"""The workshop, the eyes for pictures, the web reader and his choice of freedom. Programs here are harmless and small, nothing is installed, no page is loaded."""
import http.client,io,json,os,sys,time,unittest
from pathlib import Path
from unittest.mock import patch
import explorer,hands,lessons,nyx,photos,trust,webread,workshop
from test_brain import Base
import subprocess
REAL,RUN=subprocess.Popen,subprocess.run
def code(action,path='',text=''):return ('code',dict(action=action,path=path,text=text))
class Work(Base):
    def setUp(self):
        super().setUp();self.f=self.pc.home/'NEXUS'/'Desktop'/'Weather';self.f.mkdir(parents=True,exist_ok=True)
        
        for p in (patch.object(workshop.subprocess,'Popen',REAL),patch.object(workshop.subprocess,'run',RUN)):p.start();self.addCleanup(p.stop)
        self.addCleanup(workshop.stop_all);workshop.RUNS.clear()
    def free(self,on=True):nyx.DATA.mkdir(parents=True,exist_ok=True);(nyx.DATA/'preferences.json').write_text(json.dumps(dict(freedom='risky' if on else 'ask')))
    def put(self,name,text):(self.f/name).write_text(text,encoding='utf8')
    def test_his_own_drawing_can_be_seen_and_kept_as_a_picture(self):
        import photos
        self.put('logo.svg','<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200"><rect width="400" height="200" fill="#d9622b"/></svg>');seen=[]
        def run(cmd,**k):
            seen.append(cmd);shot=next(c for c in cmd if c.startswith('--screenshot='))[13:];Path(shot).write_bytes(b'png');return subprocess.CompletedProcess(cmd,0)
        with patch.object(photos.subprocess,'run',run),patch.object(photos,'look',lambda p,*a,**k:(b'jpg',dict(width=800,height=400))):
            r=self.say('hey make a png of my logo',('files',dict(action='see',path='NEXUS/Desktop/Weather/logo.svg',text='save: NEXUS/Desktop/Weather/logo.png 800')),'[calm] Done.')
        self.assertEqual(r['steps'][0]['state'],'done',r['steps']);self.assertEqual((self.f/'logo.png').read_bytes(),b'png')
        # The height follows the drawing, and a page gets no right to read his other files.
        self.assertIn('--window-size=800,400',seen[0]);self.assertFalse([c for c in seen[0] if 'allow-file-access' in c or 'disable-web-security' in c or 'no-sandbox' in c])
    def test_script_files_belong_into_a_project_and_no_name_makes_a_program(self):
        import hands
        root=self.f.parent
        self.assertFalse(hands.starts(self.f/'popup.js'));self.assertTrue(hands.starts(root/'popup.js'))
        for name in ('a.ps1','a.bat','a.vbs','a.jse','a.exe'):self.assertTrue(hands.starts(self.f/name),name)
        self.put('note.txt','hello')
        for action,to in (('move','NEXUS/Desktop/Weather/run.bat'),('copy','NEXUS/Desktop/Weather/run.ps1'),('rename','run.cmd')):
            r=self.say('hey change that file for me',('files',dict(action=action,path='NEXUS/Desktop/Weather/note.txt',text=to)),'[calm] No.');self.assertEqual(r['steps'][0]['state'],'failed',r['steps'])
        self.assertTrue((self.f/'note.txt').is_file())
    def test_he_writes_runs_reads_the_error_and_puts_it_right(self):
        self.free();r=self.say('bro make me something small that adds numbers',('files',dict(action='new_file',path='NEXUS/Desktop/Adder/main.py',text='import sys\nprint(sum(map(int,sys.argv[1:]))+x)\n')),code('run','NEXUS/Desktop/Adder/main.py','2 3'),('files',dict(action='edit',path='NEXUS/Desktop/Adder/main.py',text='print(sum(map(int,sys.argv[1:]))+x)\n=>\nprint(sum(map(int,sys.argv[1:])))')),code('run','NEXUS/Desktop/Adder/main.py','2 3'),'[happy] It says 5.')
        self.assertEqual(([s['state'] for s in r['steps']],self.cards),(['done','failed','done','done','done'],[]));said=[m['content'] for m in self.script.seen[-1] if m['role']=='tool'];self.assertIn('NameError',said[1]);self.assertIn('5',json.loads(said[3])['details'])
    def test_what_can_do_harm_shows_a_card_whatever_he_chose(self):
        self.free()
        for text,why in (('import shutil;shutil.rmtree("x")','delete files'),('import subprocess\nsubprocess.run(["cmd"])','other programs'),('open("../deepseek-api.env")','private things'),('import winreg','deep into Windows')):
            self.put('main.py',text);self.say('hey start that weather thing',code('run','NEXUS/Desktop/Weather/main.py'),'[calm] Ok.',press='no');self.assertEqual(len(self.cards),1,text);self.assertIn(why,self.cards[0]['details']['explanation'])
        # A download may hold anything, so it asks. What he wrote himself in this conversation runs.
        self.put('main.py','print(1)');self.say('hey start that weather thing',code('run','NEXUS/Desktop/Weather/main.py'),'[calm] Ok.',press='no');self.assertIn('did not write it',self.cards[0]['details']['explanation']);self.s.talk('a').made|={self.f/'main.py'};self.say('hey start that weather thing',code('run','NEXUS/Desktop/Weather/main.py'),'[calm] Ok.');self.assertEqual(self.cards,[])
        # A harmless main file that uses a harmful one of its own.
        self.put('main.py','import helper');self.put('helper.py','import os\nos.remove("x")');self.say('hey start that weather thing',code('run','NEXUS/Desktop/Weather/main.py'),'[calm] Ok.',press='no');self.assertIn('helper.py',self.cards[0]['details']['explanation'])
        self.free(False);self.s.talk('a').made.clear();self.put('main.py','print(1)');self.put('helper.py','');self.say('hey start that weather thing',code('run','NEXUS/Desktop/Weather/main.py'),'[calm] Ok.');self.assertEqual(len(self.cards),1);self.assertIn('ran to the end',str(self.script.seen[-1]))
    def test_answers_servers_and_stop(self):
        self.free(False);self.free();self.s.talk('a').made|={self.f/'main.py'};self.put('main.py','n=input("Name? ")\nprint("Hi",n)');self.say('hey start that weather thing',code('run','NEXUS/Desktop/Weather','---\nNitro'),'[calm] Ok.');self.assertIn('Hi Nitro',str(self.script.seen[-1]))
        self.put('main.py','import time\nprint("Running on http://127.0.0.1:5000")\ntime.sleep(60)')
        with patch.object(workshop,'EARLY',.3):self.say('hey start that weather thing',code('run','NEXUS/Desktop/Weather'),code('list'),code('stop'),'[calm] Ok.')
        said=[json.loads(m['content']) for m in self.script.seen[-1] if m['role']=='tool'];self.assertIn('http://127.0.0.1:5000',said[-3]['result']);self.assertIn('main.py',said[-2]['details']);self.assertIn('Stopped',said[-1]['result']);time.sleep(.3);self.assertFalse([r for r in workshop.RUNS.values() if r.alive()])
    def test_packages_stay_in_the_project(self):
        self.free();lines=[];p=patch.object(workshop,'start',lambda mind,name,line,folder,s,given='',stay=False:lines.append((line,folder)) or type('R',(),dict(code=0,alive=lambda s:False,tail=lambda s:'',id='x',out='',name=name))());p.start();self.addCleanup(p.stop)
        self.say('hey get requests for the weather thing',code('setup','NEXUS/Desktop/Weather','requests, rich>=13'),'[calm] Ok.');self.assertEqual(self.cards,[]);self.assertEqual(lines[0][0][1:],['-m','venv','.venv']);self.assertIn(':all:',lines[1][0]);self.assertEqual(lines[1][0][-2:],['requests','rich>=13']);self.assertEqual((self.f/'requirements.txt').read_text(),'requests\nrich>=13\n')
        for bad in ('requests; del x','--index-url http://evil.example','git+https://x.example/a','../x'):
            r=self.say('hey get that for the weather thing',code('setup','NEXUS/Desktop/Weather',bad),'[worried] No.');self.assertEqual(r['steps'][0]['state'],'failed',bad)
        r=self.say('hey get requests there',code('setup','NEXUS/Desktop','requests'),'[worried] No.');self.assertIn('folder of its own',str(self.script.seen[-1]));self.assertEqual(len(lines),2)
    def test_publishing_always_asks_and_never_takes_a_secret(self):
        self.free();done=[]
        def git(folder,*a,seconds=60,stopped=None):done.append(a);return 0,'main.py\nREADME.md' if a[0]=='ls-files' else ''
        self.put('main.py','print(1)');self.put('README.md','# Weather')
        with patch.object(workshop,'git',git):
            r=self.say('bro put the weather thing on my github',code('publish','NEXUS/Desktop/Weather','https://github.com/nitro/weather\nFirst version'),'[happy] It is up.');self.assertEqual((self.cards[0]['title'],r['steps'][0]['state']),('Publish Weather on GitHub?','done'));self.assertIn(('push','-u','origin','main'),done);self.assertIn('.env',(self.f/'.gitignore').read_text())
            self.put('main.py','password = "hunter22xyz1"');r=self.say('bro put the weather thing on my github',code('publish','NEXUS/Desktop/Weather','github.com/nitro/weather'),'[worried] No.');self.assertEqual((self.cards,r['steps'][0]['state']),([],'failed'))
            r=self.say('bro put the weather thing there',code('publish','NEXUS/Desktop/Weather','https://evil.example/a/b'),'[worried] No.');self.assertEqual(r['steps'][0]['state'],'failed')
    def test_only_what_he_saw_goes_up_and_stop_means_stop(self):
        # Real git, with a folder as the other side instead of GitHub.
        import shutil,tempfile
        t=Path(tempfile.mkdtemp());self.addCleanup(shutil.rmtree,t,True);f=t/'p';f.mkdir();(f/'a.py').write_text('print(1)');far=t/'far.git';run=lambda *a:workshop.git(f,*a)[1]
        run('init','-b','main');run('config','user.name','T');run('config','user.email','t@example.com');run('init','--bare',str(far));look=lambda:workshop.git(far,'ls-tree','-r','--name-only','main')
        run('add','-A');tree=run('write-tree');(f/'late.txt').write_text('came later');go=lambda tree,stop=lambda:False:workshop.push(f,str(t/'far').replace('\\','/'),'First',tree,stop)
        with self.assertRaisesRegex(ValueError,'changed after'):go(tree)
        self.assertNotEqual(look()[0],0);(f/'late.txt').unlink()
        with self.assertRaisesRegex(ValueError,'Stopped'):go(tree,lambda:True)
        calls=[];late=lambda:calls.append(1) or len(calls)>5
        with self.assertRaisesRegex(ValueError,'Stopped'):go(tree,late)
        self.assertNotEqual(look()[0],0);self.assertIn('It is on GitHub',go(tree)['message']);self.assertEqual(look(),(0,'a.py'))
    def test_the_emergency_stop_ends_his_programs(self):
        ended=[];r=type('R',(),dict(end=lambda s:ended.append(1)))()
        with patch.dict(workshop.RUNS,{'x':r}):
            self.s.emergency_stop();end=time.monotonic()+3
            while not ended and time.monotonic()<end:time.sleep(.01)
        self.assertEqual(ended,[1])
    def test_every_kind_of_file_of_a_project(self):
        for name,text in (('.claude-plugin/plugin.json','{"name":"x"}'),('.gitignore','.venv/'),('.env.example','DB_PASSWORD='),('hooks/hooks.json','{}'),('compose.yaml','services: {}')):
            r=self.say('hey put that into the weather thing',('files',dict(action='new_file',path='NEXUS/Desktop/Weather/'+name,text=text)),'[calm] Ok.');self.assertEqual(r['steps'][0]['state'],'done',(name,r['steps'][0]));self.assertTrue((self.f/name).is_file())
        for bad in ('.git/config','../x.txt','.ssh/id'):r=self.say('hey put that there',('files',dict(action='new_file',path='NEXUS/Desktop/Weather/'+bad,text='x')),'[worried] No.');self.assertEqual(r['steps'][0]['state'],'failed',bad)
    def test_an_order_that_broke_off_is_written_shorter(self):
        import brain
        c=brain.Calls();c.add(dict(delta=dict(tool_calls=[dict(index=0,function=dict(name='files',arguments='{"action":"new_f'))]),finish_reason='length'));(name,why),=c.finish();self.assertEqual(name,'files');self.assertIn('much shorter',str(why))
