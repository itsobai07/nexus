"""NEXUS on the iPhone. A second, much smaller server, which only this PC itself can reach. Tailscale carries it to his phone inside his own private network,
with a real certificate. Nothing is opened in the router, and the page never stands on the open internet.
Whoever holds this page holds the laptop, so: off until he switches it on, one paired phone, Face ID to come in and again for every card,
and an own short list of orders. It never sees the token of the desktop page, and it can not change these rules."""
import base64,hashlib,io,json,os,re,secrets,socketserver,subprocess,threading,time,urllib.parse,wave
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import nyx,passkey

PORT=47811
LOCAL=None          # an address like localhost:47812, only for tests on this PC
IDLE,LONGEST=15*60,12*3600      # after this time his face is asked for again
WRONG,WINDOW,CLOSED=5,15*60,3600
MOST_UP=200*1024**2
_lock=threading.RLock()
_server=None;_session=None      # the session: hash of its cookie, start, last use
_code=None                      # the pairing code: hash, end, tries left
_asked={}                       # questions for the key: (what for, end)
_chat=[];_n=[0];_run=[0]
_files={}
s_=[None]                       # the Session of the companion

# ---- What is remembered. No secret is in here: the public half of a key, and hashes.
def _place():return nyx.DATA/'phone.json'
def kept():
    try:v=json.loads(_place().read_text(encoding='utf8'))
    except (OSError,ValueError):return {}
    return v if isinstance(v,dict) else {}
def keep(**change):
    with _lock:
        v={**kept(),**change};nyx.DATA.mkdir(parents=True,exist_ok=True);t=_place().with_suffix('.tmp');t.write_text(json.dumps({k:x for k,x in v.items() if x is not None}),encoding='utf8');t.replace(_place());return v
digest=lambda text:hashlib.sha256(text.encode()).hexdigest()
def host():return LOCAL or kept().get('host','')
def origin():return ('http://' if LOCAL else 'https://')+host()
def rp():return host().split(':')[0]
def note(text):
    """Every order from outside stands in his log."""
    import journal
    journal.add(how='button',card='iPhone',answer=text[:200])

# ---- Wrong tries
def wrong():
    now=time.time();l=[t for t in kept().get('wrong',[]) if now-t<WINDOW]+[now]
    if len(l)>=WRONG:keep(wrong=[],closed=now+CLOSED);end_session();note('closed for an hour after '+str(len(l))+' wrong tries')
    else:keep(wrong=l)
def shut_now():return time.time()<kept().get('closed',0)

# ---- Questions, sessions
def question(what,seconds=180):
    raw=secrets.token_bytes(32);now=time.monotonic()
    with _lock:
        for k in [k for k,(_,end) in _asked.items() if end<now]:_asked.pop(k)
        while len(_asked)>=12:_asked.pop(next(iter(_asked)))
        _asked[raw]=(what,now+seconds)
    return raw
def answered(answer,what):
    """The question this answer belongs to. It works once."""
    try:said=json.loads(passkey.unpack(answer.get('client')));raw=passkey.unpack(said['challenge'])
    except (ValueError,KeyError,TypeError,AttributeError):raise ValueError('That is no answer of a phone.') from None
    with _lock:found=_asked.pop(raw,None)
    if not found or found[0]!=what or found[1]<time.monotonic():raise ValueError('That took too long. Try again.')
    return raw
def options(what):
    k=kept();return dict(challenge=passkey.pack(question(what)),rp=rp(),id=k['key']['id'])
def face(answer,what):
    """Face ID said yes, on the paired phone, for exactly this."""
    raw=answered(answer,what)
    with _lock:
        k=kept()
        if not k.get('key'):raise ValueError('No phone is paired.')
        count=passkey.verify(answer,k['key'],raw,origin(),rp());keep(key=dict(k['key'],count=count))
def new_session():
    global _session
    token=secrets.token_urlsafe(32);now=time.monotonic()
    with _lock:_session=dict(hash=digest(token),start=now,last=now)
    return token
