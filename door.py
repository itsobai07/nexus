"""Who is at the desk. The state lives here and not in the page, so no page can open NEXUS by itself.
NEXUS has its own PIN (pin.py). Only as long as he has not chosen one, Windows Hello checks who he is."""
import os,subprocess,tempfile,threading,time
from pathlib import Path
import pin,tasks

_lock=threading.Lock()
_build=threading.Lock()
_temp=None
_asking=None
# 'open' is the old panel, which has no login. The desktop starts 'locked'.
who='open'
# A guest was here, and the owner has not come back since. Leaving NEXUS then locks Windows.
visited=False
_turn=0

# What works before anyone is known, and for a guest. Everything else is refused, also when it is new.
LOCKED={'door','setup','enter','status','toggle','exit','look'}
GUEST=LOCKED-{'setup'}|{'leave','guest'}
SAY={'canceled':'You cancelled it. Choose your card to try again.','retries':'Too many tries. Wait a moment, then try again.','busy':'Windows Hello is busy. Try again in a moment.',
     'unset':'Windows Hello is not set up on this PC. Add a PIN or your face in Windows Settings first.','blocked':'Windows does not allow the check on this PC.',
     'missing':'Windows Hello is not available on this PC.','timeout':'Nobody answered. Choose your card to try again.'}

def full():return who in ('open','owner')
def allows(op):return full() or op in (GUEST if who=='guest' else LOCKED)

_first=None
def starting():
    """Is this the very first start? Decided once, before anything is written down, and over as soon as somebody came in."""
    global _first
    if who!='locked':return False
    if _first is None:
        import person
        _first=person.fresh()
    return _first
def first_enter():
    """The first start is done. From now on only the PIN opens NEXUS."""
    global who,visited,_first
    import person
    if not pin.chosen() or not person.name():raise ValueError('Choose your name and your PIN first.')
    with _lock:
        if not starting():raise ValueError('Open NEXUS with your PIN.')
        who,visited,_first='owner',False,False

def program():
    global _temp
    with _build:
        if _temp:return Path(_temp.name)/'Hello.exe'
        tmp=tempfile.TemporaryDirectory(prefix='NYX-Hello-')
        exe=Path(tmp.name)/'Hello.exe'
        try:subprocess.run([Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319'/'csc.exe','/nologo','/target:exe','/out:'+str(exe),Path(__file__).with_name('Hello.cs')],
                           creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True,timeout=15,check=True)
        except Exception:
            tmp.cleanup()
            raise
        _temp=tmp
        return exe

def toggle():
    import away,panels
    if away.caged():raise ValueError('NEXUS is locked.')
    return panels.toggle()
def leave_nexus():
    """Go to Windows. After a guest, Windows asks who it is first."""
    import actions,away,panels
    if away.caged():raise ValueError('NEXUS is locked. Open it first, then you can go to Windows.')
    if visited:
        lock()
        return dict(message=actions.perform('lock',''))
    window=panels.panel(tasks.apps())
    return dict(message='Windows is in front.' if window and panels.hide(window,True) else 'Use Alt+Tab to go to Windows.')

def hello(*args,seconds=90):
    """One word from Windows Hello."""
    global _asking
    if not tasks.win:return 'missing'
    try:
        process=subprocess.Popen([program(),*map(str,args)],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        if args[0]=='ask':_asking=process
        try:out,_=process.communicate(timeout=seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            return 'timeout'
        finally:
            if args[0]=='ask':_asking=None
        return out.decode('ascii','replace') if process.returncode==0 else 'error'
    except (OSError,subprocess.SubprocessError):return 'error'

def lock():
    """Close NEXUS. A question that is still open ends too."""
    global who,_turn
    with _lock:
        who='locked'
        _turn+=1;_phone[0]=0
        process=_asking
    if process and process.poll() is None:process.kill()

def enter(profile,code=None):
    """Open NEXUS for one profile. The owner only with his NEXUS PIN, or before he chose one, after a yes from Windows."""
    global who,visited
    if profile=='guest':
        with _lock:
            if who!='locked':raise ValueError('Lock NEXUS first.')
            who='guest'
            visited=True
        return dict(who=who)
    if profile!='owner':raise ValueError('This card is not open yet.')
    if who in ('owner','open'):return dict(who=who)
    if who!='locked':raise ValueError('Lock NEXUS first.')
    if not _asked.acquire(blocking=False):raise ValueError('Windows Hello is already asking.')
    try:
        # Once it is there, Windows is not asked any more: its window would take the PIN of Windows too.
        if pin.chosen():
            before=_turn
            if code is None:return dict(who=who,pin=True)
            try:pin.check(code)
            except ValueError as e:return dict(who=who,pin=True,message=str(e))
            with _lock:
                if _turn!=before or who!='locked':raise ValueError('NEXUS was locked in the meantime. Try again.')
                who,visited='owner',False
            return dict(who=who)
        import panels
        window=panels.panel(tasks.apps()) if tasks.win else None
        before=_turn
        answer=hello('ask',window['hw'] if window else 0)
        if answer!='yes':return dict(who=who,message=SAY.get(answer,'Windows Hello did not answer. Try again.'),setup=answer=='unset')
        with _lock:
            # Locked again or left as a guest while Windows was asking: this answer is for an older question.
            if _turn!=before or who!='locked':raise ValueError('NEXUS was locked in the meantime. Try again.')
            who='owner'
            visited=False
        return dict(who=who)
    finally:_asked.release()
_asked=threading.Lock()
_phone=[0]
def by_phone():
    """Did his face on the paired iPhone open this door in the last five minutes?"""
    return full() and bool(_phone[0]) and time.monotonic()-_phone[0]<300
def open_by_phone():
    """phone.py saw his Face ID on the paired phone for exactly this."""
    global who,visited,_turn
    with _lock:
        if who not in ('locked','guest','owner'):return
        who,visited='owner',False;_turn+=1;_phone[0]=time.monotonic()
    process=_asking
    if process and process.poll() is None:process.kill()
