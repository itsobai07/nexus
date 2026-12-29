"""The own PIN of NEXUS. It has nothing to do with the PIN of Windows: who knows one does not know the other.
Only a slow, salted hash is kept. Wrong tries make the next one wait, longer each time, also after a restart."""
import hashlib,json,re,secrets,threading,time
import nyx
_lock=threading.Lock();FREE=5
def _place():return nyx.DATA/'pin.json'
def _kept():
    try:v=json.loads(_place().read_text(encoding='utf8'));return v if isinstance(v,dict) and v.get('hash') and v.get('salt') else {}
    except (OSError,ValueError):return {}
def _keep(v):nyx.DATA.mkdir(parents=True,exist_ok=True);t=_place().with_suffix('.tmp');t.write_text(json.dumps(v),encoding='utf8');t.replace(_place())
def _hash(text,salt):return hashlib.scrypt(text.encode(),salt=bytes.fromhex(salt),n=2**15,r=8,p=1,maxmem=2**26).hex()
def chosen():return bool(_kept())
def check(text):
    """True, or a ValueError that says what to do."""
    with _lock:
        v=_kept();now=time.time();wait=min(v.get('until',0)-now,3600)
        if not v:raise ValueError('No NEXUS PIN is chosen yet.')
        if wait>0:raise ValueError('Too many wrong tries. Wait '+(f'{int(wait)+1} seconds' if wait<90 else f'{int(wait/60)+1} minutes')+', or open NEXUS with your iPhone.')
        if isinstance(text,str) and len(text)<=12 and secrets.compare_digest(_hash(text,v['salt']),v['hash']):
            if v.get('wrong'):_keep(dict(hash=v['hash'],salt=v['salt']))
            return True
        n=v.get('wrong',0)+1;_keep(dict(v,wrong=n,until=now+min(3600,30*2**(n-FREE)) if n>=FREE else 0))
        import journal
        journal.add(how='button',card='NEXUS PIN',answer=f'wrong PIN, try {n}')
        raise ValueError('That is not the PIN.'+(f' {FREE-n} more tries before you have to wait.' if n<FREE else ' Now you have to wait.'))
def choose(new,old=None,free=False):
    """A new PIN. free: he just came in with Face ID on his iPhone, so a forgotten one is no problem."""
    if not isinstance(new,str) or not re.fullmatch(r'\d{6,12}',new):raise ValueError('Take 6 to 12 digits.')
    if len(set(new))<3 or new in '01234567890123456789' or new in '98765432109876543210':raise ValueError('That one is too easy to guess. Take another.')
    if chosen() and not free:check(old)
    salt=secrets.token_hex(16);_keep(dict(hash=_hash(new,salt),salt=salt))
    import journal
    journal.add(how='button',card='NEXUS PIN',answer='a new PIN was chosen');return dict(set=True)