def end_session():
    global _session
    with _lock:_session=None
def inside(token):
    with _lock:
        s=_session;now=time.monotonic()
        if not s or not token or not secrets.compare_digest(digest(token).encode(),s['hash'].encode()):return False
        if now-s['last']>IDLE or now-s['start']>LONGEST:end_session();return False
        s['last']=now;return True
def here():
    """Is the phone in use right now? NEXUS shows a mark then."""
    s=_session;return bool(s and time.monotonic()-s['last']<20)

# ---- Pairing: only somebody at the desk sees the code
LETTERS='23456789ABCDEFGHJKMNPQRSTUVWXYZ'
def new_code():
    global _code
    text=''.join(secrets.choice(LETTERS) for _ in range(8))
    with _lock:_code=dict(hash=digest(text),end=time.monotonic()+300,left=5)
    return text
def code_fits(text):
    global _code
    said=re.sub(r'[^A-Z0-9]','',str(text).upper())
    with _lock:
        c=_code
        if not c or c['end']<time.monotonic():_code=None;raise ValueError('That code is not valid any more. Make a new one on the laptop.')
        if not secrets.compare_digest(digest(said).encode(),c['hash'].encode()):
            c['left']-=1
            if c['left']<=0:_code=None
            wrong();raise ValueError('Wrong code.')
        return c

# ---- The conversation, kept here so it is still there when the phone wakes up
def tell(who,text,**more):
    with _lock:_n[0]+=1;_chat.append(dict(n=_n[0],who=who,text=str(text)[:9000],at=time.strftime('%H:%M'),**more));del _chat[:-80]
def busy():
    import brain
    s=s_[0];j=s and s.job;return bool(isinstance(j,brain.Mind) and j.tab=='phone' and not j.done or s and s.plan and s.plan_tab=='phone' and not s.plan.read()['done'])
def say(text):
    """One sentence for NYX. He works on alone when the phone goes to sleep."""
    import away
    text=text.strip()
    if not 1<=len(text)<=3000:raise ValueError('Write up to 3000 letters.')
    s=s_[0];tell('you',text);note('order: '+(text if not nyx.has_secret(text) else '(hidden)'));before=set(made());_run[0]+=1;run=_run[0]
    def go():
        try:
            r=s.command(dict(kind='text',value=text,tab='phone',route='flash',mind=True,page=dict(phone=True,windows='locked' if away.windows_locked() else 'open')));follow(r,run,before)
        except ValueError as e:tell('nyx',str(e),mood='worried')
        except Exception as e:
            import errors
            errors.record('phone',e);tell('nyx','Something went wrong on the laptop. It may not be done.',mood='worried')
    threading.Thread(target=go,daemon=True).start();return {}
def follow(r,run,before=None):
    """Wait for what a sentence or a card started, and write down how it ended."""
    s=s_[0];end=time.monotonic()+1800;before=set(made()) if before is None else before
    if r.get('job'):
        job=s.job
        while not job.done and time.monotonic()<end:time.sleep(.1)
        v=job.read();text,mood=v['text'],v['mood']
        if v['error']:
            if run!=_run[0] and v['error'].startswith('Stopped'):return
            text,mood=(text+' ' if text else '')+v['error'],'worried'
        tell('nyx',text or 'I have no words for that. Look at the steps on the laptop.',mood=mood,files=[f for f in made() if f not in before][-8:]);return
    if r.get('plan') and s.plan:
        plan=s.plan
        while not plan.read()['done'] and time.monotonic()<end and not (s.pending and s.pending.get('tab')=='phone'):time.sleep(.1)
        if plan.read()['done']:tell('nyx',plan.read().get('outcome') or 'Done.',files=[f for f in made() if f not in before][-8:])
        return
    if r.get('pending'):return
    extra=str(r.get('localText') or '');tell('nyx',(r.get('message') or 'Done.')+('\n'+extra[:3000] if extra else ''),mood='worried' if r.get('failed') else 'calm')

