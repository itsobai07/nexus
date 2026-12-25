"""The voice starts early, repeats known lines at once, and never says anything private."""
import http.client,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from threading import Event
import nyx,spoken
from world import World

class Fish:
    """A pretend Fish connection. Each one answers from the shared list of statuses."""
    made=[]
    plan=[]
    def __init__(self,*a,**k):
        Fish.made.append(self)
        self.sent,self.closed=0,False
    slow=[]
    def connect(self):
        wait=Fish.slow.pop(0) if Fish.slow else 0
        if isinstance(wait,Exception):raise wait
        if wait:Event().wait(wait)
    def close(self):self.closed=True
    def request(self,*a):
        self.sent+=1
        self.now=Fish.plan.pop(0) if Fish.plan else 200
        if isinstance(self.now,Exception):raise self.now
    def getresponse(self):
        chunks=[b'ab'*4000,b'cd'*4000,b'']
        return Mock(status=self.now,will_close=False,getheader=lambda *a:'audio/pcm',read1=lambda n:chunks.pop(0))

class Voice(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for p in (patch.dict(os.environ,LOCALAPPDATA=temp.name),patch('nyx.key',return_value='fixture'),patch('http.client.HTTPSConnection',Fish),patch('nyx._lines',[]),patch('nyx.time.sleep')):
            p.start();self.addCleanup(p.stop)
        Fish.made.clear();Fish.plan.clear();Fish.slow.clear();spoken._clips.clear()
        self.addCleanup(spoken._clips.clear)
        self.home=Path(temp.name)
    def sent(self):return sum(f.sent for f in Fish.made)

    def test_the_line_stays_open_between_replies(self):
        for text in ('One two.','Three four.','Five six.'):self.assertEqual(len(b''.join(nyx.fish(text))),16000)
        self.assertEqual((len(Fish.made),self.sent()),(1,3))
        with patch('time.monotonic',return_value=time.monotonic()+60):list(nyx.fish('Later.'))
        self.assertEqual(len(Fish.made),2)
        self.assertTrue(Fish.made[0].closed)

    def test_a_line_fish_closed_is_replaced_once(self):
        list(nyx.fish('One.'))
        Fish.plan[:]=[http.client.RemoteDisconnected()]
        self.assertEqual(len(b''.join(nyx.fish('Two.'))),16000)
        self.assertEqual(len(Fish.made),2)
        nyx._lines.clear()
        Fish.plan[:]=[ConnectionResetError()]
        with self.assertRaises(ConnectionResetError):list(nyx.fish('Three.'))

    def test_a_busy_moment_gets_one_more_try(self):
        Fish.plan[:]=[429]
        self.assertEqual(len(b''.join(nyx.fish('One.'))),16000)
        Fish.plan[:]=[503,503]
        with self.assertRaises(nyx.SpeechError):list(nyx.fish('Two.'))
        Fish.plan[:]=[402]
        before=self.sent()
        with self.assertRaises(nyx.SpeechError):list(nyx.fish('Three.'))
        self.assertEqual(self.sent(),before+1)

    def test_stopping_half_way_drops_the_line_and_the_clip(self):
        voice=spoken.stream('Sound muted.')
        next(voice);voice.close()
        self.assertTrue(Fish.made[0].closed)
        self.assertIsNone(spoken.saved('Sound muted.'))
        self.assertEqual(spoken._busy,0)

    def test_known_lines_start_at_once_even_after_a_restart(self):
        first=b''.join(spoken.stream('Sound muted.'))
        spoken._clips.clear()
        self.assertEqual(b''.join(spoken.stream('Sound muted.')),first)
        self.assertEqual(self.sent(),1)

    def test_fixed_lines_and_lines_he_repeats_are_written_to_the_disk(self):
        for text in ('Your exam is on Sunday.','Sound is on.'):list(spoken.stream(text))
        self.assertEqual(len(list(spoken.folder().glob('*'))),1)
        list(spoken.stream('Your exam is on Sunday.'))
        self.assertEqual((self.sent(),len(list(spoken.folder().glob('*')))),(2,2))
        with patch.object(spoken,'OWN',2):
            for i in range(4):
                for _ in 'ab':list(spoken.stream(f'Line number {i}.'))
        self.assertEqual(len(list(spoken.folder().glob('*'))),3)
        self.assertTrue(spoken._file('Sound is on.').exists())
        spoken._file('Done.').write_bytes(b'x')
        self.assertIsNone(spoken.saved('Done.'))

    def test_a_hanging_connection_is_overtaken_and_kept_for_later(self):
        Fish.slow[:]=[1.1]
        start=time.monotonic()
        self.assertEqual(len(b''.join(nyx.fish('One.'))),16000)
        self.assertLess(time.monotonic()-start,.9)
        self.assertEqual((len(Fish.made),Fish.made[0].sent,Fish.made[1].sent),(2,0,1))
        Event().wait(.9)
        self.assertEqual(len(nyx._lines),2)

    def test_a_slow_first_sentence_is_asked_twice_and_only_one_is_heard(self):
        asked=[]
        def fish(text):
            asked.append(text);mine=len(asked)
            if mine==1:Event().wait(.5)
            for i in range(3):yield bytes([mine])*4000
        with patch.object(nyx,'fish',fish),patch.object(spoken,'SECOND',.05):
            self.assertEqual(b''.join(spoken.stream('Something new today.',True)),b'\2'*12000);self.assertEqual(len(asked),2)
            asked[:]=['x'];self.assertEqual(b''.join(spoken.stream('Another new one.',True)),b'\2'*12000);self.assertEqual(len(asked),2)
        def broken(text):
            raise nyx.SpeechError('quota')
            yield
        with patch.object(nyx,'fish',broken),self.assertRaises(nyx.SpeechError):list(spoken.stream('A third one.',True))
        self.assertEqual(spoken._busy,0)

    def test_no_internet_answers_at_once(self):
        Fish.slow[:]=[OSError('offline')]*3
        start=time.monotonic()
        with self.assertRaises(OSError):list(nyx.fish('One.'))
        self.assertLess(time.monotonic()-start,.4)

    def test_preparing_never_takes_the_open_line(self):
        list(nyx.fish('One.'))
        mine=nyx._lines[-1][0]
        background=nyx.fish('Two.',own=True)
        next(background)
        self.assertIs(nyx._lines[-1][0],mine)
        self.assertEqual(mine.sent,1)
        list(background)
        for i in range(5):list(nyx.fish('Three.',own=True))
        self.assertLessEqual(len(nyx._lines),nyx.SPARE)

    def test_warming_sends_nothing(self):
        nyx.warm_voice();nyx.warm_voice()
        self.assertEqual((len(Fish.made),self.sent()),(1,0))
        list(nyx.fish('One.'))
        self.assertEqual(len(Fish.made),1)

    def test_memory_has_a_limit(self):
        for i in range(200):spoken.keep(f'Line {i}.',b'ab'*3000)
        self.assertLessEqual(len(spoken._clips),80)

class Lines(unittest.TestCase):
    def test_a_private_reply_speaks_only_a_fixed_line(self):
        pc=World()
        self.addCleanup(pc.close)
        for text in ('open report.pdf','open receipts folder','take a screenshot','what do you remember','close notepad','open the folder','opne chrome','inspect spotify','find report.pdf',
                     'show open windows','close spotfy','hibernate my pc','set a timer','delete report.pdf','minimize the code','system health','open my report'):
            with self.subTest(text=text):
                pc.reset()
                pc.ask('save note my secret plan');pc.finish()
                try:reply=pc.ask(text)
                except ValueError:continue
                if reply.get('plan') or reply.get('job'):continue
                self.assertIn('say',reply)
                if reply.get('private') or reply.get('pending'):self.assertIn(reply['say'],spoken.LINES)

    def test_ordinary_replies_are_spoken_as_they_are(self):
        pc=World()
        self.addCleanup(pc.close)
        pc.reset()
        for text in ('volume 40','battery','5 x 10','open chrome'):self.assertNotIn('say',pc.ask(text))
