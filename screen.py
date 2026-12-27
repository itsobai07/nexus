"""The picture of the screen as a small JPEG, fast enough to watch it live: Windows shrinks it, GDI+ packs it. Nothing is stored."""
import ctypes as c,hashlib,threading
from ctypes import wintypes as w
_lock=threading.Lock();_start=[None]
class Guid(c.Structure):_fields_=[('a',w.DWORD),('b',w.WORD),('c',w.WORD),('d',c.c_ubyte*8)]
def guid(t):g=Guid();c.windll.ole32.CLSIDFromString(c.c_wchar_p(t),c.byref(g));return g
class Param(c.Structure):_fields_=[('guid',Guid),('count',w.ULONG),('type',w.ULONG),('value',c.c_void_p)]
class Params(c.Structure):_fields_=[('count',w.UINT),('one',Param)]
class Begin(c.Structure):_fields_=[('version',w.UINT),('debug',c.c_void_p),('quiet',w.BOOL),('codecs',w.BOOL)]
def size():
    u=c.windll.user32;u.SetThreadDpiAwarenessContext.restype=c.c_void_p;before=u.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    try:return [u.GetSystemMetrics(n) for n in (76,77,78,79)]
    finally:u.SetThreadDpiAwarenessContext(c.c_void_p(before))
def jpeg(wide=1100,part=None,quality=58):
    """(bytes, width, height of the whole screen). part: left, top, right, bottom from 0 to 1."""
    u,g,p,o,k=c.windll.user32,c.windll.gdi32,c.windll.gdiplus,c.windll.ole32,c.windll.kernel32;H=c.c_void_p
    for f in (u.GetDC,g.CreateCompatibleDC,g.CreateCompatibleBitmap,g.SelectObject,u.SetThreadDpiAwarenessContext,k.GlobalLock):f.restype=H
    k.GlobalSize.restype=c.c_size_t
    with _lock:
        if not _start[0]:token=c.c_size_t();p.GdiplusStartup(c.byref(token),c.byref(Begin(1,None,False,False)),None);_start[0]=token
        before=u.SetThreadDpiAwarenessContext(H(-4));screen=memory=bitmap=old=None;image=H();stream=H()
        try:
            X,Y,W_,H_=[u.GetSystemMetrics(n) for n in (76,77,78,79)];l,t,r,b=part or (0,0,1,1);x,y,sw,sh=X+int(W_*l),Y+int(H_*t),max(16,int(W_*(r-l))),max(16,int(H_*(b-t)))
            z=min(1,wide/sw);dw,dh=max(1,round(sw*z)),max(1,round(sh*z));screen=u.GetDC(None);memory=g.CreateCompatibleDC(H(screen));bitmap=g.CreateCompatibleBitmap(H(screen),dw,dh)
            if not (W_ and screen and memory and bitmap):raise OSError('no screen')
            old=g.SelectObject(H(memory),H(bitmap));g.SetStretchBltMode(H(memory),4)
            if not g.StretchBlt(H(memory),0,0,dw,dh,H(screen),x,y,sw,sh,0x00CC0020):raise OSError('no picture')
            # The mouse, so he sees where NYX is working.
            at=w.POINT();u.GetCursorPos(c.byref(at));mx,my=int((at.x-x)*z),int((at.y-y)*z)
            if 0<=mx<dw and 0<=my<dh:u.DrawIconEx(H(memory),mx,my,H(u.LoadCursorW(None,c.c_void_p(32512))),max(12,int(32*z)),max(12,int(32*z)),0,None,3)
            g.SelectObject(H(memory),H(old));old=None
            if p.GdipCreateBitmapFromHBITMAP(H(bitmap),None,c.byref(image)):raise OSError('no picture')
            o.CreateStreamOnHGlobal(None,True,c.byref(stream));level=w.ULONG(quality);params=Params(1,Param(guid('{1D5BE4B5-FA4A-452D-9CDD-5DB35105E7EB}'),1,4,c.cast(c.byref(level),H)))
            if p.GdipSaveImageToStream(image,stream,c.byref(guid('{557CF401-1A04-11D3-9A73-0000F81EF32E}')),c.byref(params)):raise OSError('no picture')
            block=H();o.GetHGlobalFromStream(stream,c.byref(block));n=k.GlobalSize(block)
            # The length of the stream, not of the block, which is larger.
            class Stat(c.Structure):_fields_=[('name',H),('type',w.DWORD),('size',c.c_ulonglong),('rest',c.c_ubyte*64)]
            s=Stat();c.WINFUNCTYPE(c.c_long,c.POINTER(Stat),w.DWORD)(12,'Stat')(stream,c.byref(s),1);at_=k.GlobalLock(block)
            try:return c.string_at(at_,min(n,s.size) or n),W_,H_
            finally:k.GlobalUnlock(block)
        finally:
            if image:p.GdipDisposeImage(image)
            if stream:c.WINFUNCTYPE(w.ULONG)(2,'Release')(stream)
            if old:g.SelectObject(H(memory),H(old))
            if bitmap:g.DeleteObject(H(bitmap))
            if memory:g.DeleteDC(H(memory))
            if screen:u.ReleaseDC(None,H(screen))
            u.SetThreadDpiAwarenessContext(H(before))
mark=lambda raw:hashlib.sha256(raw).hexdigest()[:16]
