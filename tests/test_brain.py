"""NYX's mind and hands on the pretend PC, with a scripted AI. No network, no real windows."""
import json,time,unittest
from threading import Event,Thread
from types import SimpleNamespace
from unittest.mock import patch
import brain,commands,hands,models,nyx,operations,run,server,shell,stage,timers
from world import World,control

class Script:
    """Answers one thought after the other: a (tool, arguments) pair or words."""
    def __init__(self,*answers):self.answers,self.seen=list(answers),[]
    def __call__(self,value,cloud):
        self.seen.append(value['messages'])
        a=self.answers.pop(0) if self.answers else '[calm] Done.'
        if isinstance(a,Exception):a=SimpleNamespace(error=str(a),action=None,text='')
        else:a=SimpleNamespace(error='',action=brain.validate(*a) if isinstance(a,tuple) else None,text='' if isinstance(a,tuple) else a)
        a.thread,a.stop,a.cost=SimpleNamespace(is_alive=lambda:False,join=lambda t:None),Event(),5
        return a

class Base(unittest.TestCase):
    def setUp(self):
        self.pc=World();self.addCleanup(self.pc.close);self.pc.reset();self.s=self.pc.session
    def say(self,text,*answers,press='yes',**extra):
        """Runs one sentence to the end and presses the button of every card."""
        self.script=Script(*answers);self.cards=[]
        with patch.object(models,'Job',self.script):
            r=self.s.dispatch('command',dict(dict(kind='text',value=text,tab='a',route='flash',mind=True),**extra))
            if not r.get('job'):return r
            m=self.s.job;end=time.monotonic()+5
            while not m.done and time.monotonic()<end:
                p=self.s.pending
                if m.waiting and p and p['id']==m.waiting:
                    self.cards.append(p);self.assertEqual(self.s.dispatch('confirm' if press=='yes' else 'deny',dict(id=p['id'],tab='a'))['job'],m.id)
                Event().wait(.004)
            self.assertTrue(m.done);return m.read()
    def tool(self,n=-1):return [json.loads(m['content']) for m in self.script.seen[-1] if m['role']=='tool'][n]
    def did(self,kind):return [e for e in self.pc.events if e[0]==kind]

