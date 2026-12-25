"""The Terminal of NEXUS: real shells of this PC in a console without a window. What he types goes to the shell as it is, with his normal rights.
Only the desktop page of the owner reaches this. NYX runs a line here only through run_line:
after a card, or without one when the line only looks or starts a file he wrote himself."""
import atexit,codecs,ctypes as c,os,re,secrets,shutil,threading,time
from ctypes import wintypes as w
from pathlib import Path
import tasks

TABS,KEEP,PIECE,WAIT=8,1_500_000,200_000,20
_changed=threading.Condition()
_open={}                # id: Tab, oldest first

def shells():
    """The shells of this PC: id, name and command."""
    system=Path(os.environ.get('SystemRoot','C:/Windows'))/'System32'
    found=[('powershell','PowerShell',f'"{system/"WindowsPowerShell"/"v1.0"/"powershell.exe"}" -NoLogo',system/'WindowsPowerShell'/'v1.0'/'powershell.exe')]
    newer=shutil.which('pwsh')
    if newer:found.append(('pwsh','PowerShell 7',f'"{newer}" -NoLogo',Path(newer)))
    found.append(('cmd','Command Prompt',f'"{system/"cmd.exe"}"',system/'cmd.exe'))
    bash=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Git'/'bin'/'bash.exe'
    found.append(('bash','Git Bash',f'"{bash}" --login -i',bash))
    import kali
    # The address of the machine is only asked for when the tab really opens.
    found.append(('kali','Kali','',kali.key()))
    return [(key,name,line) for key,name,line,file in found if file.is_file()]

class Size(c.Structure):_fields_=[('x',c.c_short),('y',c.c_short)]
class Startup(c.Structure):
    _fields_=[('cb',w.DWORD),('a',c.c_void_p),('desktop',w.LPWSTR),('title',w.LPWSTR),*[(n,w.DWORD) for n in ('x','y','wide','high','cx','cy','fill','flags')],('show',w.WORD),('cb2',w.WORD),('b',c.c_void_p),
              ('input',c.c_void_p),('output',c.c_void_p),('error',c.c_void_p),('attributes',c.c_void_p)]
class Process(c.Structure):_fields_=[('process',c.c_void_p),('thread',c.c_void_p),('pid',w.DWORD),('tid',w.DWORD)]

def fits(cols,rows):
    if type(cols) is not int or type(rows) is not int or not 10<=cols<=500 or not 3<=rows<=300:raise ValueError('Check the size.')
    return Size(cols,rows)

