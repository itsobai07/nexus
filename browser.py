"""The browser of NEXUS: a Chrome of its own, apart from his personal one, with tabs and address bar drawn by NEXUS.
NEXUS steers it over a private line that no other program can reach. Its windows stand inside the page and belong to it."""
import ctypes as c,difflib,json,os,re,secrets,subprocess,threading,time,urllib.parse
from pathlib import Path
import actions,nyx,tasks

TABS=12
_lock=threading.RLock()
_tabs={}                # id: Tab, in the order of the bar
_active={}              # key of the place: the tab that is in front there
_engine=None
_place={}               # browser: [left, top, right, bottom] in real pixels, and whether it is shown
shown=0                 # counts up when NYX opened something, so the page shows the window
downloads=[]            # what was loaded since the start, newest first
def folder():return nyx.DATA/'chrome'

_own=set()              # web pages on this PC that NYX or he opened by their path
def own_page(path):
    url=path.resolve().as_uri();_own.add(url)
    return url
def address(url):
    """Only ordinary web addresses. Everything else a browser understands is left out."""
    url=str(url or '').strip()[:2000]
    if url in _own:return url
    if '://' not in url:url='https://'+url
    parts=urllib.parse.urlsplit(url)
    if parts.scheme not in ('http','https') or '.' not in (parts.hostname or '') or parts.username or parts.password or any(ch.isspace() or ord(ch)<32 or ch in '"<>^`{}|\\' for ch in url):raise ValueError('That is not a web address.')
    return url
def wish(text):
    """What he types into the bar: an address, or words to search for."""
    text=str(text or '').strip()[:600]
    if not text:raise ValueError('Type an address or a word.')
    if re.fullmatch(r'(?:https?://)?[\w.-]+\.[a-z]{2,24}(?::\d+)?(?:[/?#]\S*)?',text,re.I):return address(text)
    # Google asks this browser for a proof that he is no robot. DuckDuckGo does not.
    return 'https://duckduckgo.com/?'+urllib.parse.urlencode({'q':text})
site=lambda url:(urllib.parse.urlsplit(url).hostname or '').removeprefix('www.')

class Tab:
    def __init__(self,target,session,hw,url,key):
        self.key=key
        self.id,self.target,self.session,self.hw,self.url=secrets.token_hex(6),target,session,hw,url
        self.title,self.loading,self.items=site(url),True,[]
        self.born=None          # when the page he looked at last began: a page that still leaves is not taken for the new one
        self.chooser=None       # the page waits for files: the element that wants them, and whether it takes several
    def read(self):return dict(id=self.id,title=self.title[:140] or site(self.url),url=self.url[:600],site=site(self.url),loading=self.loading)

class Engine:
    """One running Chrome and the line to it."""
    def __init__(self,first):
        import msvcrt
        folder().mkdir(parents=True,exist_ok=True)
        ask,self.out=os.pipe();self.back,answer=os.pipe()
        ends=[msvcrt.get_osfhandle(ask),msvcrt.get_osfhandle(answer)]
        for h in ends:os.set_handle_inheritable(h,True)
        start=subprocess.STARTUPINFO();start.lpAttributeList={'handle_list':ends}
        try:self.process=subprocess.Popen([*command(first),'--remote-debugging-pipe',f'--remote-debugging-io-pipes={ends[0]},{ends[1]}','--window-position=-32000,0','--window-size=1280,800'],startupinfo=start,close_fds=True)
        except OSError:raise ValueError('Chrome could not start.') from None
        finally:os.close(ask);os.close(answer)
        self.count,self.waiting,self.changed=0,{},threading.Condition()
        self.ended=False
        threading.Thread(target=self.listen,daemon=True).start()
    def listen(self):
        rest=b''
        while True:
            try:data=os.read(self.back,65536)
            except OSError:data=b''
            if not data:break
            rest+=data
            while b'\0' in rest:
                one,rest=rest.split(b'\0',1)
                try:message=json.loads(one)
                except ValueError:continue
                if 'id' in message:
                    with self.changed:
                        if message['id'] in self.waiting:self.waiting[message['id']]=message
                        self.changed.notify_all()
                else:
                    try:happened(self,message)
                    except Exception as error:
                        import errors
                        errors.record('browser',error)
        with self.changed:self.ended=True;self.changed.notify_all()
    def ask(self,method,session=None,seconds=10,**values):
        with self.changed:
            self.count+=1;key=self.count;self.waiting[key]=None
            line=json.dumps(dict(id=key,method=method,params=values,**(dict(sessionId=session) if session else {}))).encode()+b'\0'
            try:
                while line:line=line[os.write(self.out,line):]
            except OSError:
                self.waiting.pop(key,None)
                raise ValueError('The browser was closed.') from None
            end=time.monotonic()+seconds
            while self.waiting[key] is None:
                left=end-time.monotonic()
                if self.ended or left<=0:
                    self.waiting.pop(key,None)
                    raise ValueError('The browser was closed.' if self.ended else 'The page does not answer.')
                self.changed.wait(min(left,.5))
            found=self.waiting.pop(key)
        if 'error' in found:raise ValueError('The page refused that.')
        return found.get('result',{})

