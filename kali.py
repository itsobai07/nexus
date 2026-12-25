"""Kali Linux in NEXUS: NitroCrack's own virtual machine, reached over SSH with a key that only NEXUS has.
What NEXUS and NYX run there are the fixed exercises of kalitools.py: they stay inside the machine or read a file he brought in.
Everything else he types himself in the Kali tab of the Terminal. Passwords are never asked, kept or sent."""
import json,os,re,shlex,subprocess,threading,time
from pathlib import Path
import kalitools,nyx

_lock=threading.Lock();_run=threading.Lock();_last={};_known={}
QUIET=getattr(subprocess,'CREATE_NO_WINDOW',0)
SSH=Path(os.environ.get('SystemRoot','C:/Windows'))/'System32'/'OpenSSH'/'ssh.exe'
IP=re.compile(r'(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}')
def box():return nyx.DATA/'kali'
def key():return box()/'id_ed25519'
def vmrun():
    return next((p for p in (Path(os.environ.get(v,''))/'VMware'/'VMware Workstation'/'vmrun.exe' for v in ('ProgramFiles(x86)','ProgramFiles') if os.environ.get(v)) if p.is_file()),None)
def machine():
    """The file of his Kali machine, on the Desktop or where VMware keeps them."""
    home=Path.home()
    for place in (home/'Desktop',home/'Documents'/'Virtual Machines',home/'Downloads'):
        for pattern in ('*kali*/*.vmx','*kali*/*/*.vmx'):
            found=sorted(place.glob(pattern)) if place.is_dir() else []
            if found:return found[0]
def vm(*args,seconds=20):
    tool=vmrun()
    if not tool:raise ValueError('VMware Workstation is not on this PC.')
    try:r=subprocess.run([tool,'-T','ws',*map(str,args)],capture_output=True,text=True,timeout=seconds,creationflags=QUIET)
    except subprocess.TimeoutExpired:raise ValueError('VMware does not answer.') from None
    if r.returncode:raise ValueError('VMware says: '+(r.stdout or r.stderr).strip()[:200])
    return r.stdout
def address(fresh=False):
    if not fresh and _known.get('ip') and time.monotonic()-_known['at']<300:return _known['ip']
    out=vm('getGuestIPAddress',machine()).strip()
    if not IP.fullmatch(out):raise ValueError('Kali has no address yet. Give it a moment.')
    _known.update(ip=out,at=time.monotonic());return out
def options():
    # The machine is known by its own key, not by its address, so another address after a restart is fine and another machine is not.
    return ['-i',str(key()),'-o','BatchMode=yes','-o','ConnectTimeout=6','-o','HostKeyAlias=nexus-kali','-o','StrictHostKeyChecking=accept-new','-o','UserKnownHostsFile="'+str(box()/'known_hosts').replace('\\','/')+'"','-o','ServerAliveInterval=15']
def remote(command,seconds=20,data=None,ip=None):
    """One command in Kali: (code, what it printed, what went wrong)."""
    if not key().is_file():raise ValueError('NEXUS and Kali are not linked yet.')
    try:r=subprocess.run([SSH,*options(),'kali@'+(ip or address()),command],input=data,stdin=subprocess.DEVNULL if data is None else None,capture_output=True,timeout=seconds,creationflags=QUIET)
    except subprocess.TimeoutExpired:raise ValueError(f'Kali did not finish in {seconds} seconds.') from None
    out,err=(x.decode('utf8','replace') for x in (r.stdout,r.stderr))
    if r.returncode==255:_known.clear();raise ValueError('Kali does not let NEXUS in. Is it started, and did you add the key?')
    return r.returncode,out,err
def shell():
    """The line that opens the Kali tab of the Terminal."""
    if not key().is_file():raise ValueError('NEXUS and Kali are not linked yet. Open the Kali window first.')
    return subprocess.list2cmdline([str(SSH),*options(),'-t','kali@'+address()])

