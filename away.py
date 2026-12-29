"""Away mode. NEXUS covers the screen and is locked, Windows stays open below it, so NYX can go on working while he is out with his phone.
The guard: a finger on this laptop may only touch the lock screen of NEXUS. Anything else locks Windows itself, and then only his PIN or face helps.
The guard only looks where a click goes and whether a key would leave NEXUS. It keeps nothing of what is typed."""
import ctypes as c,os,subprocess,sys,threading,time
from ctypes import wintypes as w
import panels,tasks

_lock=threading.RLock();_on=None
def on():return _on is not None
def windows_locked():
    """While Windows is locked, no program can reach the desktop."""
    if not tasks.win:return False
    u=c.WinDLL('user32',use_last_error=True);u.OpenInputDesktop.restype=c.c_void_p;desk=u.OpenInputDesktop(0,False,1)
    if not desk:return True
    try:name=c.create_unicode_buffer(64);u.GetUserObjectInformationW(c.c_void_p(desk),2,name,128,None);return name.value.casefold()!='default'
    finally:u.CloseDesktop(c.c_void_p(desk))
def lock_windows():
    import actions
    actions.perform('lock','')

# Windows that belong to the login of NEXUS. His PIN is typed into the first one.
LOGIN=('credentialuibroker.exe','hello.exe','logonui.exe')
ESCAPE={0x5B,0x5C,0x5D}            # the Windows keys and the menu key
def leaves(key,alt,ctrl,shift):
    """Would this key lead out of NEXUS?"""
    return key in ESCAPE or alt and key in (0x09,0x1B,0x73,0x20) or ctrl and key in (0x1B,0x4E,0x54,0x57,0x4F,0x4A,0x48,0x55,0x50) or ctrl and shift or key in (0x70,0x7A,0x7B)
def trusted(title,program):return bool(panels.marker) and title.startswith(panels.marker) or program.casefold() in LOGIN

class Guard(threading.Thread):
    """Listens to the mouse and the keyboard as long as he is away."""
    def __init__(self,broken=lock_windows,soft=False,ended=None):
        super().__init__(daemon=True);self.soft,self.ended,self.injected=soft,ended,3;self.broken,self.ready,self.ok,self.thread,self.fired=broken,threading.Event(),False,0,False
    def alarm(self):
        if self.fired:return
        self.fired=True;threading.Thread(target=self.react,daemon=True).start()
    def react(self):
        try:self.broken()
        except Exception:
            # If the friendly way fails, the direct one has to work.
            c.WinDLL('user32').LockWorkStation()
        finally:(self.ended or stop)('touched')
    def run(self):
        u=c.WinDLL('user32',use_last_error=True);k=c.WinDLL('kernel32',use_last_error=True);LRESULT=c.c_ssize_t
        u.CallNextHookEx.argtypes=[c.c_void_p,c.c_int,w.WPARAM,w.LPARAM];u.CallNextHookEx.restype=LRESULT;u.SetWindowsHookExW.argtypes=[c.c_int,c.c_void_p,c.c_void_p,w.DWORD];u.SetWindowsHookExW.restype=c.c_void_p
        u.WindowFromPoint.argtypes=[w.POINT];u.WindowFromPoint.restype=c.c_void_p;u.GetAncestor.argtypes=[c.c_void_p,w.UINT];u.GetAncestor.restype=c.c_void_p;u.GetForegroundWindow.restype=c.c_void_p;k.GetModuleHandleW.restype=c.c_void_p
        class Mouse(c.Structure):_fields_=[('at',w.POINT),('data',w.DWORD),('flags',w.DWORD),('time',w.DWORD),('more',c.c_size_t)]
        class Key(c.Structure):_fields_=[('key',w.DWORD),('scan',w.DWORD),('flags',w.DWORD),('time',w.DWORD),('more',c.c_size_t)]
        def good(window):
            if not window:return False
            root=u.GetAncestor(c.c_void_p(window),3) or window;title=c.create_unicode_buffer(256);u.GetWindowTextW(c.c_void_p(root),title,256);pid=w.DWORD();u.GetWindowThreadProcessId(c.c_void_p(root),c.byref(pid))
            return trusted(title.value,program_of(pid.value))
        down=lambda key:bool(u.GetAsyncKeyState(key)&0x8000);HOOK=c.WINFUNCTYPE(LRESULT,c.c_int,w.WPARAM,w.LPARAM)
        def mouse(code,what,data):
            # Moving is harmless. A press or the wheel counts, but only from a hand, not from NYX.
            if code>=0 and what not in (0x200,0x202,0x205,0x208):
                e=c.cast(data,c.POINTER(Mouse)).contents
                if not e.flags&self.injected and not good(u.WindowFromPoint(e.at)):self.soft or self.alarm();return 1
            return u.CallNextHookEx(None,code,what,data)
        def key(code,what,data):
            if code>=0 and what in (0x100,0x104):
                e=c.cast(data,c.POINTER(Key)).contents
                if not (self.injected and e.flags&0x12) and (leaves(e.key,bool(e.flags&0x20),down(0x11),down(0x10)) or not good(u.GetForegroundWindow())):self.soft or self.alarm();return 1
            return u.CallNextHookEx(None,code,what,data)
        self.keep=(HOOK(mouse),HOOK(key));module=k.GetModuleHandleW(None);hooks=[u.SetWindowsHookExW(n,c.cast(f,c.c_void_p),c.c_void_p(module),0) for n,f in ((14,self.keep[0]),(13,self.keep[1]))]
        self.thread=k.GetCurrentThreadId();self.ok=all(hooks);self.ready.set()
        try:
            msg=w.MSG()
            while self.ok and u.GetMessageW(c.byref(msg),None,0,0)>0:pass
        finally:
            for h in hooks:
                if h:u.UnhookWindowsHookEx(c.c_void_p(h))
    def end(self):
        if self.thread:c.WinDLL('user32').PostThreadMessageW(self.thread,0x12,0,0)
