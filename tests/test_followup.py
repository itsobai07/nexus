"""What short replies may never do, and what the AI may never swap."""
import time,unittest
from unittest.mock import patch
import assistant_tools,commands,file_requests,followup,intent,models,nyx,sums
from world import World

def step(*actions):return dict(steps=[dict(action=a,target='chrome') for a in actions])

class Followups(unittest.TestCase):
    def setUp(self):
        self.pc=World()
        self.addCleanup(self.pc.close)
        self.pc.reset()
        (self.pc.home/'Desktop'/'rsatool').mkdir()

    def tool(self,text,name,args):
        """The AI answered this sentence with one function."""
        s=self.pc.session
        s.begin_turn(dict(tab='a'),'text',text)
        return s.run_tool(name,args,dict(text=text),s.version,'a')

    def test_the_ai_never_swaps_one_window_action_for_another(self):
        for text,name,args in [('close the rsatool folder','run_plan',step('minimize')),('please exit that thing','run_plan',step('minimize')),
                               ('shut that window','focus_app',dict(app='Chrome')),('minimize the browser thing','close_app',dict(app='chrome')),
                               ('maximize that thing','run_plan',step('minimize')),('quit it','run_plan',step('restore'))]:
            with self.subTest(text=text):
                reply=self.tool(text,name,args)
                self.assertNotIn('pending',reply)
                self.assertIn('did nothing',reply['message'])
        self.assertEqual(self.pc.events,[])
        self.assertFalse(intent.tool_conflict('hide the browser','run_plan',step('minimize')))
        self.assertFalse(intent.tool_conflict('open chrome and tidy up','run_plan',step('open')))

    def test_the_ai_can_close_a_folder_but_only_through_a_card(self):
        self.pc.ask('open rsatool folder')
        self.pc.events.clear()
        for label in ('rsatool','the rsatool folder','rsatool - File Explorer'):
            reply=self.tool('could you get that rsatool thing closed',name='close_app',args=dict(app=label))
            self.assertIn('rsatool',reply['pending']['title'])
        self.assertEqual(self.pc.events,[])
        for bad in ('',' ','x'*81,'a\nb',None,5):
            with self.assertRaises(ValueError):assistant_tools.validate('close_app',dict(app=bad))

    def test_a_correction_after_an_ai_action_works_too(self):
        s=self.pc.session
        s.did=None
        from types import SimpleNamespace
        s.job=SimpleNamespace(id='j',model=nyx.FLASH,value=dict(text='get chrome out of my face, hide it'),action=('run_plan',step('minimize')),start=time.monotonic(),read=lambda:dict(actionReady=True))
        s.job_tab='a'
        self.assertIn('pending',s.dispatch('resolve',dict(id='j',tab='a')))
        self.assertEqual(s.did.command,'window.minimize')

    def test_only_a_listed_title_reaches_the_ai(self):
        self.pc.ask('open rsatool folder')
        with patch('models.Job') as job:
            job.return_value.id='j'
            self.pc.ask('it looks nice today')
            value=job.call_args[0][0]
        self.assertEqual(value['lastAction'],'Open a folder')
        self.assertNotIn('rsatool',str(value))
        models.validate(value)
        with self.assertRaises(ValueError):models.validate(dict(value,lastAction='rsatool'))

    def test_stop_another_tab_and_time_end_the_memory(self):
        for boundary in ('stop','tab','time','new chat'):
            with self.subTest(boundary=boundary):
                self.pc.reset()
                self.pc.ask('set volume to 60')
                self.pc.events.clear()
                s=self.pc.session
                if boundary=='stop':s.emergency_stop()
                if boundary=='tab':self.pc.ask('what time is it',tab='b')
                if boundary=='new chat':s.dispatch('cancel',dict(fresh=True,tab='a'))
                with patch('time.monotonic',return_value=time.monotonic()+(followup.MEMORY+1 if boundary=='time' else 0)):self.pc.ask('more')
                self.assertEqual([e for e in self.pc.events if e[0]!='chat'],[])

    def test_yes_never_approves_a_card_and_no_ends_it(self):
        for said in ('yes','ok','do it','yes close it','approve','confirm'):
            with self.subTest(said=said):
                pending=self.pc.ask('close notepad')['pending']
                self.assertEqual(self.pc.ask(said)['pending']['id'],pending['id'])
        self.assertEqual(self.pc.events,[])
        self.assertIn('Nothing was done',self.pc.ask('no')['message'])
        self.assertIsNone(self.pc.session.pending)
        with self.assertRaises(ValueError):self.pc.confirm(pending)
        self.pc.confirm(self.pc.ask('close notepad')['pending'])
        self.assertEqual([e[1] for e in self.pc.events],['close'])

    def test_a_timer_does_not_block_stop(self):
        self.pc.ask('set a timer for 5 minutes')
        pending=self.pc.ask('close notepad')['pending']
        self.assertIn('Stopped',self.pc.ask('cancel it')['message'])
        with self.assertRaises(ValueError):self.pc.confirm(pending)
        self.assertIn('Timer: 5 minutes left',self.pc.ask('show timers')['message'])

    def test_talk_only_and_quotes_have_no_memory(self):
        self.pc.ask('set volume to 60')
        self.pc.events.clear()
        self.pc.ask('more',talkOnly=True)
        self.pc.ask('set volume to 60')
        self.pc.events.clear()
        self.pc.ask('"more"')
        self.assertEqual([e for e in self.pc.events if e[0]!='chat'],[])

    def test_a_changed_file_is_not_opened(self):
        path=self.pc.home/'Documents'/'report.pdf'
        self.pc.ask('open report.pdf')
        path.unlink()
        self.pc.events.clear()
        try:self.pc.ask('open it')
        except (ValueError,OSError):pass
        self.assertEqual([e for e in self.pc.events if e[0]=='open'],[])

    def test_long_lines_stay_fast(self):
        self.pc.ask('open chrome')
        last=self.pc.session.did
        for text in ('no '*900,'not a, '*400,'wait ,.-'*300,'close '+'a '*1400,'1+'*1400,'no i meant '+'x'*2800):
            start=time.monotonic()
            followup.read(text,last,lambda t:False)
            sums.read(text)
            self.assertLess(time.monotonic()-start,.3,text[:20])

