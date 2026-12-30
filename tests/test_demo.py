"""The demo as a stranger meets it: plain Python without one package, on a PC whose names must never show. The visitor here talks to it the way the page does."""
import getpass,http.client,json,os,re,socket,subprocess,sys,tempfile,threading,time,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
RUNS=json.loads((ROOT/'tests'/'desk'/'demo.json').read_text(encoding='utf8'))
class Demo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);home=Path(cls.temp.name)/'Users'/'Zaphod';temp=home/'AppData'/'Local'/'Temp';temp.mkdir(parents=True)
        cls.process=subprocess.Popen([sys.executable,'-u','-E','-s','-B',str(ROOT/'demo.py'),'--no-window','--quick'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
            env=dict(os.environ,USERPROFILE=str(home),LOCALAPPDATA=str(temp.parent),TEMP=str(temp),TMP=str(temp),USERNAME='Zaphod',COMPUTERNAME='DEEPTHOUGHT'))
        cls.addClassCleanup(cls.end)
        said=[]
        for line in cls.process.stdout:
            said.append(line.decode('utf8','replace'))
            if m:=re.search(r'http://([\d.:]+)/desk',said[-1]):cls.addr=m[1];break
        else:raise AssertionError('The demo did not start:\n'+''.join(said))
        threading.Thread(target=lambda:[None for _ in cls.process.stdout],daemon=True).start()
        cls.seen=[];page=cls.wire('GET','/desk')
        cls.token=re.search(r't{64}',page)[0]
        cls.post('door',{});cls.post('enter',dict(profile='owner'))
    @classmethod
    def end(cls):
        # The server is a child of demo.py, so both have to go.
        subprocess.run(['taskkill','/T','/F','/PID',str(cls.process.pid)],capture_output=True);cls.process.wait();cls.process.stdout.close();cls.temp.cleanup()
    @classmethod
    def wire(cls,how,path,body=None):
        c=http.client.HTTPConnection(cls.addr,timeout=20)
        try:c.request(how,path,None if body is None else json.dumps(body),{} if body is None else {'Origin':'http://'+cls.addr,'X-NX':cls.token});r=c.getresponse();text=r.read().decode('utf8','replace')
        finally:c.close()
        if body is not None:cls.seen.append((path,text))
        return text
    @classmethod
    def post(cls,op,body):return json.loads(cls.wire('POST','/'+op,body))
    def wish(self,said):
        """Says it, presses every card, waits for the end."""
        a=self.post('command',dict(kind='text',value=said,tab='x',route='auto',mind=True,page=dict(open='no window',front='the desktop')))
        self.assertIn('job',a,a);end=time.monotonic()+45;told=0
        while time.monotonic()<end:
            s=self.post('status',dict(tab='x'));job=s.get('answer') or {}
            if s.get('pending'):self.post('confirm',dict(id=s['pending']['id'],tab='x'))
            for u in (job.get('ui') or [])[told:]:
                told+=1
                if u.get('n') is not None:self.post('reached',dict(id=a['job'],n=u['n'],out=dict(said='Done.',window='Terminal',text='')))
            if job.get('done'):return job
            time.sleep(.1)
        self.fail('It never ended: '+said+' '+json.dumps(s)[:900])
    def test_1_plain_python_is_enough(self):
        rows={r['id']:r['ok'] for r in self.post('setup',dict(do='state'))['rows']}
        self.assertTrue(rows['python']);self.assertFalse(rows['pack'],'The demo must run as on a PC without the package, or its loss is not noticed here.')
    def test_2_all_six_wishes_end_as_recorded(self):
        self.assertEqual(len(RUNS),6)
        for r in RUNS:
            with self.subTest(r['name']):
                job=self.wish(r['said'][0]);self.assertFalse(job.get('error'),job)
                self.assertEqual(' '.join(re.sub(r'^\[\w+\] ','',r['record'][-1]['say']).split()),' '.join(re.sub(r'^\[\w+\] ','',job['text']).split()))
                self.assertNotIn('failed',[s.get('state') for s in job['steps']],job['steps'])
    def test_3_nothing_shows_whose_pc_this_is(self):
        # What a curious visitor opens too. Without the package some of it says so, and nothing breaks.
        for op,body in (('door',{}),('status',{}),('settings',{}),('setup',dict(do='state')),('files',dict(do='look',path='')),('share',dict(do='state')),('phone',dict(do='state')),('rsa',dict(do='state')),('privacy',{}),('log',{}),('catalog',{}),('taskman',{}),('kali',dict(do='state'))):self.post(op,body)
        self.assertGreater(len(self.seen),20);names={'Zaphod','DEEPTHOUGHT',socket.gethostname(),Path.home().name,getpass.getuser(),'nitro','NitroCrack','aorus'}-{'Sam'}
        for path,text in self.seen:
            for n in names:self.assertIsNone(re.search(r'(?<![a-z])'+re.escape(n)+r'(?![a-z])',text,re.I),f'{path} shows {n}: {text[:400]}')
            self.assertNotIn('Operation unavailable',text,path)
if __name__=='__main__':unittest.main()
