"""Windows application inventory. Launch only a reviewed, indexed entry."""
from dataclasses import dataclass
import hashlib,json,os,re,subprocess,threading,time
from pathlib import Path
import actions,nyx,tasks

@dataclass(frozen=True)
class Entry:
    name:str
    source:str
    target:str
    @property
    def key(self):
        return hashlib.sha256((self.source+'\0'+self.target+'\0'+self.name).encode()).hexdigest()[:24]

def norm(name):
    return ' '.join(name.casefold().split())

def shortcuts():
    if not tasks.win:return
    cmd=actions.SYS/'WindowsPowerShell/v1.0/powershell.exe'
    script='[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress'
    raw=subprocess.check_output([cmd,'-NoProfile','-NonInteractive','-Command',script],
        timeout=15,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    data=json.loads(raw.decode('utf-8-sig'))
    for row in data if isinstance(data,list) else [data]:
        name,target=row['Name'],row['AppID']
        if name and target and all(c not in target for c in '"\r\n'):
            yield Entry(name,'Start',target)

def registered():
    if not tasks.win:return
    import winreg
    for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        for wow in (winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive,r'Software\Microsoft\Windows\CurrentVersion\App Paths',0,winreg.KEY_READ|wow) as root:
                    for i in range(winreg.QueryInfoKey(root)[0]):
                        try:
                            key=winreg.EnumKey(root,i)
                            path=Path(os.path.expandvars(winreg.QueryValue(root,key).strip('" ')))
                            if path.drive and len(path.drive)==2 and path.is_absolute() and path.suffix.lower()=='.exe' and path.is_file():
                                yield Entry(path.stem,'App Paths',str(path))
                        except (OSError,ValueError,AttributeError):continue
            except OSError:continue

def desktop():
    roots=[Path.home()/'Desktop',Path(os.environ.get('PUBLIC','C:/Users/Public'))/'Desktop']
    for root in roots:
        for item in root.glob('*.lnk'):
            if item.is_file():yield Entry(item.stem,'Desktop',str(item))

def start_links():
    if not tasks.win:return
    for variable in ('APPDATA','ProgramData'):
        base=os.environ.get(variable)
        if not base:continue
        root=Path(base)/'Microsoft/Windows/Start Menu/Programs'
        for directory,dirs,files in os.walk(root):
            dirs[:]=[d for d in dirs if not getattr((Path(directory)/d).lstat(),'st_file_attributes',0)&0x400]
            for filename in files:
                link=Path(directory)/filename
                if link.suffix.casefold()=='.lnk' and link.is_file():yield Entry(link.stem,'Start shortcut',str(link))

def discover():
    result={}
    errors=[]
    for source in (shortcuts,registered,desktop,start_links):
        try:
            for item in source():
                if not item.name.isprintable() or len(item.name)>128:continue
                if re.search(r'\b(uninstall|uninstaller|remove|repair|setup|installer)\b',item.name,re.I):continue
                result[item.key]=item
        except (OSError,ValueError,subprocess.SubprocessError,KeyError,TypeError):
            errors.append(source.__name__)
    return result,errors

_lock=threading.RLock()
_entries=None
_errors=[]
_updated=0
def inventory(refresh=False):
    global _entries,_errors,_updated
    with _lock:
        if refresh or _entries is None or time.monotonic()-_updated>600:
            _entries,_errors=discover()
            _updated=time.monotonic()
        return _entries

def aliases():
    try:data=json.loads((nyx.DATA/'app-aliases.json').read_text(encoding='utf8'))
    except (OSError,ValueError):return {}
    return data if isinstance(data,dict) else {}

def alias(key,label):
    with _lock:
        if not isinstance(label,str) or key not in inventory():raise ValueError('Refresh the app list.')
        label=norm(label)
        data={a:k for a,k in aliases().items() if k!=key}
        if label:
            if not re.fullmatch(r'[\w .+-]{1,48}',label) or label in actions.APP_NAMES or label in data or any(norm(e.name)==label for e in inventory().values()):
                raise ValueError('Choose a unique short alias.')
            data[label]=key
        save('app-aliases.json',data)
    return public()

def saved_choices():
    try:data=json.loads((nyx.DATA/'app-choices.json').read_text(encoding='utf8'))
    except (OSError,ValueError):return {}
    return data if isinstance(data,dict) else {}

@dataclass(frozen=True)
class App:
    """One installed app with every way to start it, best first."""
    name:str
    launchers:tuple

NOT_APPS=re.compile(r'^https?:|\.(?:txt|html?|pdf|chm|url|rtf|md|docx?)$',re.I)
def rank(entry):
    # Windows' own app ID survives updates better than a file path or an old shortcut.
    return {'Start':1 if '\\' in entry.target or '/' in entry.target else 0,'App Paths':2,'Start shortcut':3,'Desktop':4}.get(entry.source,5)

def apps(refresh=False):
    """Installed apps by name. Help files, web links and uninstallers are not apps."""
    groups={}
    for entry in inventory(refresh).values():
        if entry.source=='Start' and NOT_APPS.search(entry.target):continue
        groups.setdefault(norm(entry.name),[]).append(entry)
    chosen=saved_choices()
    return {name:App(min((e.name for e in found),key=lambda n:(n.islower(),n)),
                     tuple(sorted(found,key=lambda e:(e.key!=chosen.get(name),rank(e),e.target)))) for name,found in groups.items()}

def owner(key):
    """The app a launcher belongs to."""
    return next((app for app in apps().values() if any(e.key==key for e in app.launchers)),None)

def remember(key):
    with _lock:
        app=owner(key) if isinstance(key,str) else None
        if not app:raise ValueError('Refresh the app list.')
        save('app-choices.json',{**saved_choices(),norm(app.name):key})
    return public()

def save(name,data):
    nyx.DATA.mkdir(parents=True,exist_ok=True)
    path=nyx.DATA/name
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,indent=2),encoding='utf8')
    temp.replace(path)

