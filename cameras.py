"""Street cameras. Only cameras that a city or a road office shows to everyone, without a password: never a private or an unprotected one.
NEXUS fetches the picture itself, so there is no website, no logo wall and no second browser. The owner is always named."""
import http.client,json,re,ssl,threading,time,urllib.parse
from pathlib import Path
import livemap

AGENT='Mozilla/5.0 (Windows NT 10.0; Win64; x64) personal desktop viewer'
ROAD='https://video.deldot.gov/live/%s.stream/playlist.m3u8'
LONDON='https://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/'
HERE=json.loads((Path(__file__).parent/'cameras.json').read_text(encoding='utf8'))
# cameras.json: "busy" is where people walk, with a name that says what he will see. They are there at once, the long lists come after.
# place: city, land, owner, clock, kind, and for the fixed lists the address and how often the owner renews the picture
PLACES=dict(
    bdg=('Bandung','Indonesia','City of Bandung','Asia/Jakarta','live'),
    de=('Delaware','USA','Delaware road office','America/New_York','live'),
    lon=('London','England','Transport for London','Europe/London','clip'),
    no=('Norway','Norway','Norwegian road office','Europe/Oslo','live','https://kamera.vegvesen.no/public/%s/manifest.m3u8',0),
    hk=('Hong Kong','China','Hong Kong Transport Department','Asia/Hong_Kong','photo','https://tdcctv.data.one.gov.hk/%s.JPG',120),
    tor=('Toronto','Canada','City of Toronto','America/Toronto','photo','https://opendata.toronto.ca/transportation/tmc/rescucameraimages/CameraImages/loc%s.jpg',120))
_have,_lock,_asked=(0,(),{}),threading.Lock(),set()
LISTS=('bandung','delaware','london')

def number(v,most):
    try:v=float(v)
    except (TypeError,ValueError):return None
    return round(v,5) if -most<=v<=most and v else None
def tidy(name):
    """"CCTV DAGO 2-SMA 1 01" becomes "Dago 2, Sma 1, camera 1"."""
    name=re.sub(r'^CCTV\s+','',' '.join(str(name).replace('_',' ').split()),flags=re.I)
    end=re.search(r'\s0?(\d)$',name)
    if end:name=name[:end.start()]
    name=' '.join(w.capitalize() if w.isupper() and w.strip('.,()') not in ('US','DE','ITB','SMA','TPS','BRI','KPU','NB','SB','EB','WB') else w for w in re.sub(r'\s*-\s*',', ',name).split())
    return livemap.text(name+(', camera '+end[1] if end else ''),60)
def rows():
    """Every camera as place, name of the owner for it, title, place on the map and address."""
    for tag,key,name,lat,lon,*url in HERE['busy']:yield tag,key,name,lat,lon,url[0] if url else LONDON+key+'.mp4' if tag=='lon' else ROAD%key
    for tag,key,name,lat,lon in HERE['fixed']:yield tag,key,name,lat,lon,PLACES[tag][5]%key
    def ask(name):
        saved=livemap.kept(name)
        if not saved or time.time()-saved[0]>86400:later(name)
        return saved[1] if saved else ()
    for x in ask('bandung') or ():
        m=re.fullmatch(r'https://pelindung\.bandung\.go\.id:3443/video/(?:DAHUA|HIKSVISION)/([\w-]+)\.m3u8',str(x.get('stream_cctv')),re.A) if isinstance(x,dict) else None
        if m:yield 'bdg',m[1],tidy(x.get('cctv_name')),number(x.get('lat'),90),number(x.get('lng'),180),m[0]
    road=ask('delaware')
    for x in (road.get('videoCameras') or ()) if isinstance(road,dict) else ():
        key=str(x.get('id'))
        if x.get('enabled') is True and re.fullmatch(r'\w{4,12}',key,re.A):yield 'de',key,tidy(x.get('title')),number(x.get('lat'),90),number(x.get('lon'),180),ROAD%key
    for x in ask('london') or ():
        if not isinstance(x,dict):continue
        facts={p.get('key'):p.get('value') for p in x.get('additionalProperties') or () if isinstance(p,dict)}
        m=re.fullmatch(re.escape(LONDON)+r'(\d{5}\.\d{5})\.mp4',str(facts.get('videoUrl')),re.A)
        if m and facts.get('available')=='true':yield 'lon',m[1],livemap.text(x.get('commonName'),60).replace('/',', '),number(x.get('lat'),90),number(x.get('lon'),180),m[0]
