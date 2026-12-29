"""The fast lane: a Wi-Fi of the laptop itself, straight to the iPhone. The router is not in the way: every byte flies once instead of twice.
On 5 GHz it is many times faster, but most cards may only open that when the router is on 5 GHz too. Otherwise it is about twice as fast.
Windows makes this network (its mobile hotspot). It has a long random password, is only on while he wants it, and ends by itself when nobody uses it."""
import base64,ipaddress,json,os,re,secrets,socket,subprocess,threading,time
import nyx
_lock=threading.Lock();_seen=[0,dict(on=False,clients=0)];_desk=[None,''];_given={}
SCRIPT=r'''$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::UTF8
$q=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($env:NYX_LANE))|ConvertFrom-Json;$o=[ordered]@{on=$false;clients=0}
try{Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager,Windows.Networking.NetworkOperators,ContentType=WindowsRuntime];$null=[Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]
$all=[System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1}
$op=@($all|Where-Object{$_.IsGenericMethod -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0];$act=@($all|Where-Object{!$_.IsGenericMethod})[0]
function Wait($x,$t){$k=if($t){$op.MakeGenericMethod($t).Invoke($null,@($x))}else{$act.Invoke($null,@($x))};if(!$k.Wait(25000)){throw 'Windows needed too long.'};if($t){$k.Result}}
# The line that carries it: his own Wi-Fi or cable, never the VPN.
$p=@([Windows.Networking.Connectivity.NetworkInformation]::GetConnectionProfiles()|Where-Object{$_.GetNetworkConnectivityLevel() -eq 'InternetAccess' -and $_.NetworkAdapter.IanaInterfaceType -in 71,6})[0]
if(!$p){$p=[Windows.Networking.Connectivity.NetworkInformation]::GetInternetConnectionProfile()}
if(!$p){throw 'The laptop is in no network.'}
$m=[Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager]::CreateFromConnectionProfile($p);$res=[Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult]
if($q.do -eq 'on' -and $m.TetheringOperationalState -ne 'On'){
 # First 5 GHz. Many cards may only do that when the router is on 5 GHz too, then the ordinary band serves. Windows needs a pause between two tries.
 $done=$false;foreach($band in 'FiveGigahertz','Auto','TwoPointFourGigahertz','Auto'){if($q.slow -and $band -eq 'FiveGigahertz'){continue}
  $a=$m.GetCurrentAccessPointConfiguration();$a.Ssid=$q.name;$a.Passphrase=$q.pass;try{$a.Band=$band}catch{};Wait ($m.ConfigureAccessPointAsync($a)) $null;$r=Wait ($m.StartTetheringAsync()) $res;if($r.Status -eq 'Success'){$done=$true;$o.used=$band;break};Start-Sleep 4}
 if(!$done){throw "Windows did not start it ($($r.Status)). Is the Wi-Fi of the laptop on?"}}
if($q.do -eq 'off' -and $m.TetheringOperationalState -eq 'On'){$null=Wait ($m.StopTetheringAsync()) $res}
$o.on=$m.TetheringOperationalState -eq 'On'
# Its own address of the laptop there: 192.168.137.1, or one that Windows took by itself (169.254...) when its internet sharing is silent.
if($o.on){for($i=0;$i -lt 8;$i++){$n=@(Get-NetAdapter|Where-Object{$_.InterfaceType -eq 71 -and $_.Status -eq 'Up' -and [guid]$_.InterfaceGuid -ne $p.NetworkAdapter.NetworkAdapterId}|ForEach-Object{(Get-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue|Where-Object AddressState -eq 'Preferred').IPAddress}|Where-Object{$_});$o.ip=[string]$n[0];if($q.do -ne 'on' -or $o.ip -eq '192.168.137.1'){break};Start-Sleep 1}}
$o.clients=[int]$m.ClientCount;$o.name=$m.GetCurrentAccessPointConfiguration().Ssid;try{$o.band=[string]$m.GetCurrentAccessPointConfiguration().Band}catch{}
}catch{$o.failed=[string]$_.Exception.GetBaseException().Message}
[Console]::Write((ConvertTo-Json $o -Compress))'''
def _place():return nyx.DATA/'fastlane.json'
def key():
    """The name and password of this network. They stay the same, so the iPhone joins by itself the next time."""
    try:
        v=json.loads(_place().read_text(encoding='utf8'))
        if len(v['pass'])>=16:return v
    except (OSError,ValueError,KeyError,TypeError):pass
    signs='23456789ABCDEFGHJKMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz';v={'name':'NEXUS fast lane','pass':''.join(secrets.choice(signs) for _ in range(20))}
    nyx.DATA.mkdir(parents=True,exist_ok=True);_place().write_text(json.dumps(v),encoding='utf8');return v
