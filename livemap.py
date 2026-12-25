"""Facts for the Live World. This PC's own connections stay here. The rest comes from a few fixed public sources, only while a scene is open, and nothing about him is sent."""
import ctypes as c,json,os,re,socket,struct,threading,time,urllib.error,urllib.parse,urllib.request,zlib
from pathlib import Path
import nyx,tasks

# name: address, seconds between two requests, largest answer
SOURCES=dict(
    ports=('https://isc.sans.edu/api/topports/records/12?json',5400,200000),
    attackers=('https://isc.sans.edu/api/sources/attacks/20?json',5400,200000),
    holes=('https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json',21600,6000000),
    victims=('https://api.ransomware.live/v2/recentvictims',3600,3000000),
    bots=('https://feodotracker.abuse.ch/downloads/ipblocklist.json',21600,3000000),
    london=('https://api.tfl.gov.uk/Place/Type/JamCam',21600,9000000),
    bandung=('https://pelindung.bandung.go.id:8443/api/cek',86400,2000000),
    delaware=('https://tmc.deldot.gov/json/videocamera.json',86400,2000000))
KEEP=('ports','attackers','holes','london','bandung','delaware','victims','bots')      # daily things survive a restart
AGENT='Mozilla/5.0 (compatible; personal desktop dashboard)'
_have,_locks={},{name:threading.Lock() for name in SOURCES}
def _file(name):return nyx.DATA/'world'/(name+'.json')

class SameHost(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,new):
        if urllib.parse.urlsplit(new)[:2]!=urllib.parse.urlsplit(req.full_url)[:2]:raise urllib.error.URLError('moved')
        return super().redirect_request(req,fp,code,msg,headers,new)
_open=urllib.request.build_opener(SameHost).open

def fetch(name):
    url,_,most=SOURCES[name]
    with _open(urllib.request.Request(url,headers={'User-Agent':AGENT,'Accept':'application/json','Accept-Encoding':'gzip'}),timeout=22) as answer:
        raw=answer.read(most+1)
        # Packed, a list of cameras is ten times smaller.
        if answer.headers.get('Content-Encoding')=='gzip':raw=zlib.decompressobj(31).decompress(raw,most+1)
    if len(raw)>most:raise ValueError('Too much data.')
    return json.loads(raw)

def kept(name):
    """What is here already, without asking the internet: when it came and the answer, or None."""
    if name not in _have and name in KEEP:
        try:
            saved=json.loads(_file(name).read_text(encoding='utf8'))
            _have[name]=(float(saved['at']),saved['data'])
        except (OSError,ValueError,KeyError,TypeError):pass
    return _have.get(name)
def source(name):
    """The newest answer and when it came. An older one is better than none, and says how old it is."""
    with _locks[name]:
        at,data=kept(name) or (0,None)
        if data is not None and 0<=time.time()-at<SOURCES[name][1]:return at,data
        try:
            data=fetch(name)
            at=time.time()
        except (OSError,ValueError,urllib.error.URLError):
            if data is None:raise ValueError('This source does not answer right now.') from None
            # Do not knock again at once.
            _have[name]=(time.time()-SOURCES[name][1]+45,data)
            return at,data
        _have[name]=(at,data)
        if name in KEEP:
            try:
                path=_file(name)
                path.parent.mkdir(parents=True,exist_ok=True)
                part=path.with_suffix('.part')
                part.write_text(json.dumps(dict(at=at,data=data)),encoding='utf8')
                os.replace(part,path)
            except OSError:pass
        return at,data

text=lambda v,limit=120:' '.join(str(v or '').split())[:limit]
def number(v,low=-1e12,high=1e12):return v if isinstance(v,(int,float)) and not isinstance(v,bool) and low<=v<=high else None

# ---- This PC. Windows itself lists its connections, without administrator rights.
STATES={2:'waiting',3:'opening',4:'opening',5:'open'}
def table(family):
    size=c.c_ulong(0)
    call=c.windll.iphlpapi.GetExtendedTcpTable
    call(None,c.byref(size),False,family,5,0)
    for _ in range(4):
        data=c.create_string_buffer(size.value+4096)
        size.value+=4096
        error=call(data,c.byref(size),False,family,5,0)
        if not error:return data.raw
        if error!=122:raise OSError(error)
    raise OSError(122)

