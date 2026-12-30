"""What the desktop page needs besides the ordinary requests: its look, facts for the login, and the few things a guest may do."""
import json,os,socket,threading
from pathlib import Path
import actions,catalog,control,door,person,pin,tasks

LOOK=Path(os.environ.get('LOCALAPPDATA',Path.home()/'.config'))/'Nexus05'/'desk.json'
CHOICES=dict(accent=('Ember','Breach','Ghost','Blackout','Vault'),hud=('Full','Quiet'),motion=('Full','Calm'))
OLD=dict(Lime='Blackout',Moon='Ghost')
SWITCHES=('night','hidden','console','saver')
START=dict(accent='Ember',hud='Full',motion='Full',night=False,hidden=True,console=True,saver=False,glass=26)
_lock=threading.Lock()

def checked(value):
    """Only known settings with allowed values."""
    if not isinstance(value,dict):raise ValueError('Check the look settings.')
    for key,choice in value.items():
        good=choice in CHOICES[key] if key in CHOICES and isinstance(choice,str) else type(choice) is bool if key in SWITCHES else key=='glass' and type(choice) is int and 0<=choice<=40
        if not good:raise ValueError('Check the look settings.')
    return value

def look(change=None):
    """The saved look. A guest and the lock screen may see it but not change it."""
    with _lock:
        try:
            saved=json.loads(LOOK.read_text(encoding='utf8'))
            # The three first looks have new names.
            if isinstance(saved,dict) and saved.get('accent') in OLD:saved['accent']=OLD[saved['accent']]
            saved=checked(saved)
        except (OSError,ValueError,TypeError):saved={}
        now={**START,**saved}
        if change is None:return now
        if not door.full():raise ValueError('Not for guests.')
        now.update(checked(change))
        LOOK.parent.mkdir(parents=True,exist_ok=True)
        part=LOOK.with_suffix('.part')
        part.write_text(json.dumps(now),encoding='utf8')
        os.replace(part,LOOK)
        return now

_hello=None
def prepare():
    """Slow things first, so the login does not wait for them."""
    global _hello
    _hello=door.hello('check',seconds=10)
    try:catalog.apps()
    except Exception as error:
        import errors
        errors.record('desk',error)

def door_facts():
    """Only what the login shows: no names of windows or files, only the one the owner chose for the card."""
    import telemetry,voice
    now=telemetry.snapshot()
    return dict(who=door.who,name=person.name(),first=door.starting(),pin=pin.chosen(),hello=_hello,host=socket.gethostname(),connected=now.get('connected'),voice=bool(voice.engine()),look=look(),visited=door.visited)

OUTSIDE=('cpu','ram','network','connected','volume','up','host','sample','free','disk','rammax')
def outside(now,rang):
    return dict({k:now.get(k) for k in OUTSIDE},who=door.who,rang=[{k:v for k,v in r.items() if k!='label'} for r in rang])

def guest(b):
    """Music and sound. Nothing else of this PC."""
    if door.who!='guest':raise ValueError('Lock NEXUS first.')
    if 'media' in b:
        seen=control.media(b['media'])
        # A guest does not learn which apps are open.
        return dict(message=control.media_said(b['media'],seen if seen in control.HEARD else None))
    if type(b.get('volume')) is int and 0<=b['volume']<=100:return dict(volume=actions.windows_volume(b['volume']))
    raise ValueError('Not for guests.')
