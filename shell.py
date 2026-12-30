"""PowerShell for NYX. Windows' own parser takes a command apart. Known reading commands run at once, everything else asks,
and a few kinds never run. The output stays on this PC."""
import base64,json,os,re,subprocess,threading,time
import nyx
from dataclasses import dataclass
from pathlib import Path

SECONDS,LONGEST,OUTPUT=30,1000,12000
_common={'erroraction','ea'}
def _p(*names):return _common|{n.casefold() for n in names}
# Every command here only reads, with exactly these parameters. A short form or any other parameter asks.
READING={k.casefold():v for k,v in {
    'Get-ChildItem':_p('Path','LiteralPath','Recurse','Filter','Include','Exclude','File','Directory','Force','Depth','Name','Hidden'),
    'Get-Item':_p('Path','LiteralPath','Force'),'Get-ItemProperty':_p('Path','LiteralPath','Name'),'Test-Path':_p('Path','LiteralPath','PathType'),
    'Get-Content':_p('Path','LiteralPath','TotalCount','Head','First','Tail','Encoding','Raw'),'Select-String':_p('Path','LiteralPath','Pattern','SimpleMatch','CaseSensitive','List','Context'),
    'Measure-Object':_p('Property','Sum','Average','Maximum','Minimum','Line','Word','Character'),'Sort-Object':_p('Property','Descending','Unique'),
    'Select-Object':_p('Property','First','Last','Skip','Unique','ExpandProperty'),'Group-Object':_p('Property','NoElement'),
    'Where-Object':_p('Property','Value','EQ','NE','GT','GE','LT','LE','Like','NotLike','Match','NotMatch','Contains','NotContains'),
    'Format-Table':_p('Property','AutoSize','Wrap'),'Format-List':_p('Property'),'Out-String':_p('Width'),
    'Get-Process':_p('Name','Id'),'Get-Service':_p('Name','DisplayName'),'Get-Date':_p('Format'),'Get-Volume':_p('DriveLetter'),'Get-Disk':_p(),'Get-PhysicalDisk':_p(),
    'Get-PSDrive':_p('Name','PSProvider'),'Get-NetAdapter':_p('Name'),'Get-NetIPAddress':_p('AddressFamily','InterfaceAlias'),'Get-NetIPConfiguration':_p(),
    'Get-ComputerInfo':_p('Property'),'Get-HotFix':_p(),'Get-FileHash':_p('Path','LiteralPath','Algorithm'),'Get-WinEvent':_p('LogName','MaxEvents'),
    'Get-ScheduledTask':_p('TaskName','TaskPath'),'Get-Printer':_p('Name'),'Get-CimInstance':_p('ClassName','Property'),'Get-Location':_p(),'Get-AppxPackage':_p('Name'),
    'ForEach-Object':_p(),'ConvertTo-Json':_p('Depth','Compress'),'ConvertTo-Csv':_p('NoTypeInformation'),'Format-Wide':_p('Property','Column'),'Get-Unique':_p(),'Out-Null':_p(),
    'Get-NetTCPConnection':_p('State','LocalPort','RemotePort','OwningProcess'),'Get-NetUDPEndpoint':_p('LocalPort','OwningProcess'),'Get-PnpDevice':_p('Class','Status','FriendlyName','PresentOnly'),
    'Get-TimeZone':_p(),'Get-Culture':_p(),'Get-Uptime':_p(),'Get-Command':_p('Name'),'Get-MpComputerStatus':_p(),'Get-MpPreference':_p(),'Get-MpThreatDetection':_p(),'Get-NetFirewallProfile':_p('Name'),'Get-NetConnectionProfile':_p(),'Get-NetAdapterStatistics':_p('Name')}.items()}
ALIASES=dict(gps='get-process',ps='get-process',gsv='get-service',gci='get-childitem',ls='get-childitem',dir='get-childitem',gc='get-content',cat='get-content',type='get-content',gi='get-item',gp='get-itemproperty',sls='select-string',gcim='get-ciminstance',
    select='select-object',where='where-object',sort='sort-object',group='group-object',measure='measure-object',foreach='foreach-object',ft='format-table',fl='format-list',fw='format-wide',date='get-date',pwd='get-location',**{'?':'where-object','%':'foreach-object'})
