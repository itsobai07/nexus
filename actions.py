"""Fixed commands. Arguments never become executable code."""
import os,re,shutil,subprocess,time,secrets,threading,ctypes as c,uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode
import tasks

HOME=Path.home()
SYS=Path(os.environ.get("SystemRoot","C:/Windows"))/"System32"
PF=Path(os.environ.get("ProgramFiles","C:/Program Files"))
X86=Path(os.environ.get("ProgramFiles(x86)","C:/Program Files (x86)"))
CHROME=next((x/'Google/Chrome/Application/chrome.exe' for x in (PF,X86,Path(os.environ.get('LOCALAPPDATA',HOME))) if (x/'Google/Chrome/Application/chrome.exe').is_file()),None)
VM=list((HOME/'Desktop').glob('kali*.vmwarevm/kali*.vmx'))
LAUNCH={
 "Chrome":[CHROME,'--new-window'] if CHROME else [],
 "Edge":[X86/'Microsoft/Edge/Application/msedge.exe','--new-window'],
 "Kali":[X86/'VMware/VMware Workstation/vmware.exe',str(VM[0])] if len(VM)==1 else [],
 "Files":[SYS.parent/'explorer.exe',str(HOME)],
 "Downloads":[SYS.parent/'explorer.exe',str(HOME/'Downloads')],
 "Notepad":[SYS/'notepad.exe'], "Terminal":[SYS/'cmd.exe'],
 "GCC":[PF/'GIGABYTE/Control Center/LaunchGCC.exe'],
 "Settings":[SYS.parent/'explorer.exe','ms-settings:'],"Task Manager":[SYS/'Taskmgr.exe'],
 "Tor":[next((p/'Tor Browser/Browser/firefox.exe' for p in (HOME/'Desktop',HOME) if (p/'Tor Browser/Browser/firefox.exe').exists()),HOME/'Tor Browser/Browser/firefox.exe')]}
OPEN_FOR=180            # seconds a card stays open
class Approvals:
    def __init__(self):
        self.items={}
        self.lock=threading.Lock()
    def clear(self):
        with self.lock:self.items.clear()
    def valid(self,key):
        with self.lock:
            if key in self.items and self.items[key][0]>time.monotonic():return True
            self.items.pop(key,None)
            return False
    def offer(self,kind,value,title):
        with self.lock:
            self.items.clear()
            key=secrets.token_urlsafe(24)
            self.items[key]=(time.monotonic()+OPEN_FOR,kind,value)
            return dict(id=key,title=title,kind=kind)
    def take(self,key,local):
        if not local:raise ValueError('Approve on Windows.')
        with self.lock:r=self.items.pop(key,None)
        if not r or time.monotonic()>r[0]:raise ValueError('Approval expired or cancelled.')
        return r[1:]

APP_NAMES={name.lower():name for name in LAUNCH}
APP_NAMES.update({'google chrome':'Chrome','chrome browser':'Chrome','google chrome browser':'Chrome',
                  'microsoft edge':'Edge','kali linux':'Kali','kali vm':'Kali','kali linux vm':'Kali',
                  'file explorer':'Files','windows explorer':'Files','tor browser':'Tor',
                  'command prompt':'Terminal','cmd':'Terminal','downloads folder':'Downloads','windows settings':'Settings',
                  'g c c':'GCC','gigabyte control center':'GCC','gigabyte control centre':'GCC',
                  'gigabyte gcc':'GCC'})
WINDOW_NAMES={'GCC':'gcc','Terminal':'windowsterminal','Settings':'systemsettings'}
APP_MENTION=re.compile(r'\b(?:'+ '|'.join(map(re.escape,sorted(APP_NAMES,key=len,reverse=True)))+r')\b',re.I)
ADDRESS=re.compile(r'^(?:(?:hi|hello|hey)[,.!]? )?(?:(?:nyx|nix|nex|knicks|niks)[,.!]? )?',re.I)
POLITE=(r'(?P<ask>(?:can|could|would|will) you |(?:no,? )?i (?:want|need) you to |i[’\x27]d like you to )?'
        r'(?:please,? )?')
