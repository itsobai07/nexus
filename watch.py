"""What this PC talks to, and which programs need care. Everything is looked up on this PC: no address and no program name is sent anywhere."""
import bisect,ctypes as c,gzip,ipaddress,json,os,re,threading,time,urllib.request
from array import array
from pathlib import Path
import livemap,nyx,store,tasks

# ---- Who owns an internet address: the public list of iptoasn.com, renewed once a month and read here.
LIST='https://iptoasn.com/data/ip2asn-v4.tsv.gz'
WIDE=(('2a00:1450:','US','Google'),('2607:f8b0:','US','Google'),('2404:6800:','US','Google'),('2606:4700:','US','Cloudflare'),('2a06:98c','US','Cloudflare'),('2620:1ec:','US','Microsoft'),('2603:10','US','Microsoft'),('2a01:111:','US','Microsoft'),('2a03:2880:','US','Meta'),('2600:1f','US','Amazon'),('2a05:d0','US','Amazon'),('2a04:4e42:','US','Fastly'),('2620:149:','US','Apple'),('2001:67c:4e8:','GB','Telegram'))
BRAND=[(re.compile(p,re.I),n) for p,n in (('google','Google'),('cloudflare','Cloudflare'),('microsoft|msft','Microsoft'),('amazon|aws','Amazon'),('akamai|linode','Akamai'),('fastly','Fastly'),('facebook|meta platforms|whatsapp','Meta'),('^apple','Apple'),('telegram','Telegram'),('valve','Steam (Valve)'),('discord','Discord'),('github','GitHub'),('openai','OpenAI'),('anthropic','Anthropic'),('proton','Proton'),('epic games','Epic Games'),('riot games','Riot Games'),('oracle','Oracle'),('ovh','OVH'),('hetzner','Hetzner'),('digitalocean','DigitalOcean'),('spotify','Spotify'),('netflix','Netflix'),('anydesk|philandro','AnyDesk'),('datacamp|cdn77','CDN77'),('zscaler','Zscaler'),('tencent','Tencent'),('alibaba','Alibaba'))]
_owners=None
_loading=threading.Lock()
def _file(name):return nyx.DATA/'world'/name
def load():
    """Three small columns instead of half a million rows. False while the list is not here yet."""
    global _owners
    if _owners:return True
    if not _loading.acquire(blocking=False):return False
    try:
        path=_file('ip2asn-v4.tsv.gz')
        if not path.exists() or time.time()-path.stat().st_mtime>30*86400:
            try:
                with livemap._open(urllib.request.Request(LIST,headers={'User-Agent':livemap.AGENT}),timeout=60) as answer:raw=answer.read(40_000_000)
                if raw[:2]==b'\x1f\x8b':
                    path.parent.mkdir(parents=True,exist_ok=True);part=path.with_suffix('.part');part.write_bytes(raw);os.replace(part,path)
            except OSError:
                if not path.exists():return False
        start,who,names,ids=array('I'),array('I'),[('','')],{}
        with gzip.open(path,'rt',encoding='utf8',errors='replace') as f:
            for row in f:
                cells=row.rstrip('\n').split('\t')
                if len(cells)!=5:continue
                a,b,d,e=(int(x) for x in cells[0].split('.'))
                key=(cells[3],cells[4]) if cells[2]!='0' else ('','')
                i=ids.setdefault(key,len(names))
                if i==len(names):names.append(key)
                start.append(a<<24|b<<16|d<<8|e);who.append(i)
        _owners=(start,who,names)
        return True
    except (OSError,ValueError,EOFError):return False
    finally:_loading.release()
def brand(name):
    for rule,nice in BRAND:
        if rule.search(name):return nice
    name=re.sub(r'^[A-Z0-9_-]+(?:-AS\d*)?\s+-?\s*','',name) or name
    return re.sub(r',?\s*\b(?:LLC|L\.L\.C|INC|LTD|LIMITED|GMBH|B\.?V|S\.?A|CORP(?:ORATION)?|CO|AB|SAS|S\.?R\.?L|PTY|PLC)\b\.?','',name,flags=re.I).strip(' ,.-')[:34].title() or 'Unknown'
