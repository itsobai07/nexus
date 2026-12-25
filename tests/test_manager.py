"""The Task Manager and the Terminal of NEXUS. Programs and shells here are pretend, except where a test starts a small one of its own."""
import json,subprocess,sys,threading,time,unittest
from unittest.mock import patch
import commands,door,run,server,shell,taskman,tasks,terminal,trust
TABLE,END,SERVICES,TAB,FACTS=taskman.table,tasks.end_all if tasks.win else None,taskman.services,terminal.Tab,taskman.facts      # the real ones
from test_brain import Base

class Ending(Base):
    def setUp(self):
        super().setUp();self.pc.open('Discord','general - Discord');self.pc.events.clear()
    def test_a_card_names_every_part_and_only_the_button_ends_it(self):
        r=self.pc.ask('end task discord');p=r['pending'];self.assertEqual((p['title'],p['details']['button'],p['details']['warning']),('End Discord?','End it',True));self.assertIn('not saved',p['details']['explanation']);self.assertEqual(self.pc.events,[])
        self.assertIn('is ended',self.pc.confirm(p)['message']);self.assertEqual([e[1] for e in self.pc.events if e[0]=='ended'],['Discord'])
        self.assertIsNone(trust.job('end',p));self.assertEqual(commands.level('end',None),'ask')
    def test_all_parts_of_a_program_go_together(self):
        r=self.pc.ask('force quit backup');self.assertEqual(len(r['pending']['details']['rows']),2);self.pc.confirm(r['pending']);self.assertEqual(len([e for e in self.pc.events if e[0]=='ended']),2)
    def test_windows_and_nexus_stay(self):
        for name in ('lsass','explorer'):
            with self.assertRaisesRegex(ValueError,'Windows needs it'):self.pc.ask('kill the process '+name)
        mine=[dict(pid=5,parent=4,birth=1,exe='python.exe',session=1),dict(pid=4,parent=3,birth=1,exe='cmd.exe',session=1),dict(pid=3,parent=0,birth=1,exe='explorer.exe',session=1),dict(pid=9,parent=3,birth=1,exe='python.exe',session=1)]
        with patch('taskman.os.getpid',lambda:5):self.assertEqual(taskman.nexus(mine),{5,4})
        page=dict(id='x',pid=20,name='msedge',title='NEXUS // Command [1]',hw=1)
        with patch('panels.marker','NEXUS // Command [1]'),patch.object(tasks,'apps',lambda:[page]),patch('taskman.os.getpid',lambda:5):self.assertEqual(taskman.nexus([*mine,dict(pid=20,parent=3,birth=1,exe='msedge.exe',session=1),dict(pid=21,parent=20,birth=1,exe='msedge.exe',session=1)]),{5,4,20,21})
    def test_only_what_stands_on_the_card_is_ended(self):
        for bad in (None,[],'x',[['a','b']],[[1]],[[999999,1]],[[901,9010],[902,9020]]):
            with self.assertRaises(ValueError,msg=str(bad)):taskman.card(bad)
        p=self.pc.ask('end task discord')['pending'];self.pc.windows=[w for w in self.pc.windows if w['name']!='Discord']
        with patch.object(tasks,'end_all',lambda wanted:(0,0,'')):self.assertIn('already gone',self.pc.confirm(p)['message'])
    def test_a_no_in_windows_is_told_and_counts_as_failed(self):
        with patch.object(tasks,'end_all',lambda wanted:(0,1,'You said No in the Windows question, or it ran out.')):
            r=self.say('discord hangs get rid of it hard',('do',dict(sentence='end task discord')),'[worried] It still runs.');self.assertEqual(r['steps'][0]['state'],'failed');self.assertIn('still running',self.tool()['failed'])
    def test_reading_is_only_for_the_owner(self):
        for op in ('taskman','terminal'):
            for who in ('locked','guest'):
                with patch.object(door,'who',who),self.assertRaises(ValueError):self.s.dispatch(op,dict(do='list'))
    def test_groups_have_what_the_page_needs(self):
        d=taskman.handle({});g=next(g for g in d['groups'] if g['exe']=='Discord');self.assertEqual((g['kind'],len(g['procs']),g['keep']),('app',1,''));self.assertEqual(next(g for g in d['groups'] if g['exe']=='lsass')['kind'],'windows');json.dumps(d)

