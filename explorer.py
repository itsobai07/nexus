"""Files, the file explorer of NEXUS. It shows what Windows shows, and every change can be undone.
Deleting means the Recycle Bin. Folders of Windows and of programs can be looked at but not changed here."""
import base64,collections,ctypes as c,os,re,shutil,stat,string,subprocess,threading,time,uuid
from pathlib import Path
import file_requests,hands,icons,operations,organizer,stage,tasks

MOST=3000               # entries of one folder that are shown
PICTURES={'.png':'png','.jpg':'jpeg','.jpeg':'jpeg','.gif':'gif','.webp':'webp','.bmp':'bmp','.avif':'avif'}
KINDS={kind:set(words.split()) for kind,words in dict(picture='.png .jpg .jpeg .gif .webp .bmp .avif .svg .heic .tif .tiff .ico .raw',video='.mp4 .mkv .mov .avi .webm .wmv .m4v',music='.mp3 .wav .flac .m4a .ogg .aac .wma .opus',
    archive='.zip .rar .7z .tar .gz .iso .bz2 .xz',code='.py .js .ts .cpp .c .h .hpp .cs .java .html .css .json .ino .rs .go .php .sh .ps1 .bat .cmd .sql .xml .yml .yaml .toml .ipynb .lua .kt .swift',
    document='.pdf .docx .doc .txt .md .rtf .odt .pptx .ppt .xlsx .xls .csv .epub .log',program='.exe .msi .lnk .appx .msix').items()}
KIND={ext:kind for kind,exts in KINDS.items() for ext in exts}
TEXT=KINDS['code']|{'.txt','.md','.csv','.log','.ini','.cfg','.srt','.tsv','.gitignore'}

def full(path,must=True):
    """An absolute path on a drive of this PC. No network, no device names, no streams, no way up with '..'."""
    raw=str(path or '').replace('/','\\')
    if tasks.win:
        if not re.fullmatch(r'[A-Za-z]:\\[^<>:"|?*\x00-\x1f]*',raw):raise ValueError('That is not a folder or file on this PC.')
    elif not raw.replace('\\','/').startswith('/'):raise ValueError('That is not a folder or file on this PC.')
    else:raw=raw.replace('\\','/')
    if '..' in re.split(r'[\\/]',raw):raise ValueError('That is not a folder or file on this PC.')
    where=Path(raw)
    if must and not os.path.lexists(where):raise ValueError(f'"{where.name or raw}" is not there any more.')
    return where

def storage():
    """The own place of NEXUS on this PC, with its own Desktop and Downloads."""
    return operations.HOME/'NEXUS'
SHELVES=('Desktop','Downloads','Documents','Pictures','Music','Videos')
def same(a,b):return os.path.normcase(str(a))==os.path.normcase(str(b))
def within(path,folder):
    path,folder=(os.path.normcase(str(p)).rstrip('\\/') for p in (path,folder))
    return path==folder or path.startswith(folder+os.sep)
def fixed():
    """Folders that hold his places. They stay where they are."""
    return [operations.HOME,*(operations.HOME/n for n in (*hands.ROOTS,'OneDrive')),*(storage()/n for n in SHELVES)]
def guarded(path):
    """Windows and its programs."""
    home=operations.HOME
    if within(path,home):
        inside=Path(path).relative_to(home).parts if not same(path,home) else ()
        return bool(inside) and inside[0].casefold() in ('appdata','ntuser.dat')
    system=[os.environ.get(n) for n in ('SystemRoot','ProgramFiles','ProgramFiles(x86)','ProgramData')]
    drive=os.environ.get('SystemDrive','C:')
    return any(within(path,s) for s in system if s) or any(within(path,Path(drive+os.sep)/n) for n in ('$Recycle.Bin','System Volume Information','Recovery','Boot','Users'))
def link(path):
    try:return path.is_symlink() or path.is_junction()
    except OSError:return False
def change(path,itself=True):
    """May NEXUS change this?"""
    if guarded(path):raise ValueError('This belongs to Windows or a program. Files does not change it.')
    if itself and (any(same(path,f) for f in fixed()) or not Path(path).name):raise ValueError('This folder stays where it is.')
    if link(Path(path)):raise ValueError('That is a link to another place. Files does not change it.')
    return path

