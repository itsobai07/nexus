"""The Task Manager of NEXUS: what runs, what it uses, and ending it. Reading needs no rights and changes nothing.
Ending a program or changing a service always shows a card, and Windows asks itself when administrator rights are needed."""
import ctypes as c,os,re,struct,subprocess,threading,time
from pathlib import Path
import tasks

CRITICAL={'system','registry','memory compression','secure system','csrss','smss','wininit','winlogon','services','lsass','lsaiso','svchost','dwm','fontdrvhost','sihost','explorer','ctfmon','conhost','runtimebroker','taskhostw',
          'startmenuexperiencehost','shellexperiencehost','searchhost','textinputhost','applicationframehost','msmpeng','nissrv','securityhealthservice','securityhealthsystray','sechealthui','smartscreen','consent','audiodg','spoolsv','wudfhost','idle'}
_lock=threading.Lock()
_before,_at,_last,_cores=None,0,None,None
_facts={}               # (pid, birth): (path, his own)
_titles={}              # path: the name its maker gave it

def table():
    """Every process in one question to Windows, also those of other users, without opening one."""
    ask=c.windll.ntdll.NtQuerySystemInformation
    size=c.c_ulong(1<<20)
    for _ in range(6):
        data=c.create_string_buffer(size.value)
        status=ask(5,data,size.value,c.byref(size))
        if status>=0:break
        size.value+=1<<18
    else:raise OSError('process list')
    base,at,raw=c.addressof(data),0,data.raw
    while True:
        step,threads,private=struct.unpack_from('<IIq',raw,at)
        birth,user,system=struct.unpack_from('<qqq',raw,at+32)
        length,where=struct.unpack_from('<H6xQ',raw,at+56)
        pid,parent,_,session=struct.unpack_from('<QQII',raw,at+80)
        read,write=struct.unpack_from('<qq',raw,at+232)
        if pid:yield dict(pid=pid,parent=parent,birth=birth,exe=raw[where-base:where-base+length].decode('utf-16-le','replace') if where else 'System',session=session,time=user+system,mb=private/1048576,io=read+write,threads=threads)
        if not step:return
        at+=step

def cores():
    """Idle and whole time of every processor core."""
    n=os.cpu_count() or 1
    data=c.create_string_buffer(48*n)
    if c.windll.ntdll.NtQuerySystemInformation(8,data,48*n,None)<0:return []
    return [(idle,kernel+user) for idle,kernel,user in (struct.unpack_from('<qqq',data.raw,48*i) for i in range(n))]

def title(path):
    """The name of a program in the words of its maker, such as "Google Chrome"."""
    if path in _titles:return _titles[path]
    name=''
    try:
        v=c.windll.version;size=v.GetFileVersionInfoSizeW(path,None)
        if size:
            data=c.create_string_buffer(size);where,n=c.c_void_p(),c.c_uint()
            if v.GetFileVersionInfoW(path,0,size,data) and v.VerQueryValueW(data,'\\VarFileInfo\\Translation',c.byref(where),c.byref(n)) and n.value>=4:
                lang,page=struct.unpack('<HH',c.string_at(where,4))
                if v.VerQueryValueW(data,f'\\StringFileInfo\\{lang:04x}{page:04x}\\FileDescription',c.byref(where),c.byref(n)) and n.value:name=' '.join(c.wstring_at(where).split())[:60]
    except (OSError,ValueError):pass
    if len(_titles)>900:_titles.clear()
    _titles[path]=name
    return name

def facts(pid,birth):
    """Where the program is and whether it is his own. Asked once for each process."""
    known=_facts.get((pid,birth))
    if known:return known
    path,own='',False
    h=tasks.k.OpenProcess(0x1000,False,pid)
    if h:
        try:
            meta=tasks.identity(h)
            if meta and meta[0]==birth:path,own=str(meta[1]),bool(tasks.me) and tasks.owner(h)==tasks.me
        finally:tasks.k.CloseHandle(tasks.H(h))
    if len(_facts)>4000:_facts.clear()
    _facts[pid,birth]=(path,own)
    return path,own

def nexus(rows):
    """The processes NEXUS itself needs: this program, what started it, and the browser that shows the page."""
    import panels
    index={r['pid']:r for r in rows}
    mine,row={os.getpid()},index.get(os.getpid())
    while row and (row:=index.get(row['parent'])) and row['exe'].casefold() not in ('explorer.exe','services.exe') and row['pid'] not in mine:mine.add(row['pid'])
    page=panels.panel(tasks.apps())
    if page:
        exe=index.get(page['pid'],{}).get('exe')
        mine|={r['pid'] for r in rows if r['exe']==exe}
    return mine