def link():
    """The key of NEXUS for this one machine, and the line he pastes into Kali himself."""
    if not key().is_file():
        box().mkdir(parents=True,exist_ok=True)
        subprocess.run([SSH.with_name('ssh-keygen.exe'),'-q','-t','ed25519','-N','','-C','nexus','-f',str(key())],check=True,capture_output=True,timeout=20,creationflags=QUIET)
    public=' '.join(key().with_suffix('.pub').read_text().split()[:2])
    return 'mkdir -p ~/.ssh && echo '+shlex.quote('from="'+'.'.join(address().split('.')[:3])+'.*" '+public+' nexus')+' >> ~/.ssh/authorized_keys && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys && sudo systemctl enable --now ssh'

# The practice folder: small harmless files with something to find, a site that only Kali itself can reach, and a recording of a visit to it.
PRACTICE=r'''
import os,zlib,struct,zipfile,io,subprocess,time,hashlib,shutil
h=os.path.expanduser('~/nexus');p=h+'/practice';s=h+'/site'
for d in (p,s,s+'/images',s+'/admin',h+'/files'):os.makedirs(d,exist_ok=True)
def w(f,t):
    with open(f,'wb') as o:o.write(t if isinstance(t,bytes) else t.encode())
w(s+'/index.html','<!doctype html><title>Petra Robotics, practice site</title><meta name="generator" content="NEXUS school 1.0"><h1>Petra Robotics</h1><p>This site only exists inside this machine.</p><a href="/images/">Images</a>')
w(s+'/robots.txt','User-agent: *\nDisallow: /admin/\n# Everybody can read this file.\n')
w(s+'/admin/index.html','<title>Forgotten</title><p>You found the forgotten folder. Nobody linked to it, and still it is open.</p>')
w(p+'/letter.txt','Dear Nitro,\nthe robot arm waits for you in Petra.\nBring six servos and a 6 volt supply.\n')
w(p+'/practice.hash',hashlib.md5(b'sunshine').hexdigest()+'\n')
def chunk(k,d):return struct.pack('>I',len(d))+k+d+struct.pack('>I',zlib.crc32(k+d))
n=96;rows=b''.join(b'\0'+b''.join(bytes((200-y,110+(x*y)%60,60)) for x in range(n)) for y in range(n))
png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',n,n,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(rows,9))+chunk(b'IEND',b'')
w(p+'/picture.png',png);w(p+'/invoice.pdf',png)
if shutil.which('exiftool'):subprocess.run(['exiftool','-q','-overwrite_original','-Artist=NYX','-Software=NEXUS school','-GPSLatitude=30.3285','-GPSLatitudeRef=N','-GPSLongitude=35.4444','-GPSLongitudeRef=E','-Comment=Look for a zip behind me',p+'/picture.png'])
b=io.BytesIO()
with zipfile.ZipFile(b,'w') as z:z.writestr('hidden_note.txt','You found the hidden file. Well done.')
with open(p+'/picture.png','ab') as o:o.write(b.getvalue())
w(p+'/letter.pdf','%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R/OpenAction 3 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\n3 0 obj<</S/JavaScript/JS(app.alert\\("practice"\\))>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n')
'''
RECORD='timeout 12 dumpcap -q -i lo -f "tcp port 8088" -a duration:3 -w nexus/practice/practice.pcapng >/dev/null 2>&1 & sleep 1.2; for x in / /robots.txt /images/ /admin/; do curl -s -o /dev/null http://127.0.0.1:8088$x; done; wait'
SITE_ON='nc -z 127.0.0.1 8088 2>/dev/null || (setsid nohup timeout 3h python3 -m http.server 8088 --bind 127.0.0.1 --directory "$HOME/nexus/site" >/dev/null 2>&1 </dev/null & for i in 1 2 3 4 5 6 7 8 9 10; do sleep .2; nc -z 127.0.0.1 8088 && break; done)'
def prepare(again=False):
    """Make the practice things once. The site goes off by itself after three hours."""
    code,_,_=remote('test -f nexus/practice/practice.pcapng')
    if code or again:
        code,_,err=remote('python3 -I -',40,PRACTICE.encode())
        if code:raise ValueError('The practice folder could not be made: '+err[-200:])
        remote(SITE_ON+'; '+RECORD,30)
    remote(SITE_ON,15)