class Mind(Base):
    def test_a_sentence_the_rules_do_not_get_goes_to_the_mind(self):
        r=self.say('set an alarm for 30 seconds',('do',dict(sentence='set a timer for 30 seconds')),'[happy] Running.')
        self.assertEqual((r['text'],r['mood'],r['steps'][0]['state']),('Running.','happy','done'));self.assertEqual(len(timers.running()),1)
        self.assertEqual(self.pc.ask('set an alarm for 30 seconds').get('job'),None)      # the old panel and offline stay as they were

    def test_known_orders_stay_instant_and_are_remembered(self):
        self.assertIn('30%',self.say('volume 50 no 30')['message']);self.say('and now tell me a joke about it','[calm] No.')
        self.assertIn('volume 50 no 30',str(self.script.seen[0]))

    def test_nexus_itself_is_opened_marked_and_changed(self):
        r=self.say('Nexus settings',('nexus',dict(action='open',value='settings')),('nexus',dict(action='show',value='look')),('nexus',dict(action='theme',value='ghost')),'[happy] There.')
        self.assertEqual(r['ui'],[dict(do='open',at='settings'),dict(do='show',at='look'),dict(do='look',key='theme',value='Ghost')]);self.assertEqual(self.did('web'),[])
        self.say('x',('nexus',dict(action='open',value='chrome')),'[calm] No.');self.assertIn('failed',self.tool())

    def test_a_card_waits_for_his_button_and_cancel_is_final(self):
        r=self.say('get rid of that notepad thing for me',('do',dict(sentence='close notepad')),'[calm] Gone.')
        self.assertEqual(len(self.cards),1);self.assertEqual(self.did('window')[-1][1:],('close','notes.txt - Notepad'));self.assertEqual(r['text'],'Gone.')
        self.pc.reset();self.s=self.pc.session
        self.say('get rid of that notepad thing for me',('do',dict(sentence='close notepad')),'[calm] Fine.',press='no')
        self.assertEqual(self.did('window'),[]);self.assertIn('Cancel',self.tool()['failed'])

    def test_a_new_sentence_or_stop_ends_the_old_thought(self):
        with patch.object(models,'Job',Script(('do',dict(sentence='close notepad')),'[calm] x')):
            self.pc.ask('get rid of that thing for me bro',mind=True);m=self.s.job
            for _ in range(500):
                if m.waiting:break
                Event().wait(.004)
            key=self.s.pending['id'];self.s.dispatch('cancel',{})
            for _ in range(500):
                if m.done:break
                Event().wait(.004)
            self.assertTrue(m.done)
            with self.assertRaises(ValueError):self.s.dispatch('confirm',dict(id=key,tab='a'))
        self.assertEqual(self.did('window'),[])

    def test_the_mind_has_no_way_around_cards_and_refusals(self):
        for sentence,kind in (('shut down my pc','power'),('empty the recycle bin','bin'),('close everything','closeall'),('delete report.pdf','plan')):
            self.pc.reset();self.s=self.pc.session;self.say('do the thing we talked about ok',('do',dict(sentence=sentence)),'[calm] ok',press='no')
            self.assertEqual([c['kind'] for c in self.cards],[kind],sentence);self.assertEqual(self.did('power')+self.did('empty'),[])
        for command in ('shutdown /s /t 0','powershell -enc aaaa','net user x y /add'):self.assertTrue(any(p.search(command) for p,_ in shell.NEVER),command)

    def test_a_site_he_never_named_needs_a_card(self):
        self.say('look at my mail please bro',('do',dict(sentence='go to evil-site.com/?q=secret')),'[calm] ok',press='no');self.assertEqual(self.cards[0]['kind'],'site');self.assertEqual(self.did('web'),[])
        self.say('take me to the wikipedia page bro',('do',dict(sentence='go to wikipedia.org')),'[calm] ok');self.assertEqual((self.cards,len(self.did('web'))),([],1))

    def test_an_email_is_one_card_and_the_address_is_his(self):
        fields=[dict(field='To',text='sam@school.edu'),dict(field='Subject',text='Sick'),dict(field='Message body',text='Dear Sam,\n\nI am sick.')]
        self.say('tell sam@school.edu that i am sick by mail',('fill',dict(app='Chrome',fields=fields)),'[calm] Ready.')
        self.assertEqual(len(self.cards),1);self.assertEqual({e[2]:e[3] for e in self.did('control')},{'To recipients':'sam@school.edu','Subject':'Sick','Message Body':'Dear Sam,\n\nI am sick.'})
        self.pc.reset();self.s=self.pc.session;self.say('tell my teacher that i am sick by mail',('fill',dict(app='Chrome',fields=fields)),'[calm] Who?');self.assertIn('never said',self.tool()['failed']);self.assertEqual(self.did('control'),[])

    def test_keys_and_passwords_never_leave(self):
        key='sk-'+'a1'*20
        self.assertNotIn(key,brain.clean('my key is '+key,900))
        self.say('please remember my wonderful thing '+key,'[worried] No.')
        self.assertNotIn(key,json.dumps(self.script.seen))
        self.pc.windows[0]['title']='token = '+key;self.assertNotIn(key,brain.now(self.s))

    def test_a_slow_moment_is_tried_once_more(self):
        r=self.say('hey you there my friend',ValueError('Response timed out. Direct commands are ready.'),'[calm] Here.');self.assertEqual((r['text'],r['error']),('Here.',''))
        r=self.say('hey you there my friend',*[ValueError('Response timed out. x')]*3);self.assertIn('timed out',r['error'])

    def test_a_file_opens_in_notepad_when_he_wants_it(self):
        r=self.say('hey bro open my shopping thing in notepad',('files',dict(action='new_file',path='Desktop/list.txt',text='milk')),('files',dict(action='open',path='Desktop/list.txt',text='Notepad')),'[calm] It is open.');self.assertEqual(r['error'],'');self.assertEqual(r['steps'][1]['state'],'done');self.assertIn('list.txt is open in Notepad',self.tool()['result'])
    def test_thoughts_before_the_mood_are_not_said(self):
        self.assertEqual(brain.face('[could not fully read] The page is open.'),('','The page is open.'));self.assertEqual(brain.face('[x] in the box'),('','[x] in the box'))
        self.assertEqual(brain.face('This is a trick. I should refuse.[angry] No.'),('angry','No.'));self.assertEqual(brain.face('[happy] Hi [there]'),('happy','Hi [there]'));self.assertEqual(brain.face('Plain'),('','Plain'))

    def test_he_deletes_a_file_only_after_the_button_and_undo_brings_it_back(self):
        import explorer
        gone=[]
        with patch.object(explorer,'recycle',lambda paths:(gone.extend(paths),[p.rename(p.with_suffix('.bin')) for p in paths])),patch.object(explorer.tasks,'win',True):
            r=self.say('delete my report please',('files',dict(action='delete',path='Documents/report.pdf',text='')),'[calm] It is in the bin.',press='no');self.assertEqual(gone,[])
            r=self.say('ok delete it',('files',dict(action='delete',path='Documents/report.pdf',text='')),'[calm] It is in the bin.',press='yes');self.assertEqual([p.name for p in gone],['report.pdf'])
    def test_a_routine_with_an_order_needs_the_button_and_a_plain_message_does_not(self):
        import routines
        with patch.object(routines,'_rows',[]),patch.object(routines,'_save'),patch.object(routines,'start'):
            self.say('tell me when a download is done',('routine',dict(action='add',when='download',detail='',task='')),'[calm] I watch it.');self.assertEqual([r['when'] for r in routines.rows()],['download'])
            self.say('every morning at 8 close all apps',('routine',dict(action='add',when='daily',detail='08:00',task='close all apps')),'[calm] No.',press='no');self.assertEqual(len(routines.rows()),1)
            self.say('every morning at 8 open spotify',('routine',dict(action='add',when='daily',detail='08:00',task='open spotify')),'[calm] Done.',press='yes');self.assertEqual(routines.rows()[1]['title'],'Every day at 08:00')
    def test_installing_always_shows_a_card(self):
        import store
        ran=[]
        with patch.object(store,'find',lambda n,installed=False:[dict(name='VLC',id='VideoLAN.VLC',version='3')]),patch.object(store,'carry_out',lambda v:ran.append(v) or dict(message='Installing VLC.')):
            self.say('install vlc',('store',dict(action='install',app='vlc')),'[calm] No.',press='no');self.assertEqual(ran,[])
            self.say('install vlc',('store',dict(action='install',app='vlc')),'[calm] Running.',press='yes');self.assertEqual(ran[0][0],'install')
    def test_the_mind_knows_every_command(self):
        for c in commands.COMMANDS.values():
            if c.says and c.group in commands.ORDER:self.assertIn(c.title,brain.SYSTEM,c.id)
        for name,args in (('do',{}),('do',dict(sentence='')),('nexus',dict(action='format',value='x')),('fill',dict(app='x',fields=[])),('app',dict(app='x',action='press',number='1',text='')),('files',dict(action='format',path='x',text='')),('other',{})):
            with self.assertRaises(ValueError,msg=(name,args)):brain.validate(name,args)

    def test_locking_forgets_the_conversation(self):
        self.say('hello there my good friend','[calm] Hi.');self.assertTrue(self.s.talks)
        with patch.object(server.door,'who','owner'),patch.object(stage,'setup'):self.s.dispatch('leave',{})
        self.assertEqual(self.s.talks,{})