class Sums(unittest.TestCase):
    def test_results_are_exact(self):
        for text,result in [('5 x 10','50'),('what is 7 / 2','3.5'),('2 + 3 x 4','14'),('0.1 + 0.2','0.3'),('10 divided by 4','2.5'),('1,200 times 3','3600'),('do 10-4','6'),('999999999999 x 999999999999','999999999998000000000001')]:
            with self.subTest(text=text):self.assertEqual(sums.answer(sums.read(text)[0]),result)
        with self.assertRaises(ValueError):sums.answer('1/0')

    def test_dates_scores_and_phone_numbers_are_not_sums(self):
        for text in ('what is 9/11','24/7','2026-12-22','call 555-1234','version 3.13','covid-19','route 66','5','a x b','1 x','open 7-zip','use 5 - 3 - 2 formation'):
            with self.subTest(text=text):self.assertIsNone(sums.read(text))

    def test_only_calculator_keys_are_ever_pressed(self):
        for text in ('5*10','1.5+2','7/2','9-4-1'):self.assertLessEqual(set(sums.keys(text)),sums.KEYS)
        # The standard Calculator would give another answer here.
        self.assertIsNone(sums.keys('2+3*4'))

class Narration(unittest.TestCase):
    """The AI may add a sentence beside its action. A question means it is not sure."""
    def test_a_question_wins_over_an_action(self):
        for text,acts in (('Closing it now.',True),('',True),('Did you mean the rsatool folder?',False)):
            with self.subTest(text=text):self.assertEqual(bool(self.stream(text)),acts)
    def stream(self,text):
        import json,tempfile
        from pathlib import Path
        def line(delta,finish=None):return b'data: '+json.dumps(dict(choices=[dict(delta=delta,finish_reason=finish)])).encode()+b'\n'
        frames=[line(dict(content=text)),line(dict(tool_calls=[dict(index=0,id='a',type='function',function=dict(name='close_app',arguments='{"app":"rsatool"}'))])),line({},'tool_calls'),b'data: [DONE]\n']
        with tempfile.TemporaryDirectory() as home,patch('nyx.DATA',Path(home)),patch('models.gate',models.Gate()),patch('nyx.key',return_value='fake'),patch('nyx.balance',return_value=1370000),patch('http.client.HTTPSConnection') as http:
            response=http.return_value.getresponse.return_value
            response.status=200
            response.readline.side_effect=frames
            job=models.Job(dict(text='close that',provider='flash'),True)
            job.thread.join(3)
            self.assertEqual(job.error,'')
            if job.action:self.assertEqual(job.text,'')
            return job.action