def drives():
    out=[]
    if not tasks.win:return out
    mask=c.windll.kernel32.GetLogicalDrives()
    for i,letter in enumerate(string.ascii_uppercase):
        if not mask>>i&1:continue
        root=letter+':\\'
        kind=c.windll.kernel32.GetDriveTypeW(root)
        if kind not in (2,3):continue
        try:use=shutil.disk_usage(root)
        except OSError:continue
        name=c.create_unicode_buffer(64)
        c.windll.kernel32.GetVolumeInformationW(root,name,64,None,None,None,None,0)
        out.append(dict(name=(name.value or ('USB drive' if kind==2 else 'Drive'))+' ('+letter+':)',path=root,free=use.free,size=use.total))
    return out

def places(s,b):
    icon=dict(Desktop='window',Documents='doc',Downloads='down',Pictures='picture',Music='music',Videos='play')
    return dict(home=str(operations.HOME),nexus=[dict(name=n,path=str(storage()/n),icon=icon[n]) for n in SHELVES if (storage()/n).is_dir()],places=[dict(name='Home',path=str(operations.HOME),icon='home')]+[dict(name=n,path=str(operations.HOME/n),icon=icon[n]) for n in hands.ROOTS if n in icon and (operations.HOME/n).is_dir()],drives=drives())

def entry(e):
    try:info=e.stat(follow_symlinks=False)
    except OSError:return None
    marks=getattr(info,'st_file_attributes',0)
    folder=e.is_dir()
    ext=os.path.splitext(e.name)[1].casefold()
    return dict(n=e.name,d=folder,s=0 if folder else info.st_size,m=int(info.st_mtime),k='folder' if folder else KIND.get(ext,'file'),h=bool(marks&(stat.FILE_ATTRIBUTE_HIDDEN|stat.FILE_ATTRIBUTE_SYSTEM)) or e.name.startswith('.'))

def listing(s,b):
    where=full(b.get('path') or str(operations.HOME))
    if not where.is_dir():raise ValueError('That is a file, not a folder.')
    items,more,hidden=[],False,0
    try:
        with os.scandir(where) as found:
            for e in found:
                row=entry(e)
                if not row:continue
                if row['h'] and not b.get('hidden'):hidden+=1;continue
                if len(items)>=MOST:more=True;break
                items.append(row)
    except PermissionError:raise ValueError('Windows does not let you open this folder.') from None
    crumbs=[]
    for p in [*reversed(where.parents),where]:crumbs.append(dict(name=p.name or str(p).rstrip('\\'),path=str(p)))
    return dict(path=str(where),parent=None if where.parent==where else str(where.parent),crumbs=crumbs,items=items,more=more,hidden=hidden,locked=guarded(where))

_search,_turn={},threading.Lock()
def scan(job,where,words):
    """Reads names in the background. What it finds shows at once, folder by folder."""
    end,stack,last=time.monotonic()+30,collections.deque([str(where)]),[]
    try:
        while stack and not job['stop'] and len(job['items'])<300:
            if time.monotonic()>end:return
            folder=stack.popleft()
            try:
                with os.scandir(folder) as rows:
                    for e in rows:
                        job['looked']+=1
                        name=e.name.casefold()
                        hit=all(w in name for w in words)
                        try:marks=e.stat(follow_symlinks=False).st_file_attributes
                        except (OSError,AttributeError):marks=0
                        if marks&(stat.FILE_ATTRIBUTE_HIDDEN|stat.FILE_ATTRIBUTE_SYSTEM) or name.startswith('.'):continue
                        if hit and (row:=entry(e)):job['items'].append(dict(row,at=folder))
                        if not e.is_dir(follow_symlinks=False) or name in ('node_modules','__pycache__','appdata','$recycle.bin') or marks&stat.FILE_ATTRIBUTE_REPARSE_POINT and link(Path(e.path)):continue
                        # Windows itself comes last: he hardly ever looks for something in there.
                        (last if name in ('windows','programdata') and folder==Path(folder).anchor else stack).append(e.path)
            except OSError:continue
            if not stack:stack.extend(last);last.clear()
        job['whole']=not stack
    finally:job['done']=True
def search(s,b):
    """Names inside this folder and everything below it. The first answer comes at once, with "more" the page asks for the rest."""
    with _turn:
        job=_search.get('job')
        if b.get('more') is not None:
            if not job or job['id']!=b['more']:raise ValueError('This search is over.')
        else:
            where,words=full(b.get('path')),str(b.get('text') or '').casefold().split()
            if not words:raise ValueError('Type a name to look for.')
            if job:job['stop']=True
            job=_search['job']=dict(id=uuid.uuid4().hex[:8],items=[],looked=0,stop=False,done=False,whole=False)
            threading.Thread(target=scan,args=(job,where,words),daemon=True).start()
    end=time.monotonic()+.4
    while not job['done'] and time.monotonic()<end:time.sleep(.02)
    return dict(id=job['id'],items=job['items'][:300],looked=job['looked'],done=job['done'],whole=job['whole'])

