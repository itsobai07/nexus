"""Write one new file with the AI, save it in Documents/NEXUS and open it in an editor. Nothing is overwritten or run."""
from dataclasses import dataclass,replace
import hashlib,os,re,subprocess,time
from pathlib import Path
import actions,catalog,errors,file_requests,nyx,operations,organizer,tasks

# Spoken name -> (ending, name for the AI)
LANGUAGES={'c++':('.cpp','C++'),'cpp':('.cpp','C++'),'c plus plus':('.cpp','C++'),'c#':('.cs','C#'),'c sharp':('.cs','C#'),'python':('.py','Python'),'java':('.java','Java'),
           'javascript':('.js','JavaScript'),'js':('.js','JavaScript'),'typescript':('.ts','TypeScript'),'html':('.html','HTML'),'css':('.css','CSS'),'sql':('.sql','SQL'),
           'arduino':('.ino','Arduino C++'),'go':('.go','Go'),'rust':('.rs','Rust'),'php':('.php','PHP'),'kotlin':('.kt','Kotlin'),'bash':('.sh','Bash'),'powershell':('.ps1','PowerShell'),
           'matlab':('.m','MATLAB'),'markdown':('.md','Markdown'),'c':('.c','C')}
TEXT=('.txt','plain text')
NAME='|'.join(re.escape(n) for n in sorted(LANGUAGES,key=len,reverse=True))
CODE=r'(?:code|program|script|app|application|game|function|class|page|web ?page|website|sketch|file|project|query)'
PROSE=r'(?:essay|story|poem|letter|summary|article|list|note|notes|report|paragraph|speech|recipe|plan|text|message|e-?mail|script|song|joke|paper|introduction|cv|review)'
EDITORS={'visual studio code':'Visual Studio Code','vs code':'Visual Studio Code','vscode':'Visual Studio Code','code editor':'Visual Studio Code','my code editor':'Visual Studio Code','notepad':'Notepad','a file':'','file':'','a text file':'Notepad','a new file':''}
EDITOR='|'.join(re.escape(n) for n in sorted(EDITORS,key=len,reverse=True))
WRITE=r'(?:start(?: to)? |begin(?: to)? )?(?:writ(?:e|ing)|mak(?:e|ing)|creat(?:e|ing)|cod(?:e|ing)|generat(?:e|ing)|build(?:ing)?|program(?:ming)?)'

@dataclass(frozen=True)
class Wish:
    what:str            # the user's own words
    ending:str
    language:str
    app:str             # the editor that shows it
    name:str=''
    base:object=None    # FileRef of the version this one continues

def language(text):
    """The programming language somebody names. A single "c" or "go" only counts right before a word like "program"."""
    for m in re.finditer(r'(?<![\w+#])('+NAME+r')(?![\w+#])',text,re.I):
        name=m[1].casefold()
        if name in ('c','go','rust','java','basic') and not re.match(r'\s*(?:'+CODE+r')\b',text[m.end():],re.I):continue
        return LANGUAGES[name]

def wish(text):
    """What to write, or None. A file is only made when an editor or a file is named."""
    text=' '.join(text.split()).strip().rstrip('.!?')
    text=re.sub(r'^(?:(?:hey )?nyx[, ]+)?(?:(?:can|could|would|will) you |i (?:want|need) you to |please )*','',text,flags=re.I)
    if len(text)>1500 or '"' in text[:12]:return None
    first=re.fullmatch(r'(?:open|start|launch|go to|use|in) (?:the |my )?(?P<app>'+EDITOR+r')(?: app)?,? (?:and |then |to |and then )*(?P<verb>'+WRITE+r') (?P<what>.+)',text,re.I)
    last=re.fullmatch(r'(?P<verb>'+WRITE+r') (?P<what>.+?),? (?:and |then |and then )*(?:(?:open|show|put|save) (?:it|that|this) )?(?:in|into|to|as|with|on) (?:the |my )?(?P<app>'+EDITOR+r')(?: (?:app|for me|please))*',text,re.I)
    m=first or last
    if not m:return None
    what=re.sub(r'^(?:me )','',m['what'],flags=re.I)
    what=re.sub(r' (?:in|inside|into) (?:it|there)\b','',what,flags=re.I).strip()
    kind=language(what)
    prose=re.match(r'(?:(?:an?|the|some|my|short|long|small|simple|nice|funny|formal|little|\w+) ){0,4}'+PROSE+r'\b',what,re.I)
    code=kind or re.search(r'\b(?:code|program|script|function|algorithm|web ?page|website|game|app)\b',what,re.I) and not prose
    if not code and not prose or len(what.split())<2:return None
    app=EDITORS[m['app'].casefold()]
    if code and not kind:kind=LANGUAGES['html'] if re.search(r'web ?page|website',what,re.I) else LANGUAGES['python']
    ending,label=kind or TEXT
    app=app or ('Visual Studio Code' if code else 'Notepad')
    made=Wish(what,ending,label,app)
    return replace(made,name=title(what)+ending)