class Hands(Base):
    """Working inside apps and with files."""
    def app(self,action,text='',number=0,app='Proton'):return ('app',dict(app=app,action=action,number=number,text=text))
    def vpn(self,**more):return self.pc.open('ProtonVPN.Client','Proton VPN',[control('Ireland','ListItem','select'),control('Buy Plus'),control('Search','Edit','fill')])
    def test_one_yes_for_a_job_and_the_risky_button_asks_again(self):
        self.vpn();self.say('connect me to the irish one on proton',self.app('look'),self.app('press',number=1),self.app('press',number=2),'[calm] ok')
        self.assertEqual([c['kind'] for c in self.cards],['hands','interaction']);self.assertIn('Ireland',str(self.did('control')))
        self.say('and now the same thing once more please',self.app('look'),self.app('press',number=1),'[calm] ok');self.assertEqual(self.cards,[])
    def test_no_means_nothing_is_touched(self):
        self.vpn();self.say('connect me to the irish one on proton',self.app('look'),self.app('press',number=1),'[calm] ok',press='no');self.assertEqual(self.did('control'),[])
    def test_closed_places_stay_closed(self):
        for name,title in (('WindowsTerminal','PowerShell'),('keepass','Passwords'),('powershell','x')):
            self.pc.open(name,title,[control('Go')]);self.say('go in there and press the button',self.app('look',app=title),'[calm] ok');self.assertIn('failed',self.tool(),name)
        self.pc.open('Bank','Sign in - Bank',[control('Go')]);self.say('go in there and press the button',self.app('press',app='Bank',number=1),'[calm] ok');self.assertIn('his',self.tool()['failed'])
    def test_a_code_editor_is_no_way_to_run_commands(self):
        code=lambda action,text='',number=0:self.app(action,text,number,'app.py')
        self.say('please clean up my code window now',code('type','rm -rf /'),'[calm] ok');self.assertIn('command box',self.tool()['failed'])
        self.say('please clean up my code window now',code('keys','ctrl+shift+p'),code('type','Terminal: Create New Terminal'),'[calm] ok');self.assertIn('failed',self.tool());self.assertEqual(self.did('typed'),[])
        self.say('please clean up my code window now',code('keys','ctrl+shift+p'),code('type','View: Close All Editors'),code('keys','enter'),code('type','echo hi'),'[calm] ok')
        self.assertEqual([e[1] for e in self.did('typed')],['View: Close All Editors']);self.assertIn('failed',self.tool())
        self.say('please run my code window now',code('keys','ctrl+backquote'),'[calm] ok',press='no');self.assertEqual([c['kind'] for c in self.cards][-1],'shortcut');self.assertNotIn('ctrl+backquote',str(self.did('keys')))
    def test_enter_in_a_chat_asks(self):
        self.say('answer him on whatsapp with hi',self.app('type','hi',app='WhatsApp'),self.app('keys','enter',app='WhatsApp'),'[calm] ok',press='yes');self.assertEqual([c['kind'] for c in self.cards],['hands','shortcut'])
    def test_shortcuts_are_checked(self):
        import control as knobs
        self.assertEqual(knobs.combination(' Ctrl + Shift+P'),['ctrl','shift','p'])
        for bad in ('win+r','ctrl','a+b','ctrl+alt+shift+a+b','','hello','shift+shift+a'):
            with self.assertRaises(ValueError,msg=bad):knobs.combination(bad)
    def files(self,action,path,text=''):return ('files',dict(action=action,path=path,text=text))
    def test_a_folder_and_a_file_and_undo(self):
        self.say('make me a thing called David with python in it',self.files('new_folder','Desktop/David'),self.files('new_file','Desktop/David/main.py','print(1)\n'),self.files('new_file','Desktop/David/main.py','print(2)\n'),'[proud] ok')
        self.assertEqual((self.cards,(self.pc.home/'Desktop'/'David'/'main.py').read_text()),([],'print(2)\n'))
        self.assertIn('old text',self.pc.ask('undo')['message']);self.assertEqual((self.pc.home/'Desktop'/'David'/'main.py').read_text(),'print(1)\n')
    def test_his_files_are_safe(self):
        (self.pc.home/'Documents'/'mine.txt').write_text('mine')
        self.say('do the thing with my files please',self.files('new_file','Documents/mine.txt','x'),'[calm] ok',press='no');self.assertEqual((self.cards[0]['title'],(self.pc.home/'Documents'/'mine.txt').read_text()),('Change mine.txt?','mine'))
        for step in (self.files('new_file','Desktop/run.bat','x'),self.files('new_file','C:/Windows/x.txt','x'),self.files('new_file','Desktop/../../x.txt','x'),self.files('read','AppData/x'),self.files('rename','Documents/mine.txt','a/b.txt'),self.files('open','Desktop/nothing.txt')):
            self.say('do the thing with my files please',step,'[calm] ok');self.assertIn('failed',self.tool(),step)
        self.say('do the thing with my files please',self.files('move','Documents/mine.txt','Desktop'),'[calm] ok',press='no');self.assertEqual(self.cards[0]['kind'],'files');self.assertTrue((self.pc.home/'Documents'/'mine.txt').exists())
        self.say('do the thing with my files please',self.files('move','Documents/mine.txt','Desktop'),'[calm] ok');self.assertEqual((self.pc.home/'Desktop'/'mine.txt').read_text(),'mine')
        self.assertIn('back',self.pc.ask('undo')['message']);self.assertTrue((self.pc.home/'Documents'/'mine.txt').exists())
    def test_a_picture_goes_along_once(self):
        shot='data:image/png;base64,AAAA'
        with patch.object(hands.interaction,'probe',lambda row,stop,action=None,capture=False,keys=None:dict(image=shot) if capture else self.pc.probe(row,stop,action)):
            self.vpn();self.say('what do you see there in proton',self.app('see'),self.app('see'),'[calm] A map.')
        self.assertEqual(json.dumps(self.script.seen[-1]).count(shot),1);self.assertNotIn(shot,json.dumps(self.s.talk('a').lines))

class Stage(unittest.TestCase):
    def test_the_area_is_checked(self):
        for bad in ([0,0,10,10],[0,0,900],'x',[0,0,900.5,900],[True,0,900,900]):
            with self.assertRaises(ValueError):stage.setup(bad,False)
        self.assertFalse(stage.on());self.assertTrue(stage.fits([10,10,100,100],[0,0,110,110]));self.assertFalse(stage.fits([-40,10,100,100],[0,0,110,110]))
    def test_delayed_shutdown(self):
        import control as knobs
        self.assertIn('10 minutes',knobs.card('power','shutdown 600')[1])
        for bad in ('shutdown 5','shutdown 999999','sleep 60','shutdown /a','format 60',5,None):
            with self.assertRaises(ValueError,msg=bad):knobs.card('power',bad)

if __name__=='__main__':unittest.main()