# ---- Files: only the storage of NEXUS, and never private ones
def made():
    """What lies on the NEXUS desktop and in its downloads, the newest first. The phone gets a number for each, never a path."""
    import explorer,study
    out=[]
    for shelf in ('Desktop','Downloads','Documents'):
        base=explorer.storage()/shelf
        if not base.is_dir():continue
        for f in base.rglob('*'):
            try:
                if len(out)>3000:break
                if not f.is_file() or f.is_symlink() or f.name.startswith('.') or f.suffix=='.part' or study.private(f):continue
                st=f.stat();out.append((st.st_mtime,f,st.st_size))
            except OSError:pass
    out.sort(key=lambda x:-x[0]);ids=[]
    with _lock:
        _files.clear()
        for when,f,size in out[:60]:key=digest(str(f)+str(when))[:16];_files[key]=(f,size,when);ids.append(key)
    return ids
def listed():
    ids=made()
    with _lock:return [dict(id=k,name=_files[k][0].name,where=_files[k][0].parent.name,size=_files[k][1],at=int(_files[k][2])) for k in ids if k in _files]
def file(key):
    with _lock:f=_files.get(key) if isinstance(key,str) else None
    if not f or not f[0].is_file():made();f=_files.get(key) if isinstance(key,str) else None
    if not f or not f[0].is_file():raise ValueError('That file is not there any more.')
    return f[0]
def peek(key):
    """The words of a file, to read on the phone."""
    import brain,study
    f=file(key)
    if f.suffix.casefold() not in study.TEXT|{'.pdf','.docx','.xlsx','.pptx','.log'}:raise ValueError('Load this one to look at it.')
    return dict(name=f.name,text=brain.cut(study.words_of(f),60000))

# ---- Cards. What needs somebody at the laptop can not be approved from outside.
AT_DESK={'service','fans','diagnostic','disconnect','vault'}
def card():
    p=s_[0].pending if s_[0] else None
    if not p or p.get('tab')!='phone':return None
    d=p.get('details') or {};return dict(id=p['id'],title=p['title'],scope=d.get('scope') or 'Your approval',explanation=d.get('explanation') or '',folder=d.get('folder') or '',rows=[dict(label=str(r.get('label','')),value=str(r.get('value',''))) for r in d.get('rows') or []],columns=d.get('columns') or None,button=d.get('button') or 'Yes',warning=bool(d.get('warning')),here=p.get('kind') not in AT_DESK)
def answer(b):
    s=s_[0];key=b.get('id');c=card()
    if not c or c['id']!=key:raise ValueError('That card is closed already.')
    if b.get('yes') is not True:
        s.deny(key);note('card refused: '+c['title'])
        if not busy():tell('nyx','Okay, I did not do it.')
        return {}
    if not c['here']:raise ValueError('This one has to be pressed at the laptop.')
    face(b.get('key') if isinstance(b.get('key'),dict) else {},'card '+key);note('card approved with Face ID: '+c['title']);run=_run[0]
    r=s.confirm(dict(id=key,tab='phone'))
    # A thinking NYX goes on by himself, and his own watcher tells the end.
    if not r.get('job'):threading.Thread(target=follow,args=(r,run),daemon=True).start()
    return {}

# ---- State and the laptop itself
def state(b):
    import away,brain,desk,device,door,run,telemetry
    s=s_[0];now=telemetry.snapshot();j=s.job;job=None
    if busy() and isinstance(j,brain.Mind) and j.tab=='phone':v=j.read();job=dict(steps=[dict(title=x['title'],state=x['state']) for x in v['steps']][-8:],text=v['text'][:600])
    since=b.get('since') if type(b.get('since')) is int else 0
    with _lock:chat=[m for m in _chat if m['n']>since]
    try:battery=device.battery()
    except Exception:battery=None
    locked=away.windows_locked()
    return dict(who=door.who,away=away.on(),windows='locked' if locked else 'open',cpu=now.get('cpu'),ram=now.get('ram'),up=now.get('up'),battery=battery and dict(percent=battery.get('percent'),plugged=battery.get('plugged')),volume=None if locked else run.current_volume(),
                busy=busy(),job=job,card=card(),chat=chat,last=_n[0],accent=desk.look()['accent'],time=time.strftime('%H:%M'))