short=lambda exe:re.sub(r'\.exe$','',exe,flags=re.I)
def why_not(row,mine):
    """Why this process stays, or ''."""
    if row['pid'] in mine:return 'NEXUS itself runs in it.'
    if short(row['exe']).casefold() in CRITICAL or row['session']==0:return 'Windows needs it.'
    if not facts(row['pid'],row['birth'])[1]:return 'It belongs to Windows or another user.'
    return ''

def connected():
    """How many open internet connections each process has."""
    import livemap
    found={}
    for family in (2,23):
        for state,address,_,pid in livemap.rows(livemap.table(family),family):
            if state==5 and not livemap.PRIVATE.match(address):found[pid]=found.get(pid,0)+1
    return found

def look():
    """One picture of everything, at most every second. Shares are measured between two pictures."""
    global _before,_at,_last,_cores
    with _lock:
        now=time.monotonic()
        if _last and now-_at<.9:return _last
        rows,seconds=list(table()),now-_at if _before else 0
        count=os.cpu_count() or 1
        old=_before or {}
        for r in rows:
            was=old.get((r['pid'],r['birth']))
            r['cpu']=round(min(100,max(0,(r['time']-was[0])/(seconds*1e5*count))),1) if was and seconds else 0
            r['disk']=max(0,round((r['io']-was[1])/seconds)) if was and seconds else 0
        _before={(r['pid'],r['birth']):(r['time'],r['io']) for r in rows}
        try:net=connected()
        except OSError:net={}
        windows={}
        for a in tasks.apps():
            if not str(a.get('title','')).startswith('NEXUS // '):windows.setdefault(a['pid'],[]).append(a)
        mine,groups=nexus(rows),{}
        for r in rows:
            path,_=facts(r['pid'],r['birth'])
            g=groups.setdefault(r['exe'].casefold(),dict(exe=short(r['exe']),name='',kind='windows',procs=[],keep='',hung=False,win='',admin=False))
            g['name']=g['name'] or (title(path) if path else '')
            own=windows.get(r['pid'],[])
            keep=why_not(r,mine)
            if own:g['kind'],g['win'],g['hung'],g['admin']='app',g['win'] or own[0]['id'],g['hung'] or any(a.get('hung') for a in own),g['admin'] or any(a.get('admin') for a in own)
            elif g['kind']!='app' and not keep.startswith(('Windows','It belongs')):g['kind']='back'
            g['keep']=g['keep'] or keep
            g['procs'].append(dict(pid=r['pid'],birth=str(r['birth']),cpu=r['cpu'],mb=round(r['mb'],1),disk=r['disk'],net=net.get(r['pid'],0),threads=r['threads'],path=path,title=own[0]['title'][:120] if own else '',keep=bool(keep)))
        for g in groups.values():
            # ChatGPT calls its program "Codex". Then the name of the file says more.
            plain=lambda t:re.sub(r'[\W_]','',t.casefold())
            words=re.findall(r'\w{3,}',re.sub(r'(?<=[a-z])(?=[A-Z])',' ',g['exe']).casefold())
            g['about']=g['name']
            if not g['name'] or not any(x in plain(g['name']) for x in words) and plain(g['name']) not in plain(g['exe']):g['name']=g['exe']
            g['procs'].sort(key=lambda p:-p['mb'])
            for k in ('cpu','mb','disk','net'):g[k]=round(sum(p[k] for p in g['procs']),1)
        fresh,load=cores(),[]
        if _cores and len(_cores)==len(fresh):load=[round(100*(1-(i-oi)/max(1,t-ot))) for (i,t),(oi,ot) in zip(fresh,_cores)]
        _cores=fresh
        _last=dict(groups=list(groups.values()),cores=[max(0,min(100,v)) for v in load],processes=len(rows),threads=sum(r['threads'] for r in rows),disk=sum(r['disk'] for r in rows),ready=bool(old))
        _at=now
        return _last