OPEN_VERB=r'(?P<verb>open(?: up)?|start(?: up)?|launch|run|bring up|pull up|optin) '
OPEN_REQUEST=re.compile(POLITE+OPEN_VERB+
    r'(?:(?:the|my) )?(?P<app>[a-z]+(?: [a-z]+){0,5}?)'
    r'(?: for me)?(?:,? please)?(?P<question>\?)?'
)
SEARCH_REQUEST=re.compile(POLITE+r'(?:'+OPEN_VERB+
    r'(?P<browser>(?:google )?chrome|(?:microsoft )?edge),? (?:and (?:then )?|then |to )(?:please )?)?'
    r'(?:search(?: (?:on )?(?P<site>youtube|google))? for|look up(?! (?:at|to|into|from)\b)) '
    r'(?P<query>.+?)(?:,? please)?[?!.]*',re.I)

def parse_search(text):
    match=SEARCH_REQUEST.fullmatch(ADDRESS.sub('', ' '.join(text.split()),count=1))
    if not match:return None
    browser=APP_NAMES[(match['browser'] or 'chrome').lower()]
    if match['verb'] and match['verb'].lower()=='optin' and browser!='Chrome':return None
    query=match['query'].strip()
    site=match['site'] or 'google'
    where=re.search(r' (?:on|in) (youtube|google)$',query,re.I)
    if where and not match['site']:query,site=query[:where.start()],where[1]
    if not query or len(query)>240 or re.search(
            r'[.!?] |(?:^| )(?:then|and|but) (?:then |please )?(?:open|close|send|run|delete|search|buy|lock|launch|start|click|stop)\b',
            query,re.I):
        return 'clarifySearch',''
    return 'browserSearch',(browser,site.lower(),query)

SITES={'gmail':'mail.google.com','youtube':'www.youtube.com','github':'github.com','google':'www.google.com'}
FILE_ENDINGS={'md','txt','pdf','doc','docx','xls','xlsx','ppt','pptx','csv','py','js','ts','cpp','c','h','cs','rs','sh','ino','ini','json','zip','rar',
              'exe','msi','lnk','bat','cmd','ps','html','css','png','jpg','jpeg','gif','mp','mov','log','xml','sql','java','go','rb','php'}
SITE_REQUEST=re.compile(POLITE+r'(?:(?:open(?: up)?|go to|visit|browse to|take me to|launch) (?:(?:a|an|the|this) )?(?:(?:url|web ?site|site|address|page|link):? )?'
    r'|(?:type|enter|write|open) (?:(?:a|an|the|this) )?(?:url|web ?site|site|address|link):? )'
    r'(?P<host>(?:https://)?(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?P<end>[a-z]{2,24})|'+'|'.join(SITES)+r')(?P<path>/[^\s<>"\\@]*)?'
    r'(?: (?:in|on|with|using) (?:(?:google |the )?chrome|(?:microsoft )?(?P<edge>edge))(?: browser)?)?(?: for me)?(?:,? please)?[.!?]*',re.I)

def parse_site(text):
    """One plain web address or well-known site. File names and other address types stay out."""
    m=SITE_REQUEST.fullmatch(ADDRESS.sub('',' '.join(text.split()),count=1))
    if not m:return None
    host=m['host'].lower()
    if m['end'] and m['end'].lower() in FILE_ENDINGS and not m['path'] and not host.startswith(('https://','www.')):return None
    return 'site',('Edge' if m['edge'] else 'Chrome','https://'+SITES.get(host,host.removeprefix('https://'))+(m['path'] or ''))

def at_home(on):
    """On the desktop of NEXUS the web opens in its own browser, unless he names another one."""
    _turn.home=bool(on)