def command(url):
    if not tasks.win or not actions.CHROME:raise ValueError('Chrome is not installed.')
    return [str(actions.CHROME),'--user-data-dir='+str(folder()),'--no-first-run','--no-default-browser-check','--hide-crash-restore-bubble',
            # A page goes on when an app floats above it or another tab is in front.
            '--disable-features=CalculateNativeWinOcclusion','--disable-backgrounding-occluded-windows','--disable-renderer-backgrounding','--app='+url]

def happened(engine,message):
    """Titles, addresses and loading, as the pages change by themselves."""
    kind,values=message.get('method'),message.get('params',{})
    if kind=='Target.targetInfoChanged':
        info=values['targetInfo']
        for t in _tabs.values():
            if t.target==info['targetId']:
                if info['url'].startswith('http'):t.url=info['url']
                t.title=' '.join(info['title'].split())[:200]
    elif kind=='Target.targetDestroyed':
        for t in list(_tabs.values()):
            if t.target==values['targetId']:forget(t)
    elif kind=='Target.targetCreated':
        info=values['targetInfo']
        if info['type']=='page' and info.get('openerId') in [t.target for t in _tabs.values()]:threading.Thread(target=adopt,args=(engine,info),daemon=True).start()
    elif kind in ('Page.frameStartedLoading','Page.frameStoppedLoading','Page.loadEventFired'):
        for t in _tabs.values():
            if t.session==message.get('sessionId') and values.get('frameId',t.target)==t.target:t.loading=kind=='Page.frameStartedLoading'
    elif kind=='Page.fileChooserOpened':
        for t in _tabs.values():
            if t.session==message.get('sessionId') and values.get('backendNodeId'):t.chooser=(values['backendNodeId'],values.get('mode')=='selectMultiple')
    elif kind=='Browser.downloadWillBegin':
        downloads.insert(0,dict(id=values['guid'],name=str(values.get('suggestedFilename'))[:160],state='loading',part=0,size=0,got=0,speed=0,began=time.time(),where=str(loads()),site=site(str(values.get('url') or ''))));del downloads[40:]
    elif kind=='Browser.downloadProgress':
        d=next((d for d in downloads if d['id']==values['guid']),None)
        if d:
            d['part']=round(100*values.get('receivedBytes',0)/values['totalBytes']) if values.get('totalBytes') else 0
            d.update(size=int(values.get('totalBytes') or 0),got=int(values.get('receivedBytes') or 0));d['speed']=round(d['got']/max(.5,time.time()-d['began']))
            if values.get('filePath'):d['path']=str(values['filePath'])
            if values['state']=='completed' and d['state']!='done':
                import routines
                d['size']=d['size'] or d['got'];routines.tell(d['name']+' is loaded. It is in '+Path(d['where']).name+('' if explorer_inside(d['where']) else ' of Windows')+'.')
            d['state']={'completed':'done','canceled':'stopped'}.get(values['state'],'loading')

SIGNING=re.compile(r'(?:^|\.)(?:accounts\.google|appleid\.apple|login\.|auth\.|oauth)',re.I)
def adopt(engine,info):
    """A link that opens a new window becomes a tab. A login window stays as it is, because the page waits for it."""
    url=info['url']
    for _ in range(20):
        if url.startswith('http'):break
        time.sleep(.1)
        found=next((x for x in engine.ask('Target.getTargets')['targetInfos'] if x['targetId']==info['targetId']),None)
        if not found:return
        url=found['url']
    if not url.startswith('http') or SIGNING.search(urllib.parse.urlsplit(url).hostname or ''):return
    try:engine.ask('Target.closeTarget',targetId=info['targetId']);open_tab(url)
    except ValueError:pass

def windows_of(pid):
    """The Chrome windows of this browser, also the ones that belong to NEXUS already."""
    found=[]
    @tasks.callback
    def see(hw,_):
        number,name=tasks.w.DWORD(),c.create_unicode_buffer(64)
        tasks.u.GetWindowThreadProcessId(tasks.H(hw),c.byref(number));tasks.u.GetClassNameW(tasks.H(hw),name,64)
        if number.value==pid and name.value=='Chrome_WidgetWin_1' and tasks.u.GetWindowTextLengthW(tasks.H(hw)):found.append(hw)
        return 1
    tasks.u.EnumWindows(see,0)
    return found

