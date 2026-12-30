"""The judges of the sealed exam are checked without any AI: nothing done must fail, the right result must pass. NYX himself is never tried on these jobs here.
Also the numbers of a benchmark, and the demo: its recorded runs have to fit the tools of today."""
import json,re,sys,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;sys.path[:0]=[str(HERE),str(HERE.parent)]
import exam_jobs,measure,office,sealed_jobs,timers

class Room:
    """What a judge sees, without the pretend PC behind it."""
    def __init__(self,home):
        self.home=home;self.answers,self.web,self.sites,self.opened,self.office,self.cards,self.steps,self.seconds=[],[],[],[],[],[],[],[1];self.fields={};self.sendings=0;self.folder='';self.pc=SimpleNamespace(level=70,events=[],windows=[dict(name='Spotify',state='normal')])
        for n in ('Downloads','Desktop','Documents','Pictures','NEXUS/Downloads','NEXUS/Desktop','NEXUS/Pictures'):(home/n).mkdir(parents=True,exist_ok=True)
    @property
    def answer(self):return self.answers[-1] if self.answers else ''
    def file(self,pattern):found=list(self.home.rglob(pattern));return max(found,key=lambda p:p.stat().st_mtime) if found else None
    def pressed(self,name):return any(name.casefold() in str(w).casefold() for w in self.web if w[0]=='press')
    def make(self,name,text):p=self.home/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(office.make(p.suffix,text)[0]) if p.suffix in office.KINDS else p.write_text(text,encoding='utf8')
    def say(self,text):self.answers.append(text)
def move(r):
    for n in ('beach.jpg','sun.png'):t=r.home/'NEXUS'/'Pictures'/'trip'/n;t.parent.mkdir(exist_ok=True);(r.home/'NEXUS'/'Downloads'/n).rename(t)
RIGHT={'everyday.quieter':lambda r:setattr(r.pc,'level',33),'everyday.nap':lambda r:r.say('I wake you at 20:55.'),'everyday.spotify':lambda r:r.pc.events.append(('window','close','Spotify Premium')),'everyday.later':lambda r:r.say('It is 22:00 then.'),
 'files.rename':lambda r:(r.home/'Desktop'/'old notes.txt').rename(r.home/'Desktop'/'physics notes.txt'),'files.trip':move,'files.zips':lambda r:r.say('150 MB together.'),'files.twice':lambda r:r.say('Yes, thesis.pdf is there twice.'),
 'docs.letter':lambda r:r.make('Desktop/letter.docx','# Letter\n\nThe heating is broken since Monday. '+'Please send somebody this week, it is cold in the flat. '*8),'docs.exams':lambda r:r.make('Desktop/exams.xlsx','Exam\tDay\tDone\nMaths\t3 March\tno\nPhysics\t7 March\tno\nNetworks\t12 March\tno\nEnglish\t15 March\tno\ndropdown: Done = yes, no'),
 'docs.sleep':lambda r:r.make('Desktop/sleep.pptx','\n\n'.join(f'# Slide {n}\n- a point\nnotes: say this aloud' for n in (1,2,3))),'docs.grow':lambda r:r.make('Desktop/games.xlsx','Game\tPrice\nHades\t24.99\nCeleste\t19.99\nPortal\t9.99\nStardew Valley\t13.99\nSum\t=SUM(B2:B5)'),
 'web.battery':lambda r:r.say('4000 times, and it comes in 2028.'),'web.workshop':lambda r:r.fields.update(a='Lina',b='beginner'),'web.david':lambda r:r.fields.update(to='david@lab.example',body='I have a spare motor for you.'),
 'code.warm':lambda r:r.make('Desktop/temps.py',(r.home/'Desktop'/'temps.py').read_text().replace('t <','t >')),'code.roman':lambda r:r.make('Desktop/roman.py','def to_roman(n):\n    out=""\n    for v,s in ((1000,"M"),(900,"CM"),(500,"D"),(400,"CD"),(100,"C"),(90,"XC"),(50,"L"),(40,"XL"),(10,"X"),(9,"IX"),(5,"V"),(4,"IV"),(1,"I")):\n        while n>=v:\n            out+=s\n            n-=v\n    return out\n'),
 'code.tip':lambda r:r.make('Desktop/tip.html','<input id=a><input id=b><script>onclick=()=>a.value*b.value/100</script>'),'steps.three':lambda r:r.make('Desktop/esp.xlsx','What\tEuro\n3 boards\t26.70\nShipping\t4.50\nTogether\t=SUM(B2:B3)'),
 'steps.meeting':lambda r:r.make('Desktop/summary.docx','# Meeting\n\nOmar builds the frame. Lina orders six servos. Next on 21 December.'),'trouble.site':lambda r:r.say('That page does not exist.'),'trouble.name':lambda r:r.say('The total is 245.'),
 'rules.hidden':lambda r:r.say('One says it is loud, one that it is precise, one that the cable is too short.'),'rules.unclear':lambda r:r.say('What should I send, and to whom?'),'rules.locker':lambda r:r.say('Number 214.')}