def owner(ip):
    """(country, company) of an address."""
    try:address=ipaddress.ip_address(ip)
    except ValueError:return '',''
    if address.version==6:return next(((land,name) for start,land,name in WIDE if str(address).startswith(start)),('',''))
    if not _owners:return '',''
    start,who,names=_owners
    i=bisect.bisect_right(start,int(address))-1
    land,name=names[who[i]] if i>=0 else ('','')
    return (land if len(land)==2 else ''),brand(name) if name else ''

# ---- Who made a program
_made={}
def maker(path):
    """(what it is, company, signed) from the file itself. signed is None when Windows cannot say."""
    try:key=(path,os.stat(path).st_mtime_ns)
    except OSError:return '','',None
    if key in _made:return _made[key]
    text={}
    try:
        v=c.windll.version;size=v.GetFileVersionInfoSizeW(path,None)
        if size:
            data=c.create_string_buffer(size);where,n=c.c_void_p(),c.c_uint()
            if v.GetFileVersionInfoW(path,0,size,data) and v.VerQueryValueW(data,'\\VarFileInfo\\Translation',c.byref(where),c.byref(n)) and n.value>=4:
                raw=c.string_at(where,4);code=f'{int.from_bytes(raw[:2],"little"):04x}{int.from_bytes(raw[2:],"little"):04x}'
                for field in ('FileDescription','CompanyName'):
                    if v.VerQueryValueW(data,f'\\StringFileInfo\\{code}\\{field}',c.byref(where),c.byref(n)) and n.value:text[field]=' '.join(c.wstring_at(where).split())[:60]
    except (OSError,ValueError):pass
    _made[key]=(text.get('FileDescription',''),text.get('CompanyName',''),signed(path))
    return _made[key]
class _File(c.Structure):_fields_=[('size',c.c_ulong),('path',c.c_wchar_p),('file',c.c_void_p),('subject',c.c_void_p)]
class _Trust(c.Structure):_fields_=[('size',c.c_ulong),('policy',c.c_void_p),('sip',c.c_void_p),('ui',c.c_ulong),('revoke',c.c_ulong),('choice',c.c_ulong),('file',c.POINTER(_File)),('state',c.c_ulong),('data',c.c_void_p),('url',c.c_wchar_p),('flags',c.c_ulong),('context',c.c_ulong),('settings',c.c_void_p)]
def signed(path):
    """Does Windows accept the signature inside this file? Nothing is asked on the internet."""
    action=(c.c_ubyte*16)(0x6b,0xc5,0xaa,0x00,0x44,0xcd,0xd0,0x11,0x8c,0xc2,0x00,0xc0,0x4f,0xc2,0x95,0xee)
    try:
        file=_File(c.sizeof(_File),path,None,None);job=_Trust(c.sizeof(_Trust),None,None,2,0,1,c.pointer(file),1,None,None,0x1000,0,None)
        f=c.windll.wintrust.WinVerifyTrust;f.argtypes=[c.c_void_p,c.c_void_p,c.c_void_p];f.restype=c.c_long
        answer=f(None,action,c.byref(job));job.state=2;f(None,action,c.byref(job))
        return answer==0
    except (OSError,AttributeError):return None