def programs():return sorted({t['program'] for t in kalitools.TOOLS.values()})
MENU=r'''
import glob,re,json
out=[]
for f in glob.glob('/usr/share/applications/kali-*.desktop'):
    t=open(f,errors='replace').read().split('\n[')[0];g=lambda k:(re.search('^'+k+'=(.*)$',t,re.M) or ['',''])[1].strip()
    c=[x[5:] for x in g('Categories').split(';') if x.startswith('kali-')]
    out.append(dict(name=g('Name'),say=g('Comment'),run=g('Exec'),kinds=c))
print(json.dumps(out))'''
def look():
    """What is installed, and everything that stands in the menu of Kali. Remembered, because it hardly changes."""
    _,out,_=remote('for p in '+' '.join(map(shlex.quote,programs()))+'; do command -v "$p" >/dev/null && echo "$p"; done; true',25)
    have=out.split();_,out,_=remote('python3 -I -',25,MENU.encode());menu=[]
    for m in json.loads(out or '[]'):
        if any('links' in k or 'system-services' in k for k in m['kinds']) or not m['name']:continue
        inside=re.search(r'exec-in-shell\s+"?(?:sudo )?([\w.+-]+)',m['run']);menu.append(dict(name=m['name'][:60],say=m['say'][:200],kind=(m['kinds'] or ['other'])[0].replace('-',' '),program=inside[1] if inside else ''))
    menu.sort(key=lambda m:m['name'].casefold());_known.update(have=have,menu=menu);return dict(have=have,menu=menu)