def rows(raw,family):
    """(state, address, port, pid) of every row. The page shows only where to and how many."""
    wide=56 if family==23 else 24
    for i in range(struct.unpack_from('<I',raw)[0]):
        at=4+i*wide
        if family==23:
            address=socket.inet_ntop(socket.AF_INET6,raw[at+24:at+40]);port,state,pid=struct.unpack_from('>H',raw,at+44)[0],*struct.unpack_from('<II',raw,at+48)
        else:
            state,_,_,_,_,pid=struct.unpack_from('<6I',raw,at);address=socket.inet_ntoa(raw[at+12:at+16]);port=struct.unpack_from('>H',raw,at+16)[0]
        yield state,address,port,pid

def listening():
    """Port: program, for every door of this PC that others in the network could reach."""
    known,found=names(),{}
    for family in (2,23):
        raw=table(family)
        wide=56 if family==23 else 24
        for i in range(struct.unpack_from('<I',raw)[0]):
            at=4+i*wide
            if family==23:local,port,state,pid=socket.inet_ntop(socket.AF_INET6,raw[at:at+16]),*struct.unpack_from('>H',raw,at+20),*struct.unpack_from('<II',raw,at+48)
            else:state,pid,port,local=*struct.unpack_from('<I',raw,at),*struct.unpack_from('<I',raw,at+20),*struct.unpack_from('>H',raw,at+8),socket.inet_ntoa(raw[at+4:at+8])
            if state==2 and not re.match(r'127\.|::1$',local):found.setdefault(port,text(known.get(pid,'Windows'),60))
    return found

PRIVATE=re.compile(r'^(?:127\.|0\.0\.0\.0|::1$|::$|::ffff:127\.)')
HOME=re.compile(r'^(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.|169\.254\.|fe80:|f[cd])',re.I)
SERVICE={443:'secure web',80:'web, not encrypted',993:'mail',995:'mail',587:'mail',22:'remote login',3389:'remote desktop',5228:'Google messages',53:'names',853:'names',1194:'VPN',51820:'VPN',445:'file sharing'}
def names():
    import monitor
    return {p['pid']:re.sub(r'\.exe$','',p['name'],flags=re.I) for p in monitor.process_entries()}
def connections():
    known,apps,waiting=names(),{},0
    for family in (2,23):
        for state,address,port,pid in rows(table(family),family):
            if state==2 and not PRIVATE.match(address):waiting+=1
            if state not in (3,4,5) or PRIVATE.match(address):continue
            app=apps.setdefault(known.get(pid,'Windows'),{})
            key=(address,port)
            app[key]=app.get(key,0)+1
    found=[dict(app=text(name,60),count=sum(ends.values()),ends=[dict(ip=ip,port=port,n=n,home=bool(HOME.match(ip)),what=SERVICE.get(port,'port '+str(port))) for (ip,port),n in sorted(ends.items(),key=lambda e:-e[1])[:24]]) for name,ends in apps.items()]
    return sorted(found,key=lambda a:-a['count'])[:18]

# ---- What the internet's alarm sensors saw today
def gates():
    """The doors robots tried most today, as counted by alarm sensors around the world."""
    raw=source('ports')[1]
    found=[dict(port=p['targetport'],hits=int(p['records'])) for p in raw.values() if isinstance(p,dict) and number(p.get('targetport'),1,65535) and number(p.get('records'),1)]
    if not found:raise ValueError('This source sent nothing useful.')
    return found