def is_home():return bool(getattr(_turn,'home',False))
OTHERS=re.compile(r'\b(?:chrome|edge|firefox|brave|opera|tor)\b',re.I)
def browse(browser,url,message,cancelled=lambda:False):
    """Open one fixed or reviewed address and remember the window that appeared."""
    import launching
    if getattr(_turn,'home',False):
        import browser as own
        check_stop()
        t=own.open_tab(url,show=True)
        return launching.Outcome('Opened '+own.site(t.url)+' in the browser.',True,None)
    cmd=LAUNCH[browser]
    if not cmd or not cmd[0].is_file():raise ValueError(browser+' is unavailable on this computer.')
    before=tasks.apps()
    if cancelled():raise ValueError('Stopped.')
    check_stop()
    subprocess.Popen([*cmd,url])
    seen=launching.observe(browser,before,exe=cmd[0].stem,cancelled=cancelled,attempts=10)
    return launching.Outcome(message if message else 'Opened '+url.split('/')[2]+' in '+browser+'.' if seen.verified else
                             'I asked '+browser+' to open '+url.split('/')[2]+". I couldn't confirm the window.",True,seen.window)

def browser_search(browser,site,query):
    # The command line receives a fixed URL and one encoded search field.
    if site=='youtube':
        url='https://www.youtube.com/results?'+urlencode({'search_query':query})
        name='YouTube'
    else:
        url='https://www.google.com/search?'+urlencode({'q':query})
        name='Google'
    return browse(browser,url,f'I sent the {name} search to {browser}.')

def unclear_app(text):
    # Unknown short names get clarification, never a fuzzy launch.
    m=OPEN_REQUEST.fullmatch(ADDRESS.sub('', ' '.join(text.lower().split()),count=1).rstrip('.!'))
    if not m or m['verb'] in ('run','open up','bring up','pull up'):return None
    name=m['app']
    if name in APP_NAMES or ' ' in name or name in ('up','by','with','talking','over','again','writing','working','typing','studying','coding'):return None
    return name

def correction(text):
    return bool(re.search(r"\b(?:you (?:opened|launched|started)|wrong (?:one|app|window)|instead of|not (?:the |my )?(?:settings|gcc)|why did you)\b",text,re.I))

def single_app(text):
    names={APP_NAMES[m.group().lower()] for m in APP_MENTION.finditer(text)}
    return names.pop() if len(names)==1 else None

def parse_launch(text):
    # Every sentence must independently request the same launch. Never execute
    # fragments of an explanation, a negation, a correction or a mixed request.
    text=ADDRESS.sub('', ' '.join(text.split()),count=1)
    target=None
    for sentence in re.split(r'(?<=[.!?]) ',text):
        match=OPEN_REQUEST.fullmatch(ADDRESS.sub('',sentence,count=1).rstrip('.!'))
        if not match or (match['question'] and not match['ask']):return None
        name=match['app']
        app=APP_NAMES.get(name)
        if match['verb']=='optin' and app!='Chrome':return None
        if name in ('it','that','that app'):app='it'
        if not app or (target and target!=app):return None
        target=app
    return ('launchRef','') if target=='it' else ('launch',target)

