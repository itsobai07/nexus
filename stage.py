"""One monitor, one desktop. NEXUS stays visible and the apps it opens float above it, in the free area beside NYX.
Only windows that were opened or shown from NEXUS are touched. They lie "always on top" only while he uses NEXUS itself. The moment he looks at anything else
(Alt+Tab, another app, the Snipping Tool) they are ordinary windows. Everything is undone when NEXUS is left, locked, minimized or closed."""
import ctypes as c,json,threading,time
import tasks

TOP,NOTOP,BEHIND=-1,-2,0
_lock=threading.RLock()
area=None               # [left, top, right, bottom] in real pixels, from the page
front=False             # a NEXUS window (Settings, Apps) is in use and lies above the apps
_until=0                # until then, a new window in front was opened from NEXUS
_mine={}                # window handle: its row
_thread=None
docked=set()            # Chrome windows that stand inside a NEXUS window, see browser.py
coming=0                # until then, a new Chrome window is meant for browser.py
_known=set()            # windows that were there before. A new one belongs to NEXUS while the desktop is open

def on():return area is not None

def setup(rect,in_front):
    """The page tells where apps fit. None ends the stage."""
    global area,front,_thread
    if rect is not None and not (isinstance(rect,list) and len(rect)==4 and all(type(v) is int and -20000<v<40000 for v in rect) and rect[2]-rect[0]>=300 and rect[3]-rect[1]>=240):raise ValueError('Check the area.')
    with _lock:
        area=rect
        changed=front!=(in_front is True)
        front=in_front is True
        if rect is None:release()
        elif changed:arrange()
        if rect and tasks.win and not _known:_known.update(hw for _,hw,_ in tasks.windows())
        if rect is None:_known.clear()
        if rect and tasks.win and not _thread:
            _thread=threading.Thread(target=watch,daemon=True)
            _thread.start()

def expect(seconds=9):
    """NEXUS or NYX is about to open or show something."""
    global _until
    _until=time.monotonic()+seconds

def _z(hw,after,flags=0x13):return tasks.u.SetWindowPos(tasks.H(hw),tasks.H(after),0,0,0,0,flags)
def _look(hw,which):
    f=tasks.u.GetWindowLongPtrW;f.restype,f.argtypes=c.c_longlong,[c.c_void_p,c.c_int]
    return f(tasks.H(hw),which)
def pinned(hw):return bool(_look(hw,-20)&8)
def now():return tasks.u.GetForegroundWindow()
_nexus=None
def nexus():
    """The window of NEXUS itself, or None."""
    global _nexus
    import panels
    title=c.create_unicode_buffer(200)
    if _nexus and tasks.u.IsWindow(tasks.H(_nexus)) and tasks.u.GetWindowTextW(tasks.H(_nexus),title,200) and panels.marker and title.value.startswith(panels.marker):return _nexus
    row=panels.panel(tasks.apps()) if panels.marker else None
    _nexus=row['hw'] if row else None
    return _nexus
# These lie over everything for a moment, or belong to Windows. They are never moved.
OVERLAY={'screenclippinghost','snippingtool','screensketch','shellexperiencehost','searchhost','startmenuexperiencehost','textinputhost','lockapp','gamebar','gamebarftserver','widgets','consent','pickerhost','explorer.exe','sharex','greenshot','lightshot','powertoys','magnify','osk'}
def movable(row):
    """An ordinary window with a frame. No overlay, no game in full screen, no menu."""
    if row['name'].casefold() in OVERLAY:return False
    style,extra=_look(row['hw'],-16),_look(row['hw'],-20)
    return bool(style&0xC00000==0xC00000 or style&0x40000) and not extra&0x88
def alive(hw):return bool(tasks.u.IsWindow(tasks.H(hw)) and tasks.u.IsWindowVisible(tasks.H(hw)))

def floats():
    """Does an app lie beside NYX right now? The page asks often, so he comes back at once when it is closed or minimized."""
    with _lock:return any(alive(hw) and not tasks.u.IsIconic(tasks.H(hw)) and not tasks.cloaked(hw) for hw in _mine) if tasks.win else False

def arrange():
    """Above NEXUS while he uses NEXUS, below it while a NEXUS window or a card is in use, and ordinary windows as soon as he looks at something else."""
    home,seen=nexus(),now()
    for hw in list(_mine):
        if not alive(hw):_mine.pop(hw);continue
        if front:
            _z(hw,NOTOP)
            if home:_z(hw,home)
        elif home and seen==home:_z(hw,TOP)
        elif pinned(hw):
            _z(hw,NOTOP)
            # Letting go puts a window on top of the others. The one he looks at has to stay above it.
            if seen and seen!=hw and not pinned(seen):_z(hw,seen)
    keep()

