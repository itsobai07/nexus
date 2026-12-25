"""Problems confirmed by the stress test of 22 December 2026. Each test states the correct behavior."""
import importlib.util,time,unittest
from unittest.mock import patch
import actions,launching,nyx,operations,server,tasks
import test_command_matrix as matrix
import test_interaction as pages

def isolated(base):
    """Reuse a fixture without running its own tests again."""
    return type('Fixture',(base,),{n:None for n in dir(base) if n.startswith('test')})

def window(pid,hw,name,title):
    row=tasks.window_row(pid,1,hw,name,title,'W',1)
    row.update(hung=False,state='normal')
    return row

class Page(isolated(pages.Interaction)):
    def show(self,*names):
        self.s=server.Session()
        self.actions.clear()
        self.windows=[pages.row()]
        self.tree['items']=[pages.control(n,key=n) for n in names]
        with patch('tasks.act',return_value=tasks.result(True,'ok')):self.ask('focus chrome')

    def test_the_named_button_is_never_shortened(self):
        for text,names,expected in [('click share screen',('Share','Share screen'),'Share screen'),
                ('click back to top',('Back','Back to top'),'Back to top'),('click left align',('Align','Left align'),'Left align'),
                ('click turn on',('Turn','Turn on'),'Turn on'),('click sign in',('Sign','Sign in'),'Sign in'),
                ('click terms and conditions',('Terms','Terms and conditions'),'Terms and conditions')]:
            with self.subTest(text=text):
                self.show(*names)
                self.confirm(self.ask(text)['pending'])
                self.assertEqual(self.actions[0]['item']['name'],expected)
        for text,only in [('click share screen','Share'),('click back to top','Back'),('click sign in','Sign'),('click turn on','Turn'),('click log in','Log')]:
            with self.subTest(text=text,only=only):
                self.show(only)
                self.assertNotIn('pending',self.ask(text))

    def test_position_words_still_work(self):
        self.show()
        self.tree['items']=[pages.control('Gmail',key='l',area='top left'),pages.control('Gmail',key='r',area='bottom right')]
        for text,key in [('click gmail on the left','l'),('click the bottom right gmail','r'),('click the gmail link at the bottom','r'),
                         ('click the gmail button that is in the top left corner','l')]:
            with self.subTest(text=text):
                for i in self.tree['items']:i['role']='Hyperlink' if 'link' in text else 'Button'
                p=self.ask(text)['pending']
                self.confirm(p)
                self.assertEqual(self.actions.pop()['item']['key'],key)

    def test_a_page_title_never_decides_which_app_moves(self):
        for text in ('minimize word','close word','close excel','minimize excel'):
            with self.subTest(text=text):
                self.show('Next')
                self.windows=[pages.row('chrome','WordPress and Excel tips - Google Chrome')]
                with patch('tasks.act',return_value=tasks.result(True,'ok')) as act,patch('models.Job') as job:
                    job.return_value.id='j'
                    reply=self.ask(text)
                act.assert_not_called()
                self.assertNotIn('pending',reply)
        with patch('tasks.act',return_value=tasks.result(True,'ok')) as act:
            choice=self.ask('minimize excel')['windowChoices']
            self.assertEqual(len(choice),1)
            act.assert_not_called()

    def test_expired_click_can_be_asked_again(self):
        self.show('Next')
        self.ask('click Next')
        with patch('time.monotonic',return_value=time.monotonic()+181):
            self.assertTrue(self.s.dispatch('status',dict(tab='a'))['expired'])
            self.assertIn('pending',self.ask('click Next'))

    def test_small_interruptions_keep_the_window(self):
        for before in ('click it','click 2','open the inbox tab','fill Search with ','click next and back'):
            with self.subTest(before=before):
                self.show('Next')
                self.ask(before)
                self.assertIn('pending',self.ask('click Next'))
        self.show('Next','Docs')
        self.ask('click Docs')
        self.assertIn('Next',str(self.ask('click Next')['pending']))
        self.show('Next')
        self.ask('click Next')
        self.s.dispatch('cancel',dict(startingMic=True,tab='a'))
        self.assertIn('pending',self.ask('click Next'))
        self.show('Next')
        with patch('actions.windows_volume',return_value=30):self.ask('volume 30')
        self.assertIn('pending',self.ask('click Next'))

    def test_code_as_a_word_is_not_the_editor(self):
        self.windows=[pages.row('Code','app.py - Visual Studio Code')]
        with patch('tasks.act',return_value=tasks.result(True,'ok')) as act,patch('models.Job') as job:
            job.return_value.id='j'
            self.ask('minimize the code')
            act.assert_not_called()
            self.ask('minimize vs code')
            act.assert_called_once()