def ask(do):
    k=key();env=dict(os.environ,NYX_LANE=base64.b64encode(json.dumps(dict(do=do,**k)).encode()).decode())
    try:r=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',base64.b64encode(SCRIPT.encode('utf-16-le')).decode()],capture_output=True,timeout=70,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout.decode('utf8','replace')
    except (OSError,subprocess.TimeoutExpired):raise ValueError('Windows did not answer about the fast lane.') from None
    try:v=json.loads(r[r.index('{'):])
    except ValueError:raise ValueError('Windows did not answer about the fast lane.') from None
    _seen[:]=time.monotonic(),dict(on=bool(v.get('on')) and v.get('name')==k['name'],clients=v.get('clients') or 0,ip=str(v.get('ip') or ''),band='5 GHz' if 'Five' in str(v.get('used') or v.get('band')) else '')
    hand_out(_seen[1]['ip'] if _seen[1]['on'] else '')
    if v.get('failed'):raise ValueError(re.sub(r'\s+',' ',str(v['failed']))[:180])
    return state()
def active():return _seen[1]['on']
def state():
    """What the window shows. While it is on, Windows is asked again now and then, beside the answer."""
    if _seen[1]['on'] and time.monotonic()-_seen[0]>20 and _lock.acquire(blocking=False):
        def look():
            try:ask('state')
            except ValueError:pass
            finally:_lock.release()
        _seen[0]=time.monotonic();threading.Thread(target=look,daemon=True).start()
    # Windows counts nobody while its own sharing is silent. Who got an address from NEXUS is in.
    k=key() if _seen[1]['on'] else {};return dict(_seen[1],clients=max(_seen[1]['clients'],sum(end>time.monotonic() for _,end in list(_given.values()))),**(dict(name=k['name'],code=f"WIFI:T:WPA;S:{k['name']};P:{k['pass']};;",password=k['pass']) if k else {}))
def switch(on):
    if not _lock.acquire(timeout=80):raise ValueError('One moment, Windows is still busy with it.')
    try:return ask('on' if on else 'off')
    finally:_lock.release()
def ours(mine,theirs):
    """Is this a device in the network of the laptop itself?"""
    if not active() or mine!=_seen[1].get('ip') or mine==theirs:return False
    try:return ipaddress.ip_address(theirs) in ipaddress.ip_network(mine+('/16' if mine.startswith('169.254.') else '/24'),strict=False)
    except ValueError:return False

# ---- The address for the iPhone. Internet sharing of Windows should hand it out, but on newer Windows it often stays silent, and then the
# iPhone waits forever. So NEXUS answers itself. It names no router and no DNS: the iPhone keeps its own internet.
LEASE=3600              # seconds. A phone asks again after half of it, an offer it never took is free again after a minute
def answer(d,mine,given):
    """The reply to one question for an address (DHCP), or None. given remembers for each device its last number and until when."""
    if len(d)<240 or d[0]!=1 or d[2]!=6 or d[236:240]!=b'\x63\x82\x53\x63':return None
    o,i={},240
    while i+1<len(d) and d[i]!=255:
        if not d[i]:i+=1;continue
        o[d[i]]=d[i+2:i+2+d[i+1]];i+=2+d[i+1]
    kind,me,who=o.get(53),socket.inet_aton(mine),d[28:34]
    if kind not in (b'\x01',b'\x03') or o.get(54,me)!=me:return None
    now=time.monotonic()
    for w in [w for w,(_,end) in given.items() if end<now]:given.pop(w)
    if who not in given:
        free=[n for n in range(2,60) if n!=me[3] and n not in [x for x,_ in given.values()]]
        if not free:return None
        given[who]=free[0],now+60
    his=me[:3]+bytes([given[who][0]]);wants=o.get(50) or d[12:16]
    say=2 if kind==b'\x01' else 5 if wants==his else 6      # an offer, a yes, or "that address is from another network, ask again"
    if say==5:given[who]=given[who][0],now+LEASE
    out=b'\x02'+d[1:3]+b'\0'+d[4:8]+b'\0\0'+d[10:12]+b'\0'*4+(his if say!=6 else b'\0'*4)+me+d[24:28]+d[28:44]+b'\0'*192+d[236:240]+bytes([53,1,say,54,4])+me
    return out+(bytes([51,4])+LEASE.to_bytes(4,'big')+bytes([1,4])+mask(mine) if say!=6 else b'')+b'\xff'
def hand_out(ip):
    """Answer in this network only, as long as it is there. When Windows does it itself, the door is taken and it stays that way."""
    if _desk[1]==ip:return
    old,_desk[:]=_desk[0],[None,'']
    if old:old.close()
    _given.clear()
    if not ip:return
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:s.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1);s.bind((ip,67))
    except OSError:s.close();return
    def run():
        while _desk[0] is s:
            try:
                r=answer(s.recvfrom(2000)[0],ip,_given)
                if r:s.sendto(r,('255.255.255.255',68))
            except OSError:time.sleep(.5)
    _desk[:]=s,ip;threading.Thread(target=run,daemon=True).start()
def mask(ip):return b'\xff\xff\0\0' if ip.startswith('169.254.') else b'\xff\xff\xff\0'
