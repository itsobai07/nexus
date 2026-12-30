"""The real server and the real desktop page on the pretend PC, with a pretend Windows Hello. Nothing here touches Windows.
Run: python -E -s -B tests/desk/bench.py   then open http://127.0.0.1:8437/desk and call: await checkDesk()"""
import http.client as _http,socket as _socket
WIRE=(_http.HTTPSConnection.connect,_socket.create_connection)
import sys,tempfile
from threading import Event
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from world import World
import desk,door,random,server,tasks,telemetry
# "demo": for somebody who only wants to see NYX work. Fictional files, a small pretend internet and mailbox, and real runs of the real AI that were recorded.
DEMO='demo' in sys.argv;QUICK='quick' in sys.argv      # quick: for tests, without the time to read
if DEMO:
    # Whoever looks at it, films it or shares a picture of it: no name of the real PC or its owner is on the page.
    import os
    _socket.gethostname=lambda:'LAPTOP';os.environ.update(COMPUTERNAME='LAPTOP',USERNAME='Sam')
if DEMO:
    import exam,shell
    exam.REAL['check']=shell.check;room=exam.Room();pc=room.pc
else:pc=World();pc.reset()
pc.session.did=None
server.session=pc.session
REAL=sys.argv[-1]=="real"
if REAL:
    # Only for looking at the real shells and programs by hand.
    import taskman,terminal
    for p in [p for p in pc.patches if getattr(p,"getter",None) and p.getter() in (taskman,terminal)]:p.stop();pc.patches.remove(p)
for i,(n,t) in enumerate([('chrome','Lecture 9 - Discrete math - YouTube - Google Chrome'),('Discord','NEXUS builders - Discord')]):pc.open(n,t)
for w in pc.windows:w.update(mb=120+37*w['pid'] if isinstance(w['pid'],int) and w['pid']<99 else 210,canArrange=True,canClose=True)
desk.LOOK=Path(tempfile.mkdtemp())/'desk.json'
n=[0]
def snap():
    n[0]+=1;return dict(cpu=int(22+18*random.random()),ram=61,network=random.random()**4*4000,connected=True,volume=pc.level,up=9200,host='LAPTOP',sample=n[0],free=210,disk=61,rammax=31.7,apps=tasks.apps(),top=[])
telemetry.snapshot=snap
tasks.elevate=lambda file,args:0      # the question of Windows, answered with Yes
answers=['canceled','yes']
def hello(*a,**k):
    if a[0]=='check':return 'ready'
    Event().wait(1.2);return answers.pop(0) if answers and not DEMO else 'yes'
door.hello=hello;door.who='locked';desk.prepare()
# "first" shows the first start of somebody who never used NEXUS. Otherwise this one belongs to Sam already.
import nyx,person
server.PREFS=nyx.DATA/'preferences.json';nyx.ROOT=nyx.DATA/'nothing here'
door._first='first' in sys.argv
if not door._first:server.PREFS.write_text('{"name":"Sam","speak":false}' if DEMO else '{"name":"Sam"}')      # the voice needs a key
# A pretend AI for the mind: it answers known sentences with an action, then with words.
import brain,models,stage,icons
SCRIPT={'nexus settings':[('nexus',dict(action='open',value='settings')),'[happy] Here are the NEXUS settings.'],'where is the settings':[('nexus',dict(action='show',value='settings')),'[calm] In the taskbar at the bottom. I marked it for you.'],
    'timer':[('do',dict(sentence='set a timer for 30 seconds')),'[happy] Your 30 seconds are running.'],'close notepad':[('do',dict(sentence='close notepad')),'[calm] Notepad is closed.'],'attack map':[('nexus',dict(action='open',value='earth')),'[happy] Here is what the internet does today.'],'hack':['[angry] Not on my watch. I am not opening that door for you.'],
    'long':['[proud] Here is the code you asked for.\n\n```cpp\nint main(){\n    return 0;\n}\n```\n\n- It starts\n- It ends'],'moon':[('nexus',dict(action='theme',value='Ghost')),'[happy] Cold and silver, like the real moon.']}
