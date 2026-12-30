"""What NYX does by himself: at a time, or when something happens on this PC.
A routine only says something, or gives NYX one of his own sentences. The sentence then runs like every other one, with its cards."""
import json,os,re,secrets,threading,time
from collections import deque
from datetime import datetime
import errors,nyx,operations,tasks

WHEN={'daily':'at a time','battery':'the battery gets low','opens':'an app opens','closes':'an app closes','download':'a download is finished','online':'a new program goes online','hung':'an app does not answer'}
DAYS=('mon','tue','wed','thu','fri','sat','sun')
LIMIT=30
_lock=threading.RLock()
_rows=None
_events=deque(maxlen=20)
_thread=None
_seen={}                # what the last look found, for each kind

def _file():return nyx.DATA/'routines.json'
def checked(r):
    """One routine with only known parts."""
    when,detail,task=r.get('when'),' '.join(str(r.get('detail') or '').split())[:80],' '.join(str(r.get('task') or '').split())[:300]
    if when not in WHEN:raise ValueError('Choose when: '+', '.join(WHEN))
    if when=='daily':
        m=re.fullmatch(r'([01]?\d|2[0-3]):([0-5]\d)(?: ((?:'+'|'.join(DAYS)+r')(?:,(?:'+'|'.join(DAYS)+r'))*))?',detail.casefold().replace(', ',','))
        if not m:raise ValueError('Give the time like 07:30, or 07:30 mon,tue for some days. For one single time use do("remind me tomorrow at 5 to call Sara") instead.')
        detail=f'{int(m[1]):02}:{m[2]}'+(' '+','.join(d for d in DAYS if d in m[3].split(',')) if m[3] else '')
    elif when=='battery':
        m=re.fullmatch(r'(\d{1,2}) ?%?',detail or '20')
        if not m or not 5<=int(m[1])<=95:raise ValueError('Give the battery level between 5 and 95.')
        detail=m[1]
    elif when in ('opens','closes') and not detail:raise ValueError('Which app?')
    if when=='daily' and not task:raise ValueError('What should happen then?')
    return dict(id=r['id'] if re.fullmatch(r'[0-9a-f]{12}',str(r.get('id'))) else secrets.token_hex(6),when=when,detail=detail,task=task,on=r.get('on') is not False)
def _load():
    global _rows
    if _rows is None:
        _rows=[]
        try:saved=json.loads(_file().read_text(encoding='utf8'))
        except (OSError,ValueError):saved=[]
        for r in saved if isinstance(saved,list) else ():
            try:_rows.append(checked(r))
            except (ValueError,TypeError,AttributeError,KeyError):continue
        _rows=_rows[:LIMIT]
    return _rows
def _save():
    path=_file()
    path.parent.mkdir(parents=True,exist_ok=True)
    part=path.with_suffix('.part')
    part.write_text(json.dumps(_rows),encoding='utf8')
    os.replace(part,path)

def said(r):
    d=r['detail']
    when={'daily':lambda:('Every day' if ' ' not in d else 'On '+d.split(' ')[1].replace(',',', '))+' at '+d.split(' ')[0],'battery':lambda:'When the battery is under '+d+'%','opens':lambda:'When '+d+' opens','closes':lambda:'When '+d+' closes'}.get(r['when'],lambda:'When '+WHEN[r['when']])()
    return dict(r,title=when,does=r['task'] or 'NYX tells you')
def rows():
    with _lock:return [said(r) for r in _load()]
def is_order(task):return bool(task) and not re.match(r'(?:say|tell me)\b',task,re.I)
def add(r):
    r=checked(r)
    with _lock:
        have=_load()
        if any((x['when'],x['detail'].casefold(),x['task'].casefold())==(r['when'],r['detail'].casefold(),r['task'].casefold()) for x in have):raise ValueError('This routine is already there.')
        if len(have)>=LIMIT:raise ValueError('Thirty routines are enough. Remove one first.')
        have.append(r);_save()
    start()
    return said(r)
def remove(key):
    with _lock:
        have=_load();gone=[r for r in have if r['id']==key]
        have[:]=[r for r in have if r['id']!=key]
        if gone:_save()
        return bool(gone)
def switch(key,on):
    with _lock:
        for r in _load():
            if r['id']==key:r['on']=on is True
        _save()

def tell(text,order=''):
    """Something for him. The page fetches it once."""
    with _lock:_events.append(dict(id=secrets.token_hex(5),text=str(text)[:300],order=order,at=time.time()))
def events():
    """Handed out once. An order that waited more than ten minutes, because NEXUS was locked, is only mentioned."""
    with _lock:
        out=[]
        while _events:
            e=_events.popleft()
            late=time.time()-e['at']
            if late>3600:continue
            out.append(dict(e,order='',text='While you were away it was time for: '+e['order']) if e['order'] and late>600 else e)
        return out

