"""What NYX says aloud, and clips it already has. Names, paths, notes and window titles are never spoken."""
import hashlib,json,os,queue,threading,time
from collections import OrderedDict
from pathlib import Path
import nyx,person

CHOOSE,DETAILS,APPROVE='Please choose one on the screen.','The details are on the screen.','I need your approval first.'
FAILED,GUESS,UNDO='That did not work. The reason is on the screen.','Is this what you meant?','Sorry. Should I undo that?'
RESULTS,DONE,REST='The results are on the screen.','Done.','The rest is on the screen.'
# Short lines used all the time. They are made once in the background and kept on this PC, so they start at once.
# The first four fill the wait for the AI and the free voice, see LATER in web/desk/voice.js.
LINES=('On it.','One moment.','Let me look.','Let me think.','Created the folder.',"I can't run that command.",'Saved and opened it.',CHOOSE,DETAILS,APPROVE,FAILED,GUESS,UNDO,RESULTS,DONE,REST,'Opened it.','Opening the folder.','Screenshot saved.','Which folder should I open?','Which file should I open?',
       'For how long?',"I can't do that yet.",'Sorry. Tell me what you meant.','Sound muted.','Sound is on.','Window minimized.','Window restored.','Window maximized.','Switched window','Window closed.',
       'Chrome is open.','Notepad is open.','Calculator is open.','Settings is open.',person.hello('Anytime, @NAME@.'),*(f'Windows output volume is {n}%.' for n in range(0,101,10)))
# What he says when he is touched: {place: [[calm],[annoyed],[angry]]}. The page shows them, the sound of all of them is prepared.
TOUCH=json.loads(Path(__file__).with_name('touch.json').read_text(encoding='utf8'))
LINES+=tuple(t for sets in TOUCH.values() for lines in sets for t in lines)

def line(result):
    """What to say for a reply that stays on the screen. None when the message itself may be spoken."""
    if result.get('pending'):return None if result['pending'].get('kind')=='cloud' else APPROVE
    if any(result.get(k) for k in ('choices','windowChoices','appChoices')):return CHOOSE
    if result.get('suggest'):return UNDO if result['suggest']=='undo' else GUESS
    return DETAILS if result.get('private') and result.get('message') else None

_lock=threading.Lock()
_clips=OrderedDict()
_busy=0
def folder():return Path(os.environ.get('LOCALAPPDATA',Path.home()/'.config'))/'Nexus05'/'voice'
def _file(text):return folder()/(hashlib.sha256((nyx.VOICE+'\n'+text).encode()).hexdigest()[:32]+'.pcm')

def saved(text):
    with _lock:
        clip=_clips.get(text)
        if clip:_clips.move_to_end(text)
    if clip:
        # Said before, so it is a line he will say again. From now on it starts at once, also tomorrow.
        if text not in LINES and not _file(text).exists():_write(text,clip)
        return clip
    if len(text)>90:return None
    try:clip=_file(text).read_bytes()
    except OSError:return None
    if not 4800<=len(clip)<=600000 or len(clip)%2:return None
    keep(text,clip,False)
    return clip

OWN=300                 # lines beside the fixed ones that stay on the disk
def _write(text,clip):
    try:
        path=_file(text)
        path.parent.mkdir(parents=True,exist_ok=True)
        part=path.with_suffix('.part')
        part.write_bytes(clip)
        os.replace(part,path)
        fixed={_file(t).name for t in LINES}
        own=sorted((f for f in path.parent.glob('*.pcm') if f.name not in fixed),key=lambda f:f.stat().st_mtime)
        for old in own[:-OWN]:old.unlink()
    except OSError:pass

def keep(text,clip,disk=True):
    """Remember a complete clip. The fixed lines are written to the disk at once, others when they are said a second time."""
    if not clip or len(clip)%2 or len(text)>90 or len(clip)>600000:return
    with _lock:
        _clips[text]=clip
        _clips.move_to_end(text)
        while len(_clips)>80:_clips.popitem(last=False)
    if disk and text in LINES:_write(text,clip)

SECOND=.8               # seconds of silence before the same sentence is asked for once more
def race(text,kind='pcm'):
    """The free voice answers after 1 to 15 seconds, by luck. Ask a second time beside a slow request and use whichever sounds first."""
    heard,over,lock=queue.Queue(),threading.Event(),threading.Lock()
    winner=[]
    def ask(n):
        voice=nyx.fish(text,kind=kind) if kind!='pcm' else nyx.fish(text)
        try:
            for chunk in voice:
                with lock:
                    if not winner:winner.append(n)
                if over.is_set() or winner[0]!=n:return
                heard.put((n,chunk))
            heard.put((n,None))
        except Exception as error:heard.put((n,error))
        finally:
            if hasattr(voice,'close'):voice.close()
    start=lambda n:threading.Thread(target=ask,args=(n,),daemon=True).start()
    asked,failed=1,0
    start(0)
    try:
        while True:
            try:n,got=heard.get(timeout=SECOND if asked==1 and not winner else 40)
            except queue.Empty:
                if asked>1 or winner:raise TimeoutError() from None
                asked=2;start(1)
                continue
            if winner and winner[0]!=n:continue
            if isinstance(got,Exception):
                failed+=1
                if winner or failed==asked:raise got
            elif got is None:return
            else:yield got
    finally:over.set()

def stream(text,first=False):
    """The clip at once when NYX has it, otherwise the live voice. Only a complete clip is remembered."""
    global _busy
    clip=saved(text)
    if clip:
        yield clip
        return
    with _lock:_busy+=1
    parts,voice=[],None
    try:
        voice=race(text) if first else nyx.fish(text)
        for chunk in voice:
            parts.append(chunk)
            yield chunk
        keep(text,b''.join(parts))
    finally:
        if hasattr(voice,'close'):voice.close()
        with _lock:_busy-=1

def small(text):
    """The whole clip as MP3, a sixth of the size: for a phone and a slow internet."""
    global _busy
    with _lock:_busy+=1
    try:return b''.join(race(text,'mp3'))
    finally:
        with _lock:_busy-=1

_preparing=None
def prepare(wait=2.0):
    """After the voice worked once, make the missing fixed lines, one at a time and never while NYX is speaking."""
    global _preparing
    def work():
        for text in LINES:
            if saved(text):continue
            time.sleep(wait)
            while _busy:time.sleep(.5)
            try:keep(text,b''.join(nyx.fish(text,own=True)))
            except Exception:return
    with _lock:
        if _preparing:return
        _preparing=threading.Thread(target=work,daemon=True)
    _preparing.start()
