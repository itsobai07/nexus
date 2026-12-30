"""Is this PC ready for NEXUS? What is there, what is missing, what does not work without it, and how to get it. Nothing is installed and nothing leaves the PC."""
import importlib.util,os,shutil,sys
from pathlib import Path

PLACE=lambda variable,*rest:Path(os.environ.get(variable) or 'C:/missing').joinpath(*rest)
def first(*places):return next((p for p in places if p.is_file()),None)
def edge():return first(*(PLACE(v,'Microsoft/Edge/Application/msedge.exe') for v in ('ProgramFiles(x86)','ProgramFiles','LOCALAPPDATA')))
def chrome():return first(*(PLACE(v,'Google/Chrome/Application/chrome.exe') for v in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA')))
def office(name):return first(*(PLACE(v,'Microsoft Office',x,name) for v in ('ProgramFiles','ProgramFiles(x86)') for x in ('root/Office16','Office16','Office15')))
def rows():
    """[dict(id, name, ok, need, what, get)] need: NEXUS does not start or think without it."""
    import kali,making,nyx,study,tasks,voice
    git=first(PLACE('ProgramFiles','Git/cmd/git.exe'));csc=PLACE('WINDIR','Microsoft.NET/Framework64/v4.0.30319/csc.exe').is_file();out=[]
    def add(id,name,ok,need,without,get=''):out.append(dict(id=id,name=name,ok=bool(ok),need=need,what='' if ok else without,get='' if ok else get))
    quiet=lambda f:_quiet(f)
    add('windows','Windows 10 or 11',tasks.win and sys.getwindowsversion().major>=10,True,'NEXUS works on Windows only')
    add('python','Python 3.10 or later',sys.version_info>=(3,10),True,'NEXUS does not start','python.org')
    add('page','Edge or Chrome',edge() or chrome(),True,'NEXUS has no window to live in','Install Microsoft Edge')
    add('mind','Key for the mind (DeepSeek)',nyx.key('deepseek'),True,'NYX understands the simple orders only','Make one at platform.deepseek.com and type it in under Settings, This PC')
    add('net','Windows tools (.NET Framework)',csc,False,'NYX can not read or press buttons in apps, and icons are missing','It is part of Windows. Switch it on under "Windows features"')
    add('browser','Google Chrome',chrome(),False,'NYX has no browser of his own, so no reading and filling in of websites','google.com/chrome')
    add('voice','Key for the voice (Fish Audio)',nyx.key('fish'),False,'NYX answers in text only','Make one at fish.audio and type it in under Settings, This PC')
    add('hear','Understanding speech (whisper.cpp)',quiet(voice.engine),False,'The microphone uses the weaker recognition of Windows','See "Optional" in the README')
    add('pack','Python package "cryptography"',importlib.util.find_spec('cryptography'),False,'No iPhone page, no Send and no RSA window','pip install cryptography')
    add('git','Git',git,False,'No Git, no publishing on GitHub and no reading of PDF files','git-scm.com')
    add('word','Microsoft Office',office('WINWORD.EXE') or office('EXCEL.EXE'),False,'NYX still writes Word, Excel and PowerPoint files, but can not change them while they are open','Any program that opens them will do')
    add('code','VS Code',quiet(lambda:making.editor('VS Code')),False,'Code opens in Notepad','code.visualstudio.com')
    add('winget','App manager of Windows',shutil.which('winget') or PLACE('LOCALAPPDATA','Microsoft/WindowsApps/winget.exe').exists(),False,'NYX can not install or update apps','"App Installer" in the Microsoft Store')
    add('earth','God\'s Eye View',(nyx.ROOT/'gods-eye-view'/'package.json').is_file(),False,'The Earth scene stays empty','See "Optional" in the README')
    add('kali','Kali Linux',quiet(lambda:kali.key().is_file()),False,'The Kali window stays empty','Only for studying security')
    return out
def _quiet(f):
    try:return f()
    except Exception:return None
def screen():
    """The size of the screen in real pixels, for the report of a problem."""
    try:
        import ctypes
        u=ctypes.windll.user32;return dict(width=u.GetSystemMetrics(0),height=u.GetSystemMetrics(1))
    except (AttributeError,OSError):return {}
def report():
    l=rows();missing=[r for r in l if not r['ok']];return dict(rows=l,ready=not any(r['need'] for r in missing),missing=len(missing),screen=screen())
if __name__=='__main__':
    # python -E -s ready.py: before the first start.
    r=report()
    for x in r['rows']:print(('ok      ' if x['ok'] else 'MISSING ' if x['need'] else 'missing ')+x['name']+('' if x['ok'] else ': '+x['what']+'. '+x['get']))
    print('\nNEXUS can start.' if r['ready'] else '\nSomething NEXUS needs is missing, see above.')
