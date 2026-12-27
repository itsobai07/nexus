"""Controls of this PC: media keys, brightness, keys for the window in use, power and the Recycle Bin.
Each function does one thing the user asked for. Levels and cards live in commands.py and server.py."""
import ctypes as c,os,re,subprocess,time
import file_requests,tasks

VK=dict(ctrl=0x11,alt=0x12,shift=0x10,win=0x5B,s=0x53,c=0x43,v=0x56,w=0x57,plus=0xBB,minus=0xBD,f11=0x7A,pageup=0x21,pagedown=0x22,home=0x24,end=0x23,
        play=0xB3,next=0xB0,previous=0xB1)
KEYS={'save':('ctrl','s'),'copy':('ctrl','c'),'paste':('ctrl','v'),'close_tab':('ctrl','w'),'full_screen':('f11',),'down':('pagedown',),'up':('pageup',),
      'top':('ctrl','home'),'bottom':('ctrl','end'),'bigger':('ctrl','plus'),'smaller':('ctrl','minus')}
PAGES={'bluetooth':'bluetooth','dark mode':'personalization-colors','light mode':'personalization-colors','night light':'nightlight','airplane mode':'network-airplanemode',
       'hotspot':'network-mobilehotspot','wifi':'network-wifi','display':'display','sound':'sound','battery':'batterysaver','updates':'windowsupdate','storage':'storagesense','notifications':'notifications'}
TOOLS=lambda name:str(tasks.Path(os.environ.get('SystemRoot','C:/Windows'))/'System32'/name)

def strike(*names):
    """Press the keys together and always let them go again."""
    down=[]
    try:
        for name in names:
            c.windll.user32.keybd_event(VK[name],0,1 if VK[name]>=0xA0 or name in ('home','end','pageup','pagedown') else 0,0)
            down.append(name)
    finally:
        for name in reversed(down):c.windll.user32.keybd_event(VK[name],0,3 if VK[name]>=0xA0 or name in ('home','end','pageup','pagedown') else 2,0)

# Windows knows which players are playing, so "pause" can never start one.
PLAYERS='''$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$kind=[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$task=[System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'}|Select-Object -First 1
function Wait-For($op,$type){$t=$task.MakeGenericMethod($type).Invoke($null,@($op));if(-not $t.Wait(2000)){throw 'slow'};$t.Result}
$all=Wait-For ($kind::RequestAsync()) $kind
$on=@($all.GetSessions()|Where-Object{$_.GetPlaybackInfo().PlaybackStatus -eq 'Playing'})
'''
PAUSE="if(-not $on.Count){'quiet'}else{foreach($s in $on){if(-not (Wait-For ($s.TryPauseAsync()) ([bool]))){throw 'refused'}};'paused'}"
PLAY="$s=$all.GetCurrentSession();if($on.Count){'already'}elseif(-not $s){'none'}elseif(Wait-For ($s.TryPlayAsync()) ([bool])){'playing'}else{'none'}"
HEARD=dict(paused='Paused.',quiet='Nothing is playing.',playing='Playing.',already='It is already playing.')
# These never tell Windows what they play, but their window listens to the same orders a media keyboard sends.
SHY=('vlc','mpc-hc','mpc-hc64','mpc-be','mpc-be64','wmplayer','foobar2000','winamp','aimp','musicbee','potplayermini','potplayermini64','kmplayer','kmplayer64')
ORDERS=dict(pause=47,play=46,next=11,previous=12)
_resting=(None,0)       # the window NYX paused last, and until when "play" means it
def shy():
    """Windows of such players."""
    return [r for r in tasks.apps() if r['name'].casefold() in SHY and not r.get('admin')]
def heard(seconds=.25):
    """Names of the apps that can be heard now. Edge is left out, because NEXUS itself speaks through it."""
    import actions
    try:pids=actions.sounding(seconds)
    except OSError:return []
    names={r['pid']:r['name'] for r in tasks.apps()}
    return sorted({names.get(p) or tasks.name_of(p) or '' for p in pids}-{'','msedge'},key=str.casefold)
PLAYS={*SHY,'spotify','itunes','applemusic','chrome','firefox','brave','opera','vivaldi','microsoft.media.player','musichub','audacity'}
_music=[0,0]            # when somebody asked last, and how many looks in a row heard music
def music():
    """Does a player or a browser play now? Looked up beside the answer, so asking costs nothing."""
    import threading
    fresh=time.monotonic()-_music[0]>30
    _music[0]=time.monotonic()
    if fresh and tasks.win:threading.Thread(target=_listen,daemon=True).start()
    return _music[1]>=2
