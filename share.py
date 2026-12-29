"""Send files between his own devices, without the internet. It speaks the open LocalSend protocol 2, so a phone or another PC only needs the free app LocalSend.
Receiving is off until he switches it on, only addresses of his home network are heard, and nothing is written before he pressed Accept."""
import hashlib,http.client,ipaddress,json,os,re,secrets,shutil,socket,socketserver,ssl,struct,subprocess,threading,time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs,quote,urlsplit
import nyx

PORT,GROUP,API=53317,'224.0.0.167','/api/localsend/v2/'
MOST_FILES,MOST_BYTES,ASK_SECONDS,SPARE=500,100*1024**3,90,2*1024**3
_lock=threading.RLock()
devices={}      # fingerprint: what the device says about itself, and where it was seen
moves=[]        # the transfers of this session, newest last
asking=None     # the one request that waits for his click
_on={}          # what runs while he is visible
QUIET=getattr(subprocess,'CREATE_NO_WINDOW',0)

def folder():return nyx.DATA/'share'
def inbox():
    import explorer
    return explorer.storage()/'Downloads'
def routes():
    """The addresses of this PC in his own networks, each with its router ('' without one). The VPN and the inner networks of Windows are left out."""
    try:text=subprocess.run([Path(os.environ.get('SystemRoot','C:/Windows'))/'System32'/'ipconfig.exe'],capture_output=True,timeout=8,creationflags=QUIET).stdout.decode('oem','replace')
    except (OSError,subprocess.SubprocessError,LookupError):return []
    found=[]
    for block in re.split(r'\n(?=\S)',text):
        if re.search(r'WSL|Hyper-V|VMnet1\b|vpn|tunnel',block,re.I):continue
        m=re.search(r'IPv4[^:\n]*:\s*([\d.]+)[^\n]*\n[^:\n]*:\s*(255\.[\d.]+)',block)
        if m and m[2]!='255.255.255.255' and ipaddress.ip_address(m[1]).is_private and not m[1].startswith('169.254'):r=re.search(r'(?<![\d.])\d+\.\d+\.\d+\.\d+',block[m.end():]);found.append((m[1],r[0] if r else ''))
    return found
def homes():return [ip for ip,_ in routes()]
def near(ip):
    """Is this an address at home?"""
    try:a=ipaddress.ip_address(ip)
    except ValueError:return False
    return a.version==4 and a.is_private and not a.is_link_local and not a.is_multicast and not a.is_unspecified
def identity():
    """A certificate of its own. Its fingerprint is how other devices recognize this PC."""
    cert,key=folder()/'cert.pem',folder()/'key.pem'
    if not (cert.is_file() and key.is_file()):
        try:
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes,serialization
            from cryptography.hazmat.primitives.asymmetric import rsa
        except ImportError:raise ValueError('This needs the Python package "cryptography". Install it with: pip install cryptography') from None
        import datetime
        k=rsa.generate_private_key(public_exponent=65537,key_size=2048);name=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,'NEXUS')]);day=datetime.datetime.now(datetime.timezone.utc)
        c=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key()).serial_number(x509.random_serial_number()).not_valid_before(day-datetime.timedelta(days=1)).not_valid_after(day+datetime.timedelta(days=3650)).sign(k,hashes.SHA256())
        folder().mkdir(parents=True,exist_ok=True);cert.write_bytes(c.public_bytes(serialization.Encoding.PEM));key.write_bytes(k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    return cert,key,hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest().upper()
def me(**more):
    return dict(alias='NEXUS on '+(os.environ.get('COMPUTERNAME') or 'this PC').title(),version='2.0',deviceModel='Windows',deviceType='desktop',fingerprint=identity()[2],port=PORT,protocol='https',download=False,**more)
def words(v,most,other=''):return ' '.join(re.sub(r'[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]',' ',v).split())[:most] if isinstance(v,str) else other
def seen(info,ip,proven=False):
    """A device said hello. It is only listed, nothing is sent to it."""
    if not isinstance(info,dict) or not near(ip):return None
    mark=words(info.get('fingerprint'),128);port=info.get('port',PORT);kind=info.get('protocol','https')
    if not mark or mark.upper()==identity()[2] or type(port) is not int or not 0<port<65536 or kind not in ('http','https'):return None
    with _lock:
        old=devices.get(mark) or {}
        if old.get('ip') and old['ip']!=ip and time.monotonic()-old['at']<20 and not proven:return old       # nobody takes the place of a device that is there
        if len(devices)>=60 and mark not in devices:devices.pop(min(devices,key=lambda k:devices[k]['at']))
        devices[mark]=d=dict(id=mark,name=words(info.get('alias'),40,'Unnamed') or 'Unnamed',model=words(info.get('deviceModel'),40),kind=info.get('deviceType') if info.get('deviceType') in ('mobile','desktop','web','headless','server') else 'desktop',ip=ip,port=port,protocol=kind,at=time.monotonic())
    return d

# ---- Sending
def line(ip,port,protocol,seconds=8,mark=''):
    """A connection to a device at home. Its certificate has to be the one it showed before."""
    if not near(ip):raise ValueError('Only devices in your own network.')
    if protocol=='http':return http.client.HTTPConnection(ip,port,timeout=seconds)
    c=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);c.check_hostname=False;c.verify_mode=ssl.CERT_NONE       # they sign themselves, so the fingerprint is compared instead
    h=http.client.HTTPSConnection(ip,port,timeout=seconds,context=c);h.connect();shown=hashlib.sha256(h.sock.getpeercert(True)).hexdigest()
    if mark and shown.casefold()!=mark.casefold():h.close();raise ValueError('Another device answers there now. Look for your devices again.')
    h.shown=shown;return h