def preview(s,b):
    where=full(b.get('path'))
    info=where.stat()
    ext=where.suffix.casefold()
    out=dict(name=where.name,path=str(where),size=info.st_size,changed=int(info.st_mtime),made=int(getattr(info,'st_birthtime',info.st_ctime)),kind='folder' if where.is_dir() else KIND.get(ext,'file'),risky=bool(hands.RISKY.search(where.name)))
    if where.is_dir():
        try:out['inside']=sum(1 for _ in os.scandir(where))
        except OSError:pass
    elif ext in PICTURES and info.st_size<=9_000_000:out['picture']='data:image/'+PICTURES[ext]+';base64,'+base64.b64encode(where.read_bytes()).decode()
    elif ext in TEXT or not ext and info.st_size<200000:
        with where.open('rb') as f:raw=f.read(24000)
        if b'\0' not in raw:out['text']=raw.decode('utf-8','replace')[:9000]
    if 'picture' not in out:
        seen=icons.pictures([str(where)]).get(str(where))
        if seen:out['icon']='data:image/png;base64,'+seen
    return out

def thumbs(s,b):
    """The small pictures Windows itself shows for these files."""
    paths=[str(full(p)) for p in (b.get('paths') if isinstance(b.get('paths'),list) else [])[:30]]
    seen=icons.pictures(paths)
    return dict(pictures={p:'data:image/png;base64,'+v for p,v in seen.items() if v})

def free_name(target):
    """Keep both: photo (2).jpg"""
    if not os.path.lexists(target):return target
    stem,ext=(target.name,'') if target.is_dir() else (target.stem,target.suffix)
    for i in range(2,500):
        other=target.with_name(f'{stem} ({i}){ext}')
        if not os.path.lexists(other):return other
    raise ValueError('There are too many copies already.')

def fresh(name):
    name=str(name or '').strip()
    if not file_requests.plain_name(name) or len(name)>150:raise ValueError('Windows does not allow this name.')
    return name

def make(s,b):
    where=full(b.get('path'))
    change(where,False)
    target=where/fresh(b.get('name') or 'New folder')
    target=free_name(target) if not b.get('name') else target
    if os.path.lexists(target):raise ValueError(f'"{target.name}" is already here.')
    target.mkdir()
    s.remember_undo('the new folder',lambda t:(target.rmdir(),'Removed the empty folder '+target.name+'.')[1])
    return dict(message='Made the folder '+target.name+'.',name=target.name)

def patient(work):
    """The preview or a virus scanner may hold a file for a moment. That is no reason to say no."""
    for wait in (.1,.2,.3,.5,0):
        try:return work()
        except PermissionError:
            if not wait:raise
            time.sleep(wait)

def rename(s,b):
    old=change(full(b.get('path')))
    new=old.with_name(fresh(b.get('name')))
    if new.name==old.name:return dict(message='Nothing changed.',name=old.name)
    if os.path.lexists(new) and not same(old,new):raise ValueError(f'"{new.name}" is already here.')
    patient(lambda:old.rename(new))
    s.remember_undo('the new name',lambda t:(new.rename(old),'It is called '+old.name+' again.')[1])
    return dict(message='Renamed to '+new.name+'.',name=new.name)

def transfer(s,b):
    """Move or copy some things into a folder. Nothing is ever written over."""
    copy=b.get('do')=='copy'
    target=full(b.get('to'))
    if not target.is_dir():raise ValueError('Choose a folder.')
    change(target,False)
    things=[full(p) for p in (b.get('paths') if isinstance(b.get('paths'),list) else [])[:500]]
    if not things:raise ValueError('Choose something first.')
    done,failed=[],[]
    for old in things:
        try:
            if not copy:change(old)
            elif link(old):raise ValueError('That is a link to another place.')
            if within(target,old):raise ValueError('A folder cannot go into itself.')
            if not copy and same(old.parent,target):continue
            new=free_name(target/old.name)
            if copy:shutil.copytree(old,new,symlinks=True) if old.is_dir() else shutil.copy2(old,new)
            else:patient(lambda:shutil.move(str(old),str(new)))
            done.append((old,new))
        except (ValueError,OSError) as error:failed.append(old.name+': '+(str(error) if isinstance(error,ValueError) else 'Windows refused.'))
    if done and not copy:
        def back(turn):
            left=0
            for old,new in reversed(done):
                if os.path.lexists(new) and not os.path.lexists(old):shutil.move(str(new),str(old))
                else:left+=1
            return 'Put everything back.' if not left else f'Put back {len(done)-left} of {len(done)}.'
        s.remember_undo('the move',back)
    elif done:s.remember_undo('the copy',lambda turn:(recycle([new for _,new in done]),'Moved the copies to the Recycle Bin.')[1])
    what=done[0][1].name if len(done)==1 else str(len(done))+' things'
    return dict(message=(('Copied ' if copy else 'Moved ')+what+' to '+(target.name or str(target))+'.' if done else 'Nothing was '+('copied' if copy else 'moved')+'.')+(' '+failed[0] if failed else ''),done=len(done),failed=failed[:8],undo=bool(done))