def holes():
    """Weak spots that are really used by attackers. The ones that may be on this PC come first."""
    import catalog
    at,raw=source('holes')
    listed=sorted((v for v in raw.get('vulnerabilities',()) if isinstance(v,dict)),key=lambda v:str(v.get('dateAdded')),reverse=True)
    total=len(listed)
    try:mine=[a.name.casefold() for a in catalog.apps().values()]+['windows']
    except Exception:mine=None
    def here(v):
        # The name of the app has to begin with the product: "Office" is not in "LibreOffice", "Backup" of Acronis is not "Windows Backup".
        product,maker=text(v.get('product'),60).casefold(),text(v.get('vendorProject'),40).casefold()
        if not mine or len(product)<4 or product==maker:return False
        if product.startswith('chrom'):return any(n in ('google chrome','microsoft edge') for n in mine)
        return any(re.match('(?:'+re.escape(maker)+r'\s+)?'+re.escape(product)+r'(?!\w)',n) for n in mine)
    # One lock for each program, with its newest hole.
    once=set()
    listed=[dict(v,product='Chrome and Edge') if text(v.get('product'),60).casefold().startswith('chromium') and here(v) else v for v in listed[:400]]
    listed_once=[v for v in listed[:400] if not (key:=(text(v.get('vendorProject'),40),text(v.get('product'),60))) in once and not once.add(key)]
    recent=[dict(id=text(v.get('cveID'),24),maker=text(v.get('vendorProject'),40),product=text(v.get('product'),60),name=text(v.get('vulnerabilityName'),110),about=text(v.get('shortDescription'),420),do=text(v.get('requiredAction'),300),added=text(v.get('dateAdded'),10),ransom=v.get('knownRansomwareCampaignUse')=='Known',here=here(v)) for v in listed_once]
    first=[v for v in recent if v['here']][:6]
    return dict(holes=first+[v for v in recent if not v['here']][:26-len(first)],total=total,checked=mine is not None,day=text(raw.get('dateReleased'),10),at=at,source='CISA, the list of weak spots attackers really use')

# ---- Who is attacked. Real reports; names of the victims are left out, only country, kind of company and day are used.
PLACES=dict(AE=(24,54),AF=(33,66),AL=(41,20),AM=(40,45),AO=(-12.5,18.5),AR=(-34,-64),AT=(47.5,14),AU=(-25,134),AZ=(40.4,47.6),BA=(44,18),BD=(24,90),BE=(50.6,4.6),BG=(42.7,25.4),BH=(26,50.5),BO=(-17,-65),BR=(-10,-52),BW=(-22,24),BY=(53.5,28),CA=(56,-106),CD=(-3,23.6),CH=(46.8,8.2),CI=(7.5,-5.5),CL=(-33,-71),CM=(5.7,12.7),CN=(35,103),CO=(4,-73),CR=(9.9,-84),CU=(21.5,-79.5),CY=(35,33),CZ=(49.8,15.5),DE=(51,10.3),DK=(56,9.5),DO=(18.9,-70.5),DZ=(28,2.6),EC=(-1.5,-78.4),EE=(58.7,25.5),EG=(26.6,29.8),ES=(40.2,-3.6),ET=(8.6,39.6),FI=(63,26.3),FR=(46.6,2.4),GB=(53,-1.6),GE=(42.2,43.5),GH=(7.9,-1.2),GR=(39,22.6),GT=(15.7,-90.4),HK=(22.3,114.2),HN=(14.8,-86.6),HR=(45.1,16),HU=(47.2,19.4),ID=(-2.2,117.3),IE=(53.2,-8.1),IL=(31.4,35),IN=(22.9,79.6),IQ=(33,43.7),IR=(32.6,54.3),IS=(65,-18.6),IT=(42.8,12.1),JM=(18.1,-77.3),JO=(31.2,36.8),JP=(36.5,138),KE=(.6,37.8),KH=(12.7,104.9),KR=(36.4,127.8),KW=(29.3,47.6),KZ=(48.2,67.3),LA=(18.5,103.8),LB=(33.9,35.9),LK=(7.6,80.7),LT=(55.3,23.9),LU=(49.8,6.1),LV=(56.9,24.9),LY=(27,18),MA=(31.9,-6.3),MD=(47.2,28.5),MG=(-19.4,46.7),MK=(41.6,21.7),MM=(21.2,96.5),MN=(46.8,103),MT=(35.9,14.4),MU=(-20.3,57.6),MX=(23.9,-102.5),MY=(3.8,109.7),MZ=(-17.3,35.5),NA=(-22.1,17.2),NG=(9.6,8.1),NI=(12.8,-85),NL=(52.2,5.6),NO=(64.6,12.7),NP=(28.2,84),NZ=(-41.8,171.5),OM=(20.6,56.1),PA=(8.5,-80.1),PE=(-9.2,-74.4),PH=(11.8,122.9),PK=(29.9,69.3),PL=(52.1,19.4),PR=(18.2,-66.5),PS=(31.9,35.2),PT=(39.6,-8.5),PY=(-23.2,-58.4),QA=(25.3,51.2),RO=(45.9,25),RS=(44.2,20.8),RU=(58,56),RW=(-2,30),SA=(24.1,44.5),SC=(-4.7,55.5),SD=(16,30),SE=(62.8,16.7),SG=(1.35,103.8),SI=(46.1,14.8),SK=(48.7,19.5),SN=(14.4,-14.5),SV=(13.7,-88.9),SY=(35,38.5),TH=(15.1,101),TN=(34.1,9.6),TR=(39.1,35.2),TT=(10.5,-61.3),TW=(23.8,121),TZ=(-6.3,34.8),UA=(49,31.4),UG=(1.3,32.4),US=(39.5,-98.4),UY=(-32.8,-56),UZ=(41.8,63.1),VE=(7.1,-66.2),VN=(16.6,106.3),YE=(15.9,47.6),ZA=(-29,25.1),ZM=(-13.5,27.8),ZW=(-19,29.9))
def owners(rows):
    """In which country the loudest addresses are registered. Asked once for each address and kept."""
    path=_file('owners')
    try:known=json.loads(path.read_text(encoding='utf8'))
    except (OSError,ValueError):known={}
    asked=0
    for r in rows:
        ip=str(r.get('ip'))
        if ip in known or asked>=8 or not re.fullmatch(r'\d{1,3}(?:\.\d{1,3}){3}',ip):continue
        asked+=1
        try:
            with _open(urllib.request.Request('https://isc.sans.edu/api/ip/'+ip+'?json',headers={'User-Agent':AGENT}),timeout=9) as answer:known[ip]=text(json.loads(answer.read(100000)).get('ip',{}).get('ascountry'),2)
        except (OSError,ValueError,AttributeError,urllib.error.URLError):break
    if asked:
        try:path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(dict(list(known.items())[-400:])),encoding='utf8')
        except OSError:pass
    return known
