"""NEXUS on the iPhone. A second, much smaller server for the home Wi-Fi, with NEXUS's own certificate (cert.py). No company stands in between.
It only answers in the network where he switched it on. Nothing is opened in the router, and the page never stands on the open internet.
Whoever holds this page holds the laptop, so: off until he switches it on, one paired phone, Face ID to come in and again for every card,
and an own short list of orders. It never sees the token of the desktop page, and it can not change these rules."""
import base64,ctypes,hashlib,io,json,re,secrets,socket,socketserver,ssl,threading,time,urllib.parse,wave
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import cert,nyx,passkey,person

PORT=47811;FAR=47813     # FAR: only this PC itself can knock there, for the line of farline.py
LOCAL=None          # an address like localhost:47812, only for tests on this PC
IDLE,LONGEST=15*60,12*3600      # after this time his face is asked for again
WRONG,WINDOW,CLOSED=5,15*60,3600
MOST_UP=8*1024**3           # one file from the phone. What is free on the disk counts too
_lock=threading.RLock()
_server=None;_session=None      # the session: hash of its cookie, start, last use
_code=None                      # the pairing code: hash, end, tries left
_asked={}                       # questions for the key: (what for, end)
_chat=[];_n=[0];_run=[0]
_files={}
s_=[None]                       # the Session of the companion

# ---- What is remembered. No secret is in here: the public half of a key, and hashes.
def _place():return nyx.DATA/'phone.json'
def papers():return nyx.DATA/'wifi'
def kept():
    try:v=json.loads(_place().read_text(encoding='utf8'))
    except (OSError,ValueError):return {}
    return v if isinstance(v,dict) else {}
def keep(**change):
    with _lock:
        v={**kept(),**change};nyx.DATA.mkdir(parents=True,exist_ok=True);t=_place().with_suffix('.tmp');t.write_text(json.dumps({k:x for k,x in v.items() if x is not None}),encoding='utf8');t.replace(_place());return v
digest=lambda text:hashlib.sha256(text.encode()).hexdigest()
# Two doors: the Wi-Fi at home, and his own address on the internet. An iPhone binds its key to the address, so each door has a key of its own.
_door=threading.local()
def far():return getattr(_door,'far',False)
def mine():return kept().get('far') or {} if far() else kept()
def keep_mine(**change):
    if far():keep(far={k:v for k,v in {**(kept().get('far') or {}),**change}.items() if v is not None})
    else:keep(**change)
def host():
    if far():import farline;return farline.host()
    return LOCAL or kept().get('host','')
def origin():return ('http://' if LOCAL and not far() else 'https://')+host()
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
    k=mine();return dict(challenge=passkey.pack(question(what)),rp=rp(),id=k['key']['id'])
def face(answer,what):
    """Face ID said yes, on the paired phone, for exactly this."""
    raw=answered(answer,what)
    with _lock:
        k=mine()
        if not k.get('key'):raise ValueError('No phone is paired.')
        count=passkey.verify(answer,k['key'],raw,origin(),rp());keep_mine(key=dict(k['key'],count=count))
def new_session():
    global _session
    token=secrets.token_urlsafe(32);now=time.monotonic()
    with _lock:_session=dict(hash=digest(token),start=now,last=now);_hand[0]=0
    return token
def end_session():
    global _session
    # The finger on the laptop ends with it. Who comes in again is asked again.
    with _lock:_session=None;_hand[0]=0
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
def new_code(away=False):
    global _code
    text=''.join(secrets.choice(LETTERS) for _ in range(8))
    with _lock:_code=dict(hash=digest(text),end=time.monotonic()+300,left=5,far=away)
    return text
def code_fits(text):
    global _code
    said=re.sub(r'[^A-Z0-9]','',str(text).upper())
    with _lock:
        c=_code
        if not c or c['end']<time.monotonic() or c['far']!=far():raise ValueError('That code is not valid any more. Make a new one on the laptop.')
        if not secrets.compare_digest(digest(said).encode(),c['hash'].encode()):
            c['left']-=1
            if c['left']<=0:_code=None
            wrong();raise ValueError('Wrong code.')
        return c

