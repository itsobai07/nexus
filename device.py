"""Battery, mute and screenshots. Everything stays on this PC."""
import ctypes as c,os,struct,subprocess,time,zlib
from datetime import datetime
from pathlib import Path
import actions,panels,tasks

def mute(on=None):
    """Read or set mute on the default output."""
    return actions.windows_sound(mute=on)[1]

class Power(c.Structure):
    _fields_=[('plugged',c.c_ubyte),('flags',c.c_ubyte),('percent',c.c_ubyte),('saver',c.c_ubyte),('seconds',c.c_uint32),('full',c.c_uint32)]

def gpu_temperature():
    """Degrees Celsius from the NVIDIA driver, or None. Windows keeps CPU heat and fan speed for administrators."""
    tool=Path(os.environ.get('SystemRoot','C:/Windows'))/'System32'/'nvidia-smi.exe'
    if not tool.is_file():return None
    try:
        out=subprocess.run([str(tool),'--query-gpu=temperature.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout
        value=round(float(out.splitlines()[0]))
    except (OSError,ValueError,IndexError,subprocess.SubprocessError):return None
    return value if 0<value<130 else None

_fans=None
def fans_known():
    """GIGABYTE and AORUS laptops tell their fan speed, but only to an administrator."""
    global _fans
    if _fans is None:
        import control
        try:_fans=control.powershell("(Get-CimClass -Namespace root/WMI -ClassName GB_WMIACPI_Get -ErrorAction Stop).CimClassMethods['getRpm1'].Name",12)=='getRpm1'
        except (OSError,subprocess.SubprocessError):_fans=False
    return _fans
def fans():
    """One reading with administrator rights, a fixed command. It comes back through a file of its own."""
    import json,tempfile
    with tempfile.TemporaryDirectory(prefix='NYX-fans-') as folder:
        out=Path(folder)/'fans.json'
        read="$g=Get-CimInstance -Namespace root/WMI -ClassName GB_WMIACPI_Get;$o=@{};foreach($n in 'getRpm1','getRpm2','getRpm3','getRpm4','getCpuTemp'){try{$o[$n]=(Invoke-CimMethod -InputObject $g -MethodName $n -ErrorAction Stop).Data}catch{}};"
        code=tasks.elevate('WindowsPowerShell\\v1.0\\powershell.exe','-NoProfile -NonInteractive -WindowStyle Hidden -Command "'+read+f"[IO.File]::WriteAllText('{out}',(ConvertTo-Json $o -Compress))"+'"')
        if code is None:return tasks.NO+'I did not read the fans.'
        try:data=json.loads(out.read_text(encoding='utf8'))
        except (OSError,ValueError):raise ValueError('The laptop gave no fan speed.') from None
    return fan_words(data)
def fan_words(data):
    def speed(v):
        if type(v) is not int or not 0<=v<=0xFFFF:return None
        # The laptop sends the two halves of the number in the other order.
        turned=(v&255)<<8|v>>8
        return turned if turned<=9000 else v if v<=9000 else None
    found=[s for s in (speed(data.get(f'getRpm{i}')) for i in range(1,5)) if s]
    heat=data.get('getCpuTemp')
    return (('Your fans turn at '+' and '.join(f'{s:,}' for s in found)+' rpm.') if found else 'Your fans stand still.')+(f' The processor is at {heat} °C.' if type(heat) is int and 10<heat<115 else '')

def battery():
    """None when this PC has no battery."""
    p=Power()
    if not c.windll.kernel32.GetSystemPowerStatus(c.byref(p)) or p.flags in (128,255) or p.percent>100:return None
    return dict(percent=p.percent,charging=bool(p.flags&8),plugged=p.plugged==1,minutes=p.seconds//60 if p.seconds not in (0,0xFFFFFFFF) else None)

def png(width,height,pixels):
    """Encode top-down BGRX pixels without another library."""
    rgb=bytearray(width*height*3)
    rgb[0::3],rgb[1::3],rgb[2::3]=pixels[2::4],pixels[1::4],pixels[0::4]
    line=width*3
    raw=b''.join(b'\0'+rgb[y*line:(y+1)*line] for y in range(height))
    def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(raw,1))+chunk(b'IEND',b'')

def capture():
    """All monitors at full resolution, as (width, height, BGRX bytes)."""
    u,g=c.windll.user32,c.windll.gdi32
    H=c.c_void_p
    for call in (u.GetDC,g.CreateCompatibleDC,g.CreateCompatibleBitmap,g.SelectObject):call.restype=H
    # Without this, Windows hands out a smaller, blurred picture on a scaled display.
    u.SetThreadDpiAwarenessContext.restype=H
    before=u.SetThreadDpiAwarenessContext(H(-4))
    screen=memory=bitmap=None
    try:
        x,y,w,h=[u.GetSystemMetrics(n) for n in (76,77,78,79)]
        screen=u.GetDC(None)
        memory=g.CreateCompatibleDC(H(screen))
        bitmap=g.CreateCompatibleBitmap(H(screen),w,h)
        if not (w and h and screen and memory and bitmap):raise OSError()
        g.SelectObject(H(memory),H(bitmap))
        if not g.BitBlt(H(memory),0,0,w,h,H(screen),x,y,0x40CC0020):raise OSError()
        header=struct.pack('<IiiHHIIiiII',40,w,-h,1,32,0,0,0,0,0,0)
        pixels=c.create_string_buffer(w*h*4)
        if g.GetDIBits(H(memory),H(bitmap),0,h,pixels,header,0)!=h:raise OSError()
        return w,h,pixels.raw
    finally:
        if bitmap:g.DeleteObject(H(bitmap))
        if memory:g.DeleteDC(H(memory))
        if screen:u.ReleaseDC(None,H(screen))
        if before:u.SetThreadDpiAwarenessContext(H(before))

def screenshot(folder=None):
    """Save the whole screen. NEXUS steps aside first, so the picture shows what is behind it."""
    folder=folder or Path.home()/'Pictures'/'Screenshots'
    panel=panels.foreground_panel()
    aside=bool(panel) and panels.hide(panel)
    try:
        if aside:time.sleep(.35)
        width,height,pixels=capture()
    finally:
        if aside:tasks.act(panel['id'],'focus',panel['hw'])
    folder.mkdir(parents=True,exist_ok=True)
    name=datetime.now().strftime('NEXUS %Y-%m-%d %H.%M.%S')
    data=png(width,height,pixels)
    for extra in ('',*(f' ({n})' for n in range(2,30))):
        # Two pictures in one second both stay.
        path=folder/(name+extra+'.png')
        try:
            with path.open('xb') as out:out.write(data)
            return path
        except FileExistsError:continue
    raise OSError('Too many screenshots at once.')