_card=(0,None)
def graphics():
    """The NVIDIA card. Not on battery, because the question alone wakes it up."""
    global _card
    import device
    if _card[0] and time.monotonic()-_card[0]<3:return _card[1]
    found,power=None,device.battery()
    tool=Path(os.environ.get('SystemRoot','C:/Windows'))/'System32'/'nvidia-smi.exe'
    if tool.is_file() and not (power and not power['plugged']):
        try:
            out=subprocess.run([str(tool),'--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=4,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout.splitlines()[0].split(', ')
            found=dict(name=out[0].replace('NVIDIA ','')[:40],load=int(out[1]),used=int(out[2]),size=int(out[3]),heat=int(out[4]))
        except (OSError,ValueError,IndexError,subprocess.SubprocessError):pass
    _card=(time.monotonic(),found)
    return found

# ---- Ending something
def find(label):
    """The programs he means, by the name of the file, the name of the maker or the number."""
    import catalog
    groups=look()['groups']
    if re.fullmatch(r'\d{1,7}',label):return [dict(g,procs=[p for p in g['procs'] if p['pid']==int(label)]) for g in groups if any(p['pid']==int(label) for p in g['procs'])]
    names={}
    for g in groups:
        for n in {g['exe'],g['name']}:names.setdefault(n,[]).append(g)
    exact=[g for n,l in names.items() if catalog.norm(n)==catalog.norm(label).removesuffix('.exe') for g in l]
    found=exact or [g for n in catalog.nearest(label,names) for g in names[n]]
    if not found:
        # The title of its window can say it too: "gigabyte" for GCC.
        import operations
        seen={w['pid'] for w in operations.window_matches(label) if not w.get('loose')}
        found=[g for g in groups if any(p['pid'] in seen for p in g['procs'])]
    return list({g['exe'].casefold():g for g in found}.values())

def card(value):
    """The checked processes and what the card says."""
    if not isinstance(value,list) or not 1<=len(value)<=200:raise ValueError('Choose what to end.')
    try:wanted={(int(p),int(b)) for p,b in value}
    except (TypeError,ValueError):raise ValueError('Choose what to end.') from None
    rows=list(table());mine=nexus(rows)
    chosen=[r for r in rows if (r['pid'],r['birth']) in wanted]
    if not chosen:raise ValueError('That is not running any more.')
    for r in chosen:
        why=why_not(r,mine)
        if why:raise ValueError(short(r['exe'])+' stays. '+why)
    names=list(dict.fromkeys((title(facts(r['pid'],r['birth'])[0]) or short(r['exe'])) for r in chosen))
    admin=any(a.get('admin') and any(a['pid']==r['pid'] for r in chosen) for a in tasks.apps())
    name=names[0] if len(names)==1 else str(len(names))+' programs'
    return (name,tuple((r['pid'],r['birth']) for r in chosen)),'End '+name+'?',dict(scope='Task Manager',button='End it',warning=True,
        explanation='It stops at once and can not ask you to save. What is not saved is lost.'+(' It runs as administrator, so Windows asks you once more. Press Yes there.' if admin else ''),
        rows=[dict(label=short(r['exe']),value=f"PID {r['pid']}, {r['mb']:.0f} MB") for r in sorted(chosen,key=lambda r:-r['mb'])[:12]]+([dict(label='and',value=str(len(chosen)-12)+' more')] if len(chosen)>12 else []))

def end(value):
    global _at
    name,wanted=value
    done,held,why=tasks.end_all(wanted)
    _at=0
    if held==0:return dict(message=name+' was already gone.')
    if done==held:return dict(message=name+' is ended'+(f', all {held} parts' if held>1 else '')+'. I checked, it no longer runs.')
    return dict(message=(f'{done} of {held} parts of {name} ended. ' if done else name+' is still running. ')+(why or 'Windows did not end it.'),failed=True)

# ---- Services
GUARD={'windefend','wdnissvc','wdnisdrv','wdfilter','sense','securityhealthservice','wscsvc','mpssvc','bfe','sgrmbroker','sgrmagent','eventlog','rpcss','rpceptmapper','dcomlaunch','samss','lsm','power','plugplay','profsvc','cryptsvc','schedule','winmgmt','trustedinstaller','keyiso','vaultsvc','usermanager','coremessagingregistrar','brokerinfrastructure','systemeventsbroker','gpsvc','staterepository','webthreatdefsvc'}
STARTS={0:'With Windows',1:'With Windows',2:'Automatic',3:'When needed',4:'Off'}
_services=(0,None)
def configured(manager,name):
    """How a service starts, its program and its description."""
    a=c.windll.advapi32
    a.OpenServiceW.restype=c.c_void_p
    h=a.OpenServiceW(c.c_void_p(manager),name,1)
    if not h:return dict(start='',path='',about='')
    try:
        data,need=c.create_string_buffer(8192),c.c_ulong()
        start,path,about='','',''
        if a.QueryServiceConfigW(c.c_void_p(h),data,8192,c.byref(need)):
            start=STARTS.get(struct.unpack_from('<I',data.raw,4)[0],'');where=struct.unpack_from('<Q',data.raw,16)[0];path=c.wstring_at(where) if where else ''
        if a.QueryServiceConfig2W(c.c_void_p(h),1,data,8192,c.byref(need)):
            where=struct.unpack_from('<Q',data.raw)[0];about=c.wstring_at(where) if where else ''
        return dict(start=start,path=path,about=' '.join(about.split())[:300])
    finally:a.CloseServiceHandle(c.c_void_p(h))

def services(fresh=False):
    global _services
    import monitor
    if not fresh and _services[1] and time.monotonic()-_services[0]<5:return _services[1]
    a=c.windll.advapi32
    a.OpenSCManagerW.restype=c.c_void_p
    manager=a.OpenSCManagerW(None,None,1)
    system=os.environ.get('SystemRoot','C:\\Windows').casefold()
    try:
        rows=[]
        for s in monitor.services():
            more=configured(manager,s['name']) if manager else dict(start='',path='',about='')
            path=more['path'].casefold().strip('"')
            rows.append(dict(s,start=more['start'],about=more['about'],other=bool(path) and not path.startswith((system,'\\systemroot','system32','%systemroot%')),keep=s['name'].casefold() in GUARD))
    finally:
        if manager:a.CloseServiceHandle(c.c_void_p(manager))
    _services=(time.monotonic(),rows)
    return rows

def service_named(label):
    import catalog
    label=catalog.norm(label).removesuffix(' service')
    rows=services(True)
    exact=[s for s in rows if label in (catalog.norm(s['name']),catalog.norm(s['display']))]
    near=[] if exact else catalog.nearest(label,{s['display']:s for s in rows})
    return exact or [s for s in rows if s['display'] in near]

DOES={'start':('Start','Running'),'stop':('Stop','Stopped'),'restart':('Restart','Running')}
def service_card(value):
    if not isinstance(value,(list,tuple)) or len(value)!=2 or value[0] not in DOES or not isinstance(value[1],str):raise ValueError('Choose a service.')
    what,name=value
    s=next((s for s in services(True) if s['name']==name),None)
    # The name goes into a command with administrator rights, so only a plain one that Windows itself lists is taken.
    if not s or not re.fullmatch(r'[\w .$-]{1,80}',name):raise ValueError('Windows has no such service.')
    if s['keep'] and what!='start':raise ValueError(s['display']+' stays. It protects Windows or Windows needs it.')
    if what=='start' and s['state']=='Running':raise ValueError(s['display']+' is running already.')
    if what=='stop' and s['state']=='Stopped':raise ValueError(s['display']+' is stopped already.')
    return (what,name,s['display']),DOES[what][0]+' '+s['display']+'?',dict(scope='Services',button=DOES[what][0],warning=what!='start',
        explanation='Windows asks you once more itself, for Windows PowerShell from Microsoft. Press Yes there.'+(' Programs that use this service can stop working until it runs again.' if what!='start' else ''),
        rows=[dict(label='Service',value=name),dict(label='Now',value=s['state']),*([dict(label='What it is for',value=s['about'])] if s['about'] else [])])

def change_service(value):
    what,name,display=value
    verb={'start':'Start-Service','stop':'Stop-Service','restart':'Restart-Service -Force'}[what]
    code=tasks.elevate('WindowsPowerShell\\v1.0\\powershell.exe',f"-NoProfile -NonInteractive -WindowStyle Hidden -Command {verb} -Name '{name}' -ErrorAction Stop")
    state=next((s['state'] for s in services(True) if s['name']==name),'gone')
    if code is None:return dict(message=tasks.NO+display+' is unchanged: '+state.lower()+'.',failed=True)
    ok=state==DOES[what][1] and not code
    return dict(message=display+(' is '+state.lower()+' now.' if ok else ' did not change as wanted. It is '+state.lower()+'.'),**({} if ok else dict(failed=True)))

def handle(b):
    """For the page. Only reading."""
    if not tasks.win:raise ValueError('The Task Manager needs Windows.')
    if b.get('part')=='services':return dict(services=services())
    seen=dict(look())
    if b.get('graphics') is True:seen['graphics']=graphics()
    return seen
