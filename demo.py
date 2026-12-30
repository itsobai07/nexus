"""NEXUS for looking at, without a key and without touching this PC: fictional files, a small pretend internet and mailbox, and recorded runs of the real AI.
    python demo.py          opens it in a browser window of its own. Close the window to end it.
Everything it writes lies in a temporary folder that is deleted at the end."""
import os,shutil,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
def main():
    import ready
    home=tempfile.mkdtemp(prefix='nexus-demo-');quiet=getattr(subprocess,'CREATE_NO_WINDOW',0)
    # -S: no installed packages, so a demo that needs one breaks here too and not only at a stranger's.
    server=subprocess.Popen([sys.executable,'-E','-s','-S','-B',str(ROOT/'tests'/'desk'/'bench.py'),'demo',*(['quick'] if '--quick' in sys.argv else [])],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=dict(os.environ,LOCALAPPDATA=home,TEMP=home,TMP=home,NYX_NO_LOG='1'),creationflags=quiet)
    try:
        said=[]
        for line in server.stdout:
            said.append(line.decode('utf8','replace'))
            if line.startswith(b'bench ready'):break
        else:print('The demo could not start:\n'+''.join(said[-12:]));return 1
        import threading
        threading.Thread(target=lambda:[None for _ in server.stdout],daemon=True).start()       # its lines are not needed, but the pipe must not fill up
        url='http://127.0.0.1:8438/desk';print('The demo is at '+url)
        if '--no-window' in sys.argv:server.wait();return 0
        page=ready.edge() or ready.chrome()
        if not page:print('No Edge or Chrome found. Open the address in your browser, and press Ctrl + C here to end the demo.');server.wait();return 0
        subprocess.run([str(page),'--app='+url,'--user-data-dir='+str(Path(home)/'page'),'--no-first-run','--no-default-browser-check','--start-maximized'])
        return 0
    except KeyboardInterrupt:return 0
    finally:
        server.kill();server.wait();shutil.rmtree(home,ignore_errors=True)
if __name__=='__main__':sys.exit(main())