def keep():
    """Which windows are pinned now, on the disk. If NEXUS ends by force, the next one lets them go."""
    global _kept
    import nyx
    held=sorted([hw,row['id']] for hw,row in _mine.items() if tasks.win and pinned(hw))
    if held==_kept:return
    _kept=held
    try:
        nyx.DATA.mkdir(parents=True,exist_ok=True)
        (nyx.DATA/'stage.json').write_text(json.dumps(held),encoding='utf8')
    except OSError:pass
_kept=[]
def tidy():
    """At the start: let go what an earlier NEXUS left pinned."""
    import nyx
    try:held=json.loads((nyx.DATA/'stage.json').read_text(encoding='utf8'))
    except (OSError,ValueError):return
    live={(r['hw'],r['id']) for r in tasks.apps()} if tasks.win else set()
    for x in held if isinstance(held,list) else []:
        if isinstance(x,list) and len(x)==2 and tuple(x) in live:_z(x[0],NOTOP)
    try:(nyx.DATA/'stage.json').unlink()
    except OSError:pass

def release():
    """Ordinary windows again."""
    for hw in list(_mine):
        if tasks.win and alive(hw) and pinned(hw):_z(hw,NOTOP)
    _mine.clear()
    if tasks.win:keep()

def fits(rect,inside):
    """Does this window already lie in the free area?"""
    return rect[0]>=inside[0]-12 and rect[1]>=inside[1]-12 and rect[2]<=inside[2]+12 and rect[3]<=inside[3]+12

def take(row):
    """Put one app window on the stage."""
    import workspaces
    with _lock:
        if row['hw'] in docked or time.monotonic()<coming and row['name'].casefold()=='chrome':return False
        if not on() or not movable(row) or not row.get('canArrange') or row.get('admin') or row.get('hung') or str(row.get('title','')).startswith('NEXUS // '):return False
        box=workspaces.w.RECT()
        tasks.u.GetWindowRect(tasks.H(row['hw']),c.byref(box))
        if row.get('state')!='normal' or row['hw'] not in _mine and not fits(workspaces.coords(box),area):
            workspaces.place(dict(id=row['id'],hw=row['hw'],title=row['title'],rect=list(area),state='normal',snug=True),lambda:not on())
        _mine[row['hw']]=row
        arrange()
        return True

def adopt(items):
    """These windows get their places from somebody else, for example side by side."""
    with _lock:
        if on():
            for item in items:_mine.setdefault(item['hw'],item)

def show():
    """Bring the apps of the stage above NEXUS, without minimizing NEXUS."""
    global front
    with _lock:
        front=False
        arrange()
    return True

def ends():
    """NEXUS has no window any more, or it lies in the taskbar: then no app belongs to it."""
    hw=nexus()
    return not hw or bool(tasks.u.IsIconic(tasks.H(hw)))
def bell():
    """Windows rings when another window comes to the front. Nothing is put into other programs. Returns how to wait for it."""
    u=tasks.u;kind=c.WINFUNCTYPE(None,c.c_void_p,c.c_uint,c.c_void_p,c.c_long,c.c_long,c.c_uint,c.c_uint);ring=kind(lambda *a:None)
    u.SetWinEventHook.restype=c.c_void_p;u.SetWinEventHook.argtypes=[c.c_uint,c.c_uint,c.c_void_p,kind,c.c_uint,c.c_uint,c.c_uint]
    hook=u.SetWinEventHook(3,3,None,ring,0,0,2);msg=(c.c_byte*64)()
    def wait(ms,held=(ring,hook)):
        if not hook:return time.sleep(ms/1000)
        u.MsgWaitForMultipleObjects(0,None,False,ms,0x4FF)
        while u.PeekMessageW(c.byref(msg),None,0,0,1):u.DispatchMessageW(c.byref(msg))
    return wait
def watch():
    """Notices which window he looks at."""
    before=last=0;gone=0;wait=bell()
    while True:
        wait(70)
        if not on():before=last=0;gone=0;continue
        try:
            if time.monotonic()-last>.6:
                last=time.monotonic();gone=gone+1 if ends() else 0
                # Twice in a row, because the title changes for a moment when the page loads.
                if gone>=2:
                    with _lock:release()
                    if not nexus():setup(None,False)
                    before=0;continue
            seen=now()
            if seen==before:continue
            came,before=before,seen
            if not seen or seen in docked:continue
            home=nexus()
            if seen==home or seen in _mine:
                with _lock:arrange()
                continue
            new=seen not in _known
            _known.add(seen)
            # A window belongs to NEXUS only when it was opened from here, not when he works in another app.
            if not gone and (time.monotonic()<_until or new and (came==home or came in _mine)):
                row=next((r for r in tasks.apps() if r['hw']==seen),None)
                if row and row['hw']!=home and take(row):continue
                if not row:before=came;time.sleep(.15);_known.discard(seen) if new else None
            with _lock:arrange()
        except Exception as error:
            import errors
            errors.record('stage',error)
            time.sleep(1)