def parse(text):
    search=parse_search(text) or parse_site(text)
    if search:return search
    t=re.sub(r'^(?:hey )?nyx[, ]+|^please ','',text.strip().lower().rstrip('.!')).strip()
    t=re.sub(r',? (?:please|for me)$','',t)
    t=re.sub(r'^(disconnect|reconnect) the ',r'\1 ',t)
    if t in ('stop','cancel','deny','توقف','توقّف','إلغاء','الغاء'):return 'stop',''
    if t.rstrip('؟?') in ('استهلاك الذاكرة','ما هو استهلاك الذاكرة','استخدام الذاكرة','استهلاك الرام'):return 'memory',''
    if t in ('افتح كروم','افتح جوجل كروم','افتح غوغل كروم'):return 'launch','Chrome'
    if re.fullmatch(r"(?:can you (?:please )?tell me )?what(?:'s| is) using (?:the )?most (?:ram|memory)\??",t):return 'memory',''
    if t.rstrip('?').replace('\u2019',"'") in ("what's using the most memory","what is using the most memory","what’s using the most memory","top apps","memory usage","show memory usage","check ram","ram usage","what is using the most ram"):return 'memory',''
    if t in ('lock screen','lock my laptop','lock windows','lock the screen'):return 'lock',''
    if t.replace('-','') in ('disconnect wifi','disconnect my wifi','disconnect from wifi'):return 'disconnect',''
    if t.replace('-','') in ('reconnect wifi','connect wifi'):return 'reconnect',''
    if t in ('lock vault','lock my vault'):return 'vault',''
    launch_request=parse_launch(t)
    if launch_request:return launch_request
    if re.fullmatch('close [a-z0-9._ -]+',t):
        name=t[6:].removesuffix('.exe')
        return 'closeName',{'google chrome':'chrome','edge':'msedge','task manager':'taskmgr'}.get(name,name)
    if re.fullmatch('focus [a-z0-9._ -]+',t):return 'focusName',t[6:]
    if text.lower().startswith('draft ') and text[6:].strip() and not re.match(r'draft (?:me )?(?:an? |the |my )?(?:\w+ ){0,2}(?:e-?mail|message|letter|reply|essay|report|speech|cv|post)\b',text,re.I):return 'draft',text[6:].strip()
    return None

def target(key):
    row=next((a for a in tasks.apps() if a['id']==key),None)
    if not row:raise ValueError('App changed. Select it again.')
    return row

class LaunchUnavailable(ValueError):pass

def launch(name,cancelled=lambda:False):
    import launching
    cmd=LAUNCH.get(name)
    if not cmd or not cmd[0].is_file():raise LaunchUnavailable('Application unavailable on this computer.')
    before=tasks.apps()
    if cancelled():raise ValueError('Stopped.')
    check_stop()
    try:proc=subprocess.Popen(cmd,creationflags=subprocess.CREATE_NEW_CONSOLE if name=='Terminal' else 0)
    except OSError as err:
        if getattr(err,'winerror',None)==1223:raise ValueError('Windows launch cancelled.') from None
        raise LaunchUnavailable('Windows could not start '+name+'.') from None
    folder=cmd[1] if name in ('Files','Downloads') else None
    return launching.observe(name,before,exe=WINDOW_NAMES.get(name,cmd[0].stem),pid=proc.pid,folder=folder,
                             cancelled=cancelled,attempts=70 if name=='GCC' else 17)

def windows_volume(level=None):
    return windows_sound(level)[0]

def _guid(s):return c.create_string_buffer(uuid.UUID(s).bytes_le)
def _com(ptr,i,*args):
    method=c.cast(ptr,c.POINTER(c.POINTER(c.c_void_p))).contents[i]
    if c.WINFUNCTYPE(c.c_long,c.c_void_p,*(type(v) for v in args))(method)(ptr,*args)<0:raise OSError()
def _speakers(service,use):
    """Open one Core Audio service of the default output, use it and give everything back."""
    ole=c.windll.ole32
    init=ole.CoInitializeEx(None,0)
    enum,device,found=[c.c_void_p() for _ in range(3)]
    try:
        if ole.CoCreateInstance(_guid('bcde0395-e52f-467c-8e3d-c4579291692e'),None,1,_guid('a95664d2-9614-4f35-a746-de8db63617e6'),c.byref(enum))<0:raise OSError()
        _com(enum,4,c.c_int(0),c.c_int(1),c.pointer(device))
        _com(device,3,c.cast(_guid(service),c.c_void_p),c.c_int(23),c.c_void_p(),c.pointer(found))
        return use(found)
    finally:
        for ptr in (found,device,enum):
            if ptr:c.WINFUNCTYPE(c.c_ulong,c.c_void_p)(c.cast(ptr,c.POINTER(c.POINTER(c.c_void_p))).contents[2])(ptr)
        if init>=0:ole.CoUninitialize()