class Tab:
    def __init__(self,key,name,line,cols,rows,folder):
        self.id,self.key,self.name=secrets.token_hex(8),key,name
        self.text,self.start,self.done,self.code='',0,False,None
        self.used=time.monotonic()      # the tab he or NYX wrote in last
        self.lock=threading.Lock()
        k=tasks.k
        size=fits(cols,rows)
        inside,outside,self.write_end,self.read_end,self.console=[c.c_void_p() for _ in range(5)]
        if not k.CreatePipe(c.byref(inside),c.byref(self.write_end),None,0) or not k.CreatePipe(c.byref(self.read_end),c.byref(outside),None,0):raise ValueError('Windows gave no terminal.')
        try:
            if k.CreatePseudoConsole(size,inside,outside,0,c.byref(self.console))<0:raise ValueError('Windows gave no terminal.')
            need=c.c_size_t()
            k.InitializeProcThreadAttributeList(None,1,0,c.byref(need))
            attributes=c.create_string_buffer(need.value)
            k.InitializeProcThreadAttributeList(attributes,1,0,c.byref(need))
            k.UpdateProcThreadAttribute(attributes,0,c.c_size_t(0x20016),self.console,c.c_size_t(c.sizeof(c.c_void_p)),None,None)
            # Empty handles, so the shell never writes into the window of this program instead.
            start=Startup(flags=0x100,attributes=c.addressof(attributes));start.cb=c.sizeof(start)
            keep={n:v for n,v in os.environ.items() if not n.upper().startswith('NYX_')}
            keep.update(COLORTERM='truecolor',TERM_PROGRAM='NEXUS')
            block=c.create_unicode_buffer(''.join(n+'='+v+'\0' for n,v in sorted(keep.items(),key=lambda e:e[0].upper()))+'\0')
            made=Process()
            # A program can hand "ignore Ctrl+C" down to its children. In a terminal it has to work.
            k.SetConsoleCtrlHandler(None,False)
            if not k.CreateProcessW(None,c.create_unicode_buffer(line),None,None,False,0x80400,block,str(folder),c.byref(start),c.byref(made)):raise ValueError(name+' did not start.')
            self.pid,self.process=made.pid,made.process
            k.CloseHandle(c.c_void_p(made.thread))
        except Exception:
            if self.console:k.ClosePseudoConsole(self.console)
            for h in (self.write_end,self.read_end):k.CloseHandle(h)
            raise
        finally:
            for h in (inside,outside):k.CloseHandle(h)
        threading.Thread(target=self.listen,daemon=True).start()
        threading.Thread(target=self.watch,daemon=True).start()

    def listen(self):
        """Everything the console draws, kept as text with a position."""
        decode=codecs.getincrementaldecoder('utf8')('replace').decode
        data,got=c.create_string_buffer(65536),w.DWORD()
        while tasks.k.ReadFile(self.read_end,data,65536,c.byref(got),None) and got.value:
            piece=decode(data.raw[:got.value])
            with _changed:
                self.text+=piece
                extra=len(self.text)-KEEP
                if extra>KEEP//4:self.text,self.start=self.text[extra:],self.start+extra
                _changed.notify_all()
        tasks.k.CloseHandle(self.read_end)
        with _changed:self.done=True;_changed.notify_all()

    def watch(self):
        """When the shell ends, the console ends too."""
        code=w.DWORD()
        tasks.k.WaitForSingleObject(c.c_void_p(self.process),0xFFFFFFFF)
        tasks.k.GetExitCodeProcess(c.c_void_p(self.process),c.byref(code))
        self.code=code.value
        time.sleep(.15)
        self.end()
        tasks.k.CloseHandle(c.c_void_p(self.process))

    def write(self,text):
        self.used=time.monotonic()
        data=text.encode('utf8')
        sent=w.DWORD()
        with self.lock:
            while data and self.console:
                if not tasks.k.WriteFile(self.write_end,data,len(data),c.byref(sent),None):raise ValueError('This shell has ended.')
                data=data[sent.value:]

    def size(self,cols,rows):
        size=fits(cols,rows)
        with self.lock:
            if self.console:tasks.k.ResizePseudoConsole(self.console,size)

    def end(self):
        """Close the console. Windows tells every program in it to stop."""
        with self.lock:console,self.console=self.console,None
        if not console:return
        tasks.k.ClosePseudoConsole(console)
        tasks.k.CloseHandle(self.write_end)

    def close(self):
        """His click on the cross of a tab."""
        threading.Thread(target=self.end,daemon=True).start()
        def sure():
            if tasks.k.WaitForSingleObject(c.c_void_p(self.process),2500)==0x102:tasks.k.TerminateProcess(c.c_void_p(self.process),1)
        threading.Thread(target=sure,daemon=True).start()

if tasks.win:
    tasks.k.CreatePseudoConsole.argtypes=[Size,c.c_void_p,c.c_void_p,w.DWORD,c.c_void_p];tasks.k.CreatePseudoConsole.restype=c.c_long
    tasks.k.ResizePseudoConsole.argtypes=[c.c_void_p,Size];tasks.k.ClosePseudoConsole.argtypes=[c.c_void_p];tasks.k.ClosePseudoConsole.restype=None
    tasks.k.WriteFile.argtypes=[c.c_void_p,c.c_char_p,w.DWORD,c.c_void_p,c.c_void_p]

def tab(b):
    t=_open.get(b.get('id')) if isinstance(b.get('id'),str) else None
    if not t:raise ValueError('That tab is closed.')
    return t

def rows():return [dict(id=t.id,name=t.name,key=t.key,done=t.done) for t in _open.values()]
def read(at):
    """What is new in every tab, or wait for it. One question for all tabs, so the page needs one connection."""
    if not isinstance(at,dict) or len(at)>TABS:raise ValueError('Check the tabs.')
    end=time.monotonic()+WAIT
    others=_open.keys()-at.keys()
    with _changed:
        while True:
            out={}
            for key,where in at.items():
                t=_open.get(key)
                if not t:out[key]=dict(gone=True);continue
                if type(where) is not int or where<0:raise ValueError('Check the tabs.')
                last=t.start+len(t.text)
                if where<last or where>last:
                    # A page that was away too long starts again with what is kept.
                    fresh=where<t.start or where>last
                    begin=t.start if fresh else where
                    piece=t.text[begin-t.start:begin-t.start+PIECE]
                    out[key]=dict(text=piece,at=begin+len(piece),fresh=fresh)
                elif t.done:out[key]=dict(text='',at=where,done=True,code=t.code)
            left=end-time.monotonic()
            # A tab that opened meanwhile has to be asked for as well.
            if out or left<=0 or _open.keys()-at.keys()-others:return out
            _changed.wait(left)