def hello(ip,port=PORT,seconds=2.5):
    """Ask one address whether LocalSend is there."""
    for protocol in ('https','http'):
        try:
            h=line(ip,port,protocol,seconds);h.request('POST',API+'register',json.dumps(me()),{'Content-Type':'application/json'});r=h.getresponse();raw=r.read(20000);h.close()
            if r.status==200:
                info=json.loads(raw);info.update(port=port,protocol=protocol)
                if protocol=='https':info['fingerprint']=h.shown
                return seen(info,ip,True)
        except ssl.SSLError:continue
        except (OSError,ValueError,http.client.HTTPException):return None
def look():
    """Find the devices: a call to everybody, and a short question to each address of the home network."""
    mine=homes();call(mine)
    def door(ip):
        try:socket.create_connection((ip,PORT),.6).close();return hello(ip)
        except OSError:return None
    every=[str(h) for a in mine for h in ipaddress.ip_network(a+'/24',False).hosts() if str(h) not in mine]
    with ThreadPoolExecutor(64) as pool:list(pool.map(door,every))
    return dict(home=bool(mine))
def call(mine):
    said=json.dumps(me(announce=True)).encode()
    for ip in mine:
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_IF,socket.inet_aton(ip));s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_TTL,1);s.sendto(said,(GROUP,PORT))
        except OSError:pass
def packed(paths):
    """What goes: (file, the name it gets there, size). A folder goes with everything in it."""
    import explorer
    out=[]
    for p in paths:
        f=explorer.full(p)
        if f.is_dir():
            for x in sorted(f.rglob('*')):
                if x.is_file() and not x.is_symlink():out.append((x,f.name+'/'+x.relative_to(f).as_posix(),x.stat().st_size))
                if len(out)>MOST_FILES:break
        elif f.is_file():out.append((f,f.name,f.stat().st_size))
        if len(out)>MOST_FILES:raise ValueError(f'More than {MOST_FILES} files. Pack them into one ZIP first.')
    if not out:raise ValueError('There is no file to send.')
    return out
KINDS={'.jpg':'image/jpeg','.jpeg':'image/jpeg','.png':'image/png','.gif':'image/gif','.webp':'image/webp','.mp4':'video/mp4','.mp3':'audio/mpeg','.pdf':'application/pdf','.txt':'text/plain','.apk':'application/vnd.android.package-archive','.zip':'application/zip'}
def own():
    """His paired iPhone with the NEXUS page: no app, nothing to accept, straight through the home Wi-Fi."""
    import phone
    return dict(id='nexus-phone',name='iPhone',model='NEXUS page',kind='mobile',ip='',port=0,protocol='nexus',at=time.monotonic()) if phone.kept().get('key') and phone._server or (phone.kept().get('far') or {}).get('key') and phone._far else None