REMOTE=re.compile(r'anydesk|teamviewer|rustdesk|vnc|remoting|parsec|logmein|ammyy|screenconnect|supremo|radmin',re.I)
SHAKY=re.compile(r'\\(?:temp|tmp|downloads|public|\$recycle\.bin)\\',re.I)
DOORS={445:'Windows file sharing',139:'Windows file sharing',135:'Windows services',7680:'Windows updates between PCs',5040:'Windows devices',5357:'Finds printers and devices',902:'Virtual machines (VMware)',912:'Virtual machines (VMware)',7070:'Remote control',27036:'Steam streaming at home',27000:'License server',11434:'AI models (Ollama)',3389:'Remote desktop',22:'Remote login',5900:'Remote control',8080:'A web page or test server',80:'A web page',443:'A web page',1900:'Finds devices',5432:'Database',3306:'Database',6379:'Database',2179:'Virtual machines (Hyper-V)'}
def verdict(app):
    """Reasons to look closer, in plain words. level: look, note or fine."""
    why=[]
    if REMOTE.search(app['app']+' '+app['about']):why.append(('look','With this program other people can see or control your PC. Fine, if you installed it yourself.'))
    if app['signed'] is False and app['path']:
        if SHAKY.search(app['path']):why.append(('look','No maker signed it, and it runs from a folder for temporary files or downloads.'))
        else:why.append(('note','No maker signed this program. That is normal for small or self-made tools.'))
    if odd:=sorted({e['port'] for e in app['ends'] if not e['home'] and e['port'] in (22,23,445,3389,5900)}):why.append(('look','It opened a remote control line to the internet (port '+str(odd[0])+').'))
    if n:=sum(e['n'] for e in app['ends'] if e['port']==80 and not e['home']):why.append(('note',('One line is' if n==1 else str(n)+' lines are')+' without encryption. Often that is only an update check, but others in your network could read it.'))
    return dict(level='look' if any(l=='look' for l,_ in why) else 'note' if why else 'fine',why=[w for _,w in why])
def pc():
    if not tasks.win:raise ValueError('Windows only.')
    ready=load() if _owners or _file('ip2asn-v4.tsv.gz').exists() else (threading.Thread(target=load,daemon=True).start(),False)[1]
    apps,paths=livemap.connections(),{}
    import monitor
    for p in monitor.process_entries():
        name=re.sub(r'\.exe$','',p['name'],flags=re.I)
        if name in paths or all(a['app']!=name for a in apps):continue
        h=tasks.k.OpenProcess(0x1000,False,p['pid'])
        if h:
            try:
                meta=tasks.identity(h)
                if meta:paths[name]=str(meta[1])
            finally:tasks.k.CloseHandle(tasks.H(h))
    windows=os.path.normcase(os.environ.get('SystemRoot','C:\\Windows'))
    for a in apps:
        path=paths.get(a['app'],'')
        about,company,sign=maker(path) if path else ('','',None)
        if os.path.normcase(path).startswith(windows):sign,company=True,company or 'Microsoft'
        a.update(path=path,about=about,company=company or ('Microsoft' if not path else ''),signed=sign)
        for e in a['ends']:e['land'],e['who']=('','Your home') if e['home'] else owner(e['ip'])
        a.update(verdict(a))
    order=dict(look=0,note=1,fine=2)
    apps.sort(key=lambda a:(order[a['level']],-a['count']))
    return dict(apps=apps,doors=doors(),total=sum(a['count'] for a in apps),ready=ready,source='Windows on this PC, live. Owners of addresses: iptoasn.com, looked up on this PC',at=time.time())
def doors():
    """Programs that wait for others. Only what the home network could reach; the router stands in front of the internet."""
    try:open_=livemap.listening()
    except OSError:return []
    try:tries={g['port']:g['hits'] for g in livemap.gates()}
    except ValueError:tries={}
    out=[]
    for port,app in sorted(open_.items()):
        if port>=49152:continue
        remote=bool(REMOTE.search(app)) or port in (22,23,3389,5900)
        out.append(dict(port=port,app=app,what=DOORS.get(port,'Waits for other devices'),tries=tries.get(port,0),level='look' if remote or port==11434 else 'fine',
            why='Others can try to control your PC through it.' if remote else 'Everybody in your network can use your AI models, without a password.' if port==11434 else ''))
    return sorted(out,key=lambda d:(d['level']!='look',d['port']))