def public(refresh=False):
    nick={v:k for k,v in aliases().items() if isinstance(v,str)}
    rows=[dict(id=a.launchers[0].key,name=a.name,source=a.launchers[0].source,alias=next((nick[e.key] for e in a.launchers if e.key in nick),''),
               launchers=[dict(id=e.key,source=e.source) for e in a.launchers]) for a in apps(refresh).values()]
    return dict(apps=sorted(rows,key=lambda r:r['name'].casefold()),errors=_errors)

SYNONYMS={
    'vs code':('visual studio code',),'vscode':('visual studio code',),'calc':('calculator',),
    'code editor':('visual studio code','visual studio','sublime text','notepad++','cursor'),
    'text editor':('notepad','notepad++','visual studio code'),
    'browser':('google chrome','microsoft edge','firefox','brave','opera'),
    'spreadsheet app':('excel','libreoffice calc'),'music player':('spotify','media player','vlc media player'),
    'photo editor':('paint','gimp','adobe photoshop'),'drawing app':('paint','krita'),
    'gigabyte control center':('gcc','gigabyte control center'),
    'gcc':('gcc','gigabyte control center'),'chrome':('google chrome','chrome'),
    'edge':('microsoft edge',),'ppt':('powerpoint','microsoft powerpoint'),'powerpoint':('powerpoint',),'word':('word','microsoft word'),'premiere':('adobe premiere pro',),'premier':('adobe premiere pro',),
    'ps':('adobe photoshop',),'whats':('whatsapp',),'insta':('instagram',),'gpt':('chatgpt',),'chat gpt':('chatgpt',),'vs':('visual studio',),'cmd':('command prompt',),'gpu z':('techpowerup gpu-z',),'afterburner':('msi afterburner',),
    'virtual machine':('vmware workstation pro','vmware workstation 17 player'),'vm':('vmware workstation pro','vmware workstation 17 player'),'bluetooth settings':(),'vpn':('proton vpn','urbanvpn'),'camera app':('camera',),'task manager':('task manager','taskmgr'),
}