class Commands(isolated(matrix.IsolatedSession)):
    def real_actions(self):
        spec=importlib.util.spec_from_file_location('real_actions',actions.__file__)
        real=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(real)
        return real

    def test_stop_while_opening_starts_nothing(self):
        import catalog
        exe=self.home/'fake.exe'
        exe.write_text('')
        entry=catalog.Entry('Fixture','App Paths',str(exe))
        def apps():
            self.session.emergency_stop()
            return []
        with patch.dict(actions.LAUNCH,{'Chrome':[exe]}),patch('tasks.apps',apps),patch('subprocess.Popen') as start:
            with patch.object(actions,'perform',lambda k,v:actions.launch(v)):
                with self.assertRaises(ValueError):self.ask('open chrome')
            with patch('catalog.inventory',lambda refresh=False:{entry.key:entry}):
                with self.assertRaises(ValueError):self.session.launch_request(entry.name,self.session.version,catalog.App(entry.name,(entry,)),'matrix')
            start.assert_not_called()

    def test_stop_while_reading_wifi_changes_nothing(self):
        state=dict(name='w',profile='p',state='connected')
        calls=[]
        def read():
            calls.append(1)
            if len(calls)==2:self.session.emergency_stop()
            return state
        with patch('actions.wifi',side_effect=read),patch('actions.wlan') as net,patch.object(actions,'perform',lambda k,v:PERFORM(k,v)):
            p=self.ask('disconnect wifi')['pending']
            with self.assertRaises(ValueError):self.session.dispatch('confirm',dict(id=p['id'],tab='matrix'))
            net.assert_not_called()

    def resolve(self,text,name,**args):
        reply=self.ask(text)
        job=self.session.job
        job.id='fixture';job.model=nyx.FLASH;job.start=time.monotonic();job.action=(name,args);job.snapshot=False
        job.read=lambda:dict(actionReady=True)
        return self.session.dispatch('resolve',dict(id=reply['job'],tab='matrix'))

    def test_a_model_cannot_act_on_a_refusal_or_a_story(self):
        for text in ("don't you dare open chrome",'do not ever open chrome','please never ever launch chrome'):
            with self.subTest(text=text):
                try:self.resolve(text,'open_app',app='Chrome')
                except ValueError:pass
                self.assertFalse([e for e in self.events if e[0]!='chat'])
        for name,args in [('open_app',dict(app='Chrome')),('focus_app',dict(app='Chrome')),
                          ('search_browser',dict(browser='Chrome',site='google',query='crashed yesterday'))]:
            with self.subTest(name=name):
                reply=self.resolve('my chrome crashed yesterday and i lost my work',name,**args)
                self.assertFalse([e for e in self.events if e[0]!='chat'])
                if name!='focus_app':self.assertIn('pending',reply)

    def test_taking_it_back_in_the_same_sentence_wins(self):
        for text in ('search for cats, no dont','look up my symptoms, never mind','search for cats just kidding','open chrome. actually no',
                     'minimize chrome and maximize notepad, no dont','set volume to 30 forget it','search for cats, cancel that'):
            with self.subTest(text=text):
                reply=self.ask(text)
                self.assertNotIn('pending',reply)
                self.assertNotIn('job',reply)
                self.assertFalse(self.events)
        for text in ('look up at the sky','look up to your parents'):
            self.assertIn('job',self.ask(text))

    @patch('telemetry.snapshot',lambda:{})
    def test_an_approval_belongs_to_the_tab_that_asked(self):
        for text in ('set volume to 20','lock windows','find notes.txt','remember that tea is nice'):
            with self.subTest(text=text):
                p=self.ask(text,tab='a')['pending']
                self.assertIsNone(self.session.dispatch('status',dict(tab='b'))['pending'])
                self.assertEqual(self.session.dispatch('status',dict(tab='a'))['pending']['id'],p['id'])
                for tab in ('b','a'):
                    with self.assertRaises(ValueError):self.session.dispatch('confirm',dict(id=p['id'],tab=tab))
                self.assertFalse(self.events)

    def test_search_inside_a_page_never_goes_to_the_web(self):
        for text in ('search for cats in the search box','search for cats in the page','search cats on this page'):
            with self.subTest(text=text):
                self.ask(text)
                self.assertFalse([e for e in self.events if e[0]=='web'])

    def test_every_way_to_save_a_note_checks_for_secrets(self):
        for text in ('save note my bank pin is 1234','remember that my bank pin is 1234','save note password hunter22','save note the token is abcd'):
            with self.subTest(text=text):self.assertNotIn('pending',self.ask(text))
        with self.assertRaises(ValueError):operations.check_steps([dict(action='save_note',target='my bank pin is 1234')])
        self.assertIn('pending',self.ask('save note buy milk'))

    def test_long_gaps_never_freeze_nyx(self):
        for text in ('check this text'+' '*2500+'x','search for'+' '*2500+'x and','open'+'\t'*2500+'x','fill the x with'+' '*2500,'click'+' '*2500+'x and y'):
            began=time.monotonic()
            try:self.ask(text)
            except ValueError:pass
            self.assertLess(time.monotonic()-began,1,text[:20])

    def test_two_verbs_can_be_conversation(self):
        for text in ('show me how to cook rice and save money','create a story and share it with me','check my homework, then create a quiz'):
            with self.subTest(text=text):self.assertIn('job',self.ask(text))
        self.assertNotIn('job',self.ask('open chrome and delete everything'))

    def test_stop_it_means_stop(self):
        for text in ('stop it','stop please','cancel that','abort','ok stop now','enough','never mind','nevermind'):
            with self.subTest(text=text):
                (self.home/'Downloads'/'a.zip.part').write_text('x')
                self.ask('watch my downloads')
                self.assertIsNotNone(self.session.ui.watch)
                self.assertEqual(self.ask(text)['message'],'Stopped.')
                self.assertIsNone(self.session.ui.watch)
        self.assertFalse(self.events)

    def test_it_in_a_plan_is_the_window_just_opened(self):
        rows=[window(1,1,'chrome','Old')]
        new=window(2,2,'chrome','New Tab')
        def launch(name,cancelled=None):
            rows.append(new)
            return launching.Outcome('ok',True,new)
        with patch('tasks.apps',lambda:list(rows)),patch('actions.launch',launch),patch('tasks.act',return_value=tasks.result(True,'ok')) as act:
            p=self.ask('open chrome and minimize it')['pending']
            self.session.dispatch('confirm',dict(id=p['id'],tab='matrix'))
            end=time.monotonic()+2
            while not self.session.plan.read()['done'] and time.monotonic()<end:time.sleep(.01)
        self.assertEqual([r['state'] for r in self.session.plan.read()['steps']],['done','done'])
        act.assert_called_once_with(new['id'],'minimize',2)

    def test_a_plan_checks_every_window_before_the_first_step(self):
        rows=[window(1,1,'chrome','Mail - Google Chrome'),window(2,2,'notepad','one - Notepad')]
        with patch('tasks.apps',lambda:list(rows)):
            for tail in ('is a bad idea','never','tomorrow','i dont want that'):
                reply=self.ask('minimize chrome and maximize notepad '+tail)
                self.assertNotIn('pending',reply)
                self.assertFalse([e for e in self.events if e[0]!='chat'])
            self.assertIn('Nothing was run',self.ask('minimize chrome and maximize paintbrush')['message'])
            self.assertIn('pending',self.ask('minimize chrome and maximize notepad'))
            self.assertIn('pending',self.ask('open notepad and minimize notepad'))
        self.assertFalse([e for e in self.events if e[0]!='chat'])

    def test_chat_is_not_a_literal_command(self):
        for text in ('draft an email to my teacher','filter coffee vs espresso','can you remember that movie with the robot?'):
            with self.subTest(text=text):
                reply=self.ask(text)
                self.assertNotIn('pending',reply)
                self.assertIn('job',reply)

PERFORM=actions.perform