def hits():
    from collections import Counter
    out=dict(targets=[],origins=[],days=0,at=0,total=0,source='')
    try:
        out['at'],rows=source('victims')
        rows=[r for r in rows if isinstance(r,dict)]
        by,kinds={},Counter()
        for r in rows:
            code=str(r.get('country') or '').upper()
            if code in PLACES:by.setdefault(code,[]).append(r)
            if r.get('activity') and r['activity'] not in ('Not Found','Other'):kinds[text(r['activity'],40)]+=1
        days=sorted(str(r.get('attackdate'))[:10] for r in rows if r.get('attackdate'))
        out.update(total=len(rows),since=days[0] if days else '',until=days[-1] if days else '',kinds=kinds.most_common(5))
        for code,l in sorted(by.items(),key=lambda e:-len(e[1])):
            lat,lon=PLACES[code];out['targets'].append(dict(code=code,n=len(l),lat=lat,lon=lon,kinds=[k for k,_ in Counter(text(r.get('activity'),40) for r in l if r.get('activity') not in (None,'','Not Found','Other')).most_common(3)],groups=[g for g,_ in Counter(text(r.get('group'),30) for r in l).most_common(3)]))
    except ValueError:pass
    try:
        from_,loud=Counter(),source('attackers')[1]
        known=owners(loud)
        for r in loud:
            code=known.get(str(r.get('ip')),'')
            if code in PLACES:from_[code]+=number(r.get('attacks'),0) or 0
        out['origins']=[dict(code=code,n=int(n),lat=PLACES[code][0],lon=PLACES[code][1]) for code,n in from_.most_common(10)]
    except ValueError:pass
    if not out['targets'] and not out['origins']:raise ValueError('The sources for attacks do not answer right now.')
    out['source']='ransomware.live (who was hit) and SANS Internet Storm Center (loudest attackers)'
    return out

PARTS=dict(pc=lambda b:watch().pc(),weak=lambda b:watch().weak(b.get('fresh') is True),hits=lambda b:hits(),cams=lambda b:cameras().look(),camline=lambda b:cameras().state(b.get('id')))
def cameras():
    import cameras
    return cameras
def watch():
    import watch
    return watch
def look(b):
    part=PARTS.get(b.get('part')) if isinstance(b.get('part'),str) else None
    if not part:raise ValueError('Unknown scene.')
    return part(b)