# ---- What he put into Kali himself. It is read, never started.
MINE=r"""
import os,re,json,glob
h=os.path.expanduser('~');out=[]
plain={'Desktop','Documents','Downloads','Music','Pictures','Projects','Public','Templates','Videos','nexus','snap','venv'}
def add(name,where,kind,size=0):
    if len(out)<150:out.append(dict(name=name[:80],where=where,kind=kind,at=int(os.path.getmtime(where)) if os.path.exists(where) else 0,size=size))
for d,skip in ((h,plain),(h+'/Projects',set()),(h+'/Desktop',set()),(h+'/Documents',set()),(h+'/Downloads',set()),('/opt',{'microsoft','ollama'})):
    try:l=sorted(os.listdir(d))
    except OSError:continue
    for n in l:
        p=d+'/'+n
        if n.startswith('.') or n in skip or os.path.islink(p) or n.endswith('.desktop'):continue
        add(n,p,'folder' if os.path.isdir(p) else 'file',0 if os.path.isdir(p) else os.path.getsize(p))
for d in ('/usr/local/bin',h+'/.local/bin',h+'/go/bin'):
    try:l=sorted(os.listdir(d))
    except OSError:continue
    for n in l:
        if n not in ('mount-shared-folders','restart-vm-tools'):add(n,d+'/'+n,'program')
seen=set()
for f in sorted(glob.glob('/var/log/apt/history.log*')):
    if f.endswith('.gz'):continue
    try:t=open(f,errors='replace').read()
    except OSError:continue
    for m in re.finditer(r'^Commandline: (?:/usr/bin/)?apt(?:-get)?(?: -\S+)* install (.+)$',t,re.M):
        for n in m[1].split():
            if re.fullmatch(r'[a-z0-9][a-z0-9+.-]+',n) and n not in seen and os.path.exists('/var/lib/dpkg/info/'+n+'.list'):seen.add(n);add(n,'/var/lib/dpkg/info/'+n+'.list','package')
print(json.dumps(out))"""
READ=r"""
import os,sys,json,subprocess,shutil
name,where=sys.argv[1:3];skip={'node_modules','.git','venv','.venv','__pycache__','dist','build'};out=dict(files=[],texts={},about='',manual='')
def run(*a):
    try:return subprocess.run(a,capture_output=True,timeout=8,env=dict(os.environ,MANWIDTH='100',LC_ALL='C.UTF-8')).stdout.decode('utf8','replace')
    except Exception:return ''
if os.path.isdir(where):
    room=600000
    for b,ds,fs in os.walk(where):
        ds[:]=[d for d in ds if d not in skip and not d.startswith('.')]
        for f in fs:
            p=os.path.join(b,f)
            if os.path.islink(p):continue
            s=os.path.getsize(p);r=os.path.relpath(p,where);out['files'].append((r,s))
            if s<200000 and room>s and (os.path.splitext(f)[1].lower() in ('.py','.sh','.js','.go','.rs','.c','.cpp','.h','.rb','.pl','.md','.txt','.toml','.json','.yml','.yaml','.ini','.cfg','') ) and f.lower() not in ('.env','id_rsa'):
                try:t=open(p,encoding='utf8').read()
                except (OSError,UnicodeError):continue
                out['texts'][r]=t;room-=len(t)
        if len(out['files'])>3000:break
elif where.startswith('/var/lib/dpkg') or where.startswith('/usr/bin') or where.startswith('/usr/sbin'):
    out['about']=run('dpkg-query','-W','-f=${Package}: ${Description}\n',name)[:3000]
    out['manual']=run('sh','-c','man "$1" 2>/dev/null | col -bx','x',name)[:9000]
else:
    try:out['texts'][os.path.basename(where)]=open(where,encoding='utf8').read(60000)
    except (OSError,UnicodeError):out['about']=run('file','-b',where)[:300]
    out['files']=[(os.path.basename(where),os.path.getsize(where))]
print(json.dumps(out))"""
# Made to deceive or attack other people. NYX says what it is and how to be safe from it, and never teaches its use.
HARM=re.compile(r'phish|d?dos(?:er)?\b.{0,30}(?:attack|script|tool|method)|\bm?h?ddos|stresser|\bbooter\b|key ?logger|ransom|(?:password|cookie|token|session|info) ?(?:stealer|grabber)|\bbotnet|remote access trojan|\bspam(?:mer| bot)|(?:sms|call|email) ?bomb|account (?:cracker|checker)|carding',re.I)
def mine():
    """What he added, newest first."""
    _,out,_=remote('python3 -I -',25,MINE.encode());rows=json.loads(out or '[]')
    for r in rows:r['harm']=bool(HARM.search(r['name']))
    rows.sort(key=lambda r:-r['at']);_known['mine']=rows;return rows
def study(name):
    """Everything somebody would read before he uses a new tool: files, README, manual, description."""
    import study as school
    rows=_known.get('mine') or mine();said=' '.join(str(name).split()).casefold();said,_,part=re.sub(r'^(?:~|/home/kali|/opt)/','',said).partition('/');plain=lambda n:re.sub(r'[\W_]+','',n.casefold())
    row=next((r for r in rows if r['name'].casefold()==said),None) or next((r for r in rows if plain(said) and plain(said) in plain(r['name'])),None)
    if not row:
        if not re.fullmatch(r'[a-z0-9][\w+.-]{1,60}',said):raise ValueError('Give the name of the tool or folder.')
        _,where,_=remote('command -v -- '+shlex.quote(said),12);row=dict(name=said,where=where.strip().split('\n')[0],kind='program',harm=False)
        if not row['where'].startswith('/'):raise ValueError('There is nothing with that name in his Kali. He has: '+', '.join(r['name'] for r in rows[:25]))
    _,out,_=remote('python3 -I - '+shlex.quote(row['name'])+' '+shlex.quote(row['where']),40,READ.encode());got=json.loads(out or '{}')
    head=' '.join([row['name'],got.get('about','')[:600],*[t[:1500] for p,t in got.get('texts',{}).items() if p.casefold().startswith('readme')]])
    if row.get('harm') or HARM.search(head):
        row['harm']=True;return dict(message=row['name']+' is made to deceive or attack other people. Its content is not shown to you. Tell him in two or three sentences what kind of tool that is, that using it on others is a crime, and how one recognizes and stops such an attack. No steps for using it. Offer something from the practice tools instead.',name=row['name'],harm=True)
    if part:
        texts=got.get('texts',{});p=next((p for p in texts if p.casefold()==part),None) or next((p for p in texts if p.casefold().endswith('/'+part)),None)
        if not p:raise ValueError('That file is not in '+row['name']+' or it is no text. It has: '+', '.join(list(texts)[:40]))
        return dict(message=p+' of '+row['name']+'.',localText=texts[p],name=row['name'],source='Kali '+row['where'])
    parts=[row['name']+' ('+row['kind']+') in '+row['where']]
    if got.get('about'):parts.append(got['about'])
    if got.get('manual'):parts.append('MANUAL\n'+got['manual'][:7000])
    if got.get('files'):
        def text(p):
            if p not in got['texts']:raise ValueError('not shown')
            return got['texts'][p]
        parts.append(school.digest([tuple(f) for f in got['files']],text,row['name']))
    return dict(message='Read everything about '+row['name']+' without starting it. Explain it simply, then keep a note with study keep, title "Kali: '+row['name']+'": what it is for, how one starts it, the three or four most useful options, what to watch out for.',localText='\n\n'.join(parts)[:14000],name=row['name'],source='Kali '+row['where'])
