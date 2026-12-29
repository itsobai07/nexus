"""The Wi-Fi guard: while it is on, the Wi-Fi stays on. Somebody switches it off, takes airplane mode, or puts the laptop into another network:
within seconds NEXUS switches it on again and goes back to his network. It ends only with his button, in NEXUS or on his paired iPhone.
It can not help when the laptop is switched off, closed, or when somebody with administrator rights takes the Wi-Fi card away."""
import ctypes as c,subprocess,threading,time
from ctypes import wintypes as w
import nyx,tasks

_lock=threading.Lock();_me=None         # the running guard: its end, the name of his network, how often it had to help
def on():return _me is not None
def facts():
    m=_me;return dict(on=bool(m),network=m['name'] if m else '',saved=m['saved'] if m else 0,home=m['home'] if m else None)
def _flag():return nyx.DATA/'wifi-guard'
def keep(value):
    """His choice outlives a restart of NEXUS."""
    if value:nyx.DATA.mkdir(parents=True,exist_ok=True);_flag().touch()
    else:_flag().unlink(missing_ok=True)

class Card:
    """The Wi-Fi card of this PC, asked over the interface of Windows itself. No program is started for it."""
    class _I(c.Structure):_fields_=[('id',c.c_ubyte*16),('desc',c.c_wchar*256),('state',w.DWORD)]
    class _P(c.Structure):_fields_=[('mode',w.DWORD),('profile',c.c_wchar_p),('ssid',c.c_void_p),('more',c.c_void_p),('kind',w.DWORD),('flags',w.DWORD)]
    def __init__(self):
        self.api=c.WinDLL('wlanapi');self.h=c.c_void_p();v=w.DWORD()
        if self.api.WlanOpenHandle(2,None,c.byref(v),c.byref(self.h)):raise ValueError('This PC has no Wi-Fi.')
    def close(self):self.api.WlanCloseHandle(self.h,None)
    def card(self):
        p=c.c_void_p()
        if self.api.WlanEnumInterfaces(self.h,None,c.byref(p)):return None
        try:
            n=w.DWORD.from_address(p.value).value;all_=(self._I*n).from_address(p.value+8) if n else []
            got=next((bytes(i.id) for i in all_ if i.state==1),None) or next((bytes(i.id) for i in all_),None);return (c.c_ubyte*16)(*got) if got else None
        finally:self.api.WlanFreeMemory(p)
    def ask(self,id_,what):
        n,d=w.DWORD(),c.c_void_p()
        if self.api.WlanQueryInterface(self.h,id_,what,None,c.byref(n),c.byref(d),None):return b''
        try:return c.string_at(d,n.value)
        finally:self.api.WlanFreeMemory(d)
    def state(self):
        """(is the radio on, the name of the saved network it is in or '')"""
        i=self.card()
        if not i:return None,''
        radio=self.ask(i,4);n=int.from_bytes(radio[:4],'little') if radio else 0;live=any(int.from_bytes(radio[8+12*k:12+12*k],'little')==1 for k in range(min(n,64))) if n else None
        at=self.ask(i,7);return live,at[8:520].decode('utf-16-le','ignore').split('\0')[0] if at[:4]==b'\1\0\0\0' else ''
    def switch_on(self):
        i=self.card();radio=self.ask(i,4) if i else b'';n=int.from_bytes(radio[:4],'little') if radio else 0;fine=False
        for k in range(min(n,64)):
            one=radio[4+12*k:8+12*k]+(1).to_bytes(4,'little')+radio[12+12*k:16+12*k];fine=not self.api.WlanSetInterface(self.h,i,4,12,one,None) or fine
        if not fine:radio_on()
    def join(self,name):
        i=self.card();return bool(i) and not self.api.WlanConnect(self.h,i,c.byref(self._P(0,name,None,None,1,0)),None)
    def paper(self,name):
        """How Windows remembers this network, its key still locked by Windows. So "forget this network" does not help anybody."""
        i,x=self.card(),c.c_void_p();flags,access=w.DWORD(0),w.DWORD()
        if not i or self.api.WlanGetProfile(self.h,i,c.c_wchar_p(name),None,c.byref(x),c.byref(flags),c.byref(access)):return ''
        try:return c.wstring_at(x.value)
        finally:self.api.WlanFreeMemory(x)
    def remember(self,paper):
        i,why=self.card(),w.DWORD();return bool(i and paper) and not self.api.WlanSetProfile(self.h,i,2,c.c_wchar_p(paper),None,True,None,c.byref(why))
RADIO=r'''Add-Type -AssemblyName System.Runtime.WindowsRuntime;$null=[Windows.Devices.Radios.Radio,Windows.System.Devices,ContentType=WindowsRuntime]
$as=@([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function W($x,$t){$k=$as.MakeGenericMethod($t).Invoke($null,@($x));$null=$k.Wait(8000);$k.Result}
$null=W ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus])
W ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])|?{$_.Kind -eq 'WiFi' -and $_.State -ne 'On'}|%{$null=W ($_.SetStateAsync('On')) ([Windows.Devices.Radios.RadioAccessStatus])}'''
def radio_on():
    try:subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',RADIO],capture_output=True,timeout=20,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except (OSError,subprocess.SubprocessError):pass

def start(card=None):
    """From now on the Wi-Fi stays as it is."""
    global _me
    with _lock:
        if _me:return facts()
        if not card and not tasks.win:raise ValueError('The Wi-Fi guard needs Windows.')
        k=card or Card();live,name=k.state()
        if live is None:k.close();raise ValueError('This PC has no Wi-Fi that Windows can switch.')
        if not name:k.close();raise ValueError('Connect the laptop to your Wi-Fi first. The guard holds exactly that network.')
        _me=dict(end=threading.Event(),name=name,saved=0,home=True);threading.Thread(target=watch,args=(_me,k,k.paper(name)),daemon=True).start()
    return facts()
def stop():
    global _me
    with _lock:m,_me=_me,None
    if m:m['end'].set()
    return facts()
def watch(me,card,paper):
    import errors
    wait,down=1,False
    try:
        while not me['end'].wait(wait):
            wait=1
            try:
                live,name=card.state();me['home']=live is not False and name==me['name']
                if me['home'] or live is None:down=False;continue
                if not down:
                    down=True;me['saved']+=1
                    import journal
                    journal.add(how='button',card='Wi-Fi guard',answer='the Wi-Fi was '+('switched off' if live is False else 'changed' if name else 'disconnected')+', it goes back')
                if live is False:card.switch_on();wait=2;continue
                # Not joined at once: forgotten in Windows, or not in reach. Then it is taught again and tried again, slower.
                if not card.join(me['name']):card.remember(paper)
                wait=5
            except OSError as e:errors.record('wifi guard',e);wait=5
    finally:card.close()
def begin():
    """With NEXUS, when he left it on. After a power cut the Wi-Fi may need minutes, so it waits for it."""
    def go():
        for _ in range(120):
            if on():return
            try:start();return
            except ValueError:time.sleep(5)
    if _flag().exists():threading.Thread(target=go,daemon=True).start()
def switch(value):
    r=start() if value else stop();keep(bool(value));return r
