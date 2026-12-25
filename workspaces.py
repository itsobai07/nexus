"""Local window groups. Store geometry and identity only. Never relaunch saved files."""
import ctypes as c
from ctypes import wintypes as w
import json, math, re, threading, time
import tasks, nyx, file_requests

_lock=threading.Lock()
LIMIT=8

class Info(c.Structure):
    _fields_=[('size',w.DWORD),('bounds',w.RECT),('work',w.RECT),('flags',w.DWORD)]
class Placement(c.Structure):
    _fields_=[('size',w.UINT),('flags',w.UINT),('show',w.UINT),('low',w.POINT),
              ('high',w.POINT),('normal',w.RECT)]

def coords(r):
    return [r.left,r.top,r.right,r.bottom]

def displays():
    if not tasks.win:raise ValueError('Workspaces require Windows.')
    items=[]
    @c.WINFUNCTYPE(w.BOOL,w.HANDLE,w.HANDLE,c.POINTER(w.RECT),c.c_ssize_t)
    def collect(handle,dc,rect,param):
        info=Info(c.sizeof(Info))
        if tasks.u.GetMonitorInfoW(w.HANDLE(handle),c.byref(info)):
            items.append((not (info.flags&1),coords(info.work),handle,coords(info.bounds)))
        return 1
    tasks.u.EnumDisplayMonitors(None,None,collect,0)
    if not items:raise ValueError('No accessible display.')
    items.sort()
    # With the NEXUS desktop open, apps share the area beside NYX.
    import stage
    if stage.on():items[0]=(items[0][0],list(stage.area),*items[0][2:])
    return items

def inventory():
    monitors=displays()
    screens=[m[1] for m in monitors]
    rows=[]
    tasks.u.MonitorFromWindow.restype=w.HANDLE
    for row in tasks.apps():
        if not row.get('canArrange') or row.get('hung'):continue
        h=w.HANDLE(row['hw'])
        handle=tasks.u.MonitorFromWindow(h,2)
        i=next((i for i,m in enumerate(monitors) if m[2]==handle),None)
        if i is None:continue
        p=Placement(c.sizeof(Placement))
        if not tasks.u.GetWindowPlacement(h,c.byref(p)):continue
        x,y=screens[i][0]-monitors[i][3][0],screens[i][1]-monitors[i][3][1]
        rect=[v+d for v,d in zip(coords(p.normal),[x,y,x,y])]
        rows.append(dict(row,screen=i+1,rect=rect))
    return screens,rows