def fire(r,what):
    task=r['task']
    if is_order(task):tell(what,task)
    else:tell(re.sub(r'^(?:say|tell me)(?: that| to)?:? ?','',task,flags=re.I) or what)

def running():return {a['name'].casefold():a for a in tasks.apps() if not str(a.get('title','')).startswith('NEXUS // ')}
PART=('.crdownload','.part','.partial','.tmp','.download','.opdownload')
def downloads():
    folder=operations.HOME/'Downloads'
    try:
        with os.scandir(folder) as found:return {e.name:e.stat().st_size for e in found if e.is_file() and not e.name.lower().endswith(PART) and not e.name.startswith(('.','~','desktop.ini'))}
    except OSError:return None

def look(now=None):
    """One round. Only what a routine asks for is looked at."""
    now=now or datetime.now()
    with _lock:active=[dict(r) for r in _load() if r['on']]
    kinds={r['when'] for r in active}
    of=lambda kind:[r for r in active if r['when']==kind]
    for r in of('daily'):
        clock,_,days=r['detail'].partition(' ')
        h,m=map(int,clock.split(':'))
        late=(now-now.replace(hour=h,minute=m,second=0,microsecond=0)).total_seconds()
        if 0<=late<120 and (not days or DAYS[now.weekday()] in days.split(',')) and _seen.get(r['id'])!=now.date():
            _seen[r['id']]=now.date()
            fire(r,'It is '+clock+'.')
    if 'battery' in kinds:
        import device
        b=device.battery()
        for r in of('battery') if b else ():
            low=not b['plugged'] and b['percent']<int(r['detail'])
            if low and not _seen.get(r['id']):fire(r,f"The battery is at {b['percent']}%. Plug the PC in.")
            _seen[r['id']]=low
    if kinds&{'opens','closes','hung'}:
        apps=running();before=_seen.get('apps')
        if before is not None:
            for r in of('opens'):
                for n in apps.keys()-before.keys():
                    if n in r['detail'].casefold() or r['detail'].casefold() in n:fire(r,r['detail']+' is open.')
            for r in of('closes'):
                for n in before.keys()-apps.keys():
                    if n in r['detail'].casefold() or r['detail'].casefold() in n:fire(r,r['detail']+' is closed.')
            for r in of('hung'):
                for n,a in apps.items():
                    if a.get('hung') and before.get(n,{}).get('hung') and n not in _seen.setdefault('told',set()):_seen['told'].add(n);fire(r,n[:1].upper()+n[1:]+' does not answer. Give it a moment, or ask me to close it.')
                    if not a.get('hung'):_seen.setdefault('told',set()).discard(n)
        _seen['apps']=apps
    else:_seen.pop('apps',None)
    if 'download' in kinds:
        files=downloads();before,sizes=_seen.get('files'),_seen.get('sizes',{})
        if files is not None:
            if before is not None:
                for n in files.keys()-before:
                    # Two looks with the same size: nothing is written any more.
                    if sizes.get(n)==files[n]:
                        before.add(n)
                        for r in of('download'):fire(r,n+' is in Downloads now.')
                before&=files.keys()
            else:_seen['files']=set(files)
            _seen['sizes']=files
    else:_seen.pop('files',None)
    if 'online' in kinds and time.monotonic()-_seen.get('online_at',-99)>15:
        import livemap
        _seen['online_at']=time.monotonic()
        known={a['app'].casefold():a for a in livemap.connections()};before=_seen.get('online')
        if before is not None:
            for n in known.keys()-before:
                for r in of('online'):fire(r,known[n]['app']+' went online for the first time since NEXUS started.')
        _seen['online']=(before or set())|known.keys()

def loop():
    while True:
        time.sleep(4)
        try:look()
        except Exception as error:
            errors.record('routines',error);time.sleep(20)
def start():
    global _thread
    if _thread or not tasks.win:return
    _thread=threading.Thread(target=loop,daemon=True);_thread.start()

def handle(b):
    """Settings: list, watch switches, remove. NYX adds his own through a card."""
    if b.get('remove'):remove(b['remove'])
    elif b.get('switch'):switch(b['switch'],b.get('on'))
    elif b.get('watch') in ('battery','download','online','hung'):add(dict(when=b['watch'],detail='20' if b['watch']=='battery' else '',task=''))
    return dict(routines=rows())

def card(value):
    r=said(dict(value,id=''))
    return value,'Add this routine?',dict(scope='Routine',button='Add it',explanation='It runs by itself until you remove it in Settings > Routines. Risky steps still ask you each time.',rows=[dict(label='When',value=r['title']),dict(label='What',value=r['does'])])
