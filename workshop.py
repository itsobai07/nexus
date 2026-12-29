"""NYX's workshop: he sets up a project, installs what it needs, runs it, reads what comes out, and stops it again.
Packages go into the folder of the project, never into Windows. A program that deletes, starts others or reads private things shows a card first."""
import os,re,secrets,subprocess,sys,threading,time
from pathlib import Path
import nyx,operations,tasks

RUNS={}                 # id: Run, the newest last
MOST=6
EARLY,QUIET=4,9         # seconds until a server or a window counts as running
PACKAGE=re.compile(r'(?:@[a-z0-9-]+/)?[A-Za-z0-9][\w.\-]{0,60}(?:\[[\w,\- ]{1,60}\])?(?:(?:==|>=|<=|~=|@)[\w.*^~\-]{1,20})?')
# What a program should not do without his button. Read as text, so a clever program could hide it: this stops accidents, not enemies.
RISKS=((r'\brmtree\b|\bos\.(?:remove|unlink|rmdir|removedirs|rename|replace)\b|\.unlink\(|\.rmdir\(|send2trash|\bfs\.(?:rm|unlink|rmdir)\w*|Remove-Item|\bdel /','it can delete files'),
 (r'\bsubprocess\b|\bos\.(?:system|popen|startfile|exec\w*|spawn\w*|kill)\b|\bchild_process\b|\bpty\b|\bWScript\b','it starts other programs'),
 (r'\bwinreg\b|\bctypes\b|\bwin32\w+|\bpynput\b|\bkeyboard\b|\bpyautogui\b','it reaches deep into Windows'),
 (r'\bsmtplib\b|\bpaho\b|\btelegram\b|discord\.(?:Client|Webhook)|webhook','it sends messages'),
 (r'\.ssh\b|Login Data|\bkeyring\b|cookies?\.sqlite|\bwin32crypt\b|id_rsa|wallet\.dat|api\.env|Nexus05','it reads private things'),
 (r'\b(?:eval|exec)\(\s*(?:requests|urllib|base64|bytes|zlib|codecs)|b64decode\([^)]*\)[^\n]{0,40}exec','it hides what it does'))
def risk(folder,first):
    """Why this program needs his button, or ''. Its own other files are read too."""
    seen=0
    for f in [first,*sorted(folder.rglob('*'))]:
        if f.suffix.casefold() not in ('.py','.js','.mjs','.cjs','.ts') or any(p in ('.venv','venv','node_modules','.git','__pycache__') for p in f.relative_to(folder).parts):continue
        seen+=1
        if seen>60:break
        try:text=f.read_text(encoding='utf8',errors='replace')[:400_000]
        except OSError:continue
        for pattern,why in RISKS:
            if m:=re.search(pattern,text):return why+' ('+f.name+': '+m[0][:40]+')'
    return ''
def env(folder):
    keep={k:v for k,v in os.environ.items() if not re.search(r'key|token|secret|password|NYX|CLAUDE|ANTHROPIC|OPENAI',k,re.I)}
    return dict(keep,PYTHONIOENCODING='utf8',PYTHONUTF8='1',PYTHONUNBUFFERED='1',PIP_DISABLE_PIP_VERSION_CHECK='1',NO_COLOR='1')
def python_of(folder):
    own=folder/'.venv'/'Scripts'/'python.exe'
    return str(own) if own.is_file() else sys.executable
def project(mind,path):
    """(the folder of the project, the file he named or None)"""
    import hands
    full=hands.near(mind,hands.meant(mind,path));folder=full if full.is_dir() else full.parent;file=None if full.is_dir() else full
    return folder,file
def own_folder(folder):
    """A folder just for this project, so packages never lie between his other things."""
    import explorer
    if folder in (operations.HOME,explorer.storage()) or folder.parent in (operations.HOME,explorer.storage()):raise ValueError('Give the project a folder of its own first, such as NEXUS/Desktop/Weather, and put its files in there. Then set it up.')

def kill(process):
    subprocess.run(['taskkill','/pid',str(process.pid),'/t','/f'],capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) if tasks.win else process.kill()