class Services(Base):
    def test_a_service_needs_the_card_and_the_question_of_windows(self):
        asked=[]
        def elevate(file,args):asked.append((file,args));self.pc.services[0]['state']='Running';return 0
        with patch.object(tasks,'elevate',elevate):
            p=self.pc.ask('restart the print spooler service')['pending'];self.assertEqual(p['title'],'Restart Print Spooler?');self.assertIn('Windows asks you',p['details']['explanation']);self.assertEqual(asked,[])
            self.assertEqual(self.pc.confirm(p)['message'],'Print Spooler is running now.')
        self.assertEqual(asked,[('WindowsPowerShell\\v1.0\\powershell.exe',"-NoProfile -NonInteractive -WindowStyle Hidden -Command Restart-Service -Force -Name 'Spooler' -ErrorAction Stop")])
    def test_no_and_failure_are_told(self):
        for code,words in ((None,'You said No'),(1,'did not change')):
            with patch.object(tasks,'elevate',lambda f,a:code):r=self.pc.confirm(self.pc.ask('stop the anydesk service')['pending']);self.assertIn(words,r['message']);self.assertTrue(r['failed'])
    def test_an_unexpected_break_after_the_button_is_heard_at_once(self):
        def broken(file,args):raise RuntimeError('odd')
        with patch.object(tasks,'elevate',broken):r=self.say('hey the printer thing is stuck',('do',dict(sentence='restart the print spooler service')),'[worried] It is not done.')
        self.assertEqual(r['steps'][0]['state'],'failed');self.assertIn('not done',self.tool()['failed']);self.assertLess(r['ms'],3000)
    def test_protection_and_odd_names_are_refused(self):
        self.pc.services.append(dict(name="x' ; calc '",display='Odd',state='Running',pid=1,start='',about='',other=True,keep=False))
        for bad in (('stop','WinDefend'),('restart','WinDefend'),('stop',"x' ; calc '"),('stop','nothing'),('delete','Spooler'),('start','Spooler'),('stop',),None,('stop',5)):
            with self.assertRaises(ValueError,msg=str(bad)):taskman.service_card(bad)