class Fake:
    heard=True
    def __init__(self,value,cloud=True):
        self.value,self.text,self.action,self.error,self.cost,self.stop=value,'',None,'',120,Event()
        turn=sum(m['role']=='tool' for m in value['messages'][len(value['messages'])-6:])
        turn=len([m for m in value['messages'] if m['role']=='tool'])-pc.told
        steps=next((v for k,v in SCRIPT.items() if k in value['text'].lower()),['[calm] I heard you. This is a pretend answer with a few words, so you can see how I talk.'])
        self.answer=steps[min(turn,len(steps)-1)]
        self.thread=threading.Thread(target=self.go,daemon=True);self.thread.start()
    def go(self):
        Event().wait(.05 if QUICK else .5)
        if isinstance(self.answer,tuple):self.action=self.answer;return
        for w in self.answer.split(' '):
            if self.stop.is_set():return
            self.text+=w+' ';Event().wait(0 if QUICK else .025)
import threading
pc.told=0
real_start=brain.Mind.__init__
def begin(self,session,tab,text,ticket,talk,*a,**k):
    pc.told=sum(m['role']=='tool' for m in talk.lines);real_start(self,session,tab,text,ticket,talk,*a,**k)
brain.Mind.__init__=begin
real_job=models.Job
models.Job=lambda v,cloud:Fake(v) if v.get('brain') else real_job(v,cloud)
if DEMO:
    import json as _json,exam_jobs
    RUNS={r['said'][0]:r for r in _json.loads((ROOT/'tests'/'desk'/'demo.json').read_text(encoding='utf8'))}
    class Played(Fake):
        """Plays the recorded thoughts one after the other. What they do really happens on the pretend PC, with every check and card."""
        left=[]
        def __init__(self,value,cloud=True):
            self.value,self.text,self.action,self.error,self.cost,self.stop=value,'',None,'',0,Event();plan=bool(value.get('bare'))
            now=Played.left.pop(0) if Played.left and ('plan' in Played.left[0])==plan else {}
            self.answer=now.get('plan') or now.get('say') or ([tuple(x) for x in now['do']] if now.get('do') else 'This demo has no key for the AI, so it only knows the examples on the left. With a DeepSeek key NYX answers everything.')
            self.thread=threading.Thread(target=self.go,daemon=True);self.thread.start()
        def go(self):
            Event().wait(.05 if QUICK else .9)
            if isinstance(self.answer,list):self.action=self.answer;return
            super().go()
    began=brain.Mind.__init__
    def begin2(self,session,tab,text,*a,**k):
        run=RUNS.get(' '.join(text.split()));Played.left=[dict(x) for x in run['record']] if run else []
        if run and (job:=exam_jobs.JOBS.get(run['name'])) and job.before:
            try:job.before(room)
            except OSError:pass         # its files are there from the last time
        k['provider']='auto' if run and any('plan' in x for x in run['record']) else 'flash';began(self,session,tab,text,*a[:2],**{**dict(zip(('provider','page'),a[2:])),**k})
    brain.Mind.__init__=begin2;models.Job=lambda v,cloud:Played(v) if v.get('brain') else real_job(v,cloud)
    server.ASSETS['/desk/demo.js']='../tests/desk/demo.js'