class Run:
    def __init__(self,name,line,folder,given=''):
        self.id=secrets.token_hex(3);self.name,self.line,self.out,self.code,self.began=name,line,'',None,time.monotonic();self.quiet=self.began
        self.process=subprocess.Popen(line,cwd=str(folder),env=env(folder),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            if given:self.process.stdin.write(given.encode('utf8'))
            self.process.stdin.close()
        except OSError:pass
        self.thread=threading.Thread(target=self.read,daemon=True);self.thread.start()
    def read(self):
        while True:
            piece=self.process.stdout.read1(8192)
            if not piece:break
            self.out=(self.out+piece.decode('utf8','replace'))[-60_000:];self.quiet=time.monotonic()
        self.code=self.process.wait()
    def alive(self):return self.code is None and self.process.poll() is None
    def end(self):
        if self.alive():
            kill(self.process)
    def tail(self,most=5500):
        text='\n'.join(l.rstrip() for l in re.sub(r'\x1b\[[0-9;?]*[A-Za-z]','',self.out).replace('\r\n','\n').split('\n'))
        text='\n'.join(l.split('\r')[-1] for l in text.split('\n')).strip()
        return text if len(text)<=most else text[:900]+'\n...\n'+text[-(most-900):]
def start(mind,name,line,folder,seconds,given='',stay=False):
    """Run it and wait. stay: a server or a window may go on after a quiet moment."""
    for k in [k for k,r in RUNS.items() if not r.alive()][:-3]:RUNS.pop(k)
    if sum(r.alive() for r in RUNS.values())>=MOST:raise ValueError('Six programs of the workshop run already. Stop one first with code stop.')
    try:r=Run(name,line,folder,given)
    except OSError:raise ValueError(Path(line[0]).name+' could not start.') from None
    RUNS[r.id]=r;end=time.monotonic()+seconds
    while r.thread.is_alive() and time.monotonic()<end:
        if mind.stopped():r.end();raise ValueError('Stopped.')
        if stay and time.monotonic()-r.began>EARLY and (re.search(r'https?://(?:127\.0\.0\.1|localhost|0\.0\.0\.0)(?::\d+)?',r.out) or time.monotonic()-r.quiet>QUIET):break
        r.thread.join(.1)
    return r
TROUBLE=((r"No module named ['\"]?([\w.]+)",lambda m:f'The package {m[1].split(".")[0]} is missing. Install it with code setup. Its name can differ: cv2 is opencv-python, PIL is pillow, sklearn is scikit-learn, serial is pyserial, yaml is pyyaml, bs4 is beautifulsoup4.'),
 (r"Cannot find module '([^']+)'",lambda m:f'The package {m[1]} is missing. Install it with code setup.'),(r'EOFError',lambda m:'The program asks for something. Give the answers after the arguments: a line with only ---, then one answer in each line.'),
 (r'No matching distribution found for (\S+)',lambda m:f'There is no ready-made package {m[1]} for this Python ({sys.version_info[0]}.{sys.version_info[1]}). Check the name or take another one.'),(r'(?:address already in use|WinError 10048)',lambda m:'That port is taken. Stop the other program with code stop, or use another port.'),
 (r'SyntaxError|IndentationError',lambda m:'Read the file at that line and put it right with files edit.'))
def told(r,said=''):
    text=r.tail();hint=next((f(m) for p,f in TROUBLE if (m:=re.search(p,r.out))),'') if r.code else ''
    if r.alive():
        url=re.search(r'https?://(?:127\.0\.0\.1|localhost|0\.0\.0\.0)(?::\d+)?\S*',r.out)
        return dict(message=(said or r.name+' runs')+f' and goes on (id {r.id}).'+(' It answers at '+url[0].replace('0.0.0.0','127.0.0.1')+'. Show it with web open.' if url else ' If it has a window, that stands on the screen.'),localText=text or 'It printed nothing so far.')
    if r.code:return dict(message=(said or r.name)+f' ended with an error (code {r.code}).'+(' '+hint if hint else ''),localText=text or 'It printed nothing.',failed=True)
    return dict(message=(said or r.name)+' ran to the end without an error.',localText=text or 'It printed nothing.')

def setup(mind,path,text):
    folder,file=project(mind,path);own_folder(folder);node=(folder/'package.json').is_file() or bool(re.match(r'\s*npm\s*:',text,re.I)) or bool(file and file.suffix.casefold() in ('.js','.mjs','.ts'))
    if re.search(r'[;&|<>`$]',text.replace('>=','').replace('<=','')):raise ValueError('Only package names with spaces between them, such as "requests flask".')
    wanted=[p for p in re.split(r'[\s,;]+',re.sub(r'^\s*(?:npm|pip)\s*:','',text,flags=re.I).strip()) if p and p.casefold() not in ('and','install','pip','npm')]
    for p in wanted:
        if not PACKAGE.fullmatch(p):raise ValueError('"'+p[:40]+'" is no package name. Write names with spaces between them, such as "requests flask".')
    if len(wanted)>25:raise ValueError('At most 25 packages at once.')
    return ask(mind,'setup',folder,file,tuple(wanted),node,'')
def install(mind,folder,wanted,node):
    if node:
        npm=next((p for p in (Path(sys.executable).parent/'npm.cmd',Path(os.environ.get('ProgramFiles','C:/Program Files'))/'nodejs'/'npm.cmd') if p.is_file()),None)
        if not npm:raise ValueError('Node.js is not installed. store find "Node.js" offers it.')
        if not (folder/'package.json').is_file():(folder/'package.json').write_text('{\n  "name": "'+(re.sub(r'[^a-z0-9-]+','-',folder.name.casefold()).strip('-') or 'project')+'",\n  "version": "1.0.0",\n  "private": true\n}\n',encoding='utf8')
        # Scripts of packages do not run while they are installed.
        return told(start(mind,'npm install',[str(npm),'install','--ignore-scripts','--no-audit','--no-fund','--loglevel=error',*wanted],folder,420),'Installing')
    if not (folder/'.venv').is_dir():
        r=start(mind,'venv',[sys.executable,'-m','venv','.venv'],folder,150)
        if r.code:return told(r,'Making the environment')
        if r.alive():r.end();raise ValueError('Making the environment took too long.')
    needs=folder/'requirements.txt'
    if not wanted and not needs.is_file():return dict(message='The project '+folder.name+' has its own Python now (.venv). It needs no packages so far.')
    # Only ready-made packages: nothing of a stranger runs while it is installed.
    r=start(mind,'pip install',[python_of(folder),'-m','pip','install','--no-input','--only-binary',':all:','-q',*(wanted or ['-r','requirements.txt'])],folder,600)
    if r.alive():return dict(message=f'It still loads, his internet is slow (id {r.id}). Look again with code read "{r.id}".',localText=r.tail())
    if r.code:return told(r,'Installing')
    if wanted:
        old=needs.read_text(encoding='utf8').splitlines() if needs.is_file() else [];name=lambda p:re.split(r'[\[=<>~!@]',p.strip())[0].casefold()
        needs.write_text('\n'.join([l for l in old if l.strip() and name(l) not in {name(w) for w in wanted}]+list(wanted))+'\n',encoding='utf8')
    return dict(message='Installed in '+folder.name+': '+(', '.join(wanted) or 'everything in requirements.txt')+'. The project has its own Python (.venv), code run uses it by itself.')

def run(mind,path,text,test=False):
    folder,file=project(mind,path)
    if not file and not test:
        file=next((folder/n for n in ('main.py','app.py','__main__.py','index.js','server.js','main.js') if (folder/n).is_file()),None) or next(iter(sorted(folder.glob('*.py'))),None)
        if not file:raise ValueError('No program is in that folder. Name the file.')
    if file and file.suffix.casefold() not in ('.py','.js','.mjs','.cjs'):raise ValueError('The workshop runs Python and Node.js files. For C++ and others use nexus run with their compiler, for .ino the Arduino IDE.')
    return ask(mind,'test' if test else 'run',folder,file,(),False,text)
def go(mind,folder,file,text,test):
    if test:
        if (folder/'package.json').is_file() and not any(folder.glob('*.py')):raise ValueError('Tests here are for Python. Run the test file itself.')
        has=(folder/'.venv'/'Lib'/'site-packages'/'pytest').is_dir();line=[python_of(folder),'-m','pytest','-q','--no-header'] if has else [python_of(folder),'-m','unittest','discover','-v','-p','*test*.py']
        return told(start(mind,'The test',line,folder,120))
    words,_,given=(text.replace('\r\n','\n')+'\n').partition('\n---\n') if '\n---\n' in text.replace('\r\n','\n')+'\n' else ('' if text.lstrip().startswith('---\n') else text,'',text.lstrip()[4:] if text.lstrip().startswith('---\n') else '')
    import shlex
    try:args=shlex.split(words,posix=True)[:30]
    except ValueError:raise ValueError('The arguments have an open quote.') from None
    if file.suffix.casefold()=='.py' and re.search(r'(?m)^\s*(?:import|from) bpy\b',file.read_text(encoding='utf8',errors='replace')):
        # A script for Blender: Blender itself runs it, without its window.
        own=sorted((Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Blender Foundation').glob('*/blender.exe'),reverse=True)
        if not own:raise ValueError('Blender is not installed. store find "Blender" offers it.')
        return told(start(mind,file.name,[str(own[0]),'--background','--factory-startup','--python-exit-code','1','--python',str(file),'--',*args],folder,300))
    if file.suffix.casefold()=='.py':line=[python_of(folder),'-u',str(file),*args]
    else:
        node=next((p for p in (Path(os.environ.get('ProgramFiles','C:/Program Files'))/'nodejs'/'node.exe',) if p.is_file()),None)
        if not node:raise ValueError('Node.js is not installed. store find "Node.js" offers it.')
        line=[str(node),str(file),*args]
    return told(start(mind,file.name,line,folder,90,given,True))

def ask(mind,what,folder,file,wanted,node,text):
    """Straight on, or his button first."""
    import trust
    value=(what,str(folder),str(file) if file else '',wanted,node,text,'')
    why='' if what=='setup' else risk(folder,file or folder)
    # Only what he wrote himself in this conversation runs at once. A download or an older program may hold anything, so it asks.
    parts=[file] if what=='run' and file else [f for f in folder.rglob('*.py') if '.venv' not in f.parts] if what=='test' else [];mine=all(p in mind.talk.made for p in parts)
    if not why and not mine:why='NYX did not write it in this conversation'
    if not why and (trust.free() or what=='run'):return do(mind,value)
    return mind.session.review('work',value[:6]+(why,),mind.ticket,tab=mind.tab)
def do(mind,v):
    what,folder,file,wanted,node,text,_=v;folder=Path(folder)
    if what=='publish':return push(folder,file,text,node,mind.stopped)
    return install(mind,folder,wanted,node) if what=='setup' else go(mind,folder,Path(file) if file else None,text,what=='test')
def card(v):
    what,folder,file,wanted,node,text,why=v
    if what=='publish':return v,'Publish '+Path(folder).name+' on GitHub?',dict(scope='GitHub',button='Publish',warning=True,explanation='These files go to this repository. Who can see it there is decided by its settings, public or private.',rows=[dict(label='To',value=file),dict(label='This version',value=text),dict(label=f'{len(wanted)} files',value=', '.join(wanted[:40])+(' and more' if len(wanted)>40 else ''))])
    if what=='setup':return v,'Install packages for '+Path(folder).name+'?',dict(scope='Workshop',button='Install',explanation='They come from '+('npmjs.com' if node else 'pypi.org')+' and stay in this folder. Windows is not changed.',rows=[dict(label='Packages',value=', '.join(wanted) or 'the list of the project'),dict(label='Folder',value=folder)])
    return v,('Run the tests in ' if what=='test' else 'Run ')+(Path(file).name if file else Path(folder).name)+'?',dict(scope='Workshop',button='Run it',warning=bool(why),explanation=('It asks because '+why+'. ' if why else '')+'It runs with your normal rights. Stop ends it.',rows=[dict(label='File',value=file or folder)]+([dict(label='With',value=text[:400])] if text.strip() else []))

class Alone:
    """After his button the thinking goes on by itself. Here only the ticket counts."""
    def __init__(self,session,ticket):self.session,self.ticket=session,ticket
    def stopped(self):return self.session.version!=self.ticket
def approved(session,v,ticket):return do(Alone(session,ticket),v)

# ---- GitHub. git itself does it, with the sign-in Windows keeps for him. NYX never sees a password or token.
LEAVE='''.venv/
venv/
node_modules/
__pycache__/
*.pyc
.env
.env.*
*.pem
*.key
dist/
build/
.DS_Store
Thumbs.db
'''
def git(folder,*args,seconds=60,stopped=lambda:False):
    exe=next((p for p in (Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Git'/'cmd'/'git.exe',) if p.is_file()),None)
    if not exe:raise ValueError('Git is not installed. store find "Git" offers it.')
    if stopped():raise ValueError('Stopped.')
    r=subprocess.Popen([str(exe),*args],cwd=str(folder),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,env=dict(env(folder),GIT_TERMINAL_PROMPT='0'),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));end=time.monotonic()+seconds
    while True:
        try:said=r.communicate(timeout=.15)[0].decode('utf8','replace').strip();return r.returncode,said
        except subprocess.TimeoutExpired:
            if not stopped() and time.monotonic()<end:continue
        # Git works through helpers of its own, so the whole family ends.
        kill(r);r.communicate()
        raise ValueError('Stopped. If it was already uploading, look at the page on GitHub.' if stopped() else 'Git got no answer in time. Perhaps a window asks him to sign in to GitHub.')
def publish(mind,path,text):
    import study
    folder,_=project(mind,path);own_folder(folder);first,_,about=text.strip().partition('\n');m=re.fullmatch(r'(?:https://)?github\.com/([\w-]{1,39})/([\w.-]{1,100}?)(?:\.git)?/?',first.strip(),re.I)
    if not m:raise ValueError('First line: the address of the repository, like https://github.com/name/project. Make it at github.com/new with web first.')
    ignore=folder/'.gitignore'
    if not ignore.is_file():ignore.write_text(LEAVE,encoding='utf8')
    if not (folder/'.git').exists():git(folder,'init','-b','main')
    # What the card shows is frozen as one picture of the folder. Only exactly that goes up later.
    git(folder,'add','-A');_,tree=git(folder,'write-tree');code,listed=git(folder,'ls-files','-z');names=[n for n in re.split(r'[\0\n]',listed) if n.strip()]
    if code or not names:raise ValueError('There is nothing to publish in '+folder.name+'.')
    # Nothing private leaves the PC, whatever a program wrote into its folder.
    for n in names:
        f=folder/n
        if not f.is_file():raise ValueError(f'"{n}" can not be checked. Leave it out with .gitignore.')
        if study.private(f):raise ValueError(f'"{n}" looks private. Put it into .gitignore or take it out first.')
        if f.stat().st_size>50*2**20:raise ValueError(f'"{n}" is larger than 50 MB. Leave it out with .gitignore.')
        if f.stat().st_size<2_000_000:
            try:words=f.read_text(encoding='utf8')
            except (OSError,UnicodeError):continue
            if nyx.has_secret(words):raise ValueError(f'"{n}" holds a key or password. Take it out before it is published.')
    return mind.session.review('work',('publish',str(folder),f'https://github.com/{m[1]}/{m[2]}',tuple(names),tree,' '.join(about.split())[:200] or 'First version',''),mind.ticket,tab=mind.tab,card=True)
def push(folder,address,about,tree,stopped):
    run=lambda *a,**k:git(folder,*a,stopped=stopped,**k)
    _,now=run('remote','get-url','origin')
    if now.removesuffix('.git')!=address:run('remote','remove','origin');run('remote','add','origin',address+'.git')
    run('add','-A')
    if run('write-tree')[1]!=tree:raise ValueError('The files changed after he said yes, so nothing went up. Publish again, then he sees the new list.')
    code,said=run('commit','-m',about)
    if code and 'nothing to commit' not in said:
        if 'user.email' in said:raise ValueError('Git does not know his name yet. He sets it once: git config --global user.name and user.email.')
        raise ValueError('Git could not save this version: '+said[-200:])
    if run('rev-parse','HEAD^{tree}')[1]!=tree:raise ValueError('The files changed after he said yes, so nothing went up. Publish again.')
    run('branch','-M','main');code,said=run('push','-u','origin','main',seconds=300)
    if code:raise ValueError('GitHub has no repository with that name, or his sign-in is missing. Make it at github.com/new first.' if re.search(r'not found|does not exist|Authentication|could not read|denied',said,re.I) else 'The repository has other files already. Fetch them first with nexus run: git pull --rebase origin main.' if 'rejected' in said else 'GitHub did not take it: '+said[-220:])
    return dict(message='It is on GitHub: '+address+'. Look at the page once, whether the README looks right.')

ORDERS=('setup','run','test','publish','read','stop','list')
def for_mind(mind,do_,path,text):
    if do_=='setup':return setup(mind,path,text)
    if do_=='publish':return publish(mind,path,text)
    if do_ in ('run','test'):return run(mind,path,text,do_=='test')
    alive=[r for r in RUNS.values() if r.alive()]
    if do_=='list':return dict(message=f'{len(alive)} programs of the workshop run.',localText='\n'.join(f'{r.id}: {r.name}, since {round(time.monotonic()-r.began)} s' for r in alive) or 'None.')
    want=(path or text).strip();r=RUNS.get(want) or next((x for x in reversed(RUNS.values()) if want and Path(want).name.casefold()==x.name.casefold()),None) or (alive[-1] if alive and not want else None)
    if not r:raise ValueError('No program of the workshop has that id. code list shows them.')
    if do_=='stop':r.end();return dict(message='Stopped '+r.name+'.')
    return told(r)
def stop_all():
    for r in list(RUNS.values()):r.end()
import atexit;atexit.register(stop_all)
