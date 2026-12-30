"""NEXUS on the iPhone away from home. The laptop calls out to Cloudflare, and Cloudflare hands the iPhone through under an address of his own domain.
Nothing is opened in the router. The program is Cloudflare's own (cloudflared). Its key goes from Cloudflare straight to this laptop, into his folder.
Whoever finds the address sees an empty page: only the paired iPhone gets more (phone.py, Far). Cloudflare itself stands in between and could read along."""
import json,os,re,secrets,shutil,socket,subprocess,threading,time
from pathlib import Path
import nyx
_lock=threading.Lock();_run=[None];_task=dict(step='',error='',link='');QUIET=getattr(subprocess,'CREATE_NO_WINDOW',0)
def box():return nyx.DATA/'away'
def program():
    own=box()/'cloudflared.exe'
    if own.is_file():return str(own)
    for base in (os.environ.get('ProgramFiles(x86)',''),os.environ.get('ProgramFiles','')):
        if base and (Path(base)/'cloudflared'/'cloudflared.exe').is_file():return str(Path(base)/'cloudflared'/'cloudflared.exe')
    return shutil.which('cloudflared') or ''
def kept():
    try:v=json.loads((box()/'far.json').read_text(encoding='utf8'));return v if isinstance(v,dict) else {}
    except (OSError,ValueError):return {}
def keep(v):box().mkdir(parents=True,exist_ok=True);t=box()/'far.tmp';t.write_text(json.dumps(v),encoding='utf8');t.replace(box()/'far.json')
def host():return kept().get('host','')
def on():p=_run[0];return bool(p and p.poll() is None)
def facts():
    k=kept();return dict(host=k.get('host',''),on=on(),wanted=bool(k.get('on')),has=bool(program()),step=_task['step'],error=_task['error'],link=_task['link'])
def call(*args,seconds=60,env=None):
    r=subprocess.run([program(),'tunnel',*args],capture_output=True,timeout=seconds,env=env,creationflags=QUIET);return r.returncode,(r.stdout+r.stderr).decode('utf8','replace')
NAME=re.compile(r'(?=.{4,80}$)[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?){2,4}')
def connect(host_):
    """Once: he allows it on the page of Cloudflare, everything after that happens by itself."""
    name=str(host_).strip().casefold().removeprefix('https://').strip('/')
    if not NAME.fullmatch(name):raise ValueError('Write an address of your own domain, like nexus.example.com.')
    if not program():raise ValueError('Cloudflare\'s program is missing. Install "cloudflared" from the app manager first.')
    with _lock:
        if _task['step']:raise ValueError('It is being connected already.')
        _task.update(step='Allow it on the page of Cloudflare: choose the domain '+'.'.join(name.split('.')[1:]),error='',link='')
    threading.Thread(target=_connect,args=(name,),daemon=True).start();return facts()
def _connect(name):
    home=box()/'login';shutil.rmtree(home,True);p=None
    try:
        # Its folder for this one sign-in, so nothing lands in his other Cloudflare work.
        home.mkdir(parents=True);env=dict(os.environ,USERPROFILE=str(home),HOME=str(home));cert=home/'.cloudflared'/'cert.pem'
        p=subprocess.Popen([program(),'tunnel','login'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,env=env,creationflags=QUIET)
        def read():
            for line in iter(p.stdout.readline,b''):
                if m:=re.search(rb'https://dash\.cloudflare\.com/\S+',line):_task['link']=m[0].decode()
        threading.Thread(target=read,daemon=True).start();end=time.monotonic()+600
        while p.poll() is None and time.monotonic()<end:time.sleep(.3)
        if p.poll() is None:raise ValueError('Nobody allowed it on the page of Cloudflare.')
        if not cert.is_file():raise ValueError('Cloudflare did not allow it.')
        _task.update(step='Making the address '+name,link='');old=kept();stop();paper=box()/'tunnel.json';paper.unlink(missing_ok=True);title='nexus-'+(re.sub(r'[^a-z0-9]+','-',socket.gethostname().casefold()).strip('-') or 'laptop')+'-'+secrets.token_hex(2)
        code,said=call('--origincert',str(cert),'create','--credentials-file',str(paper),title)
        if code or not paper.is_file():raise ValueError('Cloudflare did not make the tunnel: '+last(said))
        id_=json.loads(paper.read_text(encoding='utf8'))['TunnelID'];again=['--overwrite-dns'] if old.get('host')==name else []
        code,said=call('--origincert',str(cert),'route','dns',*again,id_,name)
        if code:
            call('--origincert',str(cert),'delete','-f',id_);paper.unlink(missing_ok=True)
            raise ValueError('That address is taken in your domain. Choose another one.' if 'already exists' in said else 'Cloudflare did not make the address: '+last(said))
        if old.get('id'):call('--origincert',str(cert),'delete','-f',old['id'])
        keep(dict(host=name,id=id_,on=True));start()
    except (ValueError,OSError,KeyError,subprocess.SubprocessError) as e:_task['error']=str(e)[:240] if isinstance(e,ValueError) and not isinstance(e,json.JSONDecodeError) else 'That did not work. Is the internet there?'
    finally:
        if p and p.poll() is None:p.kill()
        # This paper could change his whole domain. It was needed for these three orders only.
        shutil.rmtree(home,True);_task.update(step='',link='')
last=lambda said:re.sub(r'\S*Z (?:ERR|INF|WRN) ','',(said.strip().split('\n') or [''])[-1])[:160]
def start():
    """The line to Cloudflare. It comes back by itself after a power cut, and ends with NEXUS."""
    import phone
    k=kept()
    if not k.get('host') or not k.get('id') or not program():raise ValueError('Connect your domain first.')
    phone.run_far()
    with _lock:
        if on():return
        paper=box()/'config.yml';paper.write_text(json.dumps({'tunnel':k['id'],'credentials-file':str(box()/'tunnel.json'),'ingress':[{'hostname':k['host'],'service':f'http://127.0.0.1:{phone.FAR}'},{'service':'http_status:404'}]}),encoding='utf8')
        p=_run[0]=subprocess.Popen([program(),'tunnel','--no-autoupdate','--config',str(paper),'run'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,creationflags=QUIET)
    def watch():
        p.wait()
        if _run[0] is p:
            time.sleep(15)
            if _run[0] is p:
                try:start()
                except (ValueError,OSError):pass
    threading.Thread(target=watch,daemon=True).start()
def stop():
    with _lock:
        p=_run[0]
        if p and p.poll() is None:p.kill()
        _run[0]=None        # only now, or a line that could not be ended would count as closed
def switch(value):
    if value:keep(dict(kept(),on=True));start()
    else:
        # The line first: a full disk must not keep it open.
        try:stop()
        finally:keep(dict(kept(),on=False))
    return facts()
def begin():
    if kept().get('on'):
        try:start()
        except (ValueError,OSError):pass
import atexit;atexit.register(stop)
