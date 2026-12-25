"""Countdown timers. They live only while NYX is open."""
import secrets,threading,time

LIMIT,LONGEST=5,24*3600
_lock=threading.Lock()
_timers=[]

def add(seconds,label=''):
    if type(seconds)!=int or not 1<=seconds<=LONGEST:raise ValueError('Use a time from one second to 24 hours.')
    with _lock:
        if len(_timers)>=LIMIT:raise ValueError('Five timers are already running. Cancel one first.')
        timer=dict(id=secrets.token_hex(6),label=label.strip()[:60],ends=time.monotonic()+seconds)
        _timers.append(timer)
        return dict(timer)

def running():
    """Every timer that has not ended, soonest first, with the seconds left."""
    now=time.monotonic()
    with _lock:return sorted((dict(id=t['id'],label=t['label'],left=max(1,round(t['ends']-now))) for t in _timers if t['ends']>now),key=lambda t:t['left'])

def due():
    """Timers that ended. Each one is handed out exactly once."""
    now=time.monotonic()
    with _lock:
        ended=[t for t in _timers if t['ends']<=now]
        _timers[:]=[t for t in _timers if t['ends']>now]
        return [dict(id=t['id'],label=t['label']) for t in ended]

def cancel(label=None):
    """Cancel one timer by name, the only one, or all with '*'. Returns how many ended."""
    with _lock:
        match=[t for t in _timers if label=='*' or not label or t['label'].casefold()==label.casefold()]
        if not match:raise ValueError('No timer is running.' if not _timers else 'No timer has that name. '+names(_timers))
        if len(match)>1 and label!='*':raise ValueError('Which timer? '+names(match)+' Or say "cancel all timers".')
        _timers[:]=[t for t in _timers if t not in match]
        return len(match)

def drop(key):
    """Cancel exactly this timer. False when it already ended."""
    with _lock:
        left=[t for t in _timers if t['id']!=key]
        gone=len(left)!=len(_timers)
        _timers[:]=left
        return gone

def names(items):return 'Running: '+', '.join(t['label'] or 'unnamed' for t in items)+'.'