def chosen(key):
    mine=own();said=str(key).casefold().strip()
    if mine and (key=='nexus-phone' or re.fullmatch(r'(?:my |the )?(?:iphone|phone|mobile|handy)(?: \(nexus\))?',said)):return mine
    with _lock:
        d=devices.get(key);said=' '.join(str(key).casefold().split());l=sorted(devices.values(),key=lambda d:-d['at'])
        if not d and said:
            # The name, then the model, then "my phone" when there is only one. The card shows him which one it is.
            for fits in (lambda d:said==d['name'].casefold(),lambda d:len(said)>2 and (said in d['name'].casefold() or said in d['model'].casefold() or d['name'].casefold() in said or len(d['model'])>2 and d['model'].casefold() in said),
                         lambda d:d['kind']=='mobile' and re.search(r'phone|mobile|handy|tablet|ipad|android',said),lambda d:d['kind']=='desktop' and re.search(r'laptop|pc\b|computer',said)):
                found=[d for d in l if fits(d)]
                if len(found)>1:raise ValueError('Which one? '+', '.join(d['name']+' ('+(d['model'] or d['kind'])+')' for d in found)+'.')
                if found:d=found[0];break
    if not d:raise ValueError('That device is not there. Look for your devices again, and open LocalSend on it.')
    return d
def move(way,device,files):
    m=dict(id=secrets.token_hex(6),way=way,device=device['name'],count=len(files),name=files[0][0] if files else '',size=sum(n for _,n in files),done=0,state='waits',say='',begun=time.time(),stop=False)
    with _lock:moves.append(m);del moves[:-40]
    return m
def send(key,paths=(),text=''):
    """Starts a transfer. The other side has to accept it."""
    d=chosen(key)
    if d['id']=='nexus-phone':
        import explorer,phone
        files=[]
        for p in paths:
            f=explorer.full(p)
            if f.is_dir():
                to=explorer.storage()/'Downloads';to.mkdir(parents=True,exist_ok=True);f=Path(shutil.make_archive(str(explorer.free_name(to/(f.name+'.zip')).with_suffix('')),'zip',f))
            files.append(f)
        m=move('out',d,[(f.name,f.stat().st_size) for f in files] or [('Message',len(text))]);phone.drop(files,text);m.update(state='done',done=m['size'],say='It stands on his phone page.');return m
    if text:data=text.encode('utf8');files=[(data,'message.txt',len(data))]
    else:files=packed(paths)
    m=move('out',d,[(n if not text else 'Message',s) for _,n,s in files]);threading.Thread(target=carry,args=(d,files,text,m),daemon=True).start();return m
class Slow:
    """Reads a file in pieces, counts them, and stops when he presses Stop."""
    def __init__(self,f,m):self.f,self.m=f,m
    def read(self,n=-1):
        if self.m['stop']:raise ValueError('Stopped.')
        piece=self.f.read(262144);self.m['done']+=len(piece);return piece
