"""What went wrong in the live test of 24 December 2026, played again without real windows, AI or internet."""
import json,time,unittest
from types import SimpleNamespace
from unittest.mock import patch
import brain,browser,finder,hands,journal,nyx,office,operations,shell,stage,terminal,understand
from test_brain import Base

class Live(Base):
    page=dict(open='Terminal',front='Terminal',reach=True,views={'Terminal':'PS C:\\Users\\me> curl ifconfig.me'})
    def names(self,text):
        r=understand.new_folder(SimpleNamespace(text=text,lower=text.casefold()),None) if False else self.pc.ask(text)
        return r['message']
    def test_a_wish_is_no_folder_name(self):
        for text in ('make a folder robotics on my desktop with a plan for a robot arm','create a folder school and put my homework in it','make a folder for me that has all my pictures'):
            self.say(text,'[calm] ok');self.assertEqual([p.name for p in (self.pc.home/'Desktop').iterdir() if len(p.name.split())>5],[],text);self.assertTrue(self.script.seen,text)
        self.assertIn('"robot arm plans"',self.pc.ask('make a folder called robot arm plans')['message'])
    def test_undo_takes_back_everything_of_one_sentence(self):
        self.pc.level=100
        with patch('control.brightness',side_effect=lambda v=None:self.light.append(v) or v if v is not None else self.light[-1]):
            self.light=[100];self.say('hey make it 30 loud and 60 bright',('do',dict(sentence='set volume to 30')),('do',dict(sentence='brightness 60')),'[calm] ok');self.assertEqual((self.pc.level,self.light[-1]),(30,60))
            said=self.pc.ask('undo')['message'];self.assertEqual((self.pc.level,self.light[-1]),(100,100),said);self.assertIn('100%',said)
            self.assertIn('nothing to undo',self.pc.ask('undo')['message'])
    def test_two_clicks_are_two_steps_back(self):
        done=[];self.s.remember_undo('one',lambda t:done.append(1) or 'One.');self.s.remember_undo('two',lambda t:done.append(2) or 'Two.');self.assertEqual((self.s.undo(None)['message'],done),('Two.',[2]))
    def test_files_are_not_hunted_with_powershell(self):
        hunt='Get-ChildItem "$env:USERPROFILE" -Recurse -File | Sort-Object Length -Descending | Select-Object -First 5'
        self.say('hey where is my biggest video then',('powershell',dict(command=hunt,why='look')),'[calm] ok');self.assertIn('files find',self.tool()['failed'])
        for fine in ('Get-Process | Sort-Object CPU','Get-ChildItem C:\\Windows\\Temp'):self.assertIsNone(brain.HUNT.search(fine),fine)
    def test_a_command_that_was_ended_did_not_find_nothing(self):
        import run
        with patch.object(shell,'run',return_value=('No output.','It took longer than 30 seconds, so I ended it.')):
            r=run.run_shell(self.s,shell.Checked('Get-Process','read',''),self.s.version,'a')
        self.assertTrue(r['failed']);self.assertIn('does not mean there is nothing',r['message'])
    def test_tables_are_written_as_files(self):
        r=self.say('hey make me a list of costs in excel',('files',dict(action='new_file',path='Desktop/Costs.xlsx',text='Item\tQty\tPrice\tCost\nServo\t4\t8.5\t=B{r}*C{r}\nTotal\t\t\t=SUM(D2:D2)')),('files',dict(action='read',path='Desktop/Costs.xlsx',text='')),'[calm] ok')
        self.assertEqual([s['state'] for s in r['steps']],['done','done','done']);self.assertIn('formulas (2 worked out again)',r['steps'][-1]['result']);self.assertIn('D3 is 34',r['steps'][0]['result']);self.assertIn('=B{r}*C{r}',str(self.tool()))
        with patch.object(hands,'find',return_value=dict(name='EXCEL',title='Book1',hw=1,id='1-1-1')),patch.object(hands,'front',side_effect=lambda r,s:r):
            with self.assertRaisesRegex(ValueError,'files new_file'):hands.write(SimpleNamespace(stopped=lambda:False,box=False),'excel',0,'a\tb\n1\t2')
    def test_no_empty_file_instead_of_an_answer(self):
        r=self.say('make a new fresh file',('files',dict(action='new_file',path='Desktop/untitled.txt',text='')),'[calm] ok');self.assertIn('would be empty',self.tool()['failed']);self.assertFalse((self.pc.home/'Desktop'/'untitled.txt').exists())
        self.say('make an empty file called x there',('files',dict(action='new_file',path='Desktop/x.txt',text='')),'[calm] ok');self.assertTrue((self.pc.home/'Desktop'/'x.txt').exists())
    def test_the_document_answers_and_wrong_orders_are_refused(self):
        m=SimpleNamespace(stopped=lambda:False,said='',page=None);row=dict(name='WINWORD',title='Robots.docx - Word',hw=1,id='1-1-1')
        with patch.object(hands,'find',return_value=row),patch.object(office,'ask',return_value=dict(said='The text has size 16 now.',text='')) as ask:
            self.assertIn('16',hands.change(m,'word','size: 16')['message']);self.assertEqual(ask.call_args.args,('Word','size','16'))
            hands.change(m,'word','save');self.assertTrue(ask.call_args.args[2].endswith('Desktop\\Robots.docx'),ask.call_args.args)
            for bad in ('size: huge','size: 9999','cell: hello','format c:','font: "; Remove-Item x','save: ../../x.docx'):
                with self.assertRaises(ValueError,msg=bad):hands.change(m,'word',bad)
        with patch.object(hands,'find',return_value=dict(row,name='notepad')):
            with self.assertRaises(ValueError):hands.change(m,'notepad','size: 16')
    def test_a_question_in_front_of_an_app_is_the_window_to_work_in(self):
        row=dict(name='EXCEL',title='Book1 - Excel',hw=7,id='5-9-7',pid=5,canArrange=True,state='normal',active=True);ask=dict(row,hw=8,id='5-9-8',title='Save this file',dialog='Book1 - Excel',main=(row['id'],7))
        with patch.object(operations,'window_matches',return_value=[row]),patch.object(hands.tasks,'dialog',create=True,side_effect=lambda r:ask if r is row else None):self.assertEqual(hands.find('excel')['hw'],8)
    def test_the_name_an_app_was_opened_with_finds_its_window(self):
        row=dict(name='OemDrv',title='Mouse Drive Beta',hw=7,id='5-9-7',pid=5,canArrange=True,state='normal')
        with patch.object(hands,'called',{'x-11 pro gaming mouse':'oemdrv'}),patch.object(operations,'window_matches',return_value=[]),patch.object(hands.tasks,'apps',return_value=[row]),patch.object(hands.tasks,'dialog',create=True,return_value=None):self.assertEqual(hands.find('X-11 PRO Gaming mouse')['title'],'Mouse Drive Beta')

    def test_finding_files_needs_no_path(self):
        self.assertEqual(brain.validate('files',dict(action='find',path='',text='biggest videos'))[0],'files')
        with self.assertRaisesRegex(ValueError,'"text" is longer|"command" is empty'):brain.validate('powershell',dict(command='',why='x'))
    def test_an_app_that_is_not_there_is_not_hunted(self):
        self.say('hey start that krita thing',('do',dict(sentence='open Krita Pro')),'[calm] No.');self.assertIn('do not search',self.tool()['failed'])
    def test_he_stops_after_many_failures(self):
        r=self.say('hey do that strange thing',*[('do',dict(sentence='open nothing'+str(i))) for i in range(20)]);self.assertLessEqual(len(r['steps']),10);self.assertTrue(r['text'])