# ---- The conversation, kept here so it is still there when the phone wakes up
def tell(who,text,files=(),**more):
    if files:more['files']=[f for f in listed(False) if f['id'] in files]
    with _lock:_n[0]+=1;_chat.append(dict(n=_n[0],who=who,text=str(text)[:9000],at=time.strftime('%H:%M'),**more));del _chat[:-80]
def busy():
    import brain
    s=s_[0];j=s and s.job;return bool(isinstance(j,brain.Mind) and j.tab=='phone' and not j.done or s and s.plan and s.plan_tab=='phone' and not s.plan.read()['done'])
def desk_page():
    """The same desktop as at the desk, when it is open. So a sentence means the same thing here and there."""
    import away
    now=s_[0].living();return dict(now or {},phone=True,windows='locked' if away.windows_locked() else 'open',**(dict(reach=True) if now is not None else {}))
def say(text,with_=()):
    """One sentence for NYX. He works on alone when the phone goes to sleep. with_: numbers of files he put beside it, such as a photo."""
    text=text.strip();paths=[file(k) for k in with_ if isinstance(k,str)][:6]
    if paths and not text:text='Look at this and tell me what it is.'
    if not 1<=len(text)<=3000:raise ValueError('Write up to 3000 letters.')
    s=s_[0];tell('you',text,files=list(with_)[:6]);note('order: '+(text if not nyx.has_secret(text) else '(hidden)'));before=set(made());_run[0]+=1;run=_run[0]
    def go():
        try:
            import hands
            sent=' (With it he sent from his iPhone: '+', '.join(hands.inside(p) for p in paths)+'. Pictures: files see, others: files read.)' if paths else ''
            r=s.command(dict(kind='text',value=text+sent,tab='phone',route='auto',mind=True,page=desk_page()))
            if r.get('ui') and not r.get('job'):s.carry_out(r['ui'])
            follow(r,run,before)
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
_offered=[]             # pictures NYX took for him on his word from the phone
def offer(path):
    with _lock:_offered.append(path);del _offered[:-20]
def made():
    """What lies on the NEXUS desktop and in its downloads, the newest first. The phone gets a number for each, never a path."""
    import explorer,study
    out=[(f.stat().st_mtime,f,f.stat().st_size) for f in _offered if f.is_file()]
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
        # The newest sixty, and always what he sent himself: an old file has an old date.
        for when,f,size in out[:60]+[x for x in out[60:] if x[1] in _offered]:key=digest(str(f)+str(when))[:16];_files[key]=(f,size,when);ids.append(key)
    return ids
def listed(fresh=True):
    ids=made() if fresh else list(_files)
    with _lock:return [dict(id=k,name=_files[k][0].name,where=_files[k][0].parent.name,size=_files[k][1],at=int(_files[k][2])) for k in ids if k in _files]
def file(key):
    with _lock:f=_files.get(key) if isinstance(key,str) else None
    if not f or not f[0].is_file():made();f=_files.get(key) if isinstance(key,str) else None
    if not f or not f[0].is_file():raise ValueError('That file is not there any more.')
    return f[0]
