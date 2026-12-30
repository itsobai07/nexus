"""A job that a power cut ended in the middle: nothing is lost, and nothing is done twice. A pretend PC, a scripted AI, no network."""
import json,time,unittest
from unittest.mock import patch
import brain,hands,models,nyx,unfinished
import test_brain

FILE=lambda path,text='milk':('files',dict(action='new_file',path=path,text=text))
class CutOff(test_brain.Base):
    def setUp(self):
        # The disk is written beside the work. Here it has to be there at once, so that the test can take it away in the middle.
        real=unfinished.save;p=patch.object(unfinished,'save',lambda mind,covered=None,now=False:real(mind,covered,True));p.start();self.addCleanup(p.stop)
        super().setUp();self.path=nyx.DATA/'unfinished.json';self.path.unlink(missing_ok=True);self.addCleanup(lambda:self.path.unlink(missing_ok=True))
    def cut(self,text,*answers,when):
        """Runs a job and gives back what stood on the disk when the AI was asked for the time number `when`: that is what a power cut leaves."""
        kept=[];real=test_brain.Script.__call__
        def watch(me,value,cloud):
            if len(me.seen)==when and self.path.is_file():kept.append(self.path.read_text(encoding='utf8'))
            return real(me,value,cloud)
        with patch.object(test_brain.Script,'__call__',watch):self.say(text,*answers)
        self.assertFalse(self.path.exists(),'a finished job must leave nothing behind');self.assertEqual(len(kept),1)
        self.path.write_text(kept[0],encoding='utf8');self.pc.fresh() if hasattr(self.pc,'fresh') else None
        self.s.job=None;self.s.talks.clear();self.s.cancel();return json.loads(kept[0])
    def again(self,*answers,press='yes'):
        """He logs in, the page asks, and he presses "Go on"."""
        r=self.s.dispatch('unfinished',dict(tab='a'));p=r['pending'];self.assertEqual(p['kind'],'resume');self.script=test_brain.Script(*answers);self.cards=[]
        with patch.object(models,'Job',self.script):
            r=self.s.dispatch('confirm' if press=='yes' else 'deny',dict(id=p['id'],tab='a'))
            if press!='yes':return p
            m=self.s.job;self.assertEqual(r['job'],m.id);end=time.monotonic()+5
            while not m.done and time.monotonic()<end:
                q=self.s.pending
                if m.waiting and q and q['id']==m.waiting:self.cards.append(q);self.s.dispatch('confirm',dict(id=q['id'],tab='a'))
                time.sleep(.004)
            self.assertTrue(m.done);return dict(m.read(),card=p)
    def test_it_goes_on_where_it_stopped(self):
        v=self.cut('hey bro make me a list and a plan',FILE('Desktop/list.txt'),FILE('Desktop/plan.txt','go'),'[happy] Both are there.',when=1);self.assertEqual((v['said'],len(v['steps'])),('hey bro make me a list and a plan',1))
        r=self.again(FILE('Desktop/plan2.txt','go'),'[happy] The rest is done too.');rows={x['label']:x['value'] for x in r['card']['details']['rows']}
        self.assertEqual(rows['You said'],'hey bro make me a list and a plan');self.assertIn('list.txt',rows['Done']);self.assertEqual(r['text'],'The rest is done too.')
        sent=json.dumps(self.script.seen[0]);self.assertIn('this job was cut off here',sent);self.assertIn('list.txt',sent);self.assertEqual([s['title'].split('/')[-1] for s in r['steps'][:2]],['list.txt','plan2.txt'])
        self.assertIn('list.txt',r['steps'][-1]['result']);self.assertFalse(self.path.exists())      # what was made before the break is checked too
    def test_a_step_in_the_middle_is_unclear_and_said_so(self):
        real=hands.files;kept=[]
        def slow(mind,action,path,text):
            kept.append(self.path.read_text(encoding='utf8'));return real(mind,action,path,text)
        with patch.object(hands,'files',slow):self.say('hey bro make me a list',FILE('Desktop/list.txt'),'[happy] There.')
        self.path.write_text(kept[0],encoding='utf8');self.s.job=None;self.s.talks.clear();r=self.again('[calm] It is there already, I looked.')
        self.assertIn('nobody knows whether it worked',json.dumps(self.script.seen[0]));self.assertEqual((r['steps'][0]['state'],r['steps'][0]['result']),('failed','Cut off here.'))
        self.assertIn('Cut off at',[x['label'] for x in r['card']['details']['rows']])
    def test_what_he_pressed_before_the_break_is_never_done_twice(self):
        gone=[];order=('files',dict(action='delete',path='Desktop/old.txt',text=''));f=self.pc.home/'Desktop'/'old.txt';f.parent.mkdir(parents=True,exist_ok=True);f.write_text('x')
        import explorer
        def bin_(session,b):gone.append(b);kept.append(self.path.read_text(encoding='utf8'));return dict(message='It is in the Recycle Bin.')
        kept=[]
        with patch.object(explorer,'delete',bin_):
            self.say('hey bro throw old.txt on my desktop away',order,'[calm] Gone.');self.assertEqual((len(gone),len(self.cards)),(1,1));v=json.loads(kept[0]);self.assertEqual(v['once'][0][1],False)
            # The power went while it was being done. Afterwards the same card may not come again.
            self.path.write_text(kept[0],encoding='utf8');self.s.job=None;self.s.talks.clear();r=self.again(order,'[worried] It was pressed before, I did not do it again.')
        self.assertEqual((len(gone),self.cards),(1,[]));self.assertIn('not done a second time',self.tool()['failed']);self.assertIn('Never do them again',json.dumps(self.script.seen[0]))
    def test_a_press_that_can_not_be_written_down_does_nothing(self):
        import explorer
        gone=[];full=[True];real=unfinished._write;order=('files',dict(action='delete',path='Desktop/old.txt',text=''));f=self.pc.home/'Desktop'/'old.txt';f.parent.mkdir(parents=True,exist_ok=True);f.write_text('x')
        def disk(row,place):
            if row['once']:self.assertTrue(self.s.job.pressed)      # a slow disk must not count as "no button in time"
            if row['once'] and full:raise OSError(28,'No space left on device')
            real(row,place)
        with patch.object(explorer,'delete',lambda s,b:gone.append(b) or dict(message='It is in the Recycle Bin.')),patch.object(unfinished,'_write',disk):
            self.say('hey bro throw old.txt on my desktop away',order,'[worried] That did not work.');self.assertEqual((gone,len(self.cards)),([],1));self.assertIn('could not write down',self.tool()['failed'])
            # With room on the disk the same wish works, and it is not taken for one that was done before.
            full.clear();self.say('hey bro throw old.txt on my desktop away',order,'[calm] Gone.');self.assertEqual((len(gone),len(self.cards)),(1,1));self.assertNotIn('failed',self.tool())
    def test_a_full_disk_at_the_end_does_not_hang_nyx(self):
        from pathlib import Path
        write,text=unfinished._write,Path.write_text
        def full(row,place):
            if 'why' in row:raise OSError(28,'No space left on device')
            write(row,place)
        def plain(p,*a,**k):
            if p.name=='unfinished.json':raise OSError(28,'No space left on device')
            return text(p,*a,**k)
        with patch.object(unfinished,'_write',full),patch.object(Path,'write_text',plain):self.say('hey bro make me a list and a plan',FILE('Desktop/list.txt'),ValueError('DeepSeek credit is used up.'))      # say() waits until he is done
    def test_his_words_do_not_stay_on_the_disk_when_nobody_can_go_on(self):
        job=lambda age:json.dumps(dict(id='x',said='my secret job',at=time.time()-age,lines=[],steps=[],talk=[],once=[],made=[]));part=self.path.with_name('unfinished.part');self.path.parent.mkdir(parents=True,exist_ok=True)
        for text in (job(4*86400),'{"said":"my secret jo'):
            self.path.write_text(text,encoding='utf8');part.write_text(text,encoding='utf8');self.assertEqual(self.s.dispatch('unfinished',dict(tab='a')),{});self.assertEqual([p.name for p in (self.path,part) if p.exists()],[],text)
        # After a power cut the clock can be behind for a while. That is no reason to throw a good job away.
        self.path.write_text(job(-3600),encoding='utf8');self.assertIsNone(unfinished._read());self.assertTrue(self.path.exists())
    def test_a_permission_may_be_given_again(self):
        self.assertFalse(unfinished.once(dict(kind='hands',title='Let NYX work in Excel?')));self.assertFalse(unfinished.once(dict(kind='web',title='Open x.example?')));self.assertTrue(unfinished.once(dict(kind='web',title='Send this mail?')))
    def test_cancel_throws_it_away(self):
        self.cut('hey bro make me a list',FILE('Desktop/list.txt'),'[happy] There.',when=1);self.again(press='no');self.assertFalse(self.path.exists());self.assertEqual(self.s.dispatch('unfinished',dict(tab='a')),{})
    def test_go_on_works_in_words(self):
        self.cut('hey bro make me a list and a plan',FILE('Desktop/list.txt'),'[happy] There.',when=1)
        r=self.say('ok bro where did we stop');self.assertEqual(r['pending']['kind'],'resume');r=self.say('go on','[happy] All done now.');self.assertEqual(r['text'],'All done now.');self.assertIn('this job was cut off here',json.dumps(self.script.seen[0]))
        r=self.say('go on','[calm] With what?');self.assertNotIn('this job was cut off',json.dumps(self.script.seen[0]))       # nothing is left
    def test_when_the_ai_was_gone_he_can_go_on_later(self):
        self.say('hey bro make me a list and a plan',FILE('Desktop/list.txt'),ValueError('DeepSeek credit is used up.'));v=json.loads(self.path.read_text(encoding='utf8'));self.assertIn('credit',v['why'])
        r=self.say('go on','[happy] Finished.');self.assertEqual(r['text'],'Finished.');self.assertFalse(self.path.exists())
    def test_stop_and_old_or_broken_files_leave_nothing(self):
        self.say('hey bro make me a list',FILE('Desktop/list.txt'),ValueError('Stopped.'));self.assertFalse(self.path.exists())
        for text in ('{','[]','{"said":1}',json.dumps(dict(id='x',said='y',at=time.time()-9*86400,lines=[],steps=[],talk=[],once=[],made=[]))):
            self.path.write_text(text,encoding='utf8');self.assertEqual(self.s.dispatch('unfinished',dict(tab='a')),{},text)
    def test_only_his_own_folders_count_as_made(self):
        v=self.cut('hey bro make me a list',FILE('Desktop/list.txt'),'[happy] There.',when=1);v['made']=['C:/Windows/System32/drivers/etc/hosts',*v['made']];self.path.write_text(json.dumps(v),encoding='utf8');self.again('[calm] Ok.')
        self.assertEqual([p.name for p in self.s.talk('a').made],['list.txt'])
    def test_a_locked_nexus_tells_nothing(self):
        import door
        self.path.write_text(json.dumps(dict(id='x',said='my secret job',at=time.time(),lines=[],steps=[],talk=[],once=[],made=[])),encoding='utf8')
        with patch.object(door,'who','locked'):self.assertRaises(ValueError,self.s.dispatch,'unfinished',dict(tab='a'))
        with patch.object(door,'who','guest'):self.assertRaises(ValueError,self.s.dispatch,'unfinished',dict(tab='a'))