class Shell(Base):
    def tab(self,text):
        t=SimpleNamespace(id='t1',key='powershell',text=text,start=0,done=False,used=1,sent=[]);t.write=lambda s:(t.sent.append(s),setattr(t,'text',t.text+'\n1.2.3.4\nPS C:\\Users\\me> '))[0];return t
    def test_enter_shows_the_line_on_a_card_and_then_presses_it(self):
        t=self.tab('Windows PowerShell\nPS C:\\Users\\me> curl.exe -s ifconfig.me')
        with patch.object(terminal,'_open',{'t1':t}):
            r=self.say('you press enter',('nexus',dict(action='enter',value='now')),'[calm] ok');self.assertEqual((self.cards[0]['title'],self.cards[0]['details']['rows'][0]['value'],t.sent),('Press Enter in the Terminal?','curl.exe -s ifconfig.me',['\r']),r);self.assertIn('1.2.3.4',str(self.tool()))
    def test_no_is_no(self):
        t=self.tab('PS C:\\Users\\me> curl.exe -s ifconfig.me')
        with patch.object(terminal,'_open',{'t1':t}):self.say('you press enter',('nexus',dict(action='enter',value='now')),'[calm] ok',press='no')
        self.assertEqual(t.sent,[])
    def test_a_question_is_answered_with_what_the_card_says(self):
        t=self.tab('PS C:\\Users\\me> x\nSecurity Warning\nDo you want to continue?\n[Y] Yes  [A] Yes to All  [N] No (default is "N"):')
        with patch.object(terminal,'_open',{'t1':t}):self.say('bro just type y and then enter',('nexus',dict(action='enter',value='y')),'[calm] ok');self.assertEqual((self.cards[0]['title'],t.sent),('Answer the Terminal with "y"?',['y\r']))
    def test_secrets_dangers_and_changes_are_refused(self):
        for text,value,why in (('x\nEnter passphrase for key:','abc','secret'),('PS C:\\> ','now','Nothing there waits'),('PS C:\\> format c: /y','now',''),('x\nContinue?','rm -rf / && echo','one word')):
            with self.subTest(text),patch.object(terminal,'_open',{'t1':self.tab(text)}),self.assertRaisesRegex(ValueError,why):terminal.press_enter(SimpleNamespace(talk=SimpleNamespace(made=set()),session=self.s,ticket=self.s.version,tab='a'),value)
        t=self.tab('PS C:\\> dir')
        with patch.object(terminal,'_open',{'t1':t}):
            with self.assertRaisesRegex(ValueError,'something else'):terminal.enter_now(('t1','del x','',''))
        self.assertEqual(t.sent,[])
    def test_an_answer_is_no_command(self):
        with self.assertRaisesRegex(ValueError,'not a command'):terminal.for_mind(None,'y')
    def test_curl_is_the_real_one(self):self.assertEqual((terminal.plain_words('curl ifconfig.me'),terminal.plain_words('curl.exe x'),terminal.plain_words('echo curl x')),('curl.exe ifconfig.me','curl.exe x','echo curl x'))
    def test_he_sees_the_terminal_before_he_answers(self):
        page=dict(front='Terminal',views={'Terminal':'Do you want to run it? [Y] [N]'})
        self.assertIn('[Y] [N]',brain.now(self.s,page,'see the terminal what shall i click now ?'));self.assertNotIn('[Y] [N]',brain.now(self.s,page,'tell me a joke'))