_names={}
def program_of(pid):
    """The file name of a process. Asked for each click, so it is remembered for a moment."""
    seen=_names.get(pid)
    if seen and time.monotonic()-seen[1]<5:return seen[0]
    k=c.WinDLL('kernel32',use_last_error=True);k.OpenProcess.restype=c.c_void_p;h=k.OpenProcess(0x1000,False,pid);name=''
    if h:
        text=c.create_unicode_buffer(520);size=w.DWORD(520)
        if k.QueryFullProcessImageNameW(c.c_void_p(h),0,text,c.byref(size)):name=os.path.basename(text.value)
        k.CloseHandle(c.c_void_p(h))
    if len(_names)>200:_names.clear()
    _names[pid]=(name,time.monotonic());return name

# If NEXUS itself dies while he is away, nobody guards any more. This small helper sees that and locks Windows.
HELPER='''import ctypes as c,sys
k=c.WinDLL("kernel32");k.OpenProcess.restype=c.c_void_p;h=k.OpenProcess(0x100000,False,int(sys.argv[1]))
if h:k.WaitForSingleObject(c.c_void_p(h),0xFFFFFFFF)
c.WinDLL("user32").LockWorkStation()'''
def helper():return subprocess.Popen([sys.executable,'-I','-S','-c',HELPER,str(os.getpid())],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
def awake(yes):
    """The laptop does not fall asleep while he is away. The screen may go dark."""
    if tasks.win:c.WinDLL('kernel32').SetThreadExecutionState(0x80000001 if yes else 0x80000000)

def start(busy=lambda:False):
    """NEXUS has to stand in front. Otherwise there is nothing that covers Windows."""
    global _on
    import door
    if not tasks.win:raise ValueError('Away mode needs Windows.')
    if windows_locked():raise ValueError('Windows is locked already. Away mode can only begin while it is open.')
    with _lock:
        if _on:return
        row=panels.panel(tasks.apps())
        if not row:raise ValueError('The NEXUS window is not open on the laptop.')
        let_out();cover(row);guard=Guard();guard.start()
        if not guard.ready.wait(5) or not guard.ok:guard.end();raise ValueError('The guard could not start, so Away mode stays off.')
        # Whoever leaves NEXUS from now on locks Windows.
        door.visited=True;_on=dict(guard=guard,helper=helper(),since=time.time(),end=threading.Event());threading.Thread(target=watch,args=(_on,busy),daemon=True).start()
def cover(row):
    u=c.WinDLL('user32');u.ShowWindowAsync(c.c_void_p(row['hw']),3);tasks.focus(row['hw'])
def watch(me,busy):
    """Keeps the laptop awake, brings NEXUS back in front when NYX is done, and ends when he is back."""
    import door
    awake(True)
    try:
        while not me['end'].wait(1.5):
            if door.full() or windows_locked():return stop('back')
            row=panels.panel(tasks.apps())
            # Its window is gone: nothing covers Windows any more.
            if not row:me['guard'].alarm();return
            if me['helper'].poll() is not None:me['helper']=helper()
            if not busy() and not row.get('active') and not logging_in():cover(row)
    finally:awake(False)
def logging_in():
    u=c.WinDLL('user32');u.GetForegroundWindow.restype=c.c_void_p;pid=w.DWORD();u.GetWindowThreadProcessId(c.c_void_p(u.GetForegroundWindow()),c.byref(pid));return program_of(pid.value).casefold() in LOGIN
def stop(why=''):
    global _on
    with _lock:me,_on=_on,None
    if not me:return
    me['end'].set();me['guard'].end()
    try:me['helper'].kill()
    except OSError:pass
    import journal
    journal.add(how='button',card='Away mode',answer='ended'+(': '+{'touched':'somebody touched the laptop, Windows is locked','back':'he is back'}.get(why,why) if why else ''))

# ---- The lock of NEXUS. While it is locked nobody gets to the Windows behind it: the ways out do nothing, and when somebody gets past them
# or NEXUS ends, Windows locks itself. Ctrl+Alt+Del belongs to Windows and always works, so nobody can be shut in: he can always sign out there.
live=False              # only the real NEXUS sets this, never a test
_cage=None
_signs=0                # how often the page of NEXUS showed that it lives
begun=False             # NEXUS starts locked, and its first lock closes by itself too
def sign(busy=lambda:False):
    global _signs,begun
    _signs+=1
    if live and not begun:
        import door
        if door.who!='locked' or close_in(busy):begun=True
def caged():return _cage is not None
def wanted():
    """His switch in Settings, Login. On unless he turned it off."""
    import json,nyx
    try:return json.loads((nyx.DATA/'preferences.json').read_text(encoding='utf8')).get('cage') is not False
    except (OSError,ValueError,AttributeError):return True
def close_in(busy=lambda:False):
    global _cage
    import door
    if not (live and tasks.win and wanted()) or door.full() or windows_locked():return False
    with _lock:
        if _cage or _on:return False
        row=panels.panel(tasks.apps())
        if not row:return False
        cover(row);guard=Guard(soft=True,ended=let_out);guard.start()
        if not guard.ready.wait(5) or not guard.ok:guard.end();return False
        _cage=dict(guard=guard,helper=helper(),end=threading.Event());threading.Thread(target=keep,args=(_cage,busy),daemon=True).start();return True
FROZEN=90               # seconds. With the screen off Windows lets a page speak only once in a minute
def keep(me,busy):
    """NEXUS stays in front. When that does not work any more, Windows locks."""
    import door
    lost=quiet=0;last=_signs
    while not me['end'].wait(1):
        if door.full() or _on:return let_out()
        quiet=0 if _signs!=last or windows_locked() else quiet+1;last=_signs
        if windows_locked():lost=0;continue
        # A frozen page can not let him in. Then Windows locks and NEXUS lets go: his Windows PIN opens the PC.
        if quiet>=FROZEN:me['guard'].alarm();return
        row=panels.panel(tasks.apps())
        if me['helper'].poll() is not None:me['helper']=helper()
        if row and (row.get('active') or logging_in() or busy()):lost=0;continue
        lost+=1
        if row:cover(row)
        if lost>=(5 if row else 3):me['guard'].alarm();return
_alarms=[]
def let_out(why=''):
    global _cage,begun
    with _lock:me,_cage=_cage,None
    if not me:return
    me['end'].set();me['guard'].end()
    try:me['helper'].kill()
    except OSError:pass
    if why:
        # Behind the PIN of Windows the lock of NEXUS closes again, as long as its page lives. After three times in ten minutes it is no attack but a fault, so it stays open.
        now=time.monotonic();_alarms[:]=[t for t in _alarms if now-t<600]+[now]
        if len(_alarms)<3:begun=False
        import journal
        journal.add(how='button',card='NEXUS lock',answer='somebody tried to get past it, Windows is locked')