def carry(d,files,text,m):
    session=''
    def post(where,body,size,kind,seconds):
        h=line(d['ip'],d['port'],d['protocol'],8,d['id'] if d['protocol']=='https' else '');h.timeout=seconds;h.sock and h.sock.settimeout(seconds)
        try:h.request('POST',API+where,body,{'Content-Type':kind,'Content-Length':str(size)});r=h.getresponse();return r.status,r.read(1_000_000)
        finally:h.close()
    try:
        ids={str(i):dict(id=str(i),fileName=name,size=size,fileType=KINDS.get(Path(name).suffix.casefold(),'application/octet-stream'),**(dict(preview=text) if text else {})) for i,(_,name,size) in enumerate(files)}
        body=json.dumps(dict(info=me(),files=ids)).encode();code,raw=post('prepare-upload',body,len(body),'application/json',ASK_SECONDS+30)
        if code==204:m.update(state='done',done=m['size'],say='It is there.');return
        why={401:'That device wants a PIN. Switch the PIN off in its LocalSend settings.',403:'The other side said no.',409:'That device is busy with another transfer.',429:'That device asks for a pause. Try again in a minute.'}
        if code!=200:raise ValueError(why.get(code,f'That device answered with error {code}.'))
        got=json.loads(raw);session=got['sessionId'];tokens=got['files'];m['state']='goes'
        for i,token in tokens.items():
            if m['stop']:raise ValueError('Stopped.')
            what,name,size=files[int(i)];where=f'upload?sessionId={quote(session)}&fileId={i}&token={quote(token)}'
            if isinstance(what,bytes):code,_=post(where,what,size,'text/plain',60);m['done']+=size
            else:
                with open(what,'rb') as f:
                    if os.fstat(f.fileno()).st_size!=size:raise ValueError(name+' changed meanwhile. Send it again.')
                    code,_=post(where,Slow(f,m),size,'application/octet-stream',60)
            if code!=200:raise ValueError(f'"{name}" did not arrive (error {code}).')
        m.update(state='done',say='It is there.' if len(tokens)==len(files) else f'{len(tokens)} of {len(files)} files, the other side did not want the rest.')
    except (OSError,http.client.HTTPException) as error:m.update(state='bad',say='The other side took too long.' if isinstance(error,TimeoutError) else 'The connection broke off. Is the device still awake and in the same Wi-Fi?')
    except (ValueError,KeyError,IndexError,TypeError,AttributeError) as error:
        m.update(state='bad',say=str(error) if isinstance(error,ValueError) and not isinstance(error,json.JSONDecodeError) else 'That device gave an answer I do not understand.')
        if session:
            try:post('cancel?sessionId='+quote(session),b'',0,'application/json',5)
            except (OSError,ValueError,http.client.HTTPException):pass

# ---- Receiving
RESERVED=re.compile(r'(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)',re.I)
def safe(name):
    """A name of the other side as a path below the inbox. Nothing leads out of it."""
    if not isinstance(name,str):return None
    parts=[]
    for p in re.split(r'[\\/]+',name)[-6:]:
        p=re.sub(r'[<>:"|?*\x00-\x1f\u200e\u200f\u202a-\u202e\u2066-\u2069]','_',p).strip().rstrip('. ')
        if not p or set(p)<={'.'}:continue
        if RESERVED.match(p):p='_'+p
        parts.append(p if len(p)<=120 else Path(p).stem[:100]+Path(p).suffix[:15])
    return Path(*parts) if parts else None
def mark(file):
    """Windows shall know that this came from outside, and warns before a program from there starts."""
    try:Path(str(file)+':Zone.Identifier').write_text('[ZoneTransfer]\nZoneId=3\n') if os.name=='nt' else None
    except OSError:pass