# A small calculation such as { $_.WorkingSet64/1MB } only reads. It may stand in these commands or alone, never where a path or a class is chosen.
SHAPES={'where-object','foreach-object','select-object','sort-object','group-object','measure-object','format-table','format-list','format-wide'}
SUMS={'ScriptBlockExpressionAst','ScriptBlockAst','NamedBlockAst','CommandExpressionAst','BinaryExpressionAst','UnaryExpressionAst','MemberExpressionAst','InvokeMemberExpressionAst','HashtableAst','TypeExpressionAst','ConvertExpressionAst','TypeConstraintAst','SubExpressionAst','StatementBlockAst','ParenExpressionAst','IndexExpressionAst','ArrayExpressionAst'}
TYPES={'[math]','[int]','[int64]','[long]','[double]','[decimal]','[string]','[datetime]','[timespan]','[bool]'}
METHODS={'round','floor','ceiling','truncate','max','min','abs','tostring','trim','trimstart','trimend','tolower','toupper','split','substring','contains','startswith','endswith','indexof','adddays','addhours','addminutes','padleft','padright'}
# These take a path from the pipeline, so nothing calculated may come before them.
PATHS={'get-childitem','get-item','get-itemproperty','test-path','get-content','select-string','get-filehash'}
PARTS={'ScriptBlockAst','NamedBlockAst','PipelineAst','CommandAst','StringConstantExpressionAst','ConstantExpressionAst','CommandParameterAst','ArrayLiteralAst','VariableExpressionAst','ExpandableStringExpressionAst'}
VARIABLES={'_','psitem','true','false','null','env:userprofile','env:username','env:computername','env:temp','env:localappdata','env:appdata','env:programfiles','env:systemroot','home'}
CLASSES={'win32_operatingsystem','win32_computersystem','win32_processor','win32_physicalmemory','win32_diskdrive','win32_logicaldisk','win32_videocontroller','win32_battery','win32_bios','win32_baseboard','win32_desktopmonitor','win32_networkadapter','win32_startupcommand'}
PRIVATE=re.compile(r'\.env\b|\.ssh|\.pem|\.pfx|\.kdbx|\.key\b|api[-_ ]?key|password|passwort|credential|secret|token|cookies|login data|wallet|id_rsa|\\nexus05\\|history\.txt|web data|environmentvariables',re.I)
# These never run, not even with a card.
NEVER=[(re.compile(p,re.I),why) for p,why in (
    (r'\b(?:iex|invoke-expression|invoke-command|icm|start-job|register-\w+|add-type|new-object|start-bitstransfer|mshta|rundll32|regsvr32|wscript|cscript|certutil|bitsadmin)\b','it can start other code that no card shows'),
    (r'(?:^|[;|&(\s])(?:powershell|pwsh|cmd|bash|wsl|python|node)(?:\.exe)?(?=\s|$)','it starts another command line inside this one'),
    (r'-e(?:nc|ncodedcommand)?\s+[A-Za-z0-9+/=]{16}|frombase64string|\[system\.convert\]|\[scriptblock\]|\[(?:system\.)?reflection','it hides what it does'),
    (r'(?<!get-)mppreference|advfirewall(?!\s+(?:show|\w+\s+show)\b)|(?<!get-)netfirewall|set-executionpolicy|(?<![-\w])disable-\w|(?<!get-)bitlocker|manage-bde(?!\s+-status\b)|\bsc(?:\.exe)?\s+(?:stop|delete|config)|windefend|tamper|\buac\b|enablelua','it turns off protection of this PC'),
    (r'\b(?:format-volume|clear-disk|initialize-disk|remove-partition|diskpart|bcdedit|vssadmin|cipher\s+/w|reagentc|format\s+[a-z]:)','it can destroy a whole drive'),
    (r'\b(?:get-credential|convertfrom-securestring|cmdkey|vaultcmd|mimikatz|sekurlsa|export-pfxcertificate|unprotect)\b|\\sam\b|ntds\.dit|netsh\s+wlan\s+show','it reads passwords'),
    (r'\b(?:shutdown(?:\.exe)?\s+[/-]|stop-computer|restart-computer)','NYX has its own way to do that. Say "shut down my pc", so that "cancel" can still stop it'),
    (r'-verb\s+runas|\brunas\b','it asks for administrator rights'),
    (r'\b(?:remove-item|ri|rm|rmdir|rd|del|erase|move-item|clear-content|clear-item)\b[^;|]*?(?:\s|["\'=])(?:[a-z]:[\\/]?["\']?(?=\s|$|\*|,)|[a-z]:[\\/](?:windows|program files|programdata|users["\'\\/]*(?=\s|$|\*))|\$env:(?:systemroot|windir|systemdrive|programfiles|programdata)|(?:\$home|\$env:userprofile|~)["\'\\/]*(?=\s|$|\*))','it would destroy Windows or your whole user folder'),
    (r'\b(?:stop-process|spps|kill|taskkill)\b.*\b(?:csrss|lsass|wininit|winlogon|smss|services|svchost|dwm|system|msmpeng)\b','Windows would crash or lose its protection'),
    (r'\b(?:stop-process|spps|kill|taskkill)\b.*\b(?:python|pythonw|msedge)\b','it would end NEXUS itself'),
    (r'-method\s+["\']?(?:post|put|patch|delete)|-infile\b|\bsend-mailmessage\b|\bnew-psdrive\b|\bnet\s+use\b','it sends things away from this PC'),
    (r'\bnet\s+user\b|localuser|localgroup','it changes who can sign in'))]