def tiles(area,n):
    l,t,r,b=area
    cols=math.ceil(math.sqrt(n))
    count=math.ceil(n/cols)
    result=[]
    for i in range(n):
        y,x=divmod(i,cols)
        width=min(cols,n-y*cols)
        result.append([l+x*(r-l)//width,t+y*(b-t)//count,
                       l+(x+1)*(r-l)//width,t+(y+1)*(b-t)//count])
    return result

def fit(rect,area):
    l,t,r,b=area
    x,y,a,z=rect
    width=min(r-l,max(160,a-x))
    height=min(b-t,max(100,z-y))
    x=max(l,min(x,r-width))
    y=max(t,min(y,b-height))
    return [x,y,x+width,y+height]

def place(item,stopped):
    h=w.HANDLE(item['hw'])
    def valid():
        if stopped():return False
        # Its id is this exact window. A title may change while an app is still loading, as in VS Code.
        return any(r['id']==item['id'] and r.get('canArrange')
                   and not r.get('hung') for r in tasks.apps())
    if not valid():return False
    u=tasks.u
    if u.IsZoomed(h) or u.IsIconic(h):
        if not tasks.act(item['id'],'restore',item['hw'])['ok']:return False
    x,y,r,b=item['rect']
    if not valid() or stopped():return False
    for turn in range(50):
        if stopped():return False
        # Windows draws an invisible edge around a window. What he sees has to touch the next one, as when Windows snaps them.
        if turn%12==0:edge=tasks.edges(item['hw']) if item.get('snug') else (0,0,0,0)
        want=[x-edge[0],y-edge[1],r+edge[2],b+edge[3]]
        # An app that is still loading can put itself back once. Ask again until it stays.
        if turn%12==0 and not u.SetWindowPos(h,None,want[0],want[1],want[2]-want[0],want[3]-want[1],0x4014):return False
        rect=w.RECT()
        if u.GetWindowRect(h,c.byref(rect)) and all(abs(a-b)<=3 for a,b in zip(coords(rect),want)):
            if not valid():return False
            op={'maximized':'maximize','minimized':'minimize'}.get(item['state'])
            return not op or (not stopped() and tasks.act(item['id'],op,item['hw'])['ok'])
        time.sleep(.04)
    return False

def load():
    path=nyx.DATA/'workspaces.json'
    try:
        data=json.loads(path.read_text(encoding='utf8'))
        if isinstance(data,dict) and all(isinstance(k,str) and isinstance(v,list) and 1<=len(v)<=LIMIT and
            all(isinstance(a,dict) and all(isinstance(a.get(f),str) for f in ('id','title','name','state'))
                and type(a.get('screen'))==int and isinstance(a.get('rect'),list) and len(a['rect'])==4
                and all(type(i)==int for i in a['rect']) for a in v) for k,v in data.items()):return data
    except FileNotFoundError:return {}
    except (ValueError,OSError):pass
    raise ValueError('Could not read the local workspace file. No changes made.')

def public():
    screens,rows=inventory()
    return dict(screens=screens,windows=rows,groups=[dict(name=k,count=len(v)) for k,v in load().items()])

def request(text):
    original=file_requests.clean(text)
    goal=original.casefold()
    if goal in ('workspaces','show workspaces','show my workspaces','open workspaces','group windows'):return dict(mode='panel')
    m=re.fullmatch(r'(save|restore|forget) (?:my |the )?(?:workspace|project group) (?:as |called )?(.+)',goal)
    if m:return dict(mode=m[1],name=original[m.start(2):],all=True)
    m=re.fullmatch(r'(?:tile|arrange) (?:all )?(?:my |the )?(?:windows|apps)(?: on (?:screen|monitor|display) (\d{1,2}))?',goal)
    if m:return dict(mode='tile',all=True,screen=int(m[1] or 1))
    m=re.fullmatch(r'(?:tile|arrange) (.+?) and (.+?)(?: (?:side by side|together))?(?: on (?:screen|monitor|display) (\d{1,2}))?',goal)
    if m:return dict(mode='tile',labels=[m[1],m[2]],screen=int(m[3] or 1))
    m=re.fullmatch(r'move (.+?) to (?:screen|monitor|display) (\d{1,2})',goal)
    if m:return dict(mode='move',label=m[1],screen=int(m[2]))
    return None

def prepare(v):
    import operations
    if not isinstance(v,dict) or v.get('mode') not in ('move','tile','restore','save','forget'):raise ValueError('Choose a workspace action.')
    mode=v['mode']
    screens,rows=inventory()
    active={a['id']:a for a in rows if a.get('canArrange') and not a.get('hung')}
    name=''
    saved=[]
    if mode in ('save','restore','forget'):
        name=v.get('name')
        if not isinstance(name,str) or not re.fullmatch(r'[\w -]{1,48}',name) or not name.strip():raise ValueError('Use a project name of 1 to 48 letters, digits, spaces, underscores or dashes.')
        groups=load()
        name=next((k for k in groups if k.casefold()==name.strip().casefold()),name.strip())
        saved=groups.get(name,[])
        if mode!='save' and not saved:raise ValueError('Unknown workspace. Check saved groups.')
    items=[]
    if mode=='restore':
        for old in saved:
            matches=[r for r in active.values() if r['title']==old['title'] and r['name']==old['name']]
            selected=next((a for a in matches if a['id']==old['id']),None)
            if selected is None and len(matches)==1:selected=matches[0]
            if not selected or any(a['id']==selected['id'] for a in items):raise ValueError('Missing or ambiguous window for '+old['title']+'. Reopen it or update the group.')
            n=old['screen']
            if not 1<=n<=len(screens):raise ValueError('Reconnect the saved display before restoring.')
            items.append(dict(selected,rect=fit(old['rect'],screens[n-1]),screen=n,state=old['state']))
    elif mode!='forget':
        ids=v.get('ids')
        if v.get('all') is True:ids=list(active)
        if mode=='tile' and 'labels' in v:
            labels=v['labels']
            if not isinstance(labels,list) or len(labels)!=2 or not all(isinstance(s,str) for s in labels):
                raise ValueError('Choose two window titles.')
            ids=[]
            for label in labels:
                matches=operations.window_matches(label,rows)
                # Windows lists the one he used last first. With several windows of the same app that is the one he means.
                same=[r for r in matches if not r.get('loose') and r['id'] in active and r['id'] not in ids]
                if not same or len({r['name'].casefold() for r in same})>1:raise ValueError('Select a specific window for '+label+'.')
                ids.append(next((r for r in same if r.get('state')!='minimized'),same[0])['id'])
        if mode=='move' and isinstance(v.get('label'),str):
            ids=[a['id'] for a in operations.window_matches(v['label'],rows) if a['id'] in active]
        if not isinstance(ids,list) or not 1<=len(ids)<=LIMIT or any(not isinstance(i,str) or i not in active for i in ids) or len(set(ids))!=len(ids):
            raise ValueError('Select one to eight responsive windows in Workspaces.')
        items=[dict(active[key]) for key in ids]
        if mode!='save':
            n=v.get('screen')
            if type(n)!=int or not 1<=n<=len(screens):raise ValueError('Choose a connected monitor.')
            area=screens[n-1]
            if mode=='move' and len(ids)!=1:raise ValueError('Select one window to move.')
            import stage
            # Side by side means the whole width, as in Windows. Only the bar and the taskbar of NEXUS stay free.
            if mode=='tile' and n==1 and stage.on() and len(items)>1:whole=displays()[0][3];area=[whole[0],area[1],whole[2],area[3]]
            for row,cell in zip(items,tiles(area,len(items))):
                if mode=='tile':row.update(rect=cell,state='normal',snug=True)
                else:
                    origin=screens[row['screen']-1]
                    dx,dy=area[0]-origin[0],area[1]-origin[1]
                    row.update(rect=fit([a+b for a,b in zip(row['rect'],[dx,dy,dx,dy])],area))
                row['screen']=n
    button={'save':'Replace group' if saved else 'Save group','forget':'Forget group','tile':'Arrange windows','restore':'Restore layout','move':'Move window'}[mode]
    explanation={'save':'Save window titles and positions on this PC. No files are copied.',
                 'forget':'Remove this saved layout only. All windows stay open.'}.get(mode,'Only these windows will move. Stop leaves completed moves in place.')
    detail=dict(scope='Windows / Workspaces',button=button,warning=bool(saved and mode!='restore'),
        explanation=explanation,rows=[dict(label=a['title'],value=f"Monitor {a['screen']} / {a['state']} / {a['name']}") for a in (items or saved)])
    return dict(mode=mode,name=name,screens=[s[:] for s in screens],items=items,saved=saved),button+(' '+name if name else '')+'?',detail

def execute(plan,stopped):
    mode,name,items=plan['mode'],plan['name'],plan['items']
    def validate():
        screens,rows=inventory()
        live={(r['id'],r['title'],r['name']) for r in rows if r.get('canArrange') and not r.get('hung')}
        if screens!=plan['screens'] or any((r['id'],r['title'],r['name']) not in live for r in items):
            raise ValueError('Window or monitor changed. Review the layout again.')
    if stopped():raise ValueError('Stopped.')
    validate()
    if mode in ('save','forget'):
        with _lock:
            data=load()
            if data.get(name,[])!=plan['saved']:raise ValueError('Workspace changed. Refresh first.')
            if mode=='save':data[name]=[{k:r[k] for k in ('id','title','name','state','rect','screen')} for r in items]
            else:del data[name]
            nyx.DATA.mkdir(parents=True,exist_ok=True)
            file=nyx.DATA/'workspaces.json'
            tmp=file.with_suffix('.tmp')
            if stopped():raise ValueError('Stopped.')
            tmp.write_text(json.dumps(data,indent=2),encoding='utf8')
            tmp.replace(file)
        return ('Saved ' if mode=='save' else 'Forgot ')+name+'.'
    import panels,stage
    stage.adopt(items)
    panel=panels.foreground_panel()
    for i,item in enumerate(items):
        if stopped():return f'Stopped. Verified {i} of {len(items)} windows.'
        if i and inventory()[0]!=plan['screens']:return f'Displays changed. Verified {i} of {len(items)} windows.'
        if not place(item,stopped):return f"Verified {i} of {len(items)} windows. Check {item['title']}. Remaining moves stopped."
    return f'Verified {len(items)} of {len(items)} windows.'+panels.reveal(panel,items,stopped)
