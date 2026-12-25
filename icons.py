"""The real logos of apps, read from Windows on this PC and kept in memory."""
import os,subprocess,tempfile,threading
from pathlib import Path
import catalog,tasks

_lock=threading.Lock()
_temp=None
_seen={}                # shell path: PNG in base64, '' when Windows has none

def program():
    global _temp
    if _temp:return Path(_temp.name)/'Icons.exe'
    tmp=tempfile.TemporaryDirectory(prefix='NYX-Icons-')
    exe=Path(tmp.name)/'Icons.exe'
    try:subprocess.run([Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319'/'csc.exe','/nologo','/target:exe','/r:System.Drawing.dll','/out:'+str(exe),Path(__file__).with_name('Icons.cs')],
                       creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True,timeout=15,check=True)
    except Exception:
        tmp.cleanup()
        raise
    _temp=tmp
    return exe

def pictures(paths):
    """Shell path to picture. Unknown ones are read together in one go."""
    with _lock:
        new=[p for p in dict.fromkeys(paths) if p and p not in _seen]
        if new and tasks.win:
            try:
                out=subprocess.run([program()],input='\n'.join(new)+'\n',capture_output=True,text=True,encoding='utf-8',timeout=25,creationflags=subprocess.CREATE_NO_WINDOW).stdout.split('\n')
                for path,picture in zip(new,out):_seen[path]=picture.strip()
            except (OSError,subprocess.SubprocessError):pass
        while len(_seen)>900:_seen.pop(next(iter(_seen)))
        return {p:_seen.get(p,'') for p in paths}

def of_entry(entry):return 'shell:AppsFolder\\'+entry.target if entry.source=='Start' else entry.target

def of_window(row):
    """The app this window belongs to in the Start menu, or else the program itself."""
    if not tasks.win:return ''
    h=tasks.k.OpenProcess(0x1000,False,row['pid'])
    if not h:return ''
    try:
        meta=tasks.identity(h)
        return str(meta[1]) if meta else ''
    finally:tasks.k.CloseHandle(tasks.H(h))

def wanted(b):
    """Pictures for ids of installed apps and of open windows, never for a path from the page."""
    result={}
    ids=[i for i in b.get('apps',[]) if isinstance(i,str)][:60] if isinstance(b.get('apps'),list) else []
    windows=[i for i in b.get('windows',[]) if isinstance(i,str)][:40] if isinstance(b.get('windows'),list) else []
    known={e.key:e for a in catalog.apps().values() for e in a.launchers} if ids or windows else {}
    want={i:of_entry(known[i]) for i in ids if i in known}
    if windows:
        for row in tasks.apps():
            if row['id'] not in windows:continue
            found=catalog.find(NAMES.get(row['name'].casefold(),row['name'].removesuffix('.Root')))
            want[row['id']]=of_entry(found.launchers[0]) if isinstance(found,catalog.App) else of_window(row)
    names={i.casefold():i for i in b.get('names',[])[:20] if isinstance(i,str)} if isinstance(b.get('names'),list) else {}
    if names and tasks.win:
        # Programs without a window, by the name of a program that runs right now.
        import monitor
        for row in monitor.process_entries():
            name=row['name'][:-4] if row['name'].casefold().endswith('.exe') else row['name']
            if (asked:=names.get(name.casefold())) and asked not in want:want[asked]=of_window(row)
    # Programs by their title, as the list of updates names them.
    for t in [i for i in b.get('titles',[])[:60] if isinstance(i,str)] if isinstance(b.get('titles'),list) else []:
        found=catalog.find(t)
        if isinstance(found,catalog.App):want.setdefault(t,of_entry(found.launchers[0]))
    seen=pictures(list(want.values()))
    for i,path in want.items():
        if seen.get(path):result[i]='data:image/png;base64,'+seen[path]
    return dict(icons=result)
NAMES={'chrome':'Google Chrome','msedge':'Microsoft Edge','code':'Visual Studio Code','explorer':'File Explorer','winword':'Word','powerpnt':'PowerPoint','calculatorapp':'Calculator','systemsettings':'Settings','windowsterminal':'Terminal'}
