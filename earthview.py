"""Earth: the open source app God's Eye View (MIT, by Bilawal Sidhu) runs beside NEXUS on this PC and is shown inside it.
It starts when he opens Earth and ends with NEXUS. Its folder stands beside Nexus05, the changes for NEXUS are on its branch "nexus"."""
import atexit,os,shutil,socket,subprocess,threading,time,urllib.request
from pathlib import Path

HOME=Path(__file__).resolve().parent.parent/'gods-eye-view'
_lock,_run=threading.Lock(),None
def free():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def start(page):
    """The address of the running Earth. page is the address of NEXUS, the only one that may show it."""
    global _run
    with _lock:
        if _run and _run[0].poll() is None:return dict(url=_run[1])
        node=shutil.which('node')
        if not (HOME/'dist'/'index.html').exists() or not node:raise ValueError('The Earth app is not installed on this PC. It belongs in the folder gods-eye-view beside Nexus05, built with "npx vite build", and needs Node.js.')
        port=free()
        env={k:v for k,v in os.environ.items() if not k.endswith(('_API_KEY','_TOKEN'))}|dict(HOST='127.0.0.1',PORT=str(port),GEV_EMBED_FRAME_ANCESTORS='http://'+page)
        child=subprocess.Popen([node,str(HOME/'nexus-serve.mjs'),str(port)],cwd=HOME,env=env,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        # "localhost" is another site than 127.0.0.1 for the browser, so the Earth gets a process of its own and never blocks NEXUS.
        _run=(child,f'http://localhost:{port}')
        for _ in range(120):
            if child.poll() is not None:break
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/manifest.webmanifest',timeout=2):return dict(url=_run[1])
            except OSError:time.sleep(.15)
        child.kill();_run=None
        raise ValueError('The Earth did not start. Try again.')
@atexit.register
def stop():
    global _run
    if _run:_run[0].kill();_run=None