class Operation(c.Structure):_fields_=[('window',c.c_void_p),('what',c.c_uint),('source',c.c_wchar_p),('target',c.c_wchar_p),('flags',c.c_ushort),('stopped',c.c_int),('names',c.c_void_p),('title',c.c_wchar_p)]
def recycle(paths):
    """The Recycle Bin of Windows. Drives without one are refused, because there it would be gone for good."""
    for p in paths:
        if c.windll.kernel32.GetDriveTypeW(p.anchor)!=3:raise ValueError('This drive has no Recycle Bin, so it would be gone for good. Delete it in Windows if you are sure.')
    job=Operation(None,3,'\0'.join(map(str,paths))+'\0\0',None,0x40|0x10|0x4|0x400,0,None,None)
    if c.windll.shell32.SHFileOperationW(c.byref(job)) or job.stopped:raise ValueError('Windows could not delete it. It may be in use.')

BACK=r"""$ErrorActionPreference='Stop'
$bin=(New-Object -ComObject Shell.Application).NameSpace(10)
$want=$env:NYX_BACK -split '\|'
$n=0
foreach($i in @($bin.Items())){
 $from=[string]$i.ExtendedProperty('System.Recycle.DeletedFrom');$name=[IO.Path]::GetFileName($i.Name)
 foreach($w in $want){ if($from -eq [IO.Path]::GetDirectoryName($w) -and ($i.Name -eq [IO.Path]::GetFileName($w) -or $i.Name -eq [IO.Path]::GetFileNameWithoutExtension($w)) -and -not (Test-Path -LiteralPath $w)){ Move-Item -LiteralPath $i.Path -Destination $w; $n++; break } } }
$n"""
def restore(paths):
    exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    out=subprocess.run([str(exe),'-NoProfile','-NonInteractive','-Command',BACK],env={**os.environ,'NYX_BACK':'|'.join(map(str,paths))},capture_output=True,text=True,timeout=40,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    count=int((out.stdout.strip().splitlines() or ['0'])[-1] or 0) if out.returncode==0 else 0
    if not count:raise ValueError('I did not find it in the Recycle Bin. Look there by hand.')
    return count

def delete(s,b):
    things=[change(full(p)) for p in (b.get('paths') if isinstance(b.get('paths'),list) else [])[:300]]
    if not things:raise ValueError('Choose something first.')
    if not tasks.win:raise ValueError('Windows only.')
    patient(lambda:recycle(things))
    s.remember_undo('the deletion',lambda t:'Brought back '+(things[0].name if restore(things)==1 else str(len(things))+' things')+'.',900)
    return dict(message=(things[0].name if len(things)==1 else str(len(things))+' things')+' moved to the Recycle Bin.',undo=True)

def start(s,b):
    where=full(b.get('path'))
    if hands.RISKY.search(where.name) and b.get('sure') is not True:return dict(risky=True,message='This starts a program.')
    stage.expect()
    os.startfile(where)
    return dict(message='Opened '+where.name+'.')

DO=dict(places=places,list=listing,search=search,preview=preview,thumbs=thumbs,make=make,rename=rename,move=transfer,copy=transfer,delete=delete,open=start)
def handle(s,b):
    import finder
    act={**DO,**finder.DO}.get(b.get('do')) if isinstance(b.get('do'),str) else None
    if not act:raise ValueError('Unknown request.')
    try:return act(s,b)
    except PermissionError:raise ValueError('Windows does not allow this. The file may be in use.') from None
    except FileNotFoundError:raise ValueError('It is not there any more.') from None
    except OSError as error:
        raise ValueError('Windows could not do it'+(': the disk is full.' if getattr(error,'winerror',0)==112 else '.')) from None