class Door(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1';timeout=30;server_version='NEXUS';sys_version=''
    def setup(self):
        self.request.settimeout(15)
        if self.server.secure:self.request=self.server.secure.wrap_socket(self.request,server_side=True)
        super().setup()
    def log_message(self,*a):pass
    def say(self,code,value=None):
        raw=b'' if value is None else json.dumps(value).encode()
        # A refusal reads the small rest first, otherwise the other side only sees a broken line.
        if code>=400 and 0<self.rest<=100_000:self.rfile.read(self.rest)
        self.rest=0;self.send_response(code)
        if code>=400:self.close_connection=True;self.send_header('Connection','close')
        if raw:self.send_header('Content-Type','application/json')
        if code!=204:self.send_header('Content-Length',str(len(raw)))
        self.end_headers();self.wfile.write(raw)
    rest=0
    def do_GET(self):
        if not near(self.client_address[0]):return self.say(403)
        if urlsplit(self.path).path==API+'info':return self.say(200,me())
        self.say(404)
    def do_POST(self):
        ip=self.client_address[0];size=self.headers.get('Content-Length','');self.rest=int(size) if size.isdigit() else 0
        if not near(ip):return self.say(403)
        at=urlsplit(self.path);q={k:v[0] for k,v in parse_qs(at.query).items()}
        if at.path==API+'upload':return self.upload(ip,q,size)
        if at.path==API+'cancel':return self.cancel(ip,q)
        if at.path not in (API+'register',API+'prepare-upload'):return self.say(404)
        if not size.isdigit() or int(size)>2_000_000:return self.say(400)
        if not calm(ip):return self.say(429)
        self.rest=0
        try:body=json.loads(self.rfile.read(int(size)))
        except ValueError:return self.say(400)
        if at.path==API+'register':seen(body,ip);return self.say(200,me())
        self.prepare(ip,body)
    def prepare(self,ip,body):
        global asking
        info=body.get('info') if isinstance(body,dict) else None;files=body.get('files') if isinstance(body,dict) else None
        if not isinstance(info,dict) or not isinstance(files,dict) or not 0<len(files)<=MOST_FILES:return self.say(400)
        wanted={}
        for key,f in files.items():
            name=safe(f.get('fileName')) if isinstance(f,dict) else None;size=f.get('size') if isinstance(f,dict) else None
            if not name or type(size) is not int or not 0<=size<=MOST_BYTES or len(key)>200:return self.say(400)
            wanted[key]=dict(name=name,size=size,sha=words(f.get('sha256'),64).casefold(),token=secrets.token_urlsafe(18),state='')
        total=sum(f['size'] for f in wanted.values());one=next(iter(files.values()))
        text=one.get('preview') if len(files)==1 and str(one.get('fileType','')).startswith('text/') and isinstance(one.get('preview'),str) and len(one['preview'])<=20000 else ''
        inbox().mkdir(parents=True,exist_ok=True)
        if total+SPARE>shutil.disk_usage(inbox()).free:return self.say(500)
        import door as entry
        with _lock:
            if asking or _on.get('session'):return self.say(409)
            if not _on or not entry.full():return self.say(403)       # nobody can say yes while NEXUS is locked
            asking=a=dict(id=secrets.token_hex(8),name=words(info.get('alias'),40,'Unnamed') or 'Unnamed',model=words(info.get('deviceModel'),40),ip=ip,files=[dict(name=f['name'].as_posix(),size=f['size']) for f in wanted.values()],size=total,text=text,answer=None,event=threading.Event())
        try:
            a['event'].wait(ASK_SECONDS)
            with _lock:yes=a['answer']
        finally:
            with _lock:asking=None
        if not yes:return self.say(403)
        m=move('in',a,[(f['name'].name if not text else 'Message',f['size']) for f in wanted.values()])
        if text:m.update(state='done',done=m['size'],say='',text=text);return self.say(204)
        with _lock:_on['session']=s=dict(id=secrets.token_urlsafe(18),ip=ip,files=wanted,move=m,at=time.monotonic(),saved=[])
        m['state']='goes';threading.Thread(target=watch,args=(s,),daemon=True).start();self.say(200,dict(sessionId=s['id'],files={k:f['token'] for k,f in wanted.items()}))
    def upload(self,ip,q,size):
        with _lock:s=_on.get('session')
        if not s or not secrets.compare_digest(q.get('sessionId','').encode(),s['id'].encode()) or s['ip']!=ip:return self.say(403)
        f=s['files'].get(q.get('fileId',''))
        if not f or not secrets.compare_digest(q.get('token','').encode(),f['token'].encode()):return self.say(403)
        if not size.isdigit() or int(size)!=f['size']:return self.say(400)
        with _lock:
            if f['state']:return self.say(409)
            f['state']='goes'
        self.rest=0;m=s['move'];target=inbox()/f['name'];part=None;sha=hashlib.sha256()
        try:
            import explorer
            target.parent.mkdir(parents=True,exist_ok=True);part=inbox()/('.nexus-'+secrets.token_hex(8)+'.part');left=f['size']
            with part.open('xb') as out:
                while left:
                    if m['stop'] or _on.get('session') is not s:raise ValueError('stopped')
                    piece=self.rfile.read1(min(left,262144))
                    if not piece:raise ValueError('cut')
                    out.write(piece);sha.update(piece);left-=len(piece);m['done']+=len(piece);s['at']=time.monotonic()
            if f['sha'] and re.fullmatch(r'[0-9a-f]{64}',f['sha']) and sha.hexdigest()!=f['sha']:part.unlink();f['state']='bad';m.update(say=f['name'].name+' was damaged on the way.');return self.say(422)
            mark(part)
            with _lock:goal=explorer.free_name(target);part.rename(goal)
            s['saved'].append(str(goal));f['state']='done';self.say(200)
        except (OSError,ValueError):
            f['state']='bad';part and part.unlink(missing_ok=True)
            try:self.say(500)
            except OSError:pass
        finally:
            if all(x['state'] in ('done','bad') for x in s['files'].values()):finish(s)
    def cancel(self,ip,q):
        with _lock:s=_on.get('session')
        if s and s['ip']==ip and secrets.compare_digest(q.get('sessionId','').encode(),s['id'].encode()):s['move']['say']='The other side stopped it.';finish(s)
        self.say(200)
def finish(s):
    with _lock:
        if _on.get('session') is not s:return
        _on.pop('session')
    m=s['move'];good=len(s['saved']);m.update(state='done' if good==len(s['files']) else 'bad',paths=s['saved'],say=m['say'] or ('In Downloads of NEXUS.' if good==len(s['files']) else f'{good} of {len(s["files"])} files arrived.'))
def watch(s):
    """A sender that went away does not block the next one."""
    while _on.get('session') is s:
        time.sleep(1)
        if time.monotonic()-s['at']>60 or s['move']['stop']:s['move']['say']=s['move']['say'] or ('Stopped.' if s['move']['stop'] else 'Nothing came any more.');finish(s)
_calls={}
def calm(ip):
    """At most 20 questions a minute from one address."""
    with _lock:
        now=time.monotonic();l=_calls[ip]=[t for t in _calls.get(ip,[]) if now-t<60];l.append(now)
        if len(_calls)>300:_calls.clear()
        return len(l)<=20
class Server(ThreadingHTTPServer):
    daemon_threads=True;allow_reuse_address=False
    def server_bind(self):socketserver.TCPServer.server_bind(self);self.server_name,self.server_port=self.server_address[:2]       # without asking the internet for its own name
    def handle_error(self,*a):pass
def listen(mine):
    """Hear the call of other devices, and answer it."""
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);s.bind(('',PORT));s.settimeout(1)
    for ip in mine:
        try:s.setsockopt(socket.IPPROTO_IP,socket.IP_ADD_MEMBERSHIP,struct.pack('4s4s',socket.inet_aton(GROUP),socket.inet_aton(ip)))
        except OSError:pass
    def run():
        while _on.get('ear') is s:
            try:raw,(ip,_)=s.recvfrom(8000)
            except TimeoutError:continue
            except OSError:break
            if ip in mine or not calm('udp '+ip):continue
            try:info=json.loads(raw)
            except ValueError:continue
            d=seen(info,ip)
            if d and info.get('announce') is True:threading.Thread(target=hello,args=(ip,d['port']),daemon=True).start()
        s.close()
    _on['ear']=s;threading.Thread(target=run,daemon=True).start()