KILLED="""
import sys;from threading import Event;sys.path[:0]=[sys.argv[1],sys.argv[1]+'/..']
from pathlib import Path
from unittest.mock import patch
from test_brain import Script
from world import World
import models,nyx
pc=World();pc.reset();nyx.DATA=Path(sys.argv[2]);s=pc.session
class Slow(Script):
    def __call__(self,value,cloud):
        if len(self.seen)==1:Event().wait(1);print('NOW',flush=True);Event().wait(60)
        return super().__call__(value,cloud)
with patch.object(models,'Job',Slow(('files',dict(action='new_file',path='Desktop/list.txt',text='milk')),'[happy] There.')):
    s.dispatch('command',dict(kind='text',value='hey bro make me a list and a plan',tab='a',route='flash',mind=True));Event().wait(60)
"""
class PowerCut(unittest.TestCase):
    """The program is really killed in the middle, as when the power goes. No pretending about the file."""
    def test_a_killed_program_leaves_a_job_that_can_go_on(self):
        import subprocess,sys,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            p=subprocess.Popen([sys.executable,'-E','-s','-B','-W','ignore','-c',KILLED,str(Path(__file__).parent),t],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            try:self.assertEqual(p.stdout.readline().strip(),b'NOW')
            finally:p.kill();p.wait();p.stdout.close()
            with patch.object(nyx,'DATA',Path(t)):
                from types import SimpleNamespace
                v=unfinished.waiting(SimpleNamespace(job=None));self.assertEqual(v['said'],'hey bro make me a list and a plan');self.assertEqual([s['state'] for s in v['steps']],['done']);self.assertIn('list.txt',json.dumps(v['lines']))
if __name__=='__main__':unittest.main()
