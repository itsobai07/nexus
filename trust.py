"""Jobs he told NYX not to ask about any more. Only the button "Always allow" on a card adds one, and Settings takes it back.
Sending, buying, deleting, commands, power and passwords are never in this list."""
import json,os,re,threading
import nyx

_lock=threading.Lock()
BROWSERS=('chrome','msedge','firefox','brave','opera','vivaldi','iexplore')
NAME=re.compile(r'(?:hands|close):[^\x00-\x1f]{1,60}|files|make')
def _file():return nyx.DATA/'trusted.json'

def job(kind,value):
    """The name of this kind of job, or None when it always has to ask."""
    # A web page may contain orders for NYX, so work in a browser is asked for each time.
    if kind=='hands':return None if value[0].casefold() in BROWSERS else 'hands:'+value[0].casefold()[:60]
    if kind=='close':
        import actions
        try:
            row=actions.target(value if isinstance(value,str) else value[0])
            # Administrator rights are asked for every time.
            return None if row.get('admin') else 'close:'+row['name'].casefold()[:60]
        except (ValueError,KeyError,TypeError):return None
    if kind=='files' and value[0] in ('move','rename'):return 'files'
    if kind=='make':return 'make'
    return None

def free():
    """His choice in Settings, NYX: only risky things ask. Then work in apps, his own programs and changes that "undo" takes back run at once.
    Sending, paying, deleting, installing programs, administrator and ending programs ask in every case."""
    try:return json.loads((nyx.DATA/'preferences.json').read_text(encoding='utf8')).get('freedom')=='risky'
    except (OSError,ValueError,AttributeError):return False
def risky(kind,value):
    """Does this card stay even then?"""
    if kind=='files':return value[0] not in ('move','rename','edit','tidy')
    if kind in ('close','make','hands'):return job(kind,value) is None and kind=='close'
    return kind not in ('layout','fill')
def words(name):
    what,_,app=name.partition(':')
    app=app[:1].upper()+app[1:]
    return {'hands':f'Work in {app}','close':f'Close {app}','files':'Move and rename files','make':'Write new files'}[what]

def allowed():
    with _lock:
        try:return [n for n in json.loads(_file().read_text(encoding='utf8')) if isinstance(n,str) and NAME.fullmatch(n)][:100]
        except (OSError,ValueError,TypeError):return []
def _save(names):
    path=_file()
    path.parent.mkdir(parents=True,exist_ok=True)
    part=path.with_suffix('.part')
    part.write_text(json.dumps(names),encoding='utf8')
    os.replace(part,path)
def add(name):
    if not NAME.fullmatch(name):raise ValueError('This job always asks.')
    names=allowed()
    if name not in names:_save(names+[name])
def forget(name):_save([n for n in allowed() if n!=name])
def handle(b):
    if isinstance(b.get('forget'),str):forget(b['forget'])
    return dict(jobs=[dict(id=n,name=words(n)) for n in allowed()])