class Play(unittest.TestCase):
    def run_it(self,*seen):
        seen=list(seen);gone=[];t=SimpleNamespace(url='https://www.youtube.com/',id='t')
        with patch.object(browser,'running',return_value=True),patch.object(browser,'_tabs',{'t':t}),patch.object(browser,'_active',{'browser':'t'}),patch.object(browser,'go',lambda t,u:gone.append(u)),patch.object(browser,'run',lambda t,c,s:seen.pop(0) if seen else None),patch.object(browser,'tell',lambda *a,**k:gone.append('click')),patch.object(browser.time,'sleep',lambda s:None):return browser.play('some lofi',seconds=.05),gone
    def test_the_first_video_runs(self):
        video=dict(url='https://www.youtube.com/watch?v=abc',name='lofi beats');said,gone=self.run_it(None,video,dict(on=False,ad=False,x=1,y=1,ready=1),dict(on=True,ad=False,x=1,y=1,ready=4));self.assertEqual((said,gone),('It plays now: lofi beats.',['https://www.youtube.com/results?search_query=some+lofi',video['url']]))
    def test_a_check_for_robots_is_his(self):
        t=SimpleNamespace(url='https://www.google.com/sorry/index',id='t')
        with patch.object(browser,'running',return_value=False),patch.object(browser,'open_tab',return_value=t),patch.object(browser,'run',return_value=None),patch.object(browser.time,'sleep',lambda s:None):self.assertIn('he is a person',browser.play('x',seconds=1))
    def test_it_says_when_nothing_plays(self):
        self.assertIn('loads too slowly',self.run_it()[0]);self.assertIn('cookies',self.run_it(dict(ask=True))[0]);self.assertIn('does not play yet',self.run_it(dict(url='https://www.youtube.com/watch?v=a',name='x'),dict(on=False,ad=False,x=1,y=1,ready=1))[0])

class Log(unittest.TestCase):
    def test_windows_says_what_really_changed(self):
        a=dict(windows={'1':('winword','Doc - Word','normal',True)},files={'Desktop/a'},sound=30);b=dict(windows={'1':('winword','Robots - Word','minimized',False),'2':('EXCEL','Book1','normal',True)},files={'Desktop/a','Desktop/Costs.xlsx'},sound=30)
        found,front=journal.changes(a,b);self.assertEqual((sorted(found),front),(sorted(['opened EXCEL "Book1"','winword shows "Robots - Word" now','winword "Robots - Word" is minimized','new file Desktop/Costs.xlsx']),'EXCEL "Book1"'))
        self.assertEqual(journal.changes(a,a)[0],[])
    def test_the_time_is_explained(self):
        r=dict(at='2026-12-25T00:00:00',how='mind',said='x',seconds=20.0,ai=[2.0,5.0],again=1,card_wait=4.0,steps=[dict(title='Open Word',state='done',ms=3000)])
        self.assertEqual(journal.spent(r),'AI 7.0 s in 2 thoughts (slowest 5.0 s, 1 asked twice), steps 3.0 s, your card 4.0 s, rest 6.0 s');self.assertIn('Open Word, 3.0 s',journal.slow([r]))
        said=journal.talk([r,dict(at='2026-12-25T00:00:09',how='voice',seconds=2.1,long=6.0,letters=80,holes=2,trouble='timeout'),dict(at='2026-12-25T00:00:09',how='windows',changed=['opened x'],front='x',crashed=['y crashed'])]);self.assertIn('spoke 6.0 s, 80 letters, 2 holes TROUBLE timeout',said);self.assertIn('WINDOWS: opened x | in front: x | CRASHED: y crashed',said)

class Money(unittest.TestCase):
    def test_a_book_of_a_closed_nexus_does_not_block_the_next_one(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as t,patch.object(nyx,'DATA',Path(t)):
            nyx.reserve(25000,1200000);nyx.sweep()
            nyx.settle(nyx.reserve(1000,1200000),900);self.assertEqual((nyx.spending()['spent'],nyx.spending()['held']),(3400,0))
if __name__=='__main__':unittest.main()