# Words that sit around the real name of an app.
MAKERS={'microsoft','google','adobe','autodesk','the','my','app','application','program','oracle','apple'}
EXTRAS=re.compile(r'\b(?:help|manuals?|docs?|documentation|reset|reference|exports?|imports?|release notes|website|tutorial|kernel|tap|readme|visit|install|about|configure|updates?|updater|migrate|license|localization|skin|reporter|utility|samples?|command prompt|debuggable|deployment|danish|finnish|swedish|norwegian|skinned|error|host)\b',re.I)
# Everyday words. "Open a new day" is no app, even when an app has such a word in its name.
PLAIN=set('code what who how why when where which wait hey hello yes no ok okay not now then more again back here there please thanks very good bad new file files folder folders window windows tab tabs door day night life mind music song songs picture pictures photo image video videos page site web website link game games thing things stuff something anything everything one it this that up down your his her me you list note notes work home time world war man car best big small old last next first second sound online play run start stop open close add get send desktop tools data system control center centre manager panel server client link local remote free download downloads driver drivers support studio view all for and with from language settings pc computer laptop internet problem question help'.split())
def plain_words(name,split=True):
    """The words of an app name without versions, signs and brackets: "Blender 5.2" is blender, "ProtonVPN.Client" is proton vpn client."""
    name=re.sub(r'\([^)]*\)',' ',re.sub(r'(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])',' ',name) if split else name)
    return [w for w in re.findall(r'[^\W_]+',name.casefold()) if not re.fullmatch(r'v?\d+|x64|x86|\d+bit|bit',w)]
def score(label,name):return max(_score(label,name,plain_words(name)),_score(label,name,plain_words(name,False)))
def _score(label,name,words):
    """How well a short or loose name fits an app, 0 to 100."""
    said=[w for w in re.findall(r'[^\W_]+',label.casefold()) if w not in MAKERS] or re.findall(r'[^\W_]+',label.casefold())
    if not said or not words or len(said)>4:return 0
    core=[w for w in words if w not in MAKERS] or words
    joined=''.join(said)
    if all(w in PLAIN for w in said):return 0
    if joined in (''.join(words),''.join(core),re.sub(r'[\W_]','',name.casefold())):return 100
    less=15 if EXTRAS.search(name) and not EXTRAS.search(label) else 0
    if len(joined)<3:return 0
    # "vsc", "fdm", "cod": the first letters, from the first word on.
    if len(said)==1 and 3<=len(joined)<=5 and any(''.join(w[0] for w in l).startswith(joined) for l in (words,core)):return 78-less
    at=[]
    for w in said:
        k=next((i for i,x in enumerate(core) if i not in at and (x==w or len(w)>=(3 if not i else 5) and x.startswith(w) and w not in PLAIN)),None)
        if k is None:
            # Two words of him can be one word of the name: "chat gpt", "git hub".
            return max(0,88-less) if len(joined)>4 and ''.join(core).startswith(joined) else 0
        at.append(k)
    whole=all(core[k]==w for k,w in zip(at,said))
    return max(0,(72 if len(joined)==3 and not whole else 88 if at[0]==0 else 76)+(10 if whole else 0)-min(12,3*(len(core)-len(said)))-less)
def nearest(label,names):
    """The names that fit best. One when it is clear, several when he has to choose."""
    label=re.sub(r'^(?:the|my|a|an) | (?:app|program|application|game|window)$','',norm(label))
    ranked=sorted(((score(label,n),n) for n in names),key=lambda x:(-x[0],-x[1].count(' '),len(x[1]),x[1]) if x[0]>=100 else (-x[0],len(x[1]),x[1]))
    if not ranked or ranked[0][0]<55:return []
    best=ranked[0][0]
    out={}
    for s,n in ranked:
        if s>best-4:out.setdefault(re.sub(r'[\W_]','',n.casefold()),n)
    return list(out.values())[:8]

