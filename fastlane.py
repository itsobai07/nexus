"""The fast lane: a Wi-Fi of the laptop itself, straight to the iPhone. The router is not in the way: every byte flies once instead of twice.
On 5 GHz it is many times faster, but most cards may only open that when the router is on 5 GHz too. Otherwise it is about twice as fast.
Windows makes this network (its mobile hotspot). It has a long random password, is only on while he wants it, and ends by itself when nobody uses it."""
import base64,json,os,re,secrets,subprocess,threading,time
import nyx
HERE='192.168.137.1'            # Windows always takes this address for it
_lock=threading.Lock();_seen=[0,dict(on=False,clients=0)]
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
$o.on=$m.TetheringOperationalState -eq 'On';$o.clients=[int]$m.ClientCount;$o.name=$m.GetCurrentAccessPointConfiguration().Ssid;try{$o.band=[string]$m.GetCurrentAccessPointConfiguration().Band}catch{}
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
    _seen[:]=time.monotonic(),dict(on=bool(v.get('on')) and v.get('name')==k['name'],clients=v.get('clients') or 0,band='5 GHz' if 'Five' in str(v.get('used') or v.get('band')) else '')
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
    k=key() if _seen[1]['on'] else {};return dict(_seen[1],**(dict(name=k['name'],code=f"WIFI:T:WPA;S:{k['name']};P:{k['pass']};;",password=k['pass']) if k else {}))
def switch(on):
    if not _lock.acquire(timeout=80):raise ValueError('One moment, Windows is still busy with it.')
    try:return ask('on' if on else 'off')
    finally:_lock.release()
def ours(mine,theirs):
    """Is this a device in the network of the laptop itself?"""
    return active() and mine==HERE and theirs.startswith('192.168.137.') and theirs!=HERE