class Shells(Base):
    def term(self,**b):return self.s.dispatch('terminal',b)
    def test_a_tab_opens_types_and_is_read(self):
        t=self.term(do='open',cols=100,rows=30);self.assertEqual(t['name'],'PowerShell');r=self.term(do='read',at={t['id']:0})['tabs'][t['id']];self.assertTrue(r['text'].startswith('PS '))
        self.term(do='write',id=t['id'],text='hello\r');x=self.term(do='read',at={t['id']:r['at']})['tabs'][t['id']];self.assertIn('hello ok',x['text']);self.assertFalse(x['fresh'])
        self.term(do='write',id=t['id'],text='exit\r');self.term(do='read',at={t['id']:x['at']});last=self.term(do='read',at={t['id']:len(terminal._open[t['id']].text)})['tabs'][t['id']];self.assertTrue(last['done'])
        self.term(do='close',id=t['id']);self.assertEqual(self.term(do='list')['tabs'],[]);self.assertEqual(self.term(do='read',at={t['id']:0})['tabs'],{t['id']:dict(gone=True)})
    def test_a_new_tab_wakes_the_page_that_waits(self):
        t=self.term(do='open');at=len(terminal._open[t['id']].text);threading.Timer(.1,lambda:self.term(do='open')).start();begin=time.monotonic();self.assertEqual(self.term(do='read',at={t['id']:at})['tabs'],{});self.assertLess(time.monotonic()-begin,3)
    def test_wrong_requests_are_refused(self):
        t=self.term(do='open')
        for bad in (dict(do='open',shell='kali'),dict(do='open',cols=5000),dict(do='open',folder='\\\\evil\\share'),dict(do='open',folder='C:\\nowhere at all'),dict(do='write',id=t['id'],text=5),dict(do='write',id='no',text='x'),dict(do='size',id=t['id'],cols='9',rows=3),dict(do='read',at={t['id']:-1}),dict(do='read',at=[1]),dict(do='run',id=t['id'])):
            with self.assertRaises(ValueError,msg=str(bad)):self.term(**bad)
        for _ in range(terminal.TABS-1):self.term(do='open')
        with self.assertRaisesRegex(ValueError,'tabs are open'):self.term(do='open')
    def test_nyx_only_writes_a_harmless_line_and_never_presses_enter(self):
        from test_journal import PAGE
        say=lambda value:self.say('hey put that in my terminal',('nexus',dict(action='command',value=value)),'[calm] Ok.',page=dict(PAGE,reach=True))
        for bad in ('git\rstatus','git status\nexit','x\x1b[A','Remove-Item C:\\ -Recurse','powershell -enc AAAA','Set-MpPreference -DisableRealtimeMonitoring 1'):
            r=say(bad);self.assertEqual((r['steps'][0]['state'],r['ui']),('failed',[]),bad)
        with patch.object(server.brain.Mind,'reach',lambda self,do,at:dict(message=do+' '+at)):self.assertEqual(say('git status')['steps'][0]['result'],'command git status')
    def test_the_words_terminal_and_task_manager_open_the_ones_of_nexus(self):
        page=dict(open='no window',reach=True)
        for said,at in (('open terminal','terminal'),('open the task manager','task manager'),('show the taskmanager','task manager')):self.assertEqual(run.own_window(said,page)['ui'],[dict(do='open',at=at)],said)
        self.assertIsNone(run.own_window('open terminal',dict(open='no window')));self.assertEqual(run.own_window('open settings',page)['ui'],[dict(do='open',at='settings')]);self.assertIsNone(run.own_window('open windows terminal',page))

@unittest.skipUnless(tasks.win,'Windows')
class Real(unittest.TestCase):
    """Reads the real lists, and ends or drives only what the test itself started."""
    def test_every_process_is_seen_and_one_of_our_own_is_ended(self):
        child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'],creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            rows=list(TABLE());row=next(r for r in rows if r['pid']==child.pid);self.assertEqual(row['exe'].casefold(),'python.exe');self.assertGreater(len(rows),20);self.assertTrue(FACTS(row['pid'],row['birth'])[1])
            with self.assertRaisesRegex(ValueError,'changed'):END([(child.pid,row['birth']+1)])
            self.assertIsNone(child.poll());self.assertEqual(END([(child.pid,row['birth'])]),(1,1,''));self.assertIsNotNone(child.wait(3))
        finally:child.kill()
    def test_services_are_listed_and_protected(self):
        rows=SERVICES(True);self.assertGreater(len(rows),50);self.assertTrue(next(s for s in rows if s['name']=='WinDefend')['keep']);self.assertTrue(any(s['start']=='Automatic' for s in rows))
    def test_a_real_shell_answers_stops_at_ctrl_c_and_ends(self):
        key,name,line=next(s for s in terminal.shells() if s[0]=='cmd')
        t=TAB(key,name,line+' /d',90,25,terminal.Path.home())
        def until(words,seconds=8):
            end=time.monotonic()+seconds
            while words not in t.text and time.monotonic()<end:time.sleep(.03)
            self.assertIn(words,t.text)
        try:
            until('>');t.write('echo nexus-%OS%\r');until('nexus-Windows_NT');t.write('ping -n 30 127.0.0.1\r');until('TTL');t.write('\x03');until('Control-C');t.size(60,20);t.write('exit 3\r')
            end=time.monotonic()+6
            while not t.done and time.monotonic()<end:time.sleep(.03)
            self.assertEqual((t.done,t.code),(True,3))
            with self.assertRaises(ValueError):t.write('x') or t.size('a',2)
        finally:t.close()
if __name__=='__main__':unittest.main()