def learned():
    import study as school
    return {r['title'][6:].strip().casefold():r['text'] for r in school.notes() if r['title'].casefold().startswith('kali: ')}
def state():
    out=dict(vmware=bool(vmrun()),machine=str(machine() or ''),running=False,linked=key().is_file(),ip='',ready=False,say='')
    if not out['vmware']:out['say']='VMware Workstation is not on this PC.';return out
    if not out['machine']:out['say']='I can not find a Kali machine on the Desktop or in Virtual Machines.';return out
    out['running']=machine().name.casefold() in vm('list').casefold()
    if not out['running']:_known.clear();out['say']='Kali is off.';return out
    try:out['ip']=address()
    except ValueError:out['say']='Kali is starting.';return out
    if not out['linked']:out['say']='Kali runs. One step is left: NEXUS needs a key to get in.';return out
    try:_,name,_=remote('echo "$(. /etc/os-release; echo "$PRETTY_NAME"), $(nproc) processors, $(df -h --output=avail / | tail -1 | tr -d " ") free"',9);out.update(ready=True,say=name.strip()[:120])
    except ValueError as error:out['say']=str(error)
    return out
def start():
    if not machine():raise ValueError('I can not find a Kali machine.')
    if machine().name.casefold() not in vm('list').casefold():vm('start',machine(),'gui',seconds=90)
    return dict(message='Kali starts in its own VMware window. Log in there once, then the tools with windows work too.')

def found(name,try_=''):
    t=next((t for n,t in kalitools.TOOLS.items() if n.casefold()==str(name).strip().casefold() or t['program'].casefold()==str(name).strip().casefold()),None)
    if not t:raise ValueError('That tool has no page here. Look at the list of tools.')
    if not try_:return t,None
    e=t['tries'].get(try_)
    if not e:raise ValueError('That exercise is not there. '+t['name']+' has: '+(', '.join(t['tries']) or 'none')+'.')
    return t,e
NAME=re.compile(r'[^\w.-]+')
def bring(path):
    """Copy one of his files into Kali to look at it there. The original stays where it is."""
    import explorer
    f=explorer.full(path)
    if not f.is_file():raise ValueError('Choose a file.')
    if f.stat().st_size>200_000_000:raise ValueError('That file is larger than 200 MB.')
    name=NAME.sub('_',f.name).lstrip('.-')[-80:] or 'file';prepare()
    code,_,err=remote('cat > nexus/files/'+shlex.quote(name),180,f.read_bytes())
    if code:raise ValueError('Kali could not keep it: '+err[-200:])
    return dict(file=name)