def _listen():
    while time.monotonic()-_music[0]<25:
        try:_music[1]=min(4,_music[1]+1) if any(n.casefold() in PLAYS for n in heard(.3)) else max(0,_music[1]-1)
        except Exception:_music[1]=0
        time.sleep(2)
    _music[:]=[0,0]
def order(row,key):
    """Ask one player and listen whether it did it."""
    import actions
    global _resting
    answer=c.c_size_t()
    c.windll.user32.SendMessageTimeoutW(c.c_void_p(row['hw']),0x319,c.c_void_p(row['hw']),c.c_void_p(ORDERS[key]<<16),2,1500,c.byref(answer))
    for _ in range(8):
        time.sleep(.12)
        if (row['pid'] in actions.sounding(.12))==(key!='pause'):
            _resting=(row['id'],time.monotonic()+1800) if key=='pause' else (None,0)
            return True
    return False

def media(key):
    """What happened, as a word of HEARD or a whole sentence. None when only the key was pressed."""
    if key not in ('play','pause','next','previous'):raise ValueError('Unknown media key.')
    if not tasks.win:raise ValueError('Media keys need Windows.')
    import actions
    global _resting
    rows=shy()
    try:loud=[r for r in rows if r['pid'] in actions.sounding()] if rows else []
    except OSError:rows=loud=[]
    waiting=[r for r in rows if r['id']==_resting[0] and time.monotonic()<_resting[1]]
    if key in ('next','previous') and (loud or waiting):
        row=(loud or waiting)[0]
        if order(row,key):return None
        raise ValueError(row['name'].upper()+' has no other song in its list.')
    if key=='play' and not loud and waiting and order(waiting[0],key):return 'playing'
    if key in ('play','pause'):
        try:seen=powershell(PLAYERS+(PLAY if key=='play' else PAUSE))
        except (OSError,subprocess.SubprocessError):seen='none'
        if key=='pause':
            if seen=='paused':_resting=(None,0)
            for row in loud:
                if not order(row,key):raise ValueError(row['name']+' is still playing. It did not listen to me.')
            # NYX has listened: it really is silent.
            if loud:return 'Paused '+' and '.join(r['name'].upper() if len(r['name'])<4 else r['name'] for r in loud)+'. It is silent now.'
            if seen=='quiet' and (others:=heard()):return 'No player is on, but I hear '+' and '.join(others)+'.'
        elif seen=='none' and loud:return 'already'
        elif seen=='none' and rows and order(rows[0],key):return 'playing'
        if seen in HEARD:return seen
        if key=='pause':raise ValueError('That player did not let Windows pause it. Pause it there.')
    strike(key)
def media_said(key,seen):
    """The sentence for him."""
    return HEARD.get(seen) or (seen if isinstance(seen,str) and seen.endswith('.') else {'play':'Sent play/pause.','pause':'Paused.','next':'Next song.','previous':'Previous song.'}[key])

def press(row,keys):
    """Send one shortcut to exactly this window. Nothing is sent when another window is in front."""
    import interaction
    if keys not in KEYS:raise ValueError('Unknown shortcut.')
    if row.get('admin'):raise ValueError(tasks.ADMIN)
    if not interaction.eligible(row):raise ValueError('I do not send keys to this window.')
    if any(c.windll.user32.GetAsyncKeyState(VK[k])&0x8000 for k in ('ctrl','alt','shift','win')):raise ValueError('You are holding a key. Let go and ask again.')
    seen=tasks.act(row['id'],'focus',row['hw'])
    if not seen['ok']:raise ValueError(seen['message'])
    time.sleep(.08)
    if not interaction.current(row) or c.windll.user32.GetForegroundWindow()!=row['hw']:raise ValueError('Another window came to the front. Nothing was pressed.')
    strike(*KEYS[keys])