def later(name):
    """A long list comes in the background. The page asks again while something is still on its way."""
    if name in _asked:return
    _asked.add(name)
    def get():
        try:livemap.source(name)
        except ValueError:pass
        finally:threading.Timer(120,_asked.discard,(name,)).start()
    threading.Thread(target=get,daemon=True).start()
def every():
    global _have
    with _lock:
        now=tuple((livemap.kept(n) or (0,))[0] for n in LISTS)
        if _have[2] and _have[1]==now and time.time()-_have[0]<1800:return _have[2]
        first,out={r[0]+'.'+r[1]:n for n,r in enumerate(HERE['busy'],1)},{}
        for tag,key,name,lat,lon,url in rows():
            city,land,by,clock,kind=PLACES[tag][:5];full=tag+'.'+key
            out.setdefault(full,dict(id=full,tag=tag,name=name,city=city,land=land,by=by,clock=clock,kind=kind,lat=lat,lon=lon,busy=first.get(full,0),url=url,again=(PLACES[tag][6:] or (0,))[0]))
        _have=(time.time(),now,out)
        return out
def look():
    cams=list(every().values())
    return dict(cams=[{k:v for k,v in x.items() if k!='url'} for x in cams],more=any(not livemap.kept(n) and n in _asked for n in LISTS),source='The cities and road offices themselves, each named on its picture',at=time.time())

# ---- The line to a camera. The page asks NEXUS, NEXUS asks the owner of the camera, and nobody else.
TYPES=dict(m3u8='application/vnd.apple.mpegurl',ts='video/mp2t',m4s='video/iso.segment',mp4='video/mp4',jpg='image/jpeg')
MOST=24_000_000
_idle,_calm,_shots={},threading.Lock(),{}
lines={}        # camera: what the line is doing now, for the start screen
def address(path):
    """The camera and the address for a path like bdg.Dalkaum/live.m3u8. The page cannot name any other host."""
    m=re.fullmatch(r'([a-z]{2,3}\.[\w.-]{1,40})/((?:[\w-][\w.-]*/){0,3}[\w-][\w.-]*\.(m3u8|ts|m4s|mp4|jpg))(\?[\w=&.%-]{0,300})?',path,re.A)
    cam=every().get(m[1]) if m else None
    if not cam:raise ValueError('Unknown camera.')
    url,file,end=cam['url'],m[2],m[3]
    if file in ('live.m3u8','light.m3u8') and cam['kind']=='live' or file=='clip.mp4' and cam['kind']=='clip':pass
    elif file=='shot.jpg' and cam['kind']!='live':url=url.rsplit('.',1)[0]+'.jpg' if cam['kind']=='clip' else url
    elif cam['kind']=='live' and end in ('m3u8','ts','m4s'):url=urllib.parse.urljoin(url,file)+(m[4] or '')
    else:raise ValueError('Unknown picture.')
    return cam,url,TYPES[end]
def ask(url):
    """An answer from the owner of the camera. An open line is used again: a new one costs a second on a slow connection."""
    at=urllib.parse.urlsplit(url);path=urllib.parse.quote(at.path,safe='/%')+('?'+at.query if at.query else '')
    while True:
        with _calm:line=(_idle.get(at.netloc) or [None]).pop() if _idle.get(at.netloc) else None
        old=line is not None
        line=line or http.client.HTTPSConnection(at.netloc,timeout=15,context=ssl.create_default_context())
        try:
            line.request('GET',path,headers={'User-Agent':AGENT,'Accept':'*/*'})
            return line,line.getresponse()
        except (OSError,http.client.HTTPException):
            line.close()
            if not old:raise ValueError('This camera does not answer.') from None