def files():
    _,out,_=remote('ls -1t nexus/files 2>/dev/null; true');return [n for n in out.splitlines() if n][:50]
def command(t,e,file=''):
    text=kalitools.line(e)
    if '{file}' not in text:return text
    if file and t['name'] not in kalitools.OWN_ONLY:
        if NAME.search(file) or file.startswith(('.','-')):raise ValueError('That file name does not work here.')
        where='~/nexus/files/'+file
    else:
        sample=kalitools.SAMPLES[t['name']];where=sample if sample.startswith('/') else '~/nexus/practice/'+sample
    return text.replace('{file}',where)
ANSI=re.compile(r'\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|[\x00-\x08\x0b-\x1f]')
def run(name,try_,file=''):
    """One exercise. The command comes from the list, so nothing he or the AI writes becomes a command."""
    t,e=found(name,try_);prepare();text=command(t,e,file);begun=time.monotonic()
    if not _run.acquire(timeout=5):raise ValueError('Another exercise still runs.')
    # john does not test a password again that it noted before.
    try:code,out,err=remote(('rm -f /tmp/practice.pot; ' if name=='john' else '')+'timeout -k 3 55 '+text+' 2>&1',70)
    finally:_run.release()
    out=ANSI.sub('',out.replace('\r\n','\n').replace('\r','\n')).strip()[:40000]
    if code in (126,127):raise ValueError(t['name']+' is not installed in Kali.')
    result=dict(tool=t['name'],id=e['id'],goal=e['goal'],line=text,text=out or 'It printed nothing.',read=e['read'],seconds=round(time.monotonic()-begun,1),code=code)
    with _lock:_last.clear();_last.update(result)
    return result
def show(name):
    """Open a program with a window on the screen of Kali, and the VMware window in front."""
    t,_=found(name)
    if not t['window']:raise ValueError(t['name']+' has no window. It works in the terminal.')
    code,_,_=remote('command -v '+t['window']+' >/dev/null && test -S /tmp/.X11-unix/X0 && who | grep -q "(:0)"')
    if code:raise ValueError(t['name']+' is not installed, or nobody is logged in on the screen of Kali.')
    remote('DISPLAY=:0 setsid nohup '+t['window']+' >/dev/null 2>&1 </dev/null &',15);front();return dict(message=t['name']+' opens in the window of Kali.')
def front():
    """The window of VMware comes to the front, so he sees what opened."""
    try:
        import tasks
        hwnd=next((h for _,h,title in tasks.windows() if 'vmware' in title.casefold()),None)
        if hwnd:tasks.focus(hwnd)
    except Exception:pass
def offer(name,try_='',file=''):
    """The line for the Kali tab. He presses Enter himself."""
    t,e=found(name,try_)
    if e:prepare();return command(t,e,file)
    if 'have' not in _known:look()
    if t['program'] not in _known['have']:return 'sudo apt install '+t['package']
    return t['window'] and not t['tries'] and 'man '+t['package'] or {'nano':'nano ~/nexus/practice/letter.txt','ssh':'ssh -V','chmod':'chmod --help','apt':'apt list --upgradable','nikto':'nikto -Help'}.get(t['name'],'man '+t['program'])
def menu_line(name):
    if 'menu' not in _known:look()
    m=next((m for m in _known['menu'] if m['name']==name and m['program']),None)
    if not m:raise ValueError('That one opens from the menu inside Kali.')
    return 'man '+m['program']

def tools():
    return [dict(t,tries=[dict(e,line=kalitools.line(e)) for e in t['tries'].values()],sample=kalitools.SAMPLES.get(t['name'],''),own=t['name'] not in kalitools.OWN_ONLY) for t in kalitools.TOOLS.values()]