@dataclass(frozen=True)
class Checked:
    command:str
    level:str           # 'read' runs at once, 'ask' needs a card
    why:str=''

PARSE='''$ProgressPreference='SilentlyContinue';[Console]::InputEncoding=[Text.Encoding]::UTF8;[Console]::OutputEncoding=[Text.Encoding]::UTF8
$c=[Console]::In.ReadToEnd();$e=$null;$t=$null;$a=[Management.Automation.Language.Parser]::ParseInput($c,[ref]$t,[ref]$e)
$n=@($a.FindAll({$true},$true)|ForEach-Object{$x=$_;$k=$x.GetType().Name;$o=@{k=$k;t=[string]$x.Extent.Text}
$p=$x.Parent;while($p -and -not ($p -is [Management.Automation.Language.CommandAst]) -and -not ($p -is [Management.Automation.Language.ScriptBlockExpressionAst])){$p=$p.Parent}
if($p -is [Management.Automation.Language.CommandAst]){$o.a=[string]$p.GetCommandName()}
$q=$x.Parent;while($q -and -not ($q -is [Management.Automation.Language.ScriptBlockExpressionAst])){$q=$q.Parent};$o.b=[bool]$q
if($x -is [Management.Automation.Language.MemberExpressionAst]){$o.m=if($x.Member -is [Management.Automation.Language.StringConstantExpressionAst]){$x.Member.Value}else{''}}
if($k -eq 'CommandAst'){$o.n=[string]$x.GetCommandName();$o.o=[string]$x.InvocationOperator;$o.r=$x.Redirections.Count}
if($k -eq 'CommandParameterAst'){$o.n=$x.ParameterName;$o.c=[string]$x.Parent.GetCommandName()}
if($k -eq 'StringConstantExpressionAst'){$o.v=$x.Value;$o.c=if($x.Parent -is [Management.Automation.Language.CommandAst]){[string]$x.Parent.GetCommandName()}else{''}}
if($k -eq 'VariableExpressionAst'){$o.v=[string]$x.VariablePath.UserPath;$o.s=$x.Splatted}
$o})
@{errors=$e.Count;nodes=$n}|ConvertTo-Json -Depth 4 -Compress'''
# The very text that was checked is what runs.
RUN='''$ProgressPreference='SilentlyContinue';[Console]::InputEncoding=[Text.Encoding]::UTF8;[Console]::OutputEncoding=[Text.Encoding]::UTF8
$c=[Console]::In.ReadToEnd();try{& ([scriptblock]::Create($c)) 2>&1|Out-String -Width 160}catch{'Error: '+$_.Exception.Message;exit 1}'''

def start(script):
    exe=Path(os.environ.get('SystemRoot','C:/Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    return subprocess.Popen([str(exe),'-NoProfile','-NonInteractive','-NoLogo','-ExecutionPolicy','Restricted','-EncodedCommand',base64.b64encode(script.encode('utf-16-le')).decode()],
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,cwd=str(Path.home()),env=nyx.plain_env(),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))