stage.setup=lambda rect,front:print('STAGE',rect,front,flush=True)
if 'floats' in sys.argv:stage.on=lambda:True;stage._mine={pc.windows[0]['hw']:1}
# The pretend PC has no internet. The scenes get small pretend answers, or a snapshot from the folder in NYX_WORLD.
import json,livemap,os,time
def pretend(part):
    folder=os.environ.get('NYX_WORLD')
    if folder and (Path(folder)/(part+'.json')).exists():return json.loads((Path(folder)/(part+'.json')).read_text(encoding='utf8'))
    end=lambda i,**k:dict(dict(ip='203.0.113.'+str(i),port=443,n=1+i%3,home=False,what='secure web',who=('Google','Cloudflare','Amazon','Microsoft')[i%4],land='US'),**k)
    app=lambda name,ends,level='fine',why=(),**k:dict(app=name,about=name,company='Maker of '+name,path='C:/Programs/'+name+'.exe',signed=level!='look',level=level,why=list(why),count=sum(e['n'] for e in ends),ends=ends)
    hole=lambda n,ransom=False:dict(id='CVE-2026-1',maker='Maker',product=n,name=n,about='A pretend hole lets strangers run their own code.',do='Update',added='2026-12-20',ransom=ransom,here=True)
    return dict(source='Pretend data',at=time.time(),**dict(
        pc=dict(ready=True,total=17,doors=[dict(port=7070,app='AnyDesk',what='Remote control',tries=0,level='look',why='Others can try to control your PC through it.'),dict(port=445,app='System',what='Windows file sharing',tries=41962,level='fine',why='')],
            apps=[app('AnyDesk',[end(3)],'look',['With this program other people can see or control your PC.']),app('chrome',[end(i) for i in range(6)]),app('Spotify',[end(9),end(10,home=True,ip='192.168.1.4',who='Your home',land='')]),app('Discord',[end(12,port=80,what='web, not encrypted'),end(13)],'note',['One line is without encryption.'])]),
        weak=dict(asked=time.time(),busy=False,error='',total=120,known=1863,rows=[dict(name='WinRAR',id='RARLab.WinRAR',version='7.11',new='7.30',hole=hole('WinRAR',True),level='danger'),dict(name='Windows',id='',version='',new='',hole=hole('Windows'),level='self'),dict(name='VLC media player',id='VideoLAN.VLC',version='3.0.21',new='3.0.24',hole=None,level='update')]),
        hits=dict(total=3,since='2026-12-21',until='2026-12-23',kinds=[['Healthcare',2]],targets=[dict(code='US',n=2,lat=39.5,lon=-98.4,kinds=['Healthcare'],groups=['pretend']),dict(code='DE',n=1,lat=51,lon=10.3,kinds=[],groups=['pretend'])],origins=[dict(code='BG',n=8153,lat=42.7,lon=25.4)]))[part])
# A pretend Earth: a page of its own that answers like src/nexus.js in gods-eye-view. NYX_EARTH=address shows a running one.
import earthview,http.server as _web,threading as _threads
class Globe(_web.BaseHTTPRequestHandler):
    def do_GET(self):
        page=b"""<body style='background:#0a1a22;color:#8fc'>Pretend Earth<script>let on=new Set(['flights']);addEventListener('message',e=>{const m=e.data;if(m.type==='nexus:hello'){parent.postMessage({type:'nexus:ready'},e.origin);return}if(m.type!=='nexus:do')return;if(m.name==='set_layer_visibility')m.args.enabled?on.add(m.args.layerId):on.delete(m.args.layerId);document.body.append(document.createElement('br'),m.name+' '+JSON.stringify(m.args));parent.postMessage({type:'nexus:done',id:m.id,ok:true,result:m.name==='layers'?['flights','satellites','earthquakes','cctv'].map(id=>({id,on:on.has(id)})):{ok:true,did:m.name}},e.origin)})</script>"""
        self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(page)
    def log_message(self,*a):pass
def pretend_earth(page):
    if os.environ.get('NYX_EARTH')=='real':return earth_start(page)
    if os.environ.get('NYX_EARTH'):return dict(url=os.environ['NYX_EARTH'])
    if not hasattr(pretend_earth,'at'):
        web=_web.ThreadingHTTPServer(('127.0.0.1',0),Globe);_threads.Thread(target=web.serve_forever,daemon=True).start();pretend_earth.at='http://localhost:'+str(web.server_port)
    return dict(url=pretend_earth.at)