def visible(on):
    """His switch: other devices find this PC and may ask to send."""
    with _lock:
        if on and not _on.get('servers'):
            mine=homes()
            if not mine:raise ValueError('This PC is in no home network right now.')
            cert,key,_=identity();secure=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);secure.load_cert_chain(cert,key);servers=[]
            try:
                for ip in mine:s=Server((ip,PORT),Door);s.secure=secure;servers.append(s)
            except OSError:
                for s in servers:s.server_close()
                raise ValueError('The door for files is in use. If the app LocalSend is open on this PC, close it first.') from None
            _on.update(servers=servers)
            for s in servers:threading.Thread(target=s.serve_forever,kwargs=dict(poll_interval=.3),daemon=True).start()
            try:listen(mine)
            except OSError:pass
            call(mine)
        elif not on:
            servers=_on.get('servers',[]);s=_on.get('session')
            if s:s['move']['stop']=True
            _on.clear()
            if asking:asking['event'].set()
            for x in servers:threading.Thread(target=lambda x=x:(x.shutdown(),x.server_close()),daemon=True).start()
    return state()
def ask_card():
    """What the page shows him, wherever he is in NEXUS."""
    a=asking
    return None if not a or a['answer'] is not None else {k:a[k] for k in ('id','name','model','ip','size','text')}|dict(files=a['files'][:200],count=len(a['files']))
def state():
    import fastlane
    now=time.monotonic();own_=own()
    with _lock:return dict(fast=fastlane.state(),visible=bool(_on.get('servers')),name=me()['alias'],devices=[{**{k:v for k,v in d.items() if k!='at'},'fresh':now-d['at']<180} for d in [*filter(None,[own_]),*sorted(devices.values(),key=lambda d:d['name'].casefold())]],moves=[{k:v for k,v in m.items() if k!='stop'} for m in reversed(moves)],asking=ask_card())