# ---- NYX runs a line in front of him. A card asks first, except for lines that only look and for files he wrote himself in this conversation.
PLAIN=re.compile(r'\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-_=>]|[\x00-\x08\x0b-\x1f]')
PROMPT=re.compile(r'(?:^|\n)(?:PS )?[A-Za-z]:\\[^\n>]*>\s*$|(?:^|\n)[^\n]{0,120}[$#]\s*$')
LOOKS=re.compile(r'(?:git (?:status|log|diff|branch|remote -v|show)|(?:python|py|node|npm|pip|git|gcc|g\+\+|java|javac|code|arduino-cli|rustc|go|dotnet)(?:\.exe)? (?:--version|-V|-v|version)|pip (?:list|show [\w.-]+)|npm (?:ls|list)|dir|ls|pwd|whoami|ipconfig(?: /all)?|winget (?:list|upgrade)|where(?:\.exe)? [\w.-]+|tree|systeminfo|hostname|date)',re.I)
SCRIPT=re.compile(r'(?:python|py|node)(?:\.exe)?(?: -(?:3|u|m py_compile))* (?:"([^"]+)"|(\S+))',re.I)
def text_of(raw):return '\n'.join(l.rstrip() for l in PLAIN.sub('',re.sub(r'\x1b\[\d+(?:;\d+)?H','\n',raw)).splitlines() if l.strip())
def free(t):return not t.done and bool(PROMPT.search(text_of(t.text[-3000:])))
def checked(line):
    import nyx,shell
    line=line.strip()
    if not line or len(line)>500 or re.search(r'[\x00-\x1f\x7f]',line):raise ValueError('One line, please.')
    if nyx.has_secret(line):raise ValueError('That line holds a key or password.')
    for pattern,why in shell.NEVER:
        if pattern.search(line) and not why.startswith('it starts another command line'):raise ValueError('I do not run that, because '+why+'.')
    if re.search(r'(?:^|[;|&(\s])(?:powershell|pwsh|cmd|bash|wsl)(?:\.exe)?(?=\s|$)',line,re.I):raise ValueError('Run the command itself, without another shell around it.')
    return line
def asks(line,made):
    """Does this line need his button?"""
    if re.search(r'[;|&<>`$]',line):return True
    if LOOKS.fullmatch(line):return False
    m=SCRIPT.fullmatch(line)
    if not m:return True
    path=Path((m[1] or m[2]).replace('/','\\'))
    import operations
    path=path if path.is_absolute() else operations.HOME/path
    return path not in made
def plain_words(line):
    """In Windows PowerShell "curl" is another command, one that stops with a security question. curl.exe is the real one."""
    return re.sub(r'^\s*curl(?=\s)','curl.exe',line)
SECRET=re.compile(r'pass ?(?:word|phrase|code)|\bpin\b|token|secret|one.time|verification|2fa',re.I)
TYPED=re.compile(r'(?:PS )?[A-Za-z]:\\[^>\n]*>\s*(\S.*)|[^\n]{0,120}?[$#] (\S.*)')
def standing(t):
    """What the tab shows last: (a line that waits for Enter, the last lines of a question). One of the two is empty."""
    lines=text_of(t.text[-5000:]).split('\n');m=TYPED.fullmatch(lines[-1].strip()) if lines else None
    if m:return (m[1] or m[2]).strip(),''
    return '','' if PROMPT.search('\n'.join(lines)) else '\n'.join(lines[-6:]).strip()
def press_enter(mind,value):
    """Enter for the line that stands there, or the answer to a question of a program. He sees exactly that on the card."""
    open_=[t for t in _open.values() if not t.done]
    if not open_:raise ValueError('The Terminal is not open.')
    t=max(open_,key=lambda t:t.used);line,question=standing(t);value=value.strip()
    if t.key=='kali':raise ValueError('In the Kali tab he presses Enter himself. Use the tool kali with run for an exercise.')
    if value.casefold() in ('now','enter',''):value=''
    if line:
        if value and value!=line:raise ValueError('There stands: '+line[:200]+'. Use enter with "now" for it.')
        line=checked(line)
        if not asks(line,mind.talk.made):return enter_now((t.id,line,'',''))
        return mind.session.review('term',(t.id,line,'',''),mind.ticket,tab=mind.tab)
    if not question:raise ValueError('Nothing there waits for Enter or for an answer. Tell him what the Terminal shows instead of typing something.')
    if SECRET.search(question):raise ValueError('The Terminal asks for something secret. That is his.')
    if not re.fullmatch(r'[\w .-]{0,20}',value):raise ValueError('Answer with one word, such as y.')
    return mind.session.review('term',(t.id,'',value,question),mind.ticket,tab=mind.tab)
def enter_now(v):
    key,line,answer,question=v;t=_open.get(key)
    if not t or t.done:raise ValueError('That tab is closed.')
    if standing(t)!=(line,question):raise ValueError('The Terminal shows something else now. Look again.')
    mark=t.start+len(t.text);t.write((answer if question else '')+'\r')
    return outcome(t,mark,line or answer)