earth_start=earthview.start;earthview.start=pretend_earth
real_look=livemap.look
livemap.look=lambda b:real_look(b) if b.get('part') in ('cams','camline') or b.get('part') not in livemap.PARTS else pretend(b['part'])
# Cameras: one pretend photo, everything else is switched off. NYX_CAMS=1 asks the real public cameras.
import base64,cameras
if os.environ.get('NYX_CAMS'):
    class Line(cameras.http.client.HTTPSConnection):
        def __init__(self,*a,**k):super().__init__(*a,**k);self._create_connection=WIRE[1]
        connect=WIRE[0]
    cameras.http=type('http',(),dict(client=type('client',(),dict(HTTPSConnection=Line,HTTPException=cameras.http.client.HTTPException))))
else:
    PHOTO=base64.b64decode('/9j/4AAQSkZJRgABAQAAAQABAAD/4gHYSUNDX1BST0ZJTEUAAQEAAAHIAAAAAAQwAABtbnRyUkdCIFhZWiAH4AABAAEAAAAAAABhY3NwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAQAA9tYAAQAAAADTLQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAlkZXNjAAAA8AAAACRyWFlaAAABFAAAABRnWFlaAAABKAAAABRiWFlaAAABPAAAABR3dHB0AAABUAAAABRyVFJDAAABZAAAAChnVFJDAAABZAAAAChiVFJDAAABZAAAAChjcHJ0AAABjAAAADxtbHVjAAAAAAAAAAEAAAAMZW5VUwAAAAgAAAAcAHMAUgBHAEJYWVogAAAAAAAAb6IAADj1AAADkFhZWiAAAAAAAABimQAAt4UAABjaWFlaIAAAAAAAACSgAAAPhAAAts9YWVogAAAAAAAA9tYAAQAAAADTLXBhcmEAAAAAAAQAAAACZmYAAPKnAAANWQAAE9AAAApbAAAAAAAAAABtbHVjAAAAAAAAAAEAAAAMZW5VUwAAACAAAAAcAEcAbwBvAGcAbABlACAASQBuAGMALgAgADIAMAAxADb/2wBDABALDA4MChAODQ4SERATGCgaGBYWGDEjJR0oOjM9PDkzODdASFxOQERXRTc4UG1RV19iZ2hnPk1xeXBkeFxlZ2P/2wBDARESEhgVGC8aGi9jQjhCY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2P/wAARCAAkAEADASIAAhEBAxEB/8QAFwABAQEBAAAAAAAAAAAAAAAAAAUGBP/EACYQAQAAAgcJAAAAAAAAAAAAAAADBQEREhM0gbECBBUhQWNxouH/xAAYAQEBAQEBAAAAAAAAAAAAAAAAAgMBBP/EABsRAQEAAgMBAAAAAAAAAAAAAAACAQMxMkEh/9oADAMBAAIRAxEAPwDPg792l1/A2Yt7ZtV8rNfXy0qsT9yjE5rhwCpwjv8Ap9S3JrFcFTmeQBSQABdluBh560oS7LcDDz1pY7urbT2dTMNOzCdHru7wAehgAAAAAAAAAA//2Q==')
    def pretend_relay(path):
        cam,url,kind=cameras.address(path)
        if kind!='image/jpeg':raise ValueError('This camera is switched off right now.')
        cameras.lines[cam['id']]=dict(host='cameras.example',step='film done',got=len(PHOTO),size=len(PHOTO),answer=.2)
        yield kind,len(PHOTO);yield PHOTO
    cameras.relay=pretend_relay