PICTURES={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.gif':'image/gif','.webp':'image/webp'}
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
_light=[0,None]
def _bright():
    """The brightness. Windows needs half a second to tell it, so it is asked for beside the answer."""
    def ask():
        import control
        try:_light[1]=control.brightness()
        except (OSError,ValueError):_light[1]=None
    if time.monotonic()-_light[0]>25:_light[0]=time.monotonic();threading.Thread(target=ask,daemon=True).start()
    return _light[1]
def state(b):
    import away,brain,desk,device,door,run,telemetry,wifiguard
    s=s_[0];now=telemetry.snapshot();j=s.job;job=None
    if busy() and isinstance(j,brain.Mind) and j.tab=='phone':v=j.read();job=dict(steps=[dict(title=x['title'],state=x['state']) for x in v['steps']][-8:],text=v['text'][:600])
    since=b.get('since') if type(b.get('since')) is int else 0
    with _lock:chat=[m for m in _chat if m['n']>since]
    try:battery=device.battery()
    except Exception:battery=None
    locked=away.windows_locked()
    return dict(guard=wifiguard.facts(),hand=_hand[0]>time.monotonic(),light=None if locked else _bright(),who=door.who,away=away.on(),windows='locked' if locked else 'open',cpu=now.get('cpu'),ram=now.get('ram'),up=now.get('up'),battery=battery and dict(percent=battery.get('percent'),plugged=battery.get('plugged')),volume=None if locked else run.current_volume(),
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
    return dict(text=s_[0].hear(dict(audio=audio,quality=True)).get('text',''))
MUTE=dict(rest='The free voice does not answer at the moment. It is tried again in some minutes.',key='The key for the voice is missing or wrong on the laptop.',access='Fish Audio does not allow the voice right now.',quota='The free voice is used up for now.',limit='The free voice is busy. Try again in a minute.',timeout='The voice took too long. The internet is slow.')
def spoken_wav(text):
    import spoken
    if not isinstance(text,str) or not 1<=len(text)<=480:raise ValueError('That is too long to say.')
    pcm=spoken.saved(text)
    if not pcm:return spoken.small(text),'audio/mpeg'
    out=io.BytesIO()
    with wave.open(out,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(pcm[:len(pcm)//2*2])
    return out.getvalue(),'audio/wav'
def ask_key(b):
    """A question for Face ID, bound to one purpose."""
    what=b.get('for')
    if what=='card':
        c=card()
        if not c or c['id']!=b.get('id'):raise ValueError('That card is closed already.')
        return options('card '+c['id'])
    if what in ('away','open','hand'):return options(what)
    raise ValueError('Unknown request.')
def stop(b):s_[0].emergency_stop();_run[0]+=1;tell('nyx','Stopped.');note('stop');return {}
# ---- Watching the laptop, and working on it with a finger
_hand=[0]                       # until when the finger may touch the laptop
def windows_open():
    import away
    if away.windows_locked():raise ValueError('Windows is locked, so there is no picture. Only your PIN or face at the laptop opens it.')
def live(q):
    """(picture, mark) of the screen, or of the page NYX works on in the browser of NEXUS."""
    import screen
    windows_open()
    if q.get('of')=='web':
        import browser
        t=browser._tabs.get(browser._active.get('browser')) if browser.running() else None
        if not t:raise ValueError('No page is open in the browser of NEXUS.')
        raw=base64.b64decode(browser.tell(t,'Page.captureScreenshot',12,format='jpeg',quality=55)['data'])
    else:
        try:part=tuple(min(1,max(0,float(q.get(k,d)))) for k,d in (('l',0),('t',0),('r',1),('b',1)))
        except ValueError:part=(0,0,1,1)
        if part[2]-part[0]<.05 or part[3]-part[1]<.05:part=(0,0,1,1)
        # Far away, on a thin line, a smaller picture that comes often is worth more.
        try:raw=screen.jpeg(*((720,part,42) if q.get('small')=='1' else (1170,part,60)))[0]
        except OSError:raise ValueError('Windows gives no picture right now.') from None
    return raw,screen.mark(raw)
def hand():
    if _hand[0]<time.monotonic():raise ValueError('Switch on "Touch the laptop" first.')
    windows_open();_hand[0]=time.monotonic()+600
def take_hand(b):
    if b.get('on') is not True:_hand[0]=0;return {}
    face(b.get('key') if isinstance(b.get('key'),dict) else {},'hand');windows_open();_hand[0]=time.monotonic()+600;note('touches the laptop from the phone');return {}
KEYS={'find':(0x11,0x46),'cut':(0x11,0x58),'home':(0x24,),'end':(0x23,),'full':(0x7A,),'enter':(0x0D,),'esc':(0x1B,),'tab':(0x09,),'back':(0x08,),'delete':(0x2E,),'up':(0x26,),'down':(0x28,),'left':(0x25,),'right':(0x27,),'space':(0x20,),'pageup':(0x21,),'pagedown':(0x22,),'copy':(0x11,0x43),'paste':(0x11,0x56),'undo':(0x11,0x5A),'all':(0x11,0x41),'save':(0x11,0x53)}
def touch(b):
    """A tap at a place of the whole screen, both from 0 to 1."""
    import control,screen
    hand();x,y=b.get('x'),b.get('y');kind=b.get('kind')
    if any(type(v) not in (int,float) or not 0<=v<=1 for v in (x,y)) or kind not in ('tap','double','right','up','down'):raise ValueError('Invalid request.')
    X,Y,W,H=screen.size();u=ctypes.windll.user32;u.SetThreadDpiAwarenessContext.restype=ctypes.c_void_p;was=u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    try:u.SetCursorPos(X+int((W-1)*x),Y+int((H-1)*y))
    finally:u.SetThreadDpiAwarenessContext(ctypes.c_void_p(was))
    time.sleep(.03);send=lambda *f:control._send(*(control._Input(0,control._Either(mouse=control._Mouse(0,0,d&0xffffffff,k,0,0))) for k,d in f))
    if kind=='right':send((8,0),(16,0))
    elif kind in ('up','down'):send((0x800,360 if kind=='up' else -360))
    else:
        for _ in range(2 if kind=='double' else 1):send((2,0),(4,0));time.sleep(.05)
    return {}
_held=[0]                       # until when a finger holds the left button. A phone that is gone lets go
def let_go():
    import control
    while end:=_held[0]:
        if time.monotonic()>end:_held[0]=0;control._send(control._Input(0,control._Either(mouse=control._Mouse(0,0,0,4,0,0))));return
        time.sleep(.2)
def mouse(b):
    """The mousepad: how far the finger went, and what it does there. All of it from where the mouse is now."""
    import control,screen
    hand();dx,dy,wheel,do=b.get('x',0),b.get('y',0),b.get('w',0),b.get('do','')
    if any(type(v) not in (int,float) or not -4000<=v<=4000 for v in (dx,dy,wheel)) or do not in ('','left','right','double','down','up'):raise ValueError('Invalid request.')
    one=lambda flags,x=0,y=0,data=0:control._Input(0,control._Either(mouse=control._Mouse(x,y,data&0xffffffff,flags,0,0)))
    if dx or dy:
        X,Y,W,H=screen.size();u=ctypes.windll.user32;u.SetThreadDpiAwarenessContext.restype=ctypes.c_void_p;was=u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4));at=(ctypes.c_long*2)()
        try:u.GetCursorPos(at)
        finally:u.SetThreadDpiAwarenessContext(ctypes.c_void_p(was))
        # As a real movement over the whole desktop, so dragging works in every program.
        x,y=min(W-1,max(0,at[0]-X+round(dx))),min(H-1,max(0,at[1]-Y+round(dy)));control._send(one(0xC001,(x*65536+32768)//W,(y*65536+32768)//H))
    if wheel:control._send(one(0x800,data=round(wheel)))
    if do=='down':_held[0]=time.monotonic()+4;control._send(one(2));threading.Thread(target=let_go,daemon=True).start()
    elif do=='up':
        if _held[0]:_held[0]=0;control._send(one(4))
    elif do:
        for _ in range(2 if do=='double' else 1):control._send(one(8 if do=='right' else 2),one(16 if do=='right' else 4))
    elif _held[0]:_held[0]=time.monotonic()+4
    if not (dx or dy):return {}
    return dict(x=round(x/W,4),y=round(y/H,4))
def wifi(b):
    """The Wi-Fi guard. Only his button here or in NEXUS ends it."""
    import wifiguard
    if type(b.get('on')) is not bool:raise ValueError('Invalid request.')
    r=wifiguard.switch(b['on']);note('Wi-Fi guard '+('on' if b['on'] else 'off'));return r
def whole(b):
    """NEXUS over the whole screen."""
    import panels
    windows_open();return dict(message=panels.fill())
def press(b):
    import control
    hand();text,key=b.get('text'),b.get('key')
    if isinstance(key,str) and key in KEYS:
        vks=KEYS[key];control._send(*(control._key(v) for v in vks));control._send(*(control._key(v,0,2) for v in reversed(vks)));return {}
    if not isinstance(text,str) or not 0<len(text)<=2000 or re.search(r'[\x00-\x08\x0b-\x1f]',text):raise ValueError('Invalid request.')
    for ch in text.replace('\r',''):
        if ch=='\n':control._send(control._key(0x0D),control._key(0x0D,0,2));continue
        raw=ch.encode('utf-16-le')
        for i in range(0,len(raw),2):code=int.from_bytes(raw[i:i+2],'little');control._send(control._key(0,code,4),control._key(0,code,6))
    return {}
def clip(b):
    """What was copied: from the laptop to the phone, or the other way."""
    import control
    windows_open()
    if isinstance(b.get('text'),str):
        if not 0<len(b['text'])<=100_000:raise ValueError('That is too much for the clipboard.')
        control.powershell('Set-Clipboard -Value ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String("'+base64.b64encode(b['text'].encode()).decode()+'")))');note('clipboard set from the phone');return {}
    text=control.powershell('[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes([string](Get-Clipboard -Raw)))');text=base64.b64decode(text.strip() or '').decode('utf8','replace')
    if nyx.has_secret(text):raise ValueError('The clipboard holds a key or password. It stays on the laptop.')
    return dict(text=text[:100_000])
def media(b):
    import control
    if b.get('do') not in ('playpause','next','previous'):raise ValueError('Invalid request.')
    vk={'playpause':0xB3,'next':0xB0,'previous':0xB1}[b['do']];control._send(control._key(vk,0,1),control._key(vk,0,3));return {}
def light(b):
    import control
    if type(b.get('level')) is not int or not 0<=b['level']<=100:raise ValueError('Check the brightness.')
    control.brightness(max(5,b['level']));return {}
def money(b):
    c=nyx.credit();return dict(left=c['left'],today=c['today'],live=c['live'],each=c.get('each'))
def drop(paths,text=''):
    """From the laptop straight onto his phone page. No app, nothing to accept: it is his own paired phone."""
    if not (kept().get('key') and _server or (kept().get('far') or {}).get('key') and _far):raise ValueError('No iPhone is paired, or its page is switched off. Settings, Phone.')
    fine=[p for p in paths if p.is_file()]
    if len(fine)!=len(paths):raise ValueError('Folders go as a zip file. Make one first.')
    for p in fine:offer(p)
    made()
    with _lock:keys=[k for k,(f,_,_) in _files.items() if f in fine]
    if not keys:raise ValueError('That file can not go to the phone.')
    tell('drop',text or (fine[0].name if len(fine)==1 else str(len(fine))+' files')+' from your laptop',files=keys);note('sent to the phone: '+', '.join(p.name for p in fine)[:150]);return keys
def sound(b):
    import actions
    if type(b.get('level')) is not int or not 0<=b['level']<=100:raise ValueError('Check the volume.')
    actions.windows_volume(b['level']);return {}
INSIDE={'state':state,'say':lambda b:say(b.get('text') if isinstance(b.get('text'),str) else '',b['files'] if isinstance(b.get('files'),list) else ()),'hand':take_hand,'touch':touch,'mouse':mouse,'wifi':wifi,'whole':whole,'press':press,'clip':clip,'media':media,'light':light,'money':money,'stop':stop,'answer':answer,'key':ask_key,'lock':lock,'away':set_away,'open':open_nexus,'files':lambda b:dict(files=listed()),'peek':lambda b:peek(b.get('id')),'hear':hear,'sound':sound,'bye':lambda b:(end_session(),{})[1]}

# ---- Coming in
def known(headers):
    """Is this the phone that was paired? Everybody can knock, but only this one gets a question."""
    k=mine();return bool(k.get('device')) and secrets.compare_digest(digest(cookies(headers).get('nxd','')).encode(),k['device'].encode())
def hello(b,headers):
    # Opened again within the quarter of an hour: his face was just checked.
    k=mine();return dict(paired=bool(k.get('key')),closed=shut_now(),inside=not shut_now() and inside(cookies(headers).get('nxs','')),**(dict(ask=options('login')) if k.get('key') and not shut_now() and known(headers) else {}))
def pair(b,headers):
    if mine().get('key'):raise ValueError('A phone is paired already. Remove it on the laptop first.')
    c=code_fits(b.get('code'));raw=question('pair');c['ask']=raw
    return dict(challenge=passkey.pack(raw),rp=rp(),user=passkey.pack(secrets.token_bytes(16)),name=person.name() or 'NEXUS')
def paired(b,headers):
    global _code
    a=b.get('key') if isinstance(b.get('key'),dict) else {};raw=answered(a,'pair')
    with _lock:
        if not _code or _code.get('ask')!=raw or _code['end']<time.monotonic() or _code['far']!=far() or mine().get('key'):raise ValueError('That code is not valid any more. Make a new one on the laptop.')
        key=passkey.register(a,raw,origin(),rp());device=secrets.token_urlsafe(32);_code=None
        keep_mine(key=key,device=digest(device),day=time.strftime('%Y-%m-%d'));keep(wrong=[],closed=None)
    note('paired'+(' for away from home' if far() else ''));return dict(cookies=dict(nxd=(device,34560000),nxs=(new_session(),LONGEST)))
def login(b,headers):
    # The key may travel to his other Apple devices. This second mark stays in the one phone that was paired.
    # Nobody can guess it, so a stranger is not counted: otherwise anybody in the Wi-Fi could lock him out.
    if not known(headers):raise ValueError('This is not the paired phone. Pair it again on the laptop.')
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
        """Only under its own name. Another page that points its name at this laptop gets nothing."""
        return bool(host()) and self.headers.get('Host')==host()
    def do_GET(self):
        if not self.ours() or self.headers.get('Sec-Fetch-Site','none') not in ('none','same-origin'):return self.reply(403,{})
        path=urllib.parse.urlsplit(self.path).path
        if path.startswith('/file/'):return self.send_file(path[6:])
        if path.startswith('/see/'):return self.send_file(path[5:],True)
        if path=='/live':return self.show(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query)))
        if path not in ASSETS:return self.reply(404,{})
        name,kind=ASSETS[path];raw=(Path(__file__).resolve().parent/'web'/name).read_bytes();tag='"'+hashlib.sha256(raw).hexdigest()[:20]+'"'
        # The big files stay in the phone and are only asked for again when they changed.
        if self.headers.get('If-None-Match')==tag:
            self.send_response(304);self.send_header('ETag',tag);self.common(cache='no-cache');self.end_headers();return
        self.send_response(200);self.send_header('Content-Type',kind+('' if kind.startswith('image') else '; charset=utf-8'));self.send_header('Content-Length',str(len(raw)));self.send_header('ETag',tag);self.common(cache='no-cache');self.end_headers()
        try:self.wfile.write(raw)
        except OSError:pass
    def show(self,q):
        if shut_now() or not inside(cookies(self.headers).get('nxs','')):return self.reply(403,{})
        try:raw,mark=live(q)
        except ValueError as e:return self.reply(409,dict(error=str(e)))
        # The same picture as before does not travel again.
        self.send_response(204 if q.get('was')==mark else 200);self.send_header('X-Mark',mark)
        if q.get('was')!=mark:self.send_header('Content-Type','image/jpeg');self.send_header('Content-Length',str(len(raw)))
        self.common();self.end_headers()
        if q.get('was')!=mark:
            try:self.wfile.write(raw)
            except OSError:pass
    def send_file(self,key,see=False):
        """A file to keep, or a picture to look at inside the page."""
        if shut_now() or not inside(cookies(self.headers).get('nxs','')):return self.reply(403,{})
        try:f=file(key);size=f.stat().st_size;source=f.open('rb')
        except (ValueError,OSError):return self.reply(404,{})
        kind=PICTURES.get(f.suffix.casefold())
        if see and not kind:source.close();return self.reply(404,{})
        if not see:note('file loaded: '+f.name)
        with source:
            self.send_response(200);self.send_header('Content-Type',kind if see else 'application/octet-stream');self.send_header('Content-Length',str(size));self.send_header('Content-Disposition','inline' if see else "attachment; filename*=UTF-8''"+urllib.parse.quote(f.name));self.common(cache='private, max-age=3600' if see else 'no-store');self.end_headers()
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
            if op=='voice':return self.reply(200,*spoken_wav(b.get('text')))
            r=OUTSIDE[op](b,self.headers) if op in OUTSIDE else INSIDE[op](b);new=r.pop('cookies',None);self.reply(200,r,cookies=new)
        except (nyx.SpeechError,TimeoutError) as e:
            import errors
            errors.record('phone voice '+getattr(e,'issue','timeout'),e);self.reply(503,dict(error=MUTE.get(getattr(e,'issue','timeout'),'The free voice does not answer right now.')))
        except ValueError as e:self.reply(400,dict(error='Invalid request.' if isinstance(e,(json.JSONDecodeError,UnicodeError)) else str(e)[:300]))
        except (TypeError,KeyError,AttributeError):self.reply(400,dict(error='Invalid request.'))
        except Exception as e:
            import errors
            errors.record('phone '+op,e);self.reply(500,dict(error='That did not work on the laptop.'))
    def take(self,size,query):
        """A file from the phone. It goes into the downloads of NEXUS."""
        import explorer,share
        name=share.safe(urllib.parse.parse_qs(query).get('name',[''])[0]);base=explorer.storage()/'Downloads'
        if not name or not 0<=size<=MOST_UP:return self.reply(413,dict(error='Up to 8 GB for one file.'))
        import shutil
        base.mkdir(parents=True,exist_ok=True)
        if size+2*1024**3>shutil.disk_usage(base).free:return self.reply(413,dict(error='The laptop has no room for that.'))
        beside=urllib.parse.parse_qs(query).get('to',[''])[0]=='nyx'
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
        note('file came: '+goal.name);key=[x['id'] for x in listed() if x['name']==goal.name][:1]
        # Beside a sentence for NYX it shows up together with that sentence.
        if not beside:tell('you','Sent '+goal.name,files=key)
        self.reply(200,dict(name=goal.name,id=key[0] if key else ''))
class Far(Handler):
    """The door to the internet. Who is not the paired iPhone finds nothing here, not even that it is NEXUS. Only while a code for it stands on the laptop, a new one may come in."""
    server_version='nginx'
    def seen(self):
        _door.far=True;c=_code
        if known(self.headers) or c and c['far'] and c['end']>time.monotonic():return True
        self.send_error(404);return False
    def send_error(self,code,*a,**k):
        # A small rest is taken in first. Hanging up in the middle breaks the line, and Cloudflare then shows an error page instead of nothing.
        size=str((getattr(self,'headers',None) or {}).get('Content-Length',''))
        if size.isdigit() and 0<int(size)<=20_000:
            try:self.connection.settimeout(2);self.rfile.read(int(size))
            except (OSError,ValueError):pass
        self.send_response(404);self.send_header('Content-Length','0');self.send_header('Connection','close');self.end_headers();self.close_connection=True
    def do_GET(self):
        if self.seen():super().do_GET()
    def do_POST(self):
        if self.seen():super().do_POST()
class Root(BaseHTTPRequestHandler):
    """Before the phone trusts NEXUS there is no safe line. While a pairing code is shown, this gives away the public root, and nothing else."""
    timeout=10;server_version='NEXUS';sys_version=''
    def log_message(self,*a):pass
    def do_GET(self):
        raw=(papers()/'nexus.crt').read_bytes();self.send_response(200);self.send_header('Content-Type','application/x-x509-ca-cert');self.send_header('Content-Disposition','attachment; filename="nexus.crt"');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(raw)
class Server(ThreadingHTTPServer):
    daemon_threads=True;allow_reuse_address=False;tls=None
    def __init__(self,*a):self.seats=threading.BoundedSemaphore(40);super().__init__(*a)
    def verify_request(self,request,where):return bool(LOCAL) or at_home(request.getsockname()[0],where[0])
    def process_request(self,request,where):
        if not self.seats.acquire(blocking=False):return self.shutdown_request(request)
        super().process_request(request,where)
    def process_request_thread(self,request,where):
        try:super().process_request_thread(request,where)
        finally:self.seats.release()
    def finish_request(self,request,where):
        if not self.tls:return super().finish_request(request,where)
        request.settimeout(10);first=request.recv(1,socket.MSG_PEEK)
        if first==b'\x16':
            with self.tls.wrap_socket(request,server_side=True) as line:Handler(line,where,self)
        elif first and _code and _code['end']>time.monotonic():Root(request,where,self)
    def server_bind(self):socketserver.TCPServer.server_bind(self);self.server_name,self.server_port=self.server_address[:2]
    def handle_error(self,*a):pass

class FarServer(Server):
    def verify_request(self,request,where):return where[0]=='127.0.0.1'
    def finish_request(self,request,where):Far(request,where,self)
_far=None
def run_far(port=None):
    global _far
    with _lock:
        if _far:return
        try:_far=FarServer(('127.0.0.1',FAR if port is None else port),Far)
        except OSError:raise ValueError('The door for the line to the internet is in use by another program.') from None
        threading.Thread(target=_far.serve_forever,kwargs=dict(poll_interval=.3),daemon=True).start()
# ---- His switch in Settings
_seen=[0,()]
def network():
    """This PC in his own networks: its address there, and the router, known by its hardware address."""
    import share
    if not _seen[1] or time.monotonic()-_seen[0]>20:
        found=[]
        for ip,router in share.routes():
            mac=ctypes.create_string_buffer(6);n=ctypes.c_ulong(6)
            if router and not ctypes.windll.iphlpapi.SendARP(ctypes.c_uint32.from_buffer_copy(socket.inet_aton(router)),0,mac,ctypes.byref(n)):found.append((ip,mac.raw.hex()))
        _seen[:]=time.monotonic(),tuple(found)
    return _seen[1]
def at_home(mine,theirs):
    """Only in the network where he switched it on: not in a cafe, not through the VPN, not from a virtual machine."""
    import fastlane,share
    return fastlane.ours(mine,theirs) or share.near(theirs) and (mine,kept().get('home')) in network()
def connect():
    """The name of this laptop in the Wi-Fi, its certificate, and the network that counts as home."""
    name=socket.gethostname().lower()+'.local';_seen[1]=();here_=network()
    if not re.fullmatch(r'[a-z0-9-]+\.local',name):raise ValueError('The name of this PC does not work as an address. Letters, digits and dashes do.')
    if not here_:raise ValueError('This laptop is not in a home network. Connect it to your Wi-Fi first.')
    k=kept();fresh=not cert.fits(papers(),name);at=f'{name}:{PORT}'
    if fresh:cert.make(papers(),[name])
    if fresh or k.get('host') not in (None,at):keep(key=None,device=None)
    keep(host=at,home=here_[0][1])
def run_server(port=PORT):
    global _server
    with _lock:
        if _server:return
        line=None
        if not LOCAL:
            try:line=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);line.minimum_version=ssl.TLSVersion.TLSv1_2;line.load_cert_chain(papers()/'nexus.pem')
            except OSError:raise ValueError('The certificate for the phone is missing. Switch it off and on again.') from None
        try:_server=Server(('127.0.0.1' if LOCAL else '0.0.0.0',port),Handler)
        except OSError:raise ValueError('The door for the phone is in use by another program.') from None
        _server.tls=line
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
    import farline
    farline.begin()
def facts():
    import away,farline
    k=kept();f=k.get('far') or {};return dict(far=dict(farline.facts(),paired=bool(f.get('key')),day=f.get('day','')),on=bool(_server),host=host(),elsewhere=bool(_server) and not LOCAL and k.get('home') not in [m for _,m in network()],paired=bool(k.get('key')),day=k.get('day',''),here=here(),closed=shut_now(),away=away.on())
def handle(s,b):
    """From the desktop page, so only for the owner at the desk."""
    global _code
    import farline
    s_[0]=s;do=b.get('do');there=b.get('far') is True
    if do=='on':
        if not LOCAL:connect()
        run_server();keep(on=True)
    elif do=='off':
        stop_server();keep(on=False)
    elif do=='line':farline.connect(b.get('host'))
    elif do=='far':farline.switch(b.get('on') is True)
    elif do=='code' and there:
        if not farline.on():raise ValueError('Switch "Away from home" on first.')
        if (kept().get('far') or {}).get('key'):raise ValueError('An iPhone is paired there already. Remove it first.')
        return dict(facts(),farcode=new_code(True),url='https://'+farline.host())
    elif do=='forget' and there:end_session();_code=None;keep(far=None);note('removed for away from home')
    elif do=='code':
        if not _server:raise ValueError('Switch the phone on first.')
        if kept().get('key'):raise ValueError('A phone is paired already. Remove it first.')
        return dict(facts(),code=new_code(),url=origin(),root='http://'+host(),mark=cert.mark(papers()) if (papers()/'nexus.crt').exists() else '')
    elif do=='forget':
        end_session();_code=None;keep(key=None,device=None,wrong=[],closed=None);note('removed')
    elif do=='away':
        import away,server
        server.leave(s,{});away.start(busy);return {}
    elif do!='state':raise ValueError('Unknown request.')
    return facts()