def keep(url,line):
    host=urllib.parse.urlsplit(url).netloc
    with _calm:
        if len(_idle.setdefault(host,[]))<3:_idle[host].append(line);return
    line.close()
def read(url,most=200000):
    line,answer=ask(url)
    try:
        if answer.status!=200:raise ValueError('This camera is switched off right now.')
        return answer.read(most).decode('utf8','replace')
    except (OSError,http.client.HTTPException):raise ValueError('The line broke.') from None
    finally:line.close()
def pieces(cam):
    """The parts of a live stream that its owner offers now: (address, seconds), oldest first."""
    url=cam['url'];base=url.rsplit('/',1)[0]+'/'
    for _ in range(3):
        rows=[l.strip() for l in read(url).splitlines() if l.strip()]
        parts=[l for l in rows if l[0]!='#']
        if not parts:raise ValueError('This camera sends no picture right now.')
        if '.m3u8' not in parts[0]:break
        url=urllib.parse.urljoin(url,parts[0])
    out,long=[],10.0
    for l in rows:
        if m:=re.match(r'#EXTINF:([\d.]+)',l):long=float(m[1])
        elif l[0]!='#':
            piece=urllib.parse.urljoin(url,l);address(cam['id']+'/'+piece.removeprefix(base));out.append((piece,long))
    return out

def short(cam):
    """Light: only the newest piece of a live stream, as a film with an end. The page plays it round and asks again later, which needs a third of the internet."""
    parts=pieces(cam);base=cam['url'].rsplit('/',1)[0]+'/'
    piece,long=parts[-1]
    return f'#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:{int(long)+1}\n#EXT-X-MEDIA-SEQUENCE:0\n#EXTINF:{long},\n{piece.removeprefix(base)}\n#EXT-X-ENDLIST\n'.encode()
def relay(path):
    """First the kind and the size, then the bytes as they come."""
    cam,url,kind=address(path)
    if path.endswith('/light.m3u8'):
        lines[cam['id']]=dict(host=urllib.parse.urlsplit(url).hostname,step='call',got=0,size=0,answer=None);begin=time.monotonic()
        text=short(cam);lines[cam['id']]['answer']=round(time.monotonic()-begin,1)
        yield kind,len(text);yield text;return
    small=kind=='image/jpeg'
    if small and url in _shots and time.monotonic()-_shots[url][0]<60:
        yield kind,len(_shots[url][1]);yield _shots[url][1];return
    note=lines[cam['id']]=dict(host=urllib.parse.urlsplit(url).hostname,step='call' if path.split('?')[0].endswith('live.m3u8') else 'list' if '.m3u8' in path else 'film',got=0,size=0,began=time.monotonic(),answer=(lines.get(cam['id']) or {}).get('answer'))
    while len(lines)>40:lines.pop(next(iter(lines)))
    line,answer=ask(url)
    note['answer']=note['answer'] or round(time.monotonic()-note['began'],1)
    size=int(answer.headers.get('Content-Length') or 0)
    if answer.status!=200 or size>MOST:
        note['step']='gone';line.close()
        raise ValueError('This camera is switched off right now.')
    note['size']=size
    yield kind,size
    whole=[]
    try:
        while part:=answer.read1(16384):
            note['got']+=len(part)
            if note['got']>MOST:break
            if small:whole.append(part)
            yield part
        if answer.isclosed() and not answer.will_close:keep(url,line);line=None
        note['step']+=' done'
        if small:
            _shots[url]=(time.monotonic(),b''.join(whole))
            while len(_shots)>60:_shots.pop(next(iter(_shots)))
    except (OSError,http.client.HTTPException):note['step']='lost';raise ValueError('The line broke.') from None
    finally:
        if line:line.close()
def state(key):
    note=lines.get(str(key))
    return {k:note[k] for k in ('host','step','got','size','answer')} if note else dict(step='')