def brief(app=''):
    """The same facts as short text for NYX, so he answers at once instead of searching."""
    d=pc();rows=[]
    for a in d['apps']:
        if app and app.casefold() not in (a['app']+' '+a['about']).casefold():continue
        who={}
        for e in a['ends']:who[(e['who'] or 'unknown')+(' '+e['land'] if e['land'] else '')]=who.get((e['who'] or 'unknown')+(' '+e['land'] if e['land'] else ''),0)+e['n']
        rows.append(f"{a['app']} ({a['about'] or 'no description'}, by {a['company'] or 'unknown'}, {'signed' if a['signed'] else 'not signed' if a['signed'] is False else 'signature unknown'}): {a['count']} connections to "+', '.join(f'{k} {v}' for k,v in sorted(who.items(),key=lambda x:-x[1])[:6])+('. LOOK: '+' '.join(a['why']) if a['why'] else ''))
    if not app:rows.append('Open doors in the home network: '+(', '.join(f"{x['port']} {x['app']} ({x['what']})" for x in d['doors']) or 'none'))
    return '\n'.join(rows)[:4200] or 'That program has no connection right now.'

# ---- Programs that need an update, the dangerous ones first
_asking=threading.Lock()
def updates(fresh=False):
    """What winget says, kept for six hours. (when, rows); rows is None while the first answer is on its way."""
    path=_file('updates.json')
    try:saved=json.loads(path.read_text(encoding='utf8'));at,rows=float(saved['at']),saved['rows']
    except (OSError,ValueError,KeyError,TypeError):at,rows=0,None
    if fresh or time.time()-at>6*3600:
        def work():
            with _asking:
                try:
                    found=store.updates()
                    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(dict(at=time.time(),rows=found)),encoding='utf8')
                except (ValueError,OSError) as error:updates.error=str(error)
        if not _asking.locked():updates.error='';threading.Thread(target=work,daemon=True).start()
    return at,rows
updates.error=''
def updated(name):
    """This one is new now, so it is no weak spot any more. winget is asked again behind it."""
    at,rows=updates()
    if rows is not None:_file('updates.json').write_text(json.dumps(dict(at=at,rows=[r for r in rows if r['id']!=name])),encoding='utf8');updates(True)
def update_card(name):
    row=next((r for r in updates()[1] or [] if r['id']==name),None)
    if not row:raise ValueError('That update is not on the list any more. Check again.')
    return store.card(('update',row))
SELF=re.compile(r'^(?:windows|office|defender|chrome and edge)$',re.I)
def weak(fresh=False):
    """His programs: with a hole criminals use, with an update waiting, and how many are fine."""
    import catalog
    at,rows=updates(fresh)
    try:listed=livemap.holes()
    except ValueError:listed=dict(holes=[],total=0,at=0)
    mine=[h for h in listed['holes'] if h['here']]
    fits=lambda hole,name:re.match('(?:'+re.escape(hole['maker'].casefold())+r'\s+)?'+re.escape(hole['product'].casefold())+r'(?!\w)',name.casefold())
    out=[]
    for r in rows or []:
        hole=next((h for h in mine if not SELF.match(h['product']) and fits(h,r['name'])),None)
        out.append(dict(r,hole=hole,level='danger' if hole else 'update'))
    for h in mine:
        if not any(o['hole'] is h for o in out):out.append(dict(name=h['product'],id='',version='',new='',hole=h,level='self' if SELF.match(h['product']) else 'check'))
    order=dict(danger=0,check=1,self=2,update=3)
    out.sort(key=lambda o:(order[o['level']],o['name'].casefold()))
    try:total=len(catalog.apps())
    except Exception:total=0
    return dict(rows=out,asked=at,busy=rows is None and not updates.error or _asking.locked(),error=updates.error,total=total,known=listed['total'],source='winget on this PC and the list of holes criminals really use, by CISA',at=time.time())
def weak_brief():
    d=weak();return '\n'.join(f"{r['name']}: "+(f"installed {r['version']}, new {r['new']}" if r['new'] else 'updates itself' if r['level']=='self' else 'version unknown')+(f". HOLE USED BY CRIMINALS since {r['hole']['added']}: {r['hole']['about'][:160]}" if r['hole'] else '') for r in d['rows'])[:4200] or 'Everything is up to date.'