def names_for_mind():
    """The apps of this PC in one line, so NYX knows what a nickname can mean."""
    try:found=apps()
    except Exception:return ''
    return ', '.join(sorted({' '.join(a.name.split())[:40] for a in found.values() if not EXTRAS.search(a.name) and a.name.isprintable()},key=str.casefold)[:320])

def find(words):
    """One app, or a list to choose from. An alias wins, then the exact name, then a known other name."""
    label=norm(words)
    label={'web browser':'browser','internet browser':'browser','programming editor':'code editor'}.get(label,label)
    known=apps()
    nick=aliases().get(label)
    if nick:
        app=owner(nick)
        return App(app.name,tuple(sorted(app.launchers,key=lambda e:e.key!=nick))) if app else []
    if label in known:return known[label]
    def compact(t):return re.sub(r'[\s._-]','',t)
    wanted={compact(t) for t in SYNONYMS.get(label,(label,))}-{''}
    found=[app for name,app in sorted(known.items()) if compact(name) in wanted]
    if not found:
        # No app has exactly this name. A short name that clearly means one app is enough.
        near=nearest(label,{a.name:a for a in known.values()})
        found=[known[norm(n)] for n in near if norm(n) in known]
    return found[0] if len(found)==1 else found[:12]

def requested(text):
    t=actions.ADDRESS.sub('',norm(text)).rstrip('!.')
    match=actions.OPEN_REQUEST.fullmatch(t)
    if not match and re.fullmatch(r'(?:open|start|launch) [\w .+-]{2,64}',t):return t.split(' ',1)[1]
    if not match or match['verb']=='optin' or (match['question'] and not match['ask']):return None
    return match['app']

REASONS={2:'its file is missing',3:'its folder is missing',5:'Windows blocked it',740:'it needs administrator rights',1155:'Windows does not know how to open it',
         1260:'a Windows policy blocks it'}

def launch(item,cancelled=lambda:False):
    """Try one launcher. LaunchUnavailable means it certainly did not start."""
    import launching
    if inventory().get(item.key)!=item:raise ValueError('Application changed. Refresh the list.')
    before=tasks.apps()
    if cancelled():raise ValueError('Stopped.')
    actions.check_stop()
    exe,process='',None
    try:
        if item.source=='Start':os.startfile('shell:AppsFolder\\'+item.target)
        elif item.source in ('Desktop','Start shortcut'):os.startfile(item.target)
        elif item.source=='App Paths':
            exe=Path(item.target).stem
            process=subprocess.Popen([item.target])
        else:raise ValueError('Unsupported source.')
    except OSError as err:
        code=getattr(err,'winerror',None)
        if code==1223:raise ValueError('Windows launch cancelled.') from None
        raise actions.LaunchUnavailable(REASONS.get(code,'Windows could not start it')) from None
    seen=launching.observe(item.name,before,exe=exe,pid=process and process.pid,cancelled=cancelled)
    if not seen.verified and process and process.poll():raise actions.LaunchUnavailable('it closed right after starting')
    return seen

def launch_app(app,cancelled=lambda:False):
    """Start an app. Another launcher is tried only when the last one certainly failed, so a slow app never opens twice."""
    reasons=[]
    for entry in app.launchers[:3]:
        if cancelled():raise ValueError('Stopped.')
        try:seen=launch(entry,cancelled)
        except actions.LaunchUnavailable as error:
            reasons.append(str(error))
            continue
        if reasons and getattr(seen,'verified',True):remember(entry.key)
        return seen
    raise actions.LaunchUnavailable(app.name+' did not open: '+(reasons[0] if reasons else 'no launcher found')+'.')
