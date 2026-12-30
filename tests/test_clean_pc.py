"""NEXUS on a PC that is not this one: copied into a folder with spaces, an empty home, no Chrome, no Office, no Git, no keys, no name.
The real program runs as a process of its own and is asked over HTTP, as the page does. It opens no window and changes nothing outside its temporary folder."""
import http.client,json,os,re,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
START="""
import sys;sys.path.insert(0,sys.argv[1]);sys.argv=['server.py']
sys.modules['cryptography']=None       # nobody installed it there
import door,server
door.who='locked';door.starting();server.serve(server.session.dispatch)
"""
class Clean(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix='clean pc ',ignore_cleanup_errors=True);base=Path(cls.temp.name);cls.code=base/'My programs'/'NEXUS (copy)';cls.home=base/'Users'/'Zoë Ó'
        shutil.copytree(ROOT,cls.code,ignore=shutil.ignore_patterns('.git','__pycache__','tests','docs','.agents','tools'));(cls.home/'AppData'/'Local').mkdir(parents=True)
        nothing=str(base/'nothing');keep={k:os.environ[k] for k in ('SystemRoot','WINDIR','SystemDrive','COMSPEC','NUMBER_OF_PROCESSORS') if k in os.environ}
        env=dict(keep,PATH=str(Path(os.environ.get('SystemRoot','C:/Windows'))/'System32'),LOCALAPPDATA=str(cls.home/'AppData'/'Local'),APPDATA=str(cls.home/'AppData'/'Roaming'),USERPROFILE=str(cls.home),HOME=str(cls.home),HOMEDRIVE=cls.home.drive,HOMEPATH=str(cls.home)[2:],TEMP=str(base),TMP=str(base),ProgramFiles=nothing,ProgramData=nothing,COMPUTERNAME='OTHER',USERNAME='zoe',NYX_NO_LOG='1',**{'ProgramFiles(x86)':nothing})
        cls.errors=open(base/'errors.txt','w+b');cls.process=subprocess.Popen([sys.executable,'-E','-s','-B','-c',START,str(cls.code)],env=env,cwd=str(base),stdout=subprocess.PIPE,stderr=cls.errors)
        line=cls.process.stdout.readline().decode();m=re.search(r'127\.0\.0\.1:(\d+)',line)
        if not m:cls.errors.seek(0);raise AssertionError('NEXUS did not start there: '+cls.errors.read().decode('utf8','replace')[-900:])
        cls.port=int(m[1])
        # The page brings the token with it, as in the browser.
        cls.token=re.search(r'name="session" content="(\w+)"',cls.get('/desk')[1])[1]
    @classmethod
    def tearDownClass(cls):cls.process.kill();cls.process.wait();cls.process.stdout.close();cls.errors.close();cls.temp.cleanup()
    @classmethod
    def get(cls,path):
        c=http.client.HTTPConnection('127.0.0.1',cls.port,timeout=20);c.request('GET',path);r=c.getresponse();body=r.read().decode('utf8','replace');c.close();return r.status,body
    def ask(self,op,**b):
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=40);c.request('POST','/'+op,json.dumps(b),{'Origin':f'http://127.0.0.1:{self.port}','X-NX':self.token,'Content-Type':'application/json'});r=c.getresponse();out=json.loads(r.read() or b'{}');c.close();return r.status,out
    def test_a_stranger_can_start_it_and_use_it(self):
        for page in ('/','/desk','/desk/desk.js','/desk/first.js','/desk/three.js','/desk/desk.css'):self.assertEqual(self.get(page)[0],200,page)
        self.assertTrue(self.ask('door')[1]['first']);code,r=self.ask('setup');self.assertEqual((code,r['ready'],r['keys']),(200,False,dict(deepseek=False,fish=False)))
        self.assertEqual(self.ask('setup',do='name',name='Zoë')[1]['name'],'Zoë');self.ask('setup',do='pin',new='482913');self.assertEqual(self.ask('setup',do='enter')[1],dict(who='owner'))
        # Everything the desktop asks for has an answer, not an error of the program.
        for op,b in (('status',dict(tab='t',desk=True)),('settings',{}),('privacy',{}),('learned',{}),('trust',{}),('routines',{}),('unfinished',dict(tab='t')),('usage',{}),('files',dict(do='open',path='')),('phone',dict(do='state')),('catalog',{}),('icons',{}),('look',{}),('kali',{}),('share',{}),('rsa',{}),('setup',{})):
            code,r=self.ask(op,**b);self.assertIn(code,(200,400),(op,r))
            if code==400:self.assertNotIn('Traceback',r['error'])
        code,r=self.ask('command',kind='text',value='what time is it',tab='t',route='local');self.assertEqual(code,200);self.assertIn('It',str(r))
        # Without a key he says so in plain words.
        code,r=self.ask('command',kind='text',value='hey make me a nice poem about robots please bro',tab='t',route='auto',mind=True);self.assertEqual(code,200,r)
        import time
        for _ in range(100):
            a=self.ask('status',tab='t')[1].get('answer') or {}
            if a.get('done'):break
            time.sleep(.1)
        self.assertIn('key',(a.get('error') or '')+(r.get('message') or ''))
        self.assertTrue((self.home/'AppData'/'Local'/'Nexus05'/'pin.json').exists())
        self.errors.flush();self.errors.seek(0);self.assertNotIn(b'Traceback',self.errors.read())
        log=self.home/'AppData'/'Local'/'Nexus05'/'errors.log';self.assertEqual(log.read_text(encoding='utf8') if log.exists() else '','')
    def test_nothing_of_this_pc_stands_in_the_copy(self):
        me=Path.home().name
        for f in self.code.rglob('*'):
            if f.is_file() and f.suffix in ('.py','.js','.html','.css','.json','.cmd','.cs','.ps1') and f.name not in ('three.js','hls.js') and len(me)>3:self.assertNotIn(me.casefold(),f.read_text(encoding='utf8',errors='ignore').casefold(),f.name)
if __name__=='__main__':unittest.main()