def sounding(seconds=.25):
    """Process numbers that can be heard right now. Also players that never tell Windows what they play, such as VLC."""
    def listen(manager):
        rows,sessions,count,heard=[],c.c_void_p(),c.c_int(),set()
        def ask(ptr,iid):
            out=c.c_void_p()
            _com(ptr,0,c.cast(_guid(iid),c.c_void_p),c.pointer(out))
            return out
        try:
            _com(manager,5,c.pointer(sessions))
            _com(sessions,3,c.pointer(count))
            for i in range(count.value):
                one=c.c_void_p();rows.append([one])
                _com(sessions,4,c.c_int(i),c.pointer(one))
                more=ask(one,'bfb7ff88-7239-4fc9-8fa2-07c950be9c6d');rows[-1].append(more)
                rows[-1].append(ask(one,'c02216f6-8c67-4b5b-9d00-d008e73e0064'))
            end=time.monotonic()+seconds
            while True:
                for one,more,meter in rows:
                    peak,pid=c.c_float(),c.c_ulong()
                    _com(meter,3,c.pointer(peak))
                    if peak.value>0:
                        _com(more,14,c.pointer(pid))
                        if pid.value:heard.add(pid.value)
                if time.monotonic()>=end:return heard
                time.sleep(.03)
        finally:
            for ptr in [p for row in rows for p in row]+[sessions]:
                if ptr:c.WINFUNCTYPE(c.c_ulong,c.c_void_p)(c.cast(ptr,c.POINTER(c.POINTER(c.c_void_p))).contents[2])(ptr)
    return _speakers('77aa99a0-1bd6-484f-8bc7-2c654c9a9b6f',listen)

def windows_sound(level=None,mute=None):
    """Set what is given on the default output and return its level and mute state."""
    if level is not None and (type(level)!=int or not 0<=level<=100):raise ValueError('Volume must be 0 to 100.')
    def use(endpoint):
        if level is not None:_com(endpoint,7,c.c_float(level/100),c.c_void_p())
        if mute is not None:_com(endpoint,14,c.c_int(bool(mute)),c.c_void_p())
        out,silent=c.c_float(),c.c_int()
        _com(endpoint,9,c.pointer(out))
        _com(endpoint,15,c.pointer(silent))
        return round(out.value*100),bool(silent.value)
    return _speakers('5cdf2c82-841e-4546-9722-0cf74078229a',use)

def wlan(*args):
    return subprocess.check_output([SYS/'netsh.exe','wlan',*args],stderr=subprocess.DEVNULL,timeout=5,creationflags=subprocess.CREATE_NO_WINDOW).decode('oem','replace')
def wifi():
    fields={}
    for line in wlan('show','interfaces').splitlines():
        key,_,value=line.partition(':')
        key=key.strip().lower()
        if key=='name' and key in fields:raise ValueError('Multiple adapters. Use Windows network settings.')
        if key in ('name','state','profile'):fields[key]=value.strip()
    if not fields.get('name') or fields.get('state') not in ('connected','disconnected'):
        raise ValueError('Wi-Fi adapter state unavailable. Use Windows network settings.')
    return fields

last_network=None
_turn=threading.local()
@contextmanager
def stoppable(cancelled):
    """Let every action in this turn notice Stop right before it takes effect."""
    before=getattr(_turn,'cancelled',None)
    _turn.cancelled=cancelled
    try:yield
    finally:_turn.cancelled=before

def check_stop():
    cancelled=getattr(_turn,'cancelled',None)
    if cancelled and cancelled():raise ValueError('Stopped.')