# Neither the real Chrome nor the real Recycle Bin.
import browser,explorer
places,web=dict(browser=(0,0)),dict(tabs=[],active=None,running=True,signing=False,folder='C:/Users/me/NEXUS/Downloads',downloads=[dict(id='d1',name='arduino-ide_2.3.6_Windows_64bit.exe',state='loading',part=42,size=161000000,got=67600000,speed=5200000,where='C:/Users/me/NEXUS/Downloads',site='arduino.cc'),dict(id='d2',name='Physics chapter 4.pdf',state='done',part=100,size=2400000,got=2400000,speed=0,where='C:/Users/me/NEXUS/Downloads',site='uni')])
def pretend_web(b):
    do=b.get('do')
    if do in ('open','go'):
        url=browser.wish(b['url']);t=dict(id=str(len(web['tabs'])+1)+do,title='Page of '+browser.site(url),url=url,site=browser.site(url),loading=False)
        if do=='open' or not web['tabs']:web['tabs'].append(t)
        else:web['tabs'][-1]=t
        web['active']=t['id']
    elif do=='save_to':web['folder']=b['path']
    elif do=='stop_load':web['downloads'][0]['state']='stopped'
    elif do=='forget_load':web['downloads']=[d for d in web['downloads'] if d['id']!=b['id']]
    elif do=='pick':web['active']=b['id']
    elif do=='close':
        web['tabs']=[t for t in web['tabs'] if t['id']!=b.get('id')];web['active']=web['tabs'][-1]['id'] if web['tabs'] else None
    elif do=='place' and b.get('rect'):browser.area(b['rect'])
    print('WEB',b,flush=True);return json.loads(json.dumps(web))
if not REAL:browser.handle=pretend_web
binned=[]
def recycle(paths):
    for p in paths:binned.append(p);p.rename(p.with_name('.binned-'+p.name))
def restore(paths):
    for p in paths:p.with_name('.binned-'+p.name).rename(p)
    return len(paths)
explorer.recycle,explorer.restore=recycle,restore
import kali,os,kalitools
if 'kali' in sys.argv:      # his real machine, only for looking by hand
    kali.box=lambda:Path(os.environ['LOCALAPPDATA'])/'Nexus05'/'kali'
    for p in [p for p in pc.patches if getattr(p,'attribute','') in ('run','Popen') and p.getter().__name__=='subprocess']:p.stop();pc.patches.remove(p)
else:
    kali.state=lambda:dict(vmware=True,machine='kali.vmx',running=True,linked=True,ip='192.168.1.2',ready=True,say='Kali GNU/Linux Rolling, 8 processors, 54G free')
    kali.look=lambda:dict(have=[p for p in kali.programs() if p not in ('gdb','lynis')],menu=[dict(name=n,say='Network exploration tool',kind='network information',program=n) for n in ('nmap','spiderfoot','yersinia')])
    kali.files=lambda:['holiday.jpg'];kali.prepare=lambda again=False:None
    kali.mine=lambda:[dict(name='skyscan',where='/home/kali/skyscan',kind='folder',at=1798100000,harm=False),dict(name='robin',where='/home/kali/robin',kind='folder',at=1798000000,harm=False),dict(name='zphisher',where='/home/kali/zphisher',kind='folder',at=1797000000,harm=True)]
    kali.learned=lambda:dict(robin='It searches the dark web through Tor and lets an AI sum up what it finds. Start: python ui.py. Watch out: it needs an AI key and Tor.')
    kali.remote=lambda command,*a,**k:(0,'PORT     STATE SERVICE\n22/tcp   open  ssh\n8088/tcp open  http\n'*4,'')
import share,phone,time as _t
# The page of the iPhone, only on this PC: http://localhost:47812
if not DEMO:        # it needs the package "cryptography", and the demo has to run without any
    phone.LOCAL='localhost:47812';phone.cert.make(phone.papers(),['localhost']);phone.begin(pc.session)
    try:phone.run_server(47812)
    except ValueError:pass
def phones():
    for i,(n,m,k) in enumerate([('Nice Pear','Pixel 9','mobile'),('Kitchen tablet','iPad','mobile'),('Old laptop','Linux','desktop')]):share.devices[str(i)]=dict(id=str(i),name=n,model=m,kind=k,ip='192.168.1.2'+str(i),port=53317,protocol='https',at=_t.monotonic())
    return dict(home=True)