def card(line):
    import shell
    if isinstance(line,tuple):
        _,typed,answer,question=line
        if question:return line,'Answer the Terminal'+(' with "'+answer+'"?' if answer else ' with Enter?'),dict(scope='Terminal of NEXUS',button='Answer',warning=True,explanation='A program asks this. NYX types the answer and presses Enter.',rows=[dict(label='It asks',value=question[-600:]),dict(label='Answer',value=answer or 'Enter')])
        return line,'Press Enter in the Terminal?',dict(scope='Terminal of NEXUS',button='Press Enter',warning=True,explanation='This line stands there already. It runs with your normal rights.',rows=[dict(label='Command',value=typed),dict(label='What it does',value=shell.effect(typed))])
    return line,'Run this in the Terminal?',dict(scope='Terminal of NEXUS',button='Run',warning=True,explanation='It runs with your normal rights, in front of you.',rows=[dict(label='Command',value=line),dict(label='What it does',value=shell.effect(line) if not SCRIPT.match(line) else 'It starts the program in this file.')])
def run_line(line,seconds=45):
    """Type it, press Enter, and wait for the output or for a program that wants something from him."""
    end=time.monotonic()+8
    while True:
        t=next((t for t in reversed(list(_open.values())) if free(t) and t.key!='kali'),None)
        if t:break
        if time.monotonic()>end:raise ValueError('No free tab: a program runs in the Terminal, or something is typed already.' if _open else 'The Terminal is not open.')
        time.sleep(.15)
    mark=t.start+len(t.text);t.write(line+'\r')
    return outcome(t,mark,line,seconds)
def outcome(t,mark,line,seconds=45):
    """What the program printed since then, and whether it is done or waits for him."""
    begun=quiet=time.monotonic();size=0;state='runs'
    while time.monotonic()-begun<seconds:
        time.sleep(.12)
        new=t.text[max(0,mark-t.start):]
        if len(new)!=size:size,quiet=len(new),time.monotonic()
        still=time.monotonic()-quiet
        if t.done:state='ended';break
        if size and still>.5 and PROMPT.search(text_of(new)):state='done';break
        if size>len(line)+6 and still>5:state='waits';break
    out=text_of(t.text[max(0,mark-t.start):])
    out=re.sub(PROMPT,'',out).replace(line,'',1).strip()
    said={'done':'It ran to the end.','waits':'It is running and waits, perhaps for his input. It stands in the Terminal in front of him.','runs':'It still runs in the Terminal.','ended':'The shell has ended.'}[state]
    return dict(message=said,localText=out[-3000:] or 'It printed nothing.')
def for_mind(mind,line):
    if re.fullmatch(r'\s*(?:y|n|yes|no|a|ok)\s*',line,re.I):raise ValueError('That is an answer, not a command. Use enter with it when a program in the Terminal asks something, otherwise tell him that nothing waits.')
    line=checked(plain_words(line))
    mind.reach('open','terminal')
    if asks(line,mind.talk.made):return mind.session.review('term',line,mind.ticket,tab=mind.tab)
    return run_line(line)

def handle(s,b):
    if not tasks.win:raise ValueError('The Terminal needs Windows.')
    do=b.get('do')
    if do=='list':return dict(tabs=rows(),shells=[dict(id=k,name=n) for k,n,_ in shells()])
    if do=='read':return dict(tabs=read(b.get('at')))
    if do=='open':
        if sum(not t.done for t in _open.values())>=TABS:raise ValueError(f'{TABS} tabs are open. Close one first.')
        found=next((x for x in shells() if x[0]==b.get('shell','powershell')),None)
        if not found:raise ValueError('That shell is not on this PC.')
        folder=Path.home()
        if b.get('folder'):
            import explorer
            folder=explorer.full(b['folder'])
            if not folder.is_dir():folder=folder.parent
        if found[0]=='kali':
            import kali
            found=(*found[:2],kali.shell())
        t=Tab(*found,b.get('cols',120),b.get('rows',30),folder)
        with _changed:_open[t.id]=t;_changed.notify_all()
        return dict(id=t.id,name=t.name,key=t.key)
    t=tab(b)
    if do=='write':
        text=b.get('text')
        if not isinstance(text,str) or not 0<len(text)<=200_000:raise ValueError('That is too much at once.')
        t.write(text)
    elif do=='size':t.size(b.get('cols'),b.get('rows'))
    elif do=='close':
        _open.pop(t.id,None)
        t.close()
        with _changed:_changed.notify_all()
    else:raise ValueError('Unknown request.')
    return {}

@atexit.register
def close_all():
    for t in list(_open.values()):
        try:t.end()
        except Exception:pass
    _open.clear()