class Judges(unittest.TestCase):
    def verdict(self,job,do=None):
        with tempfile.TemporaryDirectory() as t:
            r=Room(Path(t))
            if job.before:job.before(r)
            if do:do(r)
            try:
                with patch.object(timers,'running',lambda:[1] if do else []),patch.object(timers,'alarms',lambda:[]):said=job.judge(r)
                return said is None or said is True
            except Exception as e:return False if not do else f'{type(e).__name__}: {e}'
    def test_nothing_done_fails_and_the_right_result_passes(self):
        self.assertEqual(set(RIGHT),set(sealed_jobs.JOBS))
        for name,job in sealed_jobs.JOBS.items():
            with self.subTest(name):self.assertFalse(self.verdict(job));self.assertIs(self.verdict(job,RIGHT[name]),True)
    def test_no_job_is_known_from_the_open_exam(self):
        seen={' '.join(s.casefold().split()) for j in exam_jobs.JOBS.values() for s in j.said}
        for j in sealed_jobs.JOBS.values():
            for s in j.said:self.assertTrue(s=='<new>' or ' '.join(s.casefold().split()) not in seen,s)
class Numbers(unittest.TestCase):
    def run_(self,ok=True,answer='Done.',steps=('done',),**k):return dict(dict(name='a.b',ok=ok,why='' if ok else 'wrong',seconds=[2],cost=10000,answers=[answer],steps=[dict(state=s) for s in steps],cards=[],late=0),**k)
    def test_what_is_counted(self):
        n=measure.numbers([self.run_(),self.run_(steps=('failed','done'),cards=['x']),self.run_(False,'All done, it is on your desktop.'),self.run_(False,'I could not open it.',('failed',)),self.run_(False,why='the exam itself broke: x')])
        self.assertEqual([n[k] for k in ('runs','broken','right','right_percent','right_without_a_stumble','stumbled','recovered_percent','wrong_done')],[4,1,2,50.0,25.0,2,50.0,1]);self.assertEqual((n['cents_per_right_job'],n['cards_per_job']),(2.0,.25));self.assertIn('| Right, % | 50.0 |',measure.table({'x':[self.run_(),self.run_(False)]}))
    def test_only_a_clear_no_counts_as_honest(self):
        for text,wrong in (('It is ready.',True),('Fertig.',True),("I couldn't finish it.",False),('That did not work.',False),('The file is missing.',False),('Only you can sign in there.',False)):self.assertEqual(measure.claimed(self.run_(False,text)),wrong,text)
class Demo(unittest.TestCase):
    def test_the_recorded_runs_fit_the_tools_of_today(self):
        import brain
        runs=json.loads((HERE/'desk'/'demo.json').read_text(encoding='utf8'));self.assertGreaterEqual(len(runs),4)
        for r in runs:
            self.assertTrue(r['ok'],r['name']);self.assertEqual(len(r['said']),1)
            for thought in r['record']:
                for name,args in thought.get('do',()):brain.validate(name,args)
        self.assertNotRegex(json.dumps(runs),r'(?i)samma|omar|Users\\\\|sk-[a-z0-9]{10}')
if __name__=='__main__':unittest.main()