share.homes,share.look=lambda:['192.168.1.5'],phones
def seen_by_all(on):share._on.clear();share._on.update(dict(servers=[1]) if on else {});return share.state()
def pretend_send(key,paths=(),text=''):m=share.move('out',share.chosen(key),[(share.Path(p).name,4_200_000) for p in paths] or [('Message',len(text))]);m.update(state='goes',done=m['size']*6//10);return m
share.visible,share.send=seen_by_all,pretend_send
import finder
finder.inside=lambda words:[]      # the search index of the real Windows stays out
import operations
for folder,names in dict(Desktop=('Shopping list.txt','Robot arm.ino'),Documents=('Discrete math notes.pdf','Budget 2026.xlsx','Thesis.docx'),Downloads=('kali-linux.iso','setup.exe','song.mp3','photo.png'),Pictures=('Night city.png',)).items():
    (operations.HOME/folder).mkdir(exist_ok=True)
    for name in names:
        if not (operations.HOME/folder/name).exists():(operations.HOME/folder/name).write_text('Milk\nBread\nCoffee' if name.endswith('.txt') else 'void setup(){}\nvoid loop(){}' if name.endswith('.ino') else 'x'*2000)
for name in ('Robot console','Uni','Old projects'):(operations.HOME/'Documents'/name).mkdir(exist_ok=True)
icons.pictures=lambda paths:{p:'' for p in paths}
real_icons=icons.wanted;PNG='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
icons.wanted=lambda b:dict(icons={} if DEMO else {i:PNG for i in [*b.get('apps',[]),*b.get('windows',[])]})
# The check is added only here. The real server does not serve it.
server.ASSETS['/desk/check.js']='../tests/desk/check.js'
if DEMO:
    read=Path.read_bytes
    Path.read_bytes=lambda self:read(self).replace(b'</body>',b'<script src="/desk/demo.js"></script></body>') if self.name=='desk.html' else read(self).replace(b'DEMO_SAYS=[]',b'DEMO_SAYS='+json.dumps([[r['title'],said] for said,r in RUNS.items()]).encode()) if self.name=='demo.js' else read(self)
# "calm" shows the page as it is with less motion chosen in Windows.
if 'calm' in sys.argv:
    from unittest.mock import patch
    whole=Path.read_bytes
    patch.object(Path,'read_bytes',lambda self:whole(self).replace(b"calm=matchMedia('(prefers-reduced-motion:reduce)').matches",b'calm=true')).start()
sys.argv=['server.py']
PORT=8438 if DEMO else 8437
Page=server.Handler
if DEMO:
    import io,json,re
    # The pretend files lie deep in a temporary folder of the real user. The page sees C:\Users\Sam instead, and what it sends back finds the real place.
    SAM='C:\\Users\\Sam';wired=lambda p:json.dumps(str(p))[1:-1]
    anywhere=lambda p:re.compile(r'[\\/]+'.join(map(re.escape,re.split(r'[\\/]+',str(p).rstrip('\\/')))),re.I)
    HIDE=[(anywhere(operations.HOME),wired(SAM)),(anywhere(os.environ['LOCALAPPDATA']),wired(SAM+'\\AppData\\Local')),(anywhere(Path.home()),wired(SAM)),
        (re.compile(r'(?<![a-z])nitro ?1?(?:crack)?(?![a-z])',re.I),'Sam'),(re.compile(r'(?<![a-z])aorus(?![a-z])',re.I),'LAPTOP')]       # and the pretend PC knows its maker's nickname and laptop
    class Page(server.Handler):
        def reply(self,code,content,typ='application/json'):
            if not isinstance(content,bytes):
                content=json.dumps(content)
                for real,shown in HIDE:content=real.sub(lambda m:shown,content)
                content=content.encode()
            super().reply(code,content,typ)
        def do_POST(self):
            raw=self.rfile.read(min(int(self.headers.get('Content-Length') or 0),2000001)).replace(wired(SAM).encode(),wired(operations.HOME).encode())
            self.headers.replace_header('Content-Length',str(len(raw)));self.rfile=io.BytesIO(raw);super().do_POST()
http=server.ThreadingHTTPServer(('127.0.0.1',PORT),Page);http.addr='127.0.0.1:'+str(PORT);http.token='t'*64;http.dispatch=pc.session.dispatch;http.opened=False
print('bench ready',flush=True);http.serve_forever()