def prepare(kind,value):
    if kind in ('close','force'):
        app=target(value)
        if not (app['end'] if kind=='force' else app.get('canClose',app['end'])):raise ValueError(tasks.reserved(app))
        if app.get('admin'):raise ValueError(tasks.ADMIN)
        verb='Force quit' if kind=='force' else 'Request close for'
        return value,f"{verb} {app.get('title') or app['name']} (PID {app['pid']})? "+('All its tabs close too. ' if app['name'].casefold() in ('chrome','msedge','firefox','brave','opera') or re.search(r' and \d+ more tabs?\b',app.get('title') or '') else '')+'Unsaved edits may be lost.'
    if kind in ('disconnect','reconnect'):
        state=wifi()
        if kind=='disconnect':
            if state['state']!='connected' or not state.get('profile'):raise ValueError('No connected saved Wi-Fi profile detected.')
            return state,'Disconnect '+state['name']+'? Online tasks may stop. The radio stays on.'
        if not last_network or state['name']!=last_network['name'] or state['state']!='disconnected':
            raise ValueError('No previous disconnect to restore. Use Windows network settings.')
        return last_network,'Reconnect '+state['name']+' to its previous saved profile?'
    if kind=='vault':
        if not re.fullmatch('[D-Z]',str(value)) or not (PF/'VeraCrypt/VeraCrypt.exe').is_file() or not Path(value+':/').exists():
            raise ValueError('Select a mounted VeraCrypt drive in Settings first.')
        return value,'Dismount VeraCrypt volume '+value+':? Close files on it first.'
    if kind=='volume':
        if type(value)!=int or not 0<=value<=100:raise ValueError('Invalid volume.')
        return value,f'Set Windows output volume to {value}%?'
    if kind=='site':return value,'Open '+value[1].split('/')[2]+' in '+value[0]+'?'
    if kind=='lock':return '','Lock your Windows session? Sign in again to resume.'
    raise ValueError('Unsupported request.')

def perform(kind,value):
    global last_network
    check_stop()
    if kind=='launch':return launch(value)
    if kind=='memory':
        rows=tasks.memory()
        return 'Top processes by working set: '+', '.join(f"{r[1]} {r[0]} MB" for r in rows[:3]) if rows else 'Memory readings unavailable.'
    if kind=='focusName':
        rows=[a for a in tasks.apps() if a['name'].lower()==value]
        if len(rows)!=1:raise ValueError('Select a specific window in Apps.')
        kind,value='focus',rows[0]['id']
    if kind in ('focus','close','force'):
        target(value)
        return tasks.act(value,kind)['message']
    if kind=='volume':return f'Windows output volume is {windows_volume(value)}%.'
    if kind=='lock':
        if not c.windll.user32.LockWorkStation():raise ValueError('Windows declined the lock request.')
        return 'Windows accepted the lock request.'
    if kind in ('disconnect','reconnect'):
        now=wifi()
        if kind=='disconnect':
            if now!=value:raise ValueError('Wi-Fi changed. Request again.')
            check_stop()
            last_network=value
            import wifiguard
            if wifiguard.on():raise ValueError('The Wi-Fi guard is on. Switch it off first: Settings, Login, or on your iPhone.')
            wlan('disconnect','interface='+value['name'])
        else:
            if now['state']!='disconnected' or value!=last_network or now['name']!=value['name']:raise ValueError('Network changed.')
            check_stop()
            wlan('connect','name='+value['profile'],'interface='+value['name'])
        for _ in range(4):
            time.sleep(.5)
            state=wifi()
            if kind=='disconnect' and state['state']=='disconnected':return 'Wi-Fi disconnected. Reconnect is available here.'
            if kind=='reconnect' and state.get('profile')==value['profile']:return 'Wi-Fi reconnected.'
        return 'State change unverified. Check Windows network settings.'
    if kind=='vault':
        prepare(kind,value)
        check_stop()
        subprocess.run([PF/'VeraCrypt/VeraCrypt.exe','/d',value,'/q'],timeout=20,check=True)
        return 'Drive dismounted.' if not Path(value+':/').exists() else 'Drive still mounted.'
    raise ValueError('Unsupported action.')