class Freedom(Base):
    def test_only_risky_things_ask(self):
        nyx.DATA.mkdir(parents=True,exist_ok=True);(nyx.DATA/'preferences.json').write_text('{"freedom":"risky"}');f=self.pc.home/'Desktop'/'a.txt';f.write_text('x')
        self.say('bro that text belongs into my documents',('files',dict(action='move',path='Desktop/a.txt',text='Documents')),'[calm] Ok.');self.assertEqual((self.cards,(self.pc.home/'Documents'/'a.txt').exists()),([],True))
        self.say('bro i never want to see that text again',('files',dict(action='delete',path='Documents/a.txt',text='')),'[calm] Ok.');self.assertEqual(len(self.cards),1)
        for kind in ('shell','power','bin','store','service','share','web','work','term','shortcut','end','force','closeall','site'):self.assertTrue(trust.risky(kind,('x','y')),kind)
class Eyes(unittest.TestCase):
    @unittest.skipUnless(os.name=='nt','Windows draws the pictures')
    def test_a_picture_and_a_part_of_it(self):
        import tempfile,device
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/'a.png';f.write_bytes(device.png(1600,800,bytes([20,40,200,0])*1600*800));data,facts=photos.look(f);self.assertEqual((data[:2],facts['width'],facts['height']),(b'\xff\xd8',1600,800));small,_=photos.look(f,crop=[0,0,250,250]);self.assertLess(len(small),len(data))
            (Path(t)/'b.png').write_text('no picture');self.assertRaises(ValueError,photos.look,Path(t)/'b.png')
