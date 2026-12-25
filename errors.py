"""Local trace of unexpected failures. Types and code places only, never messages or content."""
from datetime import datetime
from pathlib import Path
import re,threading,traceback
import nyx

ROOT=Path(__file__).resolve().parent
LIMIT=200000
_lock=threading.Lock()

def note(where,kind):
    """Append one line. A logging failure must never break the reply it describes."""
    line=' '.join([datetime.now().isoformat(timespec='seconds'),re.sub(r'[^\w /.-]','',where)[:40],
                   re.sub(r'[^\w .:<-]' if ' ' in kind else r'\W','',kind)[:300]])
    try:
        with _lock:
            path=nyx.DATA/'errors.log'
            path.parent.mkdir(parents=True,exist_ok=True)
            if path.exists() and path.stat().st_size>LIMIT:path.replace(nyx.DATA/'errors.old.log')
            with path.open('a',encoding='utf8') as out:out.write(line+'\n')
    except OSError:pass

def record(where,exc):
    frames=[f'{Path(f.filename).name}:{f.lineno}' for f in traceback.extract_tb(exc.__traceback__)
            if Path(f.filename).resolve().is_relative_to(ROOT)]
    note(where,type(exc).__name__+' '+' < '.join(reversed(frames[-6:])))