def powershell(command,seconds=8):
    """One fixed command written in this file, never text from the user."""
    out=subprocess.run([TOOLS('WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-NonInteractive','-Command',command],capture_output=True,text=True,timeout=seconds,
                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if out.returncode or out.stderr.strip():raise OSError('Windows refused.')
    return out.stdout.strip()

def brightness(level=None):
    """Read or set the built-in screen, 0 to 100."""
    read='(Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightness -ErrorAction Stop | Select-Object -First 1).CurrentBrightness'
    try:
        if level is not None:
            level=max(0,min(100,int(level)))
            powershell('$m=Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop | Select-Object -First 1;'
                       f'$null=Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness -Arguments @{{Timeout=[uint32]1;Brightness=[byte]{level}}} -ErrorAction Stop')
            time.sleep(.3)
        return int(powershell(read))
    except (OSError,ValueError,subprocess.SubprocessError):raise ValueError('This screen does not let Windows change its brightness.') from None

def settings_page(name):
    os.startfile('ms-settings:'+PAGES[name])

leaving=None
def power(kind):
    """Shutting down and restarting wait 30 seconds, so there is time to change your mind."""
    global leaving
    if kind=='sleep':
        c.windll.powrprof.SetSuspendState(0,0,0)
        return
    kind,_,later=kind.partition(' ')
    args={'shutdown':['/s','/t',later or '30'],'restart':['/r','/t',later or '30'],'sign_out':['/l']}[kind]
    if subprocess.run([TOOLS('shutdown.exe'),*args],capture_output=True,timeout=10,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).returncode:raise ValueError('Windows refused. Nothing will happen.')
    if kind!='sign_out':leaving=kind

def stay():
    """Take back a shutdown or restart that is still counting down. True when there was one."""
    global leaving
    if not leaving:return False
    leaving=None
    return not subprocess.run([TOOLS('shutdown.exe'),'/a'],capture_output=True,timeout=10,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).returncode

class Bin(c.Structure):
    _fields_=[('size',c.c_uint32),('bytes',c.c_int64),('items',c.c_int64)]
def bin_size():
    """How many things are in the Recycle Bin, and their size."""
    info=Bin();info.size=c.sizeof(Bin)
    if c.windll.shell32.SHQueryRecycleBinW(None,c.byref(info)):raise ValueError('Windows could not read the Recycle Bin.')
    return info.items,info.bytes

def empty_bin():
    if c.windll.shell32.SHEmptyRecycleBinW(None,None,7):raise ValueError('Windows did not empty the Recycle Bin.')

# ---- What each card says before one of these runs.
POWER={'shutdown':('Shut down this PC?','Shut down','It shuts down in 30 seconds. Say "cancel" to stop it. Save your work first.'),
       'restart':('Restart this PC?','Restart','It restarts in 30 seconds. Say "cancel" to stop it. Save your work first.'),
       'sign_out':('Sign out of Windows?','Sign out','Every open app closes at once. Save your work first.'),
       'sleep':('Put this PC to sleep?','Sleep','Your apps stay open. NYX pauses until you wake the PC.')}

def card(kind,value):
    """The checked value, a title and the details for one card."""
    if kind=='power':
        name,_,later=value.partition(' ') if isinstance(value,str) else ('','','')
        if name not in POWER or later and (name not in ('shutdown','restart') or not re.fullmatch(r'\d{2,5}',later) or not 30<=int(later)<=86400):raise ValueError('Unknown power action. A delay is between 30 seconds and 24 hours.')
        title,button,text=POWER[name]
        if later:
            import timers
            title,text=title[:-1]+' in '+timers.words(int(later))+'?','Say "cancel the shutdown" to stop it. Windows closes your apps then, so save your work before.'
        return value,title,dict(scope='Windows / This PC',button=button,explanation=text,warning=value!='sleep')
    if kind=='bin':
        items,total=bin_size()
        if not items:raise ValueError('The Recycle Bin is already empty.')
        return (items,total),'Empty the Recycle Bin?',dict(scope='Windows / Permanent',button='Delete forever',warning=True,explanation='This cannot be undone.',
            rows=[dict(label='Items',value=str(items)),dict(label='Size',value=file_requests.size(total))])
    if kind=='closeall':
        rows={r['id']:r for r in tasks.apps()}
        chosen=[rows[k] for k in value if k in rows]
        if not chosen:raise ValueError('Those windows are closed already.')
        return tuple((r['id'],r['hw'],r['title']) for r in chosen),f'Close these {len(chosen)} windows?' if len(chosen)>1 else 'Close this window?',dict(
            scope='Windows',button=f'Close {len(chosen)}',warning=True,explanation='Each app can still ask you to save. Browser windows close with all their tabs.',
            rows=[dict(label=r['name'],value=r['title'] or r['name']) for r in chosen])
    key,keys=value
    row=next((r for r in tasks.apps() if r['id']==key),None)
    if not row:raise ValueError('That window closed.')
    title={'close_tab':'Close the tab in front?','paste':'Paste what you copied?'}[keys]
    return (key,row['hw'],row['title'],keys),title,dict(scope='The window in use',button='Close tab' if keys=='close_tab' else 'Paste',warning=keys=='close_tab',
        explanation='Unsaved text on that page is lost.' if keys=='close_tab' else 'NYX has not looked at your clipboard. It goes where the cursor is.',rows=[dict(label='Window',value=row['title'])])

def closable(rows,labels=None):
    """Windows NYX may close. Never its own page, a terminal, an administrator app or a Windows part."""
    import launching,operations
    ids=None if labels is None else {r['id'] for label in labels for r in operations.window_matches(label,rows) if not r.get('loose')}
    return [r['id'] for r in rows if r.get('canClose') and not r.get('admin') and launching.ordinary(r) and (ids is None or r['id'] in ids)]

def close_all(chosen,stopped):
    """Close the windows on the card. Anything that changed since then is left alone."""
    closed,left=0,[]
    for key,hw,title in chosen:
        if stopped():break
        row=next((r for r in tasks.apps() if r['id']==key),None)
        if not row:closed+=1;continue
        if row['hw']!=hw or row['title']!=title:left.append(title);continue
        seen=tasks.act(key,'close',hw)
        if seen['ok'] and not any(r['id']==key for r in tasks.apps()):closed+=1
        else:left.append(title)
    text=f'Closed {closed} of {len(chosen)} windows.'
    return text+(' Still open, maybe asking you to save: '+', '.join(t[:40] for t in left[:4])+'.' if left else '')

# ---- Free typing and shortcuts for NYX's hands. Only into one window, and only while that window is in front.
KEYBOARD={**{c_:ord(c_.upper()) for c_ in 'abcdefghijklmnopqrstuvwxyz0123456789'},**{f'f{n}':0x6F+n for n in range(1,13)},'ctrl':0x11,'alt':0x12,'shift':0x10,'enter':0x0D,'esc':0x1B,'tab':0x09,'space':0x20,'backspace':0x08,'delete':0x2E,
    'up':0x26,'down':0x28,'left':0x25,'right':0x27,'home':0x24,'end':0x23,'pageup':0x21,'pagedown':0x22,'plus':0xBB,'minus':0xBD,'comma':0xBC,'period':0xBE,'slash':0xBF,'backquote':0xC0}
WIDE={0x2E,0x26,0x28,0x25,0x27,0x24,0x23,0x21,0x22}
def combination(text):
    """"Ctrl+Shift+P" as checked key names."""
    names=[{'control':'ctrl','escape':'esc','return':'enter','del':'delete','page up':'pageup','page down':'pagedown','=':'plus','-':'minus',',':'comma','.':'period','/':'slash','`':'backquote'}.get(n,n) for n in re.split(r'\s*\+\s*',text.strip().casefold())]
    if not 1<=len(names)<=4 or any(n not in KEYBOARD for n in names) or len(set(names))<len(names) or any(n in ('ctrl','alt','shift') for n in names[-1:]) or any(n not in ('ctrl','alt','shift') for n in names[:-1]):raise ValueError('Use one shortcut such as ctrl+shift+p, enter or f5. The Windows key is not for me.')
    return names

class _Key(c.Structure):_fields_=[('vk',c.c_ushort),('scan',c.c_ushort),('flags',c.c_ulong),('time',c.c_ulong),('extra',c.c_size_t)]
class _Mouse(c.Structure):_fields_=[('x',c.c_long),('y',c.c_long),('data',c.c_ulong),('flags',c.c_ulong),('time',c.c_ulong),('extra',c.c_size_t)]
class _Either(c.Union):_fields_=[('key',_Key),('mouse',_Mouse)]
class _Input(c.Structure):_fields_=[('type',c.c_ulong),('u',_Either)]
def _send(*items):
    block=(_Input*len(items))(*items)
    return c.windll.user32.SendInput(len(items),block,c.sizeof(_Input))==len(items)
def _key(vk=0,scan=0,flags=0):return _Input(1,_Either(key=_Key(vk,scan,flags,0,0)))
def ahead(row):
    """The window must be in front at this very moment."""
    if row.get('admin'):raise ValueError(tasks.ADMIN)
    if c.windll.user32.GetForegroundWindow()!=row['hw']:raise ValueError('Another window came to the front, so I stopped typing.')

def combo(row,names):
    if any(c.windll.user32.GetAsyncKeyState(VK[k])&0x8000 for k in ('ctrl','alt','shift','win')):raise ValueError('He is holding a key. Try again.')
    ahead(row)
    codes=[KEYBOARD[n] for n in names]
    try:_send(*[_key(vk,0,1 if vk in WIDE else 0) for vk in codes])
    finally:_send(*[_key(vk,0,2|(1 if vk in WIDE else 0)) for vk in reversed(codes)])

def write(row,text):
    """Letters go in as letters, whatever the keyboard language is."""
    if len(text)>4000:raise ValueError('That is too long to type. Make a file instead.')
    for n,line in enumerate(text.replace('\r','').split('\n')):
        if n:combo(row,['enter'])
        # In a table the tab is a key, not a letter: it goes to the next cell.
        for k,cell in enumerate(line.split('\t') if row['name'].casefold() in ('excel','winword') else [line]):
            if k:combo(row,['tab'])
            units=cell.encode('utf-16-le')
            for i in range(0,len(units),40):
                ahead(row)
                part=[int.from_bytes(units[j:j+2],'little') for j in range(i,min(i+40,len(units)),2)]
                _send(*[k for u in part for k in (_key(0,u,4),_key(0,u,6))])
                time.sleep(.012)

def mouse(row,kind,at,to=None,turns=0):
    """Double and right clicks, dragging, scrolling and resting at a part of the window. Afterwards the mouse goes back to where he had it, except for "move"."""
    ahead(row);box,was=(c.c_long*4)(),(c.c_long*2)();u=c.windll.user32;u.GetWindowRect(tasks.H(row['hw']),c.byref(box));u.WindowFromPoint.restype=c.c_void_p;u.GetAncestor.restype=c.c_void_p
    class P(c.Structure):_fields_=[('x',c.c_long),('y',c.c_long)]
    def spot(p):
        x,y=int(box[0]+(box[2]-box[0])*p[0]),int(box[1]+(box[3]-box[1])*p[1])
        if u.GetAncestor(c.c_void_p(u.WindowFromPoint(P(x,y))),2)!=row['hw']:raise ValueError('Something else lies over that place.')
        return x,y
    button=lambda flags,data=0:_send(_Input(0,_Either(mouse=_Mouse(0,0,data&0xffffffff,flags,0,0))))
    a=spot(at);b=spot(to) if to else None;u.GetCursorPos(c.byref(was));u.SetCursorPos(*a);time.sleep(.07)
    if kind=='double':
        for _ in range(2):button(2);button(4);time.sleep(.05)
    elif kind=='right':button(8);button(16)
    elif kind=='scroll':
        for _ in range(abs(turns)):button(0x800,120 if turns>0 else -120);time.sleep(.02)
    elif kind=='drag':
        button(2);time.sleep(.12)
        try:
            for n in range(1,21):u.SetCursorPos(int(a[0]+(b[0]-a[0])*n/20),int(a[1]+(b[1]-a[1])*n/20));time.sleep(.016)
            time.sleep(.12)
        finally:button(4)
    if kind!='move':time.sleep(.08);u.SetCursorPos(was[0],was[1])
def click(row,x,y):
    """One left click at a part of the window, and the mouse goes back to where he had it."""
    ahead(row)
    box,was=(c.c_long*4)(),(c.c_long*2)()
    u=c.windll.user32
    u.GetWindowRect(tasks.H(row['hw']),c.byref(box))
    px,py=int(box[0]+(box[2]-box[0])*x),int(box[1]+(box[3]-box[1])*y)
    u.WindowFromPoint.restype=c.c_void_p
    u.GetAncestor.restype=c.c_void_p
    class P(c.Structure):_fields_=[('x',c.c_long),('y',c.c_long)]
    top=u.GetAncestor(c.c_void_p(u.WindowFromPoint(P(px,py))),2)
    if top!=row['hw']:raise ValueError('Something else lies over that place.')
    u.GetCursorPos(c.byref(was))
    u.SetCursorPos(px,py)
    time.sleep(.06)
    _send(_Input(0,_Either(mouse=_Mouse(0,0,0,2,0,0))),_Input(0,_Either(mouse=_Mouse(0,0,0,4,0,0))))
    time.sleep(.06)
    u.SetCursorPos(was[0],was[1])