def parse(command):
    """What PowerShell itself sees in this text. Nothing runs."""
    process=start(PARSE)
    try:out,_=process.communicate(command.encode('utf8'),timeout=10)
    except subprocess.TimeoutExpired:
        end(process)
        raise ValueError('PowerShell did not answer.') from None
    try:data=json.loads(out)
    except ValueError:raise ValueError('PowerShell could not read that command.') from None
    nodes=data.get('nodes') or []
    return data.get('errors',1),nodes if isinstance(nodes,list) else [nodes]

def full_name(name):
    name=(name or '').casefold()
    return ALIASES.get(name,name)
def allowed_part(command,part):
    """A parameter from the list, or a clear beginning of exactly one of them, such as -Desc."""
    known,part=READING.get(command,()),part.casefold()
    return part in known or len(part)>=3 and sum(k.startswith(part) for k in known)==1
def judge(nodes):
    """Why this is more than plain reading, or '' when it is not."""
    if not nodes:return 'it contains a script'
    summed,own=False,set()
    for i,n in enumerate(nodes):
        kind,owner=n.get('k'),full_name(n.get('a'))
        if kind=='AssignmentStatementAst':
            # "$f = Get-ChildItem x; $f.Count": a short name of its own, never one that steers PowerShell.
            m=re.match(r'\$([a-z]\w{0,15})\s*=(?!=)',n['t'],re.I)
            if not m or n.get('b') or owner or re.search(r'preference|^(?:input|args|home|host|ofs|this|error|matches|profile|pshome|pwd|shellid|true|false|null|psitem)$|default',m[1],re.I):return 'it contains a variable'
            own.add(m[1].casefold())
            continue
        if kind=='VariableExpressionAst' and not n.get('s') and (n.get('v') or '').casefold() in own:
            if nodes[i-1].get('k')=='AssignmentStatementAst':continue
            if owner and owner not in SHAPES or owner=='foreach-object':return 'it calculates what '+str(n.get('a'))+' gets'
            summed=True
            continue
        # The first two are the command itself, not a block inside it.
        if i>1 and kind in SUMS:
            if owner and owner not in SHAPES:return 'it calculates what '+str(n.get('a'))+' gets'
            if kind in ('ScriptBlockExpressionAst','HashtableAst') and not owner:return 'it contains a script'
            if kind in ('MemberExpressionAst','InvokeMemberExpressionAst') and not n.get('m'):return 'it contains a hidden name'
            if kind=='InvokeMemberExpressionAst' and n['m'].casefold() not in METHODS:return 'it contains a program call'
            if kind in ('TypeExpressionAst','TypeConstraintAst') and re.sub(r'\s|system\.','',n['t'].casefold()) not in TYPES:return 'it uses '+n['t'][:40]
            if kind=='UnaryExpressionAst' and re.search(r'\+\+|--',n['t']):return 'it changes a value'
            summed=True
            continue
        # "ForEach-Object Delete" would call that method on everything.
        if owner=='foreach-object' and full_name(n.get('v'))!='foreach-object' and kind!='CommandAst':return 'it calls something on every result'
        if kind not in PARTS and i>1:
            return 'it contains '+{'FileRedirectionAst':'writing to a file','AssignmentStatementAst':'a variable'}.get(kind,'something I do not know')
        if kind=='CommandAst':
            name=full_name(n.get('n'))
            if name not in READING:return (n.get('n') or 'one part')+' is not on my list of reading commands'
            if n.get('o') not in ('Unknown',None) or n.get('r'):return 'it starts a command in an unusual way'
            if n.get('b'):return 'it starts a command inside a script'
            if summed and name in PATHS:return 'it calculates what '+n['n']+' gets'
        elif kind=='CommandParameterAst' and not allowed_part(full_name(n.get('c')),n.get('n') or ''):return '-'+str(n.get('n'))+' is not a part I know for '+str(n.get('c'))
        elif kind=='VariableExpressionAst' and ((n.get('v') or '').casefold() not in VARIABLES or n.get('s')):return 'it uses the variable $'+str(n.get('v'))
        elif kind in ('StringConstantExpressionAst','ExpandableStringExpressionAst'):
            # Parts inside a text such as "$(...)" are judged as parts of their own.
            value=re.sub(r'\[(?:math|datetime|timespan)\]::','',n.get('v') or (n.get('t') or '').strip('"'),flags=re.I)
            if value.startswith(('\\\\','//')) or '::' in value:return 'it reaches another computer or an unusual place'
            if re.match(r'(?![a-z]:)\w{2,}:',value,re.I):return 'it reads '+value.split(':')[0]+':, not files'
    classes=[(n.get('v') or '').casefold() for n in nodes if n.get('k')=='StringConstantExpressionAst' and full_name(n.get('c'))=='get-ciminstance']
    if classes and any(v not in CLASSES|{'get-ciminstance','gcim','silentlycontinue','ignore','stop','continue'} for v in classes):return 'that Windows class is not on my list'
    return ''