class Reader(unittest.TestCase):
    PAGE='<html lang="en"><head><title>Robot arms, a short guide</title><meta name="description" content="x"><script>var a=1</script></head><body><nav><a href="/">Home</a></nav><main><h1>Robot arms</h1><p>An MG996R lifts 11 kg cm.</p>'+'<p>More words about it here.</p>'*30+'</main><img src="a.png"><footer>Imprint</footer></body></html>'
    def test_only_public_addresses(self):
        for ip in ('127.0.0.1','192.168.1.1','10.0.0.5','169.254.1.1','::1','fd00::1'):
            with patch('socket.getaddrinfo',lambda *a,ip=ip:[(0,0,0,'',(ip,0))]),self.assertRaisesRegex(ValueError,'no public'):webread.fetch('https://router.example')
        for bad in ('file:///c:/x','ftp://a.example','https://u:p@a.example/'):self.assertRaises(ValueError,webread.fetch,bad)
    def test_the_text_without_the_frame(self):
        p=webread.parse('https://a.example/x',self.PAGE);w=p.words();self.assertIn('11 kg cm',w);self.assertNotIn('Imprint',w);self.assertNotIn('var a',w);self.assertEqual((p.title,p.heads,p.links[0][0],p.images),('Robot arms, a short guide',[('h1','Robot arms')],'https://a.example/',[False]))
    def test_several_pages_at_once_and_a_check_of_a_site(self):
        head=http.client.HTTPMessage();head['Server']='nginx/1.2'
        def fetch(url,seconds=0):
            if 'dead' in url:raise ValueError('dead.example does not answer.')
            return url,200,head,self.PAGE,.2,5000
        with patch.object(webread,'fetch',fetch),patch.object(webread,'certificate',lambda h:'TLSv1.3'):
            r=webread.research('mg996r kg cm',[('Guide to robot arms','https://a.example/x'),('The same site again','https://a.example/y'),('A dead page about it','https://dead.example/')]);self.assertIn('Read 1 pages',r['message']);self.assertIn('11 kg cm',r['localText']);self.assertIn('could not be read',r['localText']);self.assertIn('https://a.example/y',r['localText'])
            r=webread.site('https://a.example/x');t=r['localText'];self.assertIn('missing HSTS',t);self.assertIn('it tells its software: nginx/1.2',t);self.assertIn('ok   one main heading',t);self.assertIn('weak pictures with a description: 0 of 1',t)
if __name__=='__main__':unittest.main()