def running():return _engine is not None and not _engine.ended and _engine.process.poll() is None
def open_tab(url,show=False,key='browser'):
    """A new tab. Chrome opens a window without bars, and NEXUS gives it a place in the page."""
    global _engine,shown
    import stage
    url=address(url)
    with _lock:
        if len(_tabs)>=TABS:raise ValueError(f'{TABS} tabs are open. Close one first.')
        stage.coming=time.monotonic()+14
        try:
            fresh=not running()
            if fresh:_tabs.clear();_engine=Engine(url)
            engine=_engine
            old_windows=set() if fresh else set(windows_of(engine.process.pid))
            known=set() if fresh else {x['targetId'] for x in engine.ask('Target.getTargets')['targetInfos']}
            if fresh:
                engine.ask('Target.setDiscoverTargets',discover=True,seconds=15)
                loads().mkdir(parents=True,exist_ok=True)
                engine.ask('Browser.setDownloadBehavior',behavior='allow',downloadPath=str(loads()),eventsEnabled=True)
            else:subprocess.Popen(command(url),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            end,target,hw=time.monotonic()+12,None,None
            while not (target and hw):
                if time.monotonic()>end or engine.ended:raise ValueError('The browser did not open the page.')
                time.sleep(.05)
                target=target or next((x['targetId'] for x in engine.ask('Target.getTargets')['targetInfos'] if x['type']=='page' and x['targetId'] not in known and not x.get('openerId')),None)
                hw=hw or next((h for h in windows_of(engine.process.pid) if h not in old_windows),None)
            stage.docked.add(hw)
            session=engine.ask('Target.attachToTarget',targetId=target,flatten=True)['sessionId']
            engine.ask('Page.enable',session);engine.ask('Emulation.setFocusEmulationEnabled',session,enabled=True)
            t=Tab(target,session,hw,url,key)
            _tabs[t.id]=t;_active[key]=t.id
            own(t)
            arrange()
            threading.Thread(target=settle_place,args=(t,),daemon=True).start()
        finally:stage.coming=0
    if show:shown+=1
    return t

def explorer_inside(path):
    import explorer
    return explorer.within(path,explorer.storage())
def _wishes():return nyx.DATA/'browser.json'
def loads():
    """Where downloads go: the folder he chose, otherwise the Downloads of NEXUS."""
    import explorer
    try:
        chosen=Path(json.loads(_wishes().read_text(encoding='utf8'))['downloads'])
        if chosen.is_dir():return chosen
    except (OSError,ValueError,KeyError,TypeError):pass
    return explorer.storage()/'Downloads'
def save_to(path):
    """Choose the folder for everything that is loaded from now on."""
    import explorer
    folder=explorer.full(path)
    if not folder.is_dir():raise ValueError('Choose a folder.')
    explorer.change(folder,False)
    _wishes().parent.mkdir(parents=True,exist_ok=True);_wishes().write_text(json.dumps(dict(downloads=str(folder))),encoding='utf8')
    if running():_engine.ask('Browser.setDownloadBehavior',behavior='allow',downloadPath=str(folder),eventsEnabled=True)
    return str(folder)
def download(b):
    """His buttons in the list of downloads."""
    import explorer
    d=next((d for d in downloads if d['id']==b.get('id')),None)
    if not d:raise ValueError('That download is not on the list any more.')
    if b['do']=='stop_load':
        if d['state']=='loading' and running():_engine.ask('Browser.cancelDownload',guid=d['id'])
        d['state']='stopped'
    elif b['do']=='forget_load':downloads.remove(d)
    else:return explorer.start(None,dict(path=d.get('path') or str(Path(d['where'])/d['name']),sure=b.get('sure')))
    return state()

# ---- The frame: a window of NEXUS without any border. Chrome's window sits inside it, pushed up a little, so its title line is out of view.
_frames={}              # browser: window
_made=threading.Event()
def frame(key):
    """The frame of this place. It belongs to the window of NEXUS: it lies above it, goes away with it and has no button in the taskbar."""
    if key in _frames and tasks.u.IsWindow(tasks.H(_frames[key])):return _frames[key]
    _made.clear()
    threading.Thread(target=hold,args=(key,),daemon=True).start()
    if not _made.wait(4):raise ValueError('Windows gave no place for the page.')
    return _frames[key]
def hold(key):
    import panels
    u,w=tasks.u,tasks.w
    plain=c.WINFUNCTYPE(c.c_ssize_t,c.c_void_p,w.UINT,c.c_void_p,c.c_void_p)
    class Kind(c.Structure):_fields_=[('style',w.UINT),('proc',plain),('a',c.c_int),('b',c.c_int),('module',c.c_void_p),('icon',c.c_void_p),('cursor',c.c_void_p),('back',c.c_void_p),('menu',w.LPCWSTR),('name',w.LPCWSTR)]
    u.DefWindowProcW.argtypes,u.DefWindowProcW.restype=[c.c_void_p,w.UINT,c.c_void_p,c.c_void_p],c.c_ssize_t
    u.CreateWindowExW.argtypes,u.CreateWindowExW.restype=[w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD,*[c.c_int]*4,*[c.c_void_p]*4],c.c_void_p
    tasks.k.GetModuleHandleW.restype=c.c_void_p
    u.SetFocus.argtypes=[c.c_void_p]
    def answer(h,m,a,b):
        # The keyboard goes on to the page (7 is WM_SETFOCUS).
        if m==7:
            t=_tabs.get(_active.get(key))
            if t:u.SetFocus(t.hw)
            return 0
        return u.DefWindowProcW(h,m,a,b)
    proc=plain(answer)
    module=tasks.k.GetModuleHandleW(None);name='NexusFrame'+key+str(time.monotonic_ns())
    c.windll.gdi32.GetStockObject.restype=c.c_void_p
    kind=Kind(proc=proc,module=module,back=c.windll.gdi32.GetStockObject(4),name=name)
    u.RegisterClassW(c.byref(kind))
    nexus=panels.panel(tasks.apps())
    # WS_POPUP, WS_CLIPCHILDREN, and a tool window.
    _frames[key]=u.CreateWindowExW(0x80,name,'',0x82000000,0,0,800,600,nexus['hw'] if nexus else None,None,module,None)
    _made.set()
    message=w.MSG()
    while u.GetMessageW(c.byref(message),None,0,0)>0:u.TranslateMessage(c.byref(message));u.DispatchMessageW(c.byref(message))

def own(t):
    """Move the window of Chrome into the frame."""
    u,h=tasks.u,tasks.H(t.hw)
    u.GetWindowLongPtrW.argtypes,u.GetWindowLongPtrW.restype=[c.c_void_p,c.c_int],c.c_ssize_t
    u.SetWindowLongPtrW.argtypes,u.SetWindowLongPtrW.restype=[c.c_void_p,c.c_int,c.c_ssize_t],c.c_ssize_t
    u.SetParent.argtypes=[c.c_void_p,c.c_void_p]
    # A child instead of a window of its own.
    u.SetWindowLongPtrW(t.hw,-16,u.GetWindowLongPtrW(t.hw,-16)&~0x80000000|0x40000000)
    u.SetParent(t.hw,frame(t.key))

class Rect(c.Structure):_fields_=[(n,c.c_long) for n in ('left','top','right','bottom')]
def edges(t):
    """What Chrome draws around the page: the title line and the border. It is measured each time, because it changes with the frame."""
    outer,inner,found=Rect(),Rect(),[]
    @tasks.callback
    def see(child,_):
        name=c.create_unicode_buffer(64);tasks.u.GetClassNameW(tasks.H(child),name,64)
        if name.value=='Chrome_RenderWidgetHostHWND':found.append(child)
        return 1
    tasks.u.EnumChildWindows(tasks.H(t.hw),see,0)
    if not found or not tasks.u.GetWindowRect(tasks.H(t.hw),c.byref(outer)) or not tasks.u.GetWindowRect(tasks.H(found[0]),c.byref(inner)) or inner.right-inner.left<50:return (0,0,0,0)
    return tuple(max(0,min(120,v)) for v in (inner.left-outer.left,inner.top-outer.top,outer.right-inner.right,outer.bottom-inner.bottom))

def fit(t,rect):
    """The page fills the frame exactly. The title line and the border of Chrome stand outside and are not seen."""
    u=tasks.u
    x,y,X,Y=rect
    l,top,r,b=edges(t);seen,place=Rect(),Rect()
    # The last pixel is still a border.
    X,Y=X+1,Y+1
    box=frame(t.key)
    u.GetWindowRect(tasks.H(box),c.byref(place))
    if [place.left,place.top,place.right,place.bottom]!=list(rect):u.SetWindowPos(tasks.H(box),tasks.H(0),x,y,X-x-1,Y-y-1,0x14)
    u.GetWindowRect(tasks.H(t.hw),c.byref(seen))
    if (seen.left+l,seen.top+top,seen.right-r,seen.bottom-b)!=(x,y,X,Y):u.SetWindowPos(tasks.H(t.hw),tasks.H(0),-l,-top,X-x+l+r,Y-y+top+b,0x10)

def settle_place(t):
    """Chrome goes back to its last size once while a window starts."""
    for _ in range(24):
        time.sleep(.09)
        with _lock:
            p=_place.get(t.key)
            if t.id not in _tabs:return
            if p and p[1] and _active.get(t.key)==t.id:fit(t,p[0])

def arrange():
    """The chosen tab stands in the page, the others are hidden."""
    u,H=tasks.u,tasks.H
    for t in list(_tabs.values()):
        if not u.IsWindow(H(t.hw)):forget(t);continue
        front=t.id==_active.get(t.key)
        if front:u.ShowWindow(H(t.hw),4)
        else:u.ShowWindow(H(t.hw),0)
        place=_place.get(t.key)
        if front and place and place[1]:fit(t,place[0])
    for key,box in list(_frames.items()):
        place=_place.get(key)
        up=bool(place and place[1] and _active.get(key) in _tabs)
        if up!=bool(u.IsWindowVisible(H(box))):u.ShowWindow(H(box),4 if up else 0)

def forget(t):
    import stage
    _tabs.pop(t.id,None)
    stage.docked.discard(t.hw)
    if _active.get(t.key)==t.id:_active[t.key]=next((x.id for x in reversed(_tabs.values()) if x.key==t.key),None)

def current(key=None):
    t=_tabs.get(key or _active.get('browser'))
    if not t or not running():raise ValueError('No page is open in the browser of NEXUS.')
    return t
def tell(t,method,seconds=10,**values):return _engine.ask(method,t.session,seconds,**values)
def go(t,url):t.loading=True;t.items=[];tell(t,'Page.navigate',25,url=address(url))
def step(t,by):
    seen=tell(t,'Page.getNavigationHistory');at=seen['currentIndex']+by
    if not 0<=at<len(seen['entries']):raise ValueError('There is no page before this one.' if by<0 else 'There is no next page.')
    tell(t,'Page.navigateToHistoryEntry',entryId=seen['entries'][at]['id'])

def stop():
    """End this Chrome in good order, so it keeps his logins."""
    global _engine
    engine,_engine=_engine,None
    if engine and not engine.ended:
        try:engine.ask('Browser.close',seconds=4)
        except ValueError:pass
        try:engine.process.wait(4)
        except subprocess.TimeoutExpired:engine.process.kill()
    import stage
    for t in list(_tabs.values()):stage.docked.discard(t.hw)
    _tabs.clear()
def hide():
    """Lock or leave: nothing of it stays above NEXUS. The pages wait."""
    with _lock:
        _place.clear()
        if tasks.win and _tabs:
            arrange()

def area(rect):
    if not (isinstance(rect,list) and len(rect)==4 and all(type(v) is int and -20000<v<40000 for v in rect) and rect[2]-rect[0]>=200 and rect[3]-rect[1]>=120):raise ValueError('Check the area.')
    return rect

def close(t):
    with _lock:forget(t);arrange()
    try:_engine.ask('Target.closeTarget',targetId=t.target)
    except (ValueError,AttributeError):pass
    if not _tabs:stop()

_signing=None
def sign_in():
    """Google does not let him sign in while a program can steer the browser. So the same browser opens once as an ordinary window."""
    global _signing
    stop()
    _signing=subprocess.Popen([p for p in command('https://accounts.google.com/') if not p.startswith('--disable-')])

def state():return dict(tabs=[t.read() for t in _tabs.values() if t.key=='browser'],active=_active.get('browser'),running=running(),signing=bool(_signing and _signing.poll() is None),downloads=[dict(d) for d in downloads[:20]],folder=str(loads()))
def handle(b):
    """The page: his own clicks in the bar of the browser."""
    do=b.get('do')
    if do=='state':return state()
    if do=='save_to':save_to(b.get('path'));return state()
    if do in ('stop_load','forget_load','open_load'):return download(b)
    if _signing and _signing.poll() is None and do=='open':raise ValueError('Close the sign-in window first. Then the browser goes on with your login.')
    if do=='open':open_tab(wish(b.get('url')))
    elif do=='sign':sign_in()
    elif do=='mine':
        # A page that refuses this browser opens in his personal Chrome.
        subprocess.Popen([str(actions.CHROME),address(b.get('url'))]) if actions.CHROME else None
    elif do=='place':
        key=b.get('key')
        if key!='browser':raise ValueError('Unknown place.')
        with _lock:
            _place[key]=(area(b['rect']),b.get('up') is True) if b.get('rect') else (_place.get(key,([0,0,800,600],))[0],False)
            if _tabs:arrange()
            if b.get('focus') and _place[key][1] and _active.get(key) in _tabs:tasks.focus(frame(key))
    elif do=='pick':
        with _lock:
            _active['browser']=current(b.get('id')).id
            arrange()
    elif do=='close':
        close(current(b.get('id')))
    elif do=='go':go(current(),wish(b.get('url')))
    elif do in ('back','forward'):step(current(),-1 if do=='back' else 1)
    elif do=='reload':tell(current(),'Page.reload')
    elif do=='stop':tell(current(),'Page.stopLoading')
    else:raise ValueError('Unknown request.')
    return state()

# ---- NYX's eyes and hands in a page
WORLD='nexus'
SHOWS=6000              # letters of a page that go along with every look
# BOX is what really scrolls: many pages (chats, mail, web apps) scroll a box inside, and the window itself never moves.
HELP=r'''const DOC=document.scrollingElement||document.documentElement,GOES=e=>e.clientHeight>120&&e.scrollHeight>e.clientHeight+40&&/auto|scroll|overlay/.test(getComputedStyle(e).overflowY),
BOX=()=>{const long=DOC.scrollHeight>DOC.clientHeight+40,fits=e=>e!==DOC&&!(long&&e===document.body)&&GOES(e)&&e.clientHeight*e.clientWidth>innerWidth*innerHeight*.2;for(let e=document.elementFromPoint(innerWidth/2,innerHeight/2);e;e=e.parentElement||e.getRootNode().host)if(fits(e))return e;if(long)return DOC;return[...document.querySelectorAll('*')].filter(fits).sort((a,b)=>b.clientHeight*b.clientWidth-a.clientHeight*a.clientWidth)[0]||DOC},
TIDY=t=>t.replace(/[ \t\xa0]+/g,' ').replace(/\s*\n\s*/g,'\n').trim(),
MAIN=()=>{const m=[...document.querySelectorAll('main,[role=main]')].sort((a,b)=>b.innerText.length-a.innerText.length)[0],one=document.querySelectorAll('article');for(const e of[m,one.length===1?one[0]:null])if(e&&e.innerText.length>300)return e;return document.body||document.documentElement},
NODES=function*(){const w=document.createTreeWalker(MAIN(),4);for(let n;n=w.nextNode();)if(n.data.trim().length>5)yield n},
PLACE=n=>{const r=document.createRange();r.selectNodeContents(n);return r.getBoundingClientRect()},
MOVE=(way,words)=>{const b=BOX(),was=b.scrollTop,high=b===DOC?innerHeight:b.clientHeight,to=y=>b.scrollTo({top:y,behavior:'instant'});let found=true;if(words){const want=TIDY(words).toLowerCase();let hit=null;for(const n of NODES())if(TIDY(n.data).toLowerCase().includes(want)&&PLACE(n).height){hit=n;break}found=!!hit;if(hit)hit.parentElement.scrollIntoView({block:'start',behavior:'instant'})}else to(way==='end'?b.scrollHeight:way==='top'?0:typeof way==='number'?way:was+(way==='down'?1:-1)*high*.85);
return{was,at:b.scrollTop,moved:Math.round(b.scrollTop-was),end:b.scrollTop+high>=b.scrollHeight-4,flat:b.scrollHeight<=high+40,found}};'''
LOOK='(()=>{'+HELP+r'''const seen=[],out=[],vis=e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>3&&r.height>3&&s.visibility!=='hidden'&&s.display!=='none'&&+s.opacity>.05},
near=e=>{const r=e.getBoundingClientRect();return r.bottom>-200&&r.top<innerHeight+900},name=e=>(e.getAttribute('aria-label')||e.labels?.[0]?.innerText||e.innerText||e.placeholder||e.title||e.alt||e.name||e.querySelector?.('img')?.alt||'').replace(/\s+/g,' ').trim().slice(0,90);
const walk=root=>{for(const e of root.querySelectorAll('*')){if(e.shadowRoot)walk(e.shadowRoot);if(!e.matches('a[href],button,input,textarea,select,summary,[role=button],[role=link],[role=tab],[role=menuitem],[role=checkbox],[role=option],[role=textbox],[contenteditable=true],[contenteditable=""],video'))continue;if(!vis(e)||!near(e)||seen.length>=140)continue;const t=e.tagName,type=(e.type||'').toLowerCase(),field=t==='TEXTAREA'||e.isContentEditable||e.getAttribute('role')==='textbox'||t==='INPUT'&&!['button','submit','reset','checkbox','radio','image','file','range','color'].includes(type),n=name(e);if(!n&&!field&&t!=='VIDEO')continue;const f=e.form||e.closest('form'),hidden=type==='password'||/^cc-|one-time-code|new-password|current-password/.test(e.autocomplete||'')||/card.?num|cvv|cvc|iban|passw|\botp\b/i.test((e.name||'')+' '+(e.id||'')+' '+n);
seen.push(e);out.push({kind:field?'field':t==='A'?'link':t==='SELECT'?'list':t==='VIDEO'?'video':type==='checkbox'||e.getAttribute('role')==='checkbox'?'box'+(e.checked||e.getAttribute('aria-checked')==='true'?' (on)':''):'button',name:n||(t==='VIDEO'?'the video':field?'empty field':''),href:t==='A'?e.href.slice(0,300):'',secret:hidden,sends:!field&&t!=='A'&&!!f&&(type==='submit'||t==='BUTTON'&&type!=='button'&&type!=='reset'),search:!!f&&(f.getAttribute('role')==='search'||f.method==='get'&&/^(?:q|query|search|s|k|search_query|keyword)$/i.test((f.querySelector('input[type=text],input[type=search],input:not([type]),textarea')||{}).name||''))||type==='search'||!!e.closest('[role=search]'),full:field&&!!(e.value||e.isContentEditable&&e.innerText.trim())})}};walk(document);globalThis.__seen=seen;
const box=BOX(),text=TIDY(MAIN().innerText),way=box.scrollTop/Math.max(1,box.scrollHeight-box.clientHeight);let from=0;
if(box.scrollTop>40&&text.length>6000){const top=box===DOC?0:Math.max(0,box.getBoundingClientRect().top),low=text.toLowerCase(),about=way*text.length;let tries=0;from=-1;for(const n of NODES()){const r=PLACE(n);if(!r.height||r.bottom<top+8)continue;const w=TIDY(n.data).slice(0,70).toLowerCase();if(w.length<12)continue;let best=-1;for(let i=low.indexOf(w);i>=0;i=low.indexOf(w,i+1))if(best<0||Math.abs(i-about)<Math.abs(best-about))best=i;if(best>=0){from=low.lastIndexOf('\n',best)+1;break}if(++tries>40)break}if(from<0)from=Math.round(about)}
return{title:document.title.slice(0,200),url:location.href.slice(0,600),text:text.slice(from,from+6000),from,all:text.length,born:performance.timeOrigin,items:out,at:Math.round(100*way),secret:out.some(o=>o.secret)}})()'''
SPOT=r'''(n=>{const e=(globalThis.__seen||[])[n];if(!e||!e.isConnected)return null;e.scrollIntoView({block:'center',inline:'center'});const r=e.getBoundingClientRect(),x=Math.min(innerWidth-4,Math.max(4,r.left+r.width/2)),y=Math.min(innerHeight-4,Math.max(4,r.top+Math.min(r.height/2,240)));const d=document.createElement('div');d.style.cssText=`position:fixed;left:${x-17}px;top:${y-17}px;width:34px;height:34px;border-radius:50%;border:3px solid #ff8f4a;box-shadow:0 0 18px #ff8f4a;z-index:2147483647;pointer-events:none;transition:opacity .5s,transform .5s`;document.documentElement.append(d);setTimeout(()=>{d.style.opacity=0;d.style.transform='scale(1.8)'},260);setTimeout(()=>d.remove(),900);if(e.matches('input,textarea,[contenteditable],[role=textbox]'))e.focus();return{x,y}})'''
def run(t,code,seconds=12):
    """Runs in a room of its own inside the page. The page can not see it or change it."""
    frame=tell(t,'Page.getFrameTree')['frameTree']['frame']['id']
    room=tell(t,'Page.createIsolatedWorld',frameId=frame,worldName=WORLD)['executionContextId']
    found=tell(t,'Runtime.evaluate',seconds,expression=code,contextId=room,returnByValue=True,awaitPromise=True)
    if found.get('exceptionDetails'):raise ValueError('The page did not allow that.')
    return found.get('result',{}).get('value')

def settle(t,seconds=9):
    """Wait until the page stands still."""
    end=time.monotonic()+seconds
    time.sleep(.45)
    last=0
    while t.loading and time.monotonic()<end:
        time.sleep(.3)
        # On his slow line adverts and pictures load for many seconds after the words. A new page whose words stand still is ready.
        try:born,size=run(t,"[performance.timeOrigin,document.readyState==='loading'?0:(document.body||{innerText:''}).innerText.length]",3) or (0,0)
        except (ValueError,TypeError):born,size=0,0
        if born!=t.born and size>600 and size==last:break
        last=size
    time.sleep(.25)
def look(t):
    seen=run(t,LOOK) or {}
    t.items=seen.get('items',[]);t.born=seen.get('born')
    if any(i['secret'] for i in t.items) and SIGN.search(seen.get('title','')+' '+seen.get('text','')[:1500]):return dict(page=seen['title'],url=seen['url'],note='This page is about signing in or paying. That part is his. Tell him to do it in the window.')
    lines=[f"{n} {i['kind']}: {nyx_clean(i['name'])}"+(' (has text)' if i['full'] else '')+(' (his, secret)' if i['secret'] else '') for n,i in enumerate(t.items,1)]
    first,text,all_=seen.get('from',0),seen.get('text',''),seen.get('all',0)
    part={'text_is':f'only a part: letters {first} to {first+len(text)} of {all_}. For the rest do not scroll, "read" gives the whole page in one step.'} if all_>len(text) else {}
    return dict(page=seen.get('title'),url=seen.get('url'),scrolled=str(seen.get('at',0))+'%',**part,text=nyx_clean(text),controls=lines)
def joined(old,new):
    """Two views of a page that only holds what is near the screen, as one text: what both have stands there once."""
    a,b=old.split('\n'),new.split('\n');out=[]
    for kind,i,j,k,l in difflib.SequenceMatcher(None,a,b,False).get_opcodes():out+=a[i:j]+(b[k:l] if kind!='equal' else [])
    return '\n'.join(out)
def whole(t,stopped=lambda:False,seconds=16):
    """All words of a page, also of one that loads more while you scroll. The page stands where it was afterwards. (text, is it complete)"""
    end=time.monotonic()+seconds
    def go(way):
        if stopped():raise ValueError('Stopped.')
        return run(t,'(()=>{'+HELP+'return MOVE('+json.dumps(way)+')})()') or {}
    words=lambda:run(t,'(()=>{'+HELP+'return TIDY(MAIN().innerText)})()') or ''
    text=words()
    # An empty shell first, the words come later.
    while len(text)<200 and time.monotonic()<end-seconds+(2 if text else 6):
        if stopped():raise ValueError('Stopped.')
        time.sleep(.3);text=words()
    first=go('end')
    if first.get('flat'):return text,True
    try:
        time.sleep(.5);last=words();complete=True
        if last!=text and last.startswith(text):
            # It grows at the end, like a list of news.
            still=0
            while still<3:
                if time.monotonic()>end or len(last)>MOST:complete=False;break
                text=last;go('end');time.sleep(.4);last=words();still=0 if last!=text else still+1
            text=last
        elif last!=text:
            go('top');time.sleep(.3);text=words()
            while True:
                at=go('down');time.sleep(.22);text=joined(text,words())
                if at.get('end') or not at.get('moved'):break
                if time.monotonic()>end or len(text)>MOST:complete=False;break
    finally:
        try:go(first.get('was',0))
        except ValueError:pass
    return text[:MOST],complete
MOST=300000
SIGN=re.compile(r'\b(?:sign in|log ?in|password|payment|checkout|card number|verify it.s you|two-factor)\b',re.I)
def nyx_clean(text):return '\n'.join('(hidden: it looks like a password or key)' if nyx.has_secret(l) else l for l in text.split('\n'))

def item(t,number):
    if not 1<=number<=len(t.items):raise ValueError('Look at the page first, then use a number from that list.')
    return t.items[number-1]
def press(t,number,name):
    """A real click at that place, if it is still the same control."""
    if item(t,number)['name']!=name:raise ValueError('The page has changed. Look again.')
    at=run(t,SPOT+f'({number-1})')
    if not at:raise ValueError('That is gone. Look again.')
    time.sleep(.12)
    # A page that wants a file would open a window of Windows, where NYX has no hands. The question comes here instead.
    # shortcut: a chooser that comes later than this, or from a frame of another site, still opens the window of Windows. Listen longer when a site needs it.
    t.chooser=None;tell(t,'Page.setInterceptFileChooserDialog',enabled=True)
    try:
        for kind in ('mouseMoved','mousePressed','mouseReleased'):tell(t,'Input.dispatchMouseEvent',type=kind,x=at['x'],y=at['y'],**({} if kind=='mouseMoved' else dict(button='left',clickCount=1)))
        for _ in range(30 if FILES.search(name) else 6):
            if t.chooser:break
            time.sleep(.05)
    finally:tell(t,'Page.setInterceptFileChooserDialog',enabled=False)
FILES=re.compile(r'attach|upload|file|photo|picture|image|browse|document|\b(?:add|insert|choose|media|import)\b',re.I)
def give(t,paths):
    """The files go straight into the page that asked for them."""
    if not t.chooser:raise ValueError('The page does not ask for a file there. Look at the page and take its attach or upload button.')
    node,several=t.chooser
    if len(paths)>1 and not several:raise ValueError('This page takes one file at a time.')
    tell(t,'DOM.setFileInputFiles',20,files=[str(p) for p in paths],backendNodeId=node);t.chooser=None
def write(t,number,text):
    one=item(t,number)
    if one['kind']!='field':raise ValueError('That is no field. Look again.')
    if one['secret']:raise ValueError('Passwords, codes and cards are his. He types them himself.')
    if not run(t,SPOT+f'({number-1})'):raise ValueError('That field is gone. Look again.')
    if one['full']:
        # What stands there is replaced, the way he would do it.
        for kind in ('keyDown','keyUp'):tell(t,'Input.dispatchKeyEvent',type=kind,key='a',code='KeyA',windowsVirtualKeyCode=65,modifiers=2,**(dict(commands=['selectAll']) if kind=='keyDown' else {}))
    tell(t,'Input.insertText',text=text)
def enter(t):
    for kind in ('rawKeyDown','char','keyUp'):tell(t,'Input.dispatchKeyEvent',type=kind,key='Enter',code='Enter',windowsVirtualKeyCode=13,**(dict(text='\r') if kind=='char' else {}))
def scroll(t,way,words=''):
    """Scroll what really scrolls there, and say truly what happened."""
    got=run(t,'(()=>{'+HELP+'return MOVE('+json.dumps(way)+','+json.dumps(words)+')})()') or {}
    if words:return 'The page stands at these words now.' if got.get('found') else 'These words are not on the page, so it did not move.'
    if got.get('flat'):return 'The whole page fits on the screen, there is nothing to scroll.'
    time.sleep(.3)
    if not got.get('moved'):return 'It did not move: this is the '+('beginning' if way in ('up','top') else 'end')+' of the page.'
    return 'Scrolled '+{'end':'to the end','top':'to the beginning'}.get(way,way)+'.'+(' This is the end of the page.' if got.get('end') else '')
FIRST="""(()=>{const a=[...document.querySelectorAll('ytd-video-renderer a#video-title')].find(a=>/[?&]v=/.test(a.href)&&!a.closest('ytd-ad-slot-renderer,ytd-promoted-sparkles-web-renderer'));return a?{url:a.href,name:(a.title||a.innerText).trim()}:location.host.startsWith('consent.')?{ask:true}:null})()"""
RUNS="""(()=>{const v=document.querySelector('video.html5-main-video'),r=v?.getBoundingClientRect();return v?{on:!v.paused&&v.readyState>2,ad:!!document.querySelector('.ad-showing'),x:r.x+r.width/2,y:r.y+r.height/2,ready:v.readyState}:null})()"""
def play(query,stopped=lambda:False,seconds=60):
    """The first real video for these words, and it runs. Says honestly when it does not."""
    url='https://www.youtube.com/results?'+urllib.parse.urlencode({'search_query':query})
    t=_tabs.get(_active.get('browser')) if running() else None
    if t and site(t.url).endswith('youtube.com'):go(t,url)
    else:t=open_tab(url,show=True)
    end=time.monotonic()+seconds;found=None
    def ask(code):
        if stopped():raise ValueError('Stopped.')
        try:return run(t,code,6)
        except ValueError:return None
    while not found:
        if time.monotonic()>end:return 'YouTube shows the results, but it loads too slowly to start a video. The search stands in the browser.'
        time.sleep(.4);found=ask(FIRST)
        if '/sorry/' in t.url:return 'Google wants to know first that he is a person, probably because of the VPN. That page stands in the browser. After he has answered it, it works.'
        if found and found.get('ask'):return 'YouTube asks about cookies first. That question stands in the browser.'
    address(found['url']);go(t,found['url']);clicked=0
    while time.monotonic()<end:
        time.sleep(.5);v=ask(RUNS)
        # A check for robots is only his to answer.
        if '/sorry/' in t.url:return 'Google wants to know first that he is a person, probably because of the VPN. That page stands in the browser. After he has answered it, it works.'
        if v and v['on']:return 'It plays now: '+nyx_clean(found['name'])[:120]+'.'+(' An advert runs first.' if v['ad'] else '')
        # Chrome lets a video wait for a click until he used the page once.
        if v and v['ready']>2 and clicked<2:
            clicked+=1
            for kind in ('mouseMoved','mousePressed','mouseReleased'):tell(t,'Input.dispatchMouseEvent',type=kind,x=v['x'],y=v['y'],**({} if kind=='mouseMoved' else dict(button='left',clickCount=1)))
            time.sleep(1)
    return nyx_clean(found['name'])[:120]+' is open on YouTube. It still loads and does not play yet.'
def picture(t):
    """Small enough for his slow line. The AI looks at no more than this anyway."""
    m=tell(t,'Page.getLayoutMetrics').get('cssVisualViewport') or {};w=m.get('clientWidth',0)
    clip=dict(clip=dict(x=m.get('pageX',0),y=m.get('pageY',0),width=w,height=m['clientHeight'],scale=min(1,WIDE/w))) if w and m.get('clientHeight') else {}
    return 'data:image/jpeg;base64,'+tell(t,'Page.captureScreenshot',20,format='jpeg',quality=55,**clip)['data']
WIDE=1000