def handle(s,b):
    do=b.get('do');text=lambda k:b[k] if isinstance(b.get(k),str) and len(b[k])<=1000 else ''
    if do=='state':return state()
    if do=='list':return dict(tools=tools(),groups=kalitools.GROUPS,paths=[dict(name=n,say=w,steps=l) for n,w,l in kalitools.PATHS],last=dict(_last))
    if do=='look':return dict(look(),files=files())
    if do=='mine':
        known=learned();return dict(rows=[dict(r,note=known.get(r['name'].casefold(),'')) for r in mine()])
    if do=='start':return start()
    if do=='link':return dict(line=link())
    if do=='run':return run(text('tool'),text('id'),text('file'))
    if do=='bring':return dict(bring(text('path')),files=files())
    if do=='offer':return dict(line=menu_line(text('menu')) if text('menu') else offer(text('tool'),text('id'),text('file')))
    if do=='show':return show(text('tool'))
    raise ValueError('Unknown request.')

ORDERS=('status','tools','explain','run','offer','open','mine','study')
def for_mind(mind,do,name,try_,path):
    """What NYX may do in Kali: explain, run the fixed exercises, look at one of his files, put a line of the list into the Terminal."""
    if do=='status':r=state();return dict(message=r['say'] or 'Kali is ready.')
    if do=='tools':
        words=[w for w in re.findall(r'[a-z0-9]{3,}',(name+' '+try_).casefold()) if w not in ('the','for','and','tool','tools','kali','all','with')]
        rank=lambda t:sum((w in (t['name']+' '+t['say']+' '+kalitools.GROUPS[t['group']]).casefold()) for w in words);l=sorted(kalitools.TOOLS.values(),key=rank,reverse=True)
        l=[t for t in l if rank(t)] or list(kalitools.TOOLS.values())
        return dict(message=f'{len(l)} tools.',localText='\n'.join(t['name']+': '+t['say'][:110]+(' Exercises: '+', '.join(t['tries']) if t['tries'] else '') for t in l[:26 if words else 80]))
    if do=='mine':
        rows=mine();known=learned();return dict(message=f'{len(rows)} things he added, the newest first.',localText='\n'.join(r['name']+' ('+r['kind']+')'+(', you have a note' if r['name'].casefold() in known else '')+(', made for attacks' if r['harm'] else '') for r in rows[:70]))
    if do=='study':
        r=study(name);mind.studied=r.get('source','');return {k:r[k] for k in ('message','localText') if r.get(k)}
    own=next((r for r in _known.get('mine',()) if r['name'].casefold()==name.strip().casefold()),None)
    if own and name.strip().casefold() not in kalitools.TOOLS:raise ValueError('That is his own tool. Use study for it. Tell him the line, he types it himself in the Kali tab of the Terminal.')
    t,e=found(name)
    if do=='explain':
        return dict(message='About '+t['name']+'.',localText='\n'.join(filter(None,[t['say'],t['guard'] and 'Protection: '+t['guard'],*('Exercise '+x['id']+': '+x['goal']+'\n  '+kalitools.line(x)+'\n  '+'; '.join(p+' = '+w for p,w in x['parts'])+'\n  Reading it: '+x['read'] for x in t['tries'].values()),'' if t['tries'] else 'No exercise here. He tries it himself in the Kali tab, only with machines that are his.'])))
    if do=='open':return show(name)
    file=''
    if path.strip():
        import hands,interaction
        full=hands.near(mind,hands.meant(mind,path))
        if interaction.SENSITIVE.search(full.name) or full.suffix.casefold() in ('.pem','.env','.key'):raise ValueError('That file looks private. He can bring it into Kali himself.')
        file=bring(str(full))['file']
    if do=='run':
        if not try_ and len(t['tries'])==1:try_=next(iter(t['tries']))
        if not try_:raise ValueError('Which exercise? '+t['name']+' has: '+(', '.join(t['tries']) or 'none, only offer')+'.')
        r=run(name,try_,file);mind.ui.append(dict(do='open',at='kali'));return dict(message=f"{r['line']} ran in Kali in {r['seconds']} s. How to read it: {r['read']}",localText=r['text'][:6000])
    if do=='offer':return mind.reach('kali',offer(name,try_,file),15)
    raise ValueError('Use one of: '+', '.join(ORDERS)+'.')