LITTLE=set('''a an the and or of for to in on at with about regarding that which this these those it its is are be my me your their there they them his her our some any one two new simple small short long please
    code program script file app application game function class page website count counting number numbers total calculate calculating using use uses create creating make making write writing start starting
    where when can will should would asks ask show shows showing print prints from by into each every all name names user essay story poem letter text list nice'''.split())
def title(what):
    """A short, safe file name from the user's own words."""
    words=[w for w in re.findall(r'[a-z0-9]+',what.casefold()) if w not in LITTLE and w not in LANGUAGES and w!='c' and len(w)>1]
    name='_'.join(words[:3])[:40]
    if not name:
        kind=re.search(r'\b'+PROSE+r'\b',what,re.I)
        name=re.sub(r'\W','',kind[0].casefold()) if kind else 'nyx_file'
    # Windows keeps a few names such as "con" for itself.
    return name if file_requests.plain_name(name+'.txt') else 'my_'+name

def folder():return operations.HOME/'Documents'/'NEXUS'
def free_name(name):
    """The name, or the same name with the next number."""
    stem,ending=os.path.splitext(name)
    stem=re.sub(r'_\d+$','',stem)
    for n in range(1,200):
        path=folder()/(stem+(f'_{n}' if n>1 else '')+ending)
        if not os.path.lexists(path):return path
    raise ValueError('Too many files with that name.')

def prompt(w,old=''):
    if w.language=='plain text':
        ask='Write this text for a file: '+w.what+'\nReply with only the text itself, without a title line about yourself, quotes or code fences.'
    else:
        ask=(f'Write one complete {w.language} file named {w.name}: '+w.what+f'\nReply with exactly one fenced code block that holds the whole file and nothing after it. It must work as it is. '
             'Check what the user types in, keep it clear for a student, and add short comments. Do not delete files, use the network or run other programs.')
    if old:ask+='\n\nThis is the current file. Keep everything that still fits and return the whole new file.\n```\n'+old+'\n```'
    return ask

def extract(reply,w):
    """The file inside the answer. A cut-off or unclear answer is refused as a whole."""
    text=reply.replace('\r\n','\n').strip()
    if w.language=='plain text':
        fenced=re.fullmatch(r'```\w*\n(.*?)\n?```',text,re.S)
        body=fenced[1] if fenced else text
    else:
        blocks=re.findall(r'^```[^\n]*\n(.*?)^```[ \t]*$',text,re.S|re.M)
        if text.count('```')%2:raise ValueError('The answer was cut off, so nothing was saved. Ask for something smaller.')
        if not blocks:raise ValueError('The AI sent no code, so nothing was saved. Try again.')
        body=max(blocks,key=len)
        if len(blocks)>1 and sorted(map(len,blocks))[-2]*3>len(body):raise ValueError('The AI sent several files, and I save one at a time. Nothing was saved. Ask for one file.')
    if len(body.strip())<2 or '\0' in body:raise ValueError('The answer was empty, so nothing was saved.')
    return body.strip('\n')+'\n'

def answered(text,cancelled,seconds,end='Nothing was saved.'):
    """Ask Flash and wait. Stop ends the request."""
    import models
    until=time.monotonic()+seconds
    for turn in range(3):
        job=models.Job(dict(text=text,provider='flash',talkOnly=True,long=True),True)
        while job.thread.is_alive():
            if cancelled() or time.monotonic()>until:
                job.stop.set()
                raise ValueError('Stopped.' if cancelled() else 'The AI took too long. '+end)
            job.thread.join(.1)
        # Nothing was written yet, so asking once more is safe.
        if not job.error.startswith(('Response timed out','DeepSeek unavailable','Response interrupted','DeepSeek stream')):break
    if job.error:raise ValueError(job.error)
    if job.cut:raise ValueError('The answer was cut off. '+end+' Ask for something smaller.')
    return job.text