def words(seconds):
    parts=[(seconds//3600,'hour'),(seconds%3600//60,'minute'),(seconds%60,'second')]
    return ' '.join(f'{n} {unit}'+('s' if n!=1 else '') for n,unit in parts if n) or '0 seconds'

# ---- Alarms at a time of day. They are saved, so closing NYX does not lose them.
import json,os,re
from datetime import datetime,timedelta
from pathlib import Path
_alarms=None
def store():return Path(os.environ.get('LOCALAPPDATA',Path.home()/'.config'))/'Nexus05'/'alarms.json'

def _load():
    """The saved alarms. A damaged file counts as empty and is replaced by the next save."""
    global _alarms
    if _alarms is None:
        try:
            rows=json.loads(store().read_text(encoding='utf8'))
            _alarms=[dict(id=str(r['id'])[:20],label=str(r['label'])[:60],when=float(r['when'])) for r in rows][:20]
        except (OSError,ValueError,TypeError,KeyError):_alarms=[]
    return _alarms

def _save():
    path=store()
    path.parent.mkdir(parents=True,exist_ok=True)
    part=path.with_suffix('.part')
    part.write_text(json.dumps(_alarms),encoding='utf8')
    os.replace(part,path)

def forget_loaded():
    global _alarms
    _alarms=None

def alarm(when,label=''):
    with _lock:
        rows=_load()
        if len(rows)>=20:raise ValueError('Twenty alarms are already set. Cancel one first.')
        row=dict(id=secrets.token_hex(6),label=label.strip()[:60],when=when.timestamp())
        rows.append(row)
        _save()
        return dict(row)

def alarms():
    with _lock:return sorted((dict(r) for r in _load()),key=lambda r:r['when'])

def drop_alarms(key=None):
    """Cancel one alarm by id, or all of them. Returns how many ended."""
    with _lock:
        rows=_load()
        left=[r for r in rows if key and r['id']!=key]
        gone=len(rows)-len(left)
        if gone:
            rows[:]=left
            _save()
        return gone

def rung(now=None):
    """Alarms whose time has come, each handed out once. Later than two minutes means NYX was closed or the PC slept."""
    now=time.time() if now is None else now
    with _lock:
        rows=_load()
        ended=[r for r in rows if r['when']<=now]
        if ended:
            rows[:]=[r for r in rows if r['when']>now]
            _save()
    return [dict(id=r['id'],label=r['label'],alarm=said(datetime.fromtimestamp(r['when'])),missed=now-r['when']>120) for r in ended]

DAYS=('monday','tuesday','wednesday','thursday','friday','saturday','sunday')
def said(when,now=None):
    """A time as people say it: "7:00 AM tomorrow"."""
    now=now or datetime.now()
    days=(when.date()-now.date()).days
    clock=when.strftime('%I:%M %p').lstrip('0')
    return clock+(' today' if days==0 else ' tomorrow' if days==1 else ' yesterday' if days==-1 else ' on '+when.strftime('%A') if 1<days<7 else ' on '+when.strftime('%d %B').lstrip('0'))

HOURS=('one','two','three','four','five','six','seven','eight','nine','ten','eleven','twelve')
def digits(text):
    """"half past seven" and "quarter to 8" as 7:30 and 7:45."""
    text=re.sub(r'\b('+'|'.join(HOURS)+r')\b',lambda m:str(HOURS.index(m[1].casefold())+1),text,flags=re.I)
    def clock(m):
        hour=int(m[3])
        if not 1<=hour<=12:return m[0]
        if m[2].casefold()=='to':return f'{(hour-2)%12+1}:45' if m[1].casefold()!='half' else m[0]
        return f"{hour}:{30 if m[1].casefold()=='half' else 15}"
    return re.sub(r'\b(?:a )?(half|quarter) (past|to) (\d{1,2})\b',clock,text,flags=re.I)

TIME_OF_DAY=re.compile(r'(?:(?P<day1>today|tonight|tomorrow|(?:on |next )?(?:'+'|'.join(DAYS)+r'))(?: (?P<early>morning|afternoon|evening|night))?[ ,]*)?(?:at |for )?(?:(?P<h>\d{1,2})(?:[:.](?P<m>\d{2}))?(?: ?o\'? ?clock)? ?(?P<half>a\.?m\.?|p\.?m\.?)?|(?P<word>noon|midnight))'
                       r'(?: (?:in the )?(?P<part>morning|afternoon|evening|night|tonight))?(?:[ ,]*(?P<day2>today|tonight|tomorrow|(?:on |next )?(?:'+'|'.join(DAYS)+r')))?',re.I)
def moment(text,now=None,waking=False,daytime=False):
    """The next time this can mean, or None. "7" alone is the next seven o'clock, and seven in the morning when waking up."""
    now=now or datetime.now()
    m=TIME_OF_DAY.fullmatch(digits(' '.join(text.split()).strip(' .!?')))
    if not m or m['day1'] and m['day2']:return None
    day=(m['day1'] or m['day2'] or '').casefold()
    if m['part'] and m['early']:return None
    part=(m['part'] or m['early'] or '').casefold() or ('night' if day=='tonight' else '')
    if m['word']:hours=[12 if m['word'].casefold()=='noon' else 0]
    else:
        h=int(m['h'])
        half=(m['half'] or '').replace('.','').casefold()
        if h>23 or half and not 1<=h<=12:return None
        if half:hours=[h%12+(12 if half=='pm' else 0)]
        elif part=='morning' or waking and h<12 and not part:hours=[h%12 if h<=12 else h]
        elif part:hours=[h%12+12 if h<=12 and not (part in ('night','tonight') and h==12) else 0 if h==12 else h]
        elif h>12 or h==0:hours=[h]
        else:hours=[h%12,h%12+12]
    minute=int(m['m'] or 0)
    if minute>59:return None
    start=now.replace(minute=minute,second=0,microsecond=0)
    ahead=1 if day=='tomorrow' else 0
    week=next((i for i,name in enumerate(DAYS) if name in day),None)
    if week is not None:ahead=(week-now.weekday())%7
    # "Tomorrow at 5" to study is the afternoon. Only an explicit AM or "morning" means five at night.
    if (day or daytime) and len(hours)==2 and day not in ('today','tonight'):hours=[hours[1] if int(m['h'])<7 or int(m['h'])==12 else hours[0]]
    found=sorted(start.replace(hour=h)+timedelta(days=ahead) for h in hours)
    later=[t for t in found if t>now]
    if later:return later[0]
    if day in ('today','tonight'):return None
    return found[0]+timedelta(days=7 if week is not None else 1)