def check(command):
    """Refuse, ask or read. Refusals raise."""
    command=command.strip() if isinstance(command,str) else ''
    if not command or len(command)>LONGEST or any(ord(ch)<32 and ch not in '\n\t' or ch in '\u2028\u2029\u202e\u202d\u200b' for ch in command):raise ValueError('Use one PowerShell command of up to 1000 characters.')
    # Quotes and backticks can split a word, so look at the text without them as well.
    for text in (command,re.sub(r'[`\'"^+]','',command)):
        for pattern,why in NEVER:
            if pattern.search(text):raise ValueError('I will not run that, because '+why+'.')
    errors,nodes=parse(command)
    if errors:raise ValueError('That is no complete PowerShell command.')
    why=judge(nodes)
    if not why and PRIVATE.search(command):why='it may show something secret'
    return Checked(command,'ask' if why else 'read',why)

WHAT=((r'\b(?:stop-process|kill|taskkill|stop-service)\b','ends programs, unsaved work in them is lost'),(r'\b(?:remove-|clear-|ri\b|rm\b|del\b|rd\b)','deletes for good, without the Recycle Bin'),(r'\b(?:move-|rename-|copy-)','moves or copies files'),
      (r'\b(?:set-|new-|add-|out-file|enable-|reg\b)|>','writes or changes something'),(r'\b(?:start-|restart-)','starts something'),(r'\b(?:invoke-web|invoke-rest|curl|wget|iwr|irm|test-connection|resolve-dns)','goes to the internet'))
def effect(command):
    """What a command can do to him, in plain words, for the card."""
    found=[words for pattern,words in WHAT if re.search(pattern,command,re.I)]
    return 'It '+' and '.join(found)+'.' if found else 'It should only read, but I can not be sure.'

def end(process):
    """End PowerShell and everything it started."""
    if process.poll() is not None:return
    try:subprocess.run([str(Path(os.environ.get('SystemRoot','C:/Windows'))/'System32'/'taskkill.exe'),'/T','/F','/PID',str(process.pid)],capture_output=True,timeout=8,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except (OSError,subprocess.SubprocessError):pass
    if process.poll() is None:process.kill()

def run(checked,stopped=lambda:False,seconds=SECONDS):
    """Run exactly the checked text with ordinary rights. Returns (output, note)."""
    process=start(RUN)
    kept,size=[],0
    def read():
        nonlocal size
        while chunk:=process.stdout.read1(65536):
            size+=len(chunk)
            if size<=4*OUTPUT:kept.append(chunk)
            if size>8_000_000:return
    reader=threading.Thread(target=read,daemon=True)
    try:
        process.stdin.write(checked.command.encode('utf8'));process.stdin.close()
        reader.start()
        limit=time.monotonic()+seconds
        while reader.is_alive():
            if stopped():
                end(process)
                raise ValueError('Stopped. The command was ended.')
            if time.monotonic()>limit or size>8_000_000:
                end(process)
                break
            reader.join(.05)
        late=time.monotonic()>limit
    except OSError:raise ValueError('PowerShell could not start.') from None
    finally:end(process)
    text=b''.join(kept).decode('utf8','replace').replace('\r\n','\n')
    text='\n'.join(line.rstrip() for line in text.splitlines()).strip('\n')
    note='It took longer than '+str(seconds)+' seconds, so I ended it.' if late else ''
    if len(text)>OUTPUT:text,note=text[:OUTPUT],note or 'Only the beginning is shown.'
    return text or 'No output.',note