def generate(w,cancelled):
    """The body of one file."""
    old=''
    if w.base:
        # The user may have edited it since then. What is in it now is what counts.
        old=w.base.path.read_text(encoding='utf8')
        if len(old)>9000:raise ValueError('That file is too long for me to rewrite.')
    return extract(answered(prompt(w,old),cancelled,100),w)

def save(body,name):
    """A new file, complete or not at all."""
    root=folder()
    root.parent.mkdir(exist_ok=True)
    root.mkdir(exist_ok=True)
    if not operations.ordinary(root.parent) or not operations.ordinary(root):raise ValueError('Choose a local Documents folder.')
    path=free_name(name)
    if not file_requests.plain_name(path.name):raise ValueError('That is no usable file name.')
    data=body.encode('utf8')
    with path.open('xb') as out:out.write(data)
    if path.read_bytes()!=data:raise ValueError('The file could not be checked.')
    return file_requests.FileRef.capture(path)

def remove(ref,body):
    """Undo: take the file away only while it is exactly what NYX wrote."""
    wanted=hashlib.sha256(body.encode('utf8')).digest()
    def back(turn):
        if hashlib.sha256(ref.path.read_bytes()).digest()!=wanted:raise ValueError('You changed the file since then, so I left it.')
        ref.path.unlink()
        return 'Removed '+ref.path.name+'.'
    return back

def editor(app):
    """The program file of an editor on this PC, or None."""
    if app=='Notepad':return Path(os.environ.get('SystemRoot','C:/Windows'))/'System32'/'notepad.exe'
    places=[Path(os.environ[k])/rest for k,rest in (('LOCALAPPDATA','Programs/Microsoft VS Code/Code.exe'),('ProgramFiles','Microsoft VS Code/Code.exe')) if os.environ.get(k)]
    return next((p for p in places if p.is_file()),None)

def show(ref,app,cancelled=lambda:False):
    """Open the file in exactly this editor, so a script is shown and never run. Waits for a window with its name."""
    import launching
    exe=editor(app)
    if not exe:
        app,exe='Notepad',editor('Notepad')
    before={r['id']:r['title'] for r in tasks.apps()}
    subprocess.Popen([str(exe),str(ref.path)],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    for _ in range(80):
        if cancelled():raise ValueError('Stopped. The file is saved.')
        window=next((r for r in tasks.apps() if r['name'].casefold()==exe.stem.casefold() and ref.path.name.casefold() in r['title'].casefold()),None)
        if window:return launching.Outcome(ref.path.name+' is open in '+app+'.',True,window)
        time.sleep(.15)
    return launching.Outcome('I asked '+app+' to open '+ref.path.name+", but I couldn't confirm its window.",True)

def card(w):
    """The checked wish, a title and what the card says."""
    nyx.safe_text(w.what)
    name=free_name(w.name).name
    app=w.app if editor(w.app) else 'Notepad'
    w=replace(w,name=name,app=app)
    sent='Your request and the current file go' if w.base else 'Your request goes'
    return w,('Write a new version, '+name+'?' if w.base else 'Write '+name+' and open it?'),dict(scope='AI + new file',button='Write it',warning=False,
        explanation=sent+' to DeepSeek Flash, for less than one cent. NYX saves a new file and never runs it.',
        rows=[dict(label='Write',value=w.what[:300]),dict(label='Language',value=w.language),dict(label='Save in',value='Documents/NEXUS/'+name),dict(label='Open in',value=app)])

def steps(w,done):
    """The three visible steps for operations.Run. `done` hears about the saved file."""
    kept={}
    def write(step,cancelled):
        kept['body']=generate(w,cancelled)
        return str(kept['body'].count('\n'))+' lines written.'
    def store(step,cancelled):
        if cancelled():raise ValueError('Stopped. Nothing was saved.')
        kept['ref']=ref=save(kept['body'],w.name)
        step['undo']=('the new file',remove(ref,kept['body']))
        done(ref)
        return 'Saved '+ref.path.name+' in Documents/NEXUS.'
    def opened(step,cancelled):return show(kept['ref'],w.app,cancelled)
    return [dict(action='make',target='',label=label,do=do) for label,do in (('Write the '+('text' if w.language=='plain text' else w.language+' code'),write),('Save '+w.name,store),('Open it in '+w.app,opened))]