def handle(s,b):
    do=b.get('do');t=lambda k,most=2000:b[k] if isinstance(b.get(k),str) and len(b[k])<=most else ''
    if do=='state':return state()
    if do=='visible':return visible(b.get('on') is True)
    if do=='fast':
        import fastlane
        fastlane.switch(b.get('on') is True);return state()
    if do=='look':return look()|state()
    if do=='add':
        if not near(t('ip')):raise ValueError('Write the address like 192.168.1.20. It stands in LocalSend on the other device, under the little i.')
        if not hello(t('ip'),seconds=5):raise ValueError('Nobody answers there. Open LocalSend on that device and check that it is in the same Wi-Fi.')
        return state()
    if do=='send':
        paths=b.get('paths')
        if t('text',20000).strip():send(t('to'),text=t('text',20000))
        elif isinstance(paths,list) and 0<len(paths)<=200 and all(isinstance(p,str) for p in paths):send(t('to'),paths)
        else:raise ValueError('Choose files or write a message first.')
        return state()
    if do=='answer':
        with _lock:
            if not asking or asking['id']!=t('id') or asking['answer'] is not None:raise ValueError('That request is over.')
            asking['answer']=b.get('yes') is True;asking['event'].set()
        return state()
    if do=='stop':
        with _lock:m=next((m for m in moves if m['id']==t('id')),None)
        if m:m['stop']=True
        return state()
    raise ValueError('Unknown request.')

ORDERS=('devices','send','message','state')
def for_mind(mind,do,device,what):
    """NYX finds devices and prepares a transfer. The card is his, every time."""
    if do in ('devices','state'):
        if do=='devices' and not any(time.monotonic()-d['at']<120 for d in devices.values()):look()
        r=state();return dict(message=f"{len(r['devices'])} devices."+('' if r['devices'] else ' On the other device LocalSend has to be open, in the same Wi-Fi.'),localText='\n'.join([d['name']+', '+(d['model'] or d['kind']) for d in r['devices']]+[f"{m['way']}: {m['count']} files, {m['device']}: {m['state']} {m['say']}" for m in r['moves'][:6]]+['Receiving is '+('on' if r['visible'] else 'off. He switches it on in the window "Send".')]))
    if not devices and not own():look()
    d=chosen(device);import trust
    # Onto his own paired phone, and nowhere else, it goes without a question when he wants it like that.
    straight=d['id']=='nexus-phone' and trust.free()
    if do=='message':
        if not what.strip() or nyx.has_secret(what):raise ValueError('Write the message. Keys and passwords do not go this way.')
        return approved((d['id'],(),what[:5000])) if straight else mind.session.review('share',(d['id'],(),what[:5000]),mind.ticket,tab=mind.tab)
    import hands,interaction
    paths=[str(hands.near(mind,hands.meant(mind,p.strip()))) for p in what.split('\n') if p.strip()]
    if not paths:raise ValueError('Which file? Give its path.')
    if any(interaction.SENSITIVE.search(Path(p).name) or Path(p).suffix.casefold() in ('.pem','.env','.key') for p in paths):raise ValueError('That looks private. He sends it himself in the window "Send".')
    return approved((d['id'],tuple(paths),'')) if straight else mind.session.review('share',(d['id'],tuple(paths),''),mind.ticket,tab=mind.tab)
def card(v):
    import file_requests
    key,paths,text=v;d=chosen(key);files=packed(paths) if not text else []
    rows=[dict(label='To',value=d['name']+', '+(d['model'] or d['kind'])+', '+d['ip'])]+([dict(label='Message',value=text)] if text else [dict(label=file_requests.size(s),value=n) for _,n,s in files[:200]])
    return v,'Send this message?' if text else f"Send {len(files)} {'file' if len(files)==1 else 'files'}?",dict(scope='Your home network',button='Send',explanation='It goes straight to that device, not through the internet. The other side has to accept it.',rows=rows)
def approved(v):
    key,paths,text=v;m=send(key,paths,text);end=time.monotonic()+8
    while m['state']=='waits' and time.monotonic()<end:time.sleep(.2)
    return dict(message={'waits':'It waits for a yes on '+m['device']+'.','goes':'It is on its way to '+m['device']+'.','done':'It is on '+m['device']+'.'}.get(m['state'],m['say']),private=True)