def lock(b):
    import away,server
    if b.get('what')=='nexus':server.leave(s_[0],{});note('NEXUS locked');return {}
    if b.get('what')=='windows':note('Windows locked');away.stop('Windows locked from the phone');away.lock_windows();return {}
    raise ValueError('Unknown request.')
def set_away(b):
    import away,server
    if b.get('on') is not True:
        # Ending the guard with Windows open would leave the laptop open. So Windows locks.
        if away.on():note('Away mode ended, Windows locked');away.stop('ended from the phone');away.lock_windows()
        return {}
    if busy():raise ValueError('NYX is still working. Wait for him, or press Stop first.')
    face(b.get('key') if isinstance(b.get('key'),dict) else {},'away');server.leave(s_[0],{});away.start(busy);note('Away mode started');return {}
def open_nexus(b):
    """He comes home: NEXUS opens without the PIN, because his face just said yes. Windows itself stays as it is."""
    import away,door
    face(b.get('key') if isinstance(b.get('key'),dict) else {},'open')
    if away.windows_locked():raise ValueError('Windows is locked. Only your PIN or face at the laptop opens it.')
    away.stop('back');door.open_by_phone();note('NEXUS opened with Face ID');return {}
def hear(b):
    audio=b.get('audio')
    if not isinstance(audio,str):raise ValueError('I did not hear anything.')
    return dict(text=s_[0].hear(dict(audio=audio,quality=True,careful=True)).get('text',''))
def spoken_wav(text):
    import spoken
    if not isinstance(text,str) or not 1<=len(text)<=480:raise ValueError('That is too long to say.')
    pcm=b''.join(spoken.stream(text,True));out=io.BytesIO()
    with wave.open(out,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(pcm[:len(pcm)//2*2])
    return out.getvalue()
def ask_key(b):
    """A question for Face ID, bound to one purpose."""
    what=b.get('for')
    if what=='card':
        c=card()
        if not c or c['id']!=b.get('id'):raise ValueError('That card is closed already.')
        return options('card '+c['id'])
    if what in ('away','open'):return options(what)
    raise ValueError('Unknown request.')
def stop(b):s_[0].emergency_stop();_run[0]+=1;tell('nyx','Stopped.');note('stop');return {}
def sound(b):
    import actions
    if type(b.get('level')) is not int or not 0<=b['level']<=100:raise ValueError('Check the volume.')
    actions.windows_volume(b['level']);return {}
INSIDE={'state':state,'say':lambda b:say(b.get('text') if isinstance(b.get('text'),str) else ''),'stop':stop,'answer':answer,'key':ask_key,'lock':lock,'away':set_away,'open':open_nexus,'files':lambda b:dict(files=listed()),'peek':lambda b:peek(b.get('id')),'hear':hear,'sound':sound,'bye':lambda b:(end_session(),{})[1]}

# ---- Coming in
def hello(b,headers):
    k=kept();return dict(paired=bool(k.get('key')),closed=shut_now(),**(dict(ask=options('login')) if k.get('key') and not shut_now() else {}))
def pair(b,headers):
    if kept().get('key'):raise ValueError('A phone is paired already. Remove it on the laptop first.')
    c=code_fits(b.get('code'));raw=question('pair');c['ask']=raw
    return dict(challenge=passkey.pack(raw),rp=rp(),user=passkey.pack(secrets.token_bytes(16)))
def paired(b,headers):
    global _code
    a=b.get('key') if isinstance(b.get('key'),dict) else {};raw=answered(a,'pair')
    with _lock:
        if not _code or _code.get('ask')!=raw or _code['end']<time.monotonic() or kept().get('key'):raise ValueError('That code is not valid any more. Make a new one on the laptop.')
        key=passkey.register(a,raw,origin(),rp());device=secrets.token_urlsafe(32);_code=None
        keep(key=key,device=digest(device),owner=headers.get('Tailscale-User-Login'),day=time.strftime('%Y-%m-%d'),wrong=[],closed=None)
    note('paired');return dict(cookies=dict(nxd=(device,34560000),nxs=(new_session(),LONGEST)))
def login(b,headers):
    k=kept();cookie=cookies(headers).get('nxd','')
    # The key may travel to his other Apple devices. This second mark stays in the one phone that was paired.
    if not k.get('device') or not secrets.compare_digest(digest(cookie).encode(),k['device'].encode()):wrong();raise ValueError('This is not the paired phone. Pair it again on the laptop.')
    try:face(b.get('key') if isinstance(b.get('key'),dict) else {},'login')
    except ValueError:wrong();raise
    keep(wrong=[]);note('came in with Face ID');return dict(cookies=dict(nxs=(new_session(),LONGEST)))
OUTSIDE={'hello':hello,'pair':pair,'paired':paired,'login':login}
def cookies(headers):return dict(p.strip().split('=',1) for p in headers.get('Cookie','').split(';') if '=' in p)

ASSETS={'/':('phone/index.html','text/html'),'/phone.css':('phone/phone.css','text/css'),'/phone.js':('phone/phone.js','application/javascript'),'/three.js':('desk/three.js','application/javascript'),'/scene.js':('desk/scene.js','application/javascript'),'/nyx.jpg':('phone/nyx.jpg','image/jpeg'),'/icon.png':('phone/icon.png','image/png'),'/app.webmanifest':('phone/app.webmanifest','application/manifest+json')}
class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1';timeout=40;rest=0;server_version='NEXUS';sys_version=''
    def log_message(self,*a):pass
    def reply(self,code,body=b'',kind='application/json',**more):
        if not isinstance(body,bytes):body=json.dumps(body).encode()
        self.send_response(code);self.send_header('Content-Type',kind+('; charset=utf-8' if kind.startswith('text') or 'json' in kind or 'script' in kind else ''));self.send_header('Content-Length',str(len(body)))
        # The small rest of a refused request is read first, otherwise the phone only sees a broken line.
        if code>=400 and 0<self.rest<=1_500_000:
            try:self.rfile.read(self.rest)
            except OSError:pass
        self.rest=0
        if code>=400:self.close_connection=True;self.send_header('Connection','close')
        self.common(**more);self.end_headers()
        try:self.wfile.write(body)
        except OSError:pass
    def common(self,cookies=None,cache='no-store'):
        for k,v in {'Cache-Control':cache,'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Cross-Origin-Resource-Policy':'same-origin','Cross-Origin-Opener-Policy':'same-origin','Permissions-Policy':'microphone=(self), camera=(), geolocation=()',
                    'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self'; manifest-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"}.items():self.send_header(k,v)
        for name,(value,age) in (cookies or {}).items():self.send_header('Set-Cookie',f'{name}={value}; Path=/; Max-Age={age}; HttpOnly; Secure; SameSite=Strict')
    def ours(self):
        """Only through his own private network, only for him."""
        if not host() or host() not in (self.headers.get('Host'),self.headers.get('X-Forwarded-Host')) or self.headers.get('Tailscale-Funnel-Request'):return False
        if LOCAL:return True
        who=self.headers.get('Tailscale-User-Login');owner=kept().get('owner')
        return bool(who) and (not owner or who==owner)
    def do_GET(self):
        if not self.ours() or self.headers.get('Sec-Fetch-Site','none') not in ('none','same-origin'):return self.reply(403,{})
        path=urllib.parse.urlsplit(self.path).path
        if path.startswith('/file/'):return self.send_file(path[6:])
        if path not in ASSETS:return self.reply(404,{})
        name,kind=ASSETS[path];raw=(Path(__file__).resolve().parent/'web'/name).read_bytes();tag='"'+hashlib.sha256(raw).hexdigest()[:20]+'"'
        # The big files stay in the phone and are only asked for again when they changed.
        if self.headers.get('If-None-Match')==tag:
            self.send_response(304);self.send_header('ETag',tag);self.common(cache='no-cache');self.end_headers();return
        self.send_response(200);self.send_header('Content-Type',kind+('' if kind.startswith('image') else '; charset=utf-8'));self.send_header('Content-Length',str(len(raw)));self.send_header('ETag',tag);self.common(cache='no-cache');self.end_headers()
        try:self.wfile.write(raw)
        except OSError:pass
    def send_file(self,key):
        if shut_now() or not inside(cookies(self.headers).get('nxs','')):return self.reply(403,{})
        try:f=file(key);size=f.stat().st_size;source=f.open('rb')
        except (ValueError,OSError):return self.reply(404,{})
        note('file loaded: '+f.name)
        with source:
            self.send_response(200);self.send_header('Content-Type','application/octet-stream');self.send_header('Content-Length',str(size));self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+urllib.parse.quote(f.name));self.common();self.end_headers()
            try:
                left=size
                while left:
                    piece=source.read(min(262144,left))
                    if not piece:self.close_connection=True;break
                    self.wfile.write(piece);left-=len(piece)
            except OSError:self.close_connection=True
    def do_POST(self):
        size=self.headers.get('Content-Length','');path=urllib.parse.urlsplit(self.path)
        if not size.isdigit():return self.reply(411,{})
        size=int(size);self.rest=size
        if not self.ours() or self.headers.get('Origin')!=origin():return self.reply(403,{})
        op=path.path.removeprefix('/api/');came=inside(cookies(self.headers).get('nxs',''))
        if shut_now() and op!='hello':return self.reply(403,dict(error='Too many wrong tries. NEXUS is closed for the phone for an hour.'))
        if path.path=='/up':return self.take(size,path.query) if came else self.reply(401,{})
        if op in INSIDE and not came:return self.reply(401,dict(error='Face ID, please.'))
        if op not in INSIDE and op not in OUTSIDE and op!='voice':return self.reply(404,{})
        if op=='voice' and not came:return self.reply(401,{})
        if not 0<size<=(1_400_000 if op=='hear' else 60_000):return self.reply(413,dict(error='That is too much at once.'))
        try:
            raw=self.rfile.read(size);self.rest=0;b=json.loads(raw)
            if not isinstance(b,dict):raise TypeError
            if op=='voice':return self.reply(200,spoken_wav(b.get('text')),'audio/wav')
            r=OUTSIDE[op](b,self.headers) if op in OUTSIDE else INSIDE[op](b);new=r.pop('cookies',None);self.reply(200,r,cookies=new)
        except nyx.SpeechError:self.reply(503,dict(error='The voice does not answer.'))
        except ValueError as e:self.reply(400,dict(error='Invalid request.' if isinstance(e,(json.JSONDecodeError,UnicodeError)) else str(e)[:300]))
        except (TypeError,KeyError,AttributeError):self.reply(400,dict(error='Invalid request.'))
        except Exception as e:
            import errors
            errors.record('phone '+op,e);self.reply(500,dict(error='That did not work on the laptop.'))
    def take(self,size,query):
        """A file from the phone. It goes into the downloads of NEXUS."""
        import explorer,share
        name=share.safe(urllib.parse.parse_qs(query).get('name',[''])[0]);base=explorer.storage()/'Downloads'
        if not name or not 0<=size<=MOST_UP:return self.reply(413,dict(error='Up to 200 MB for one file.'))
        self.rest=0;base.mkdir(parents=True,exist_ok=True);part=base/('.nexus-'+secrets.token_hex(8)+'.part')
        try:
            left=size
            with part.open('xb') as out:
                while left:
                    piece=self.rfile.read1(min(left,262144))
                    if not piece:raise OSError('cut')
                    out.write(piece);left-=len(piece)
            share.mark(part)
            with _lock:goal=explorer.free_name(base/name.name);part.rename(goal)
        except (OSError,ValueError):part.unlink(missing_ok=True);return self.reply(500,dict(error='The file did not arrive whole.'))
        note('file came: '+goal.name);tell('you','Sent '+goal.name,files=[x['id'] for x in listed() if x['name']==goal.name][:1]);self.reply(200,dict(name=goal.name))
class Server(ThreadingHTTPServer):
    daemon_threads=True;allow_reuse_address=False
    def server_bind(self):socketserver.TCPServer.server_bind(self);self.server_name,self.server_port=self.server_address[:2]
    def handle_error(self,*a):pass

# ---- His switch in Settings
def tailscale(*args,seconds=25):
    tool=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Tailscale'/'tailscale.exe'
    if not tool.is_file():raise ValueError('Tailscale is not on this PC yet. Install it from tailscale.com and sign in.')
    try:r=subprocess.run([tool,*args],capture_output=True,text=True,encoding='utf8',errors='replace',timeout=seconds,stdin=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except subprocess.TimeoutExpired as e:
        # The first time, Tailscale waits for him and shows an address where he allows it.
        seen=re.search(r'https://login\.tailscale\.com/\S+',str(e.stdout or '')+str(e.stderr or ''));raise ValueError('Tailscale needs your permission once. Open '+seen[0] if seen else 'Tailscale does not answer.') from None
    if r.returncode:raise ValueError('Tailscale says: '+(r.stderr or r.stdout).strip()[:240])
    return r.stdout
def connect():
    """Find the private name of this laptop, and let Tailscale carry the page to his own devices. Never to the internet."""
    me=json.loads(tailscale('status','--json')).get('Self') or {};name=str(me.get('DNSName','')).rstrip('.')
    if not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+\.ts\.net',name):raise ValueError('Tailscale is not connected. Open it, sign in, and try again.')
    tailscale('serve','--bg','--https=443',f'http://127.0.0.1:{PORT}')
    if any((json.loads(tailscale('serve','status','--json') or '{}') or {}).get('AllowFunnel',{}).values()):
        tailscale('serve','--https=443','off');raise ValueError('Tailscale would have shown this page to the whole internet (Funnel). I switched it off. Turn Funnel off for this laptop first.')
    old=kept().get('host')
    if old and old!=name:keep(key=None,device=None,owner=None)
    keep(host=name);return name
def run_server(port=PORT):
    global _server
    with _lock:
        if _server:return
        try:_server=Server(('127.0.0.1',port),Handler)
        except OSError:raise ValueError('The door for the phone is in use by another program.') from None
        threading.Thread(target=_server.serve_forever,kwargs=dict(poll_interval=.3),daemon=True).start()
def stop_server():
    global _server
    end_session()
    with _lock:old,_server=_server,None
    if old:threading.Thread(target=lambda:(old.shutdown(),old.server_close()),daemon=True).start()
def begin(session):
    """With NEXUS, when he left the switch on."""
    s_[0]=session
    if kept().get('on') and host():
        try:run_server()
        except ValueError:pass
def facts():
    import away
    k=kept();return dict(on=bool(_server),host=host(),paired=bool(k.get('key')),day=k.get('day',''),here=here(),closed=shut_now(),away=away.on())
def handle(s,b):
    """From the desktop page, so only for the owner at the desk."""
    global _code
    s_[0]=s;do=b.get('do')
    if do=='on':
        if not LOCAL:connect()
        run_server();keep(on=True)
    elif do=='off':
        stop_server();keep(on=False)
        if not LOCAL and host():
            try:tailscale('serve','--https=443','off')
            except ValueError:pass
    elif do=='code':
        if not _server:raise ValueError('Switch the phone on first.')
        if kept().get('key'):raise ValueError('A phone is paired already. Remove it first.')
        return dict(facts(),code=new_code(),url=origin())
    elif do=='forget':
        end_session();_code=None;keep(key=None,device=None,owner=None,wrong=[],closed=None);note('removed')
    elif do=='away':
        import away,server
        server.leave(s,{});away.start(busy);return {}
    elif do!='state':raise ValueError('Unknown request.')
    return facts()
