"""Read-only local Windows process and service snapshots. No external dependencies."""
import ctypes as c
from ctypes import wintypes as w
import os
import threading
import time
import tasks

class Process(c.Structure):
    _fields_=[('size',w.DWORD),('usage',w.DWORD),('pid',w.DWORD),('heap',c.c_size_t),
              ('module',w.DWORD),('threads',w.DWORD),('parent',w.DWORD),('priority',w.LONG),
              ('flags',w.DWORD),('exe',w.WCHAR*260)]

class Service(c.Structure):
    _fields_=[('name',w.LPWSTR),('display',w.LPWSTR)]+[
        (field,w.DWORD) for field in ('type','state','accepted','exit','specific','checkpoint',
                                      'wait','pid','flags')]

STATES=['Unknown','Stopped','Starting','Stopping','Running','Resuming','Pausing','Paused']
if tasks.win:
    kernel=c.WinDLL('kernel32',use_last_error=True)
    scm=c.WinDLL('advapi32',use_last_error=True)
    kernel.OpenProcess.restype=w.HANDLE
    kernel.CreateToolhelp32Snapshot.restype=w.HANDLE
    scm.OpenSCManagerW.restype=w.HANDLE
    scm.EnumServicesStatusExW.argtypes=[w.HANDLE,w.DWORD,w.DWORD,w.DWORD,c.c_void_p,w.DWORD,
                                        c.POINTER(w.DWORD),c.POINTER(w.DWORD),c.POINTER(w.DWORD),w.LPCWSTR]

def services():
    manager=scm.OpenSCManagerW(None,None,4)  # SC_MANAGER_ENUMERATE_SERVICE
    if not manager:raise c.WinError(c.get_last_error())
    rows=[]
    try:
        resume=w.DWORD()
        while True:
            buf=c.create_string_buffer(256*1024)
            count,needed=w.DWORD(),w.DWORD()
            old=resume.value
            ok=scm.EnumServicesStatusExW(manager,0,0x30,3,buf,len(buf),c.byref(needed),
                                         c.byref(count),c.byref(resume),None)
            error=c.get_last_error()
            for item in (Service*count.value).from_buffer(buf):
                state=STATES[item.state] if item.state<len(STATES) else 'Unknown'
                rows.append(dict(name=item.name,display=item.display or item.name,state=state,pid=item.pid or None))
            if ok:return rows
            if error!=234 or resume.value==old:raise c.WinError(error)
    finally:scm.CloseServiceHandle(w.HANDLE(manager))

def process_entries():
    snapshot=kernel.CreateToolhelp32Snapshot(2,0)
    if snapshot in (None,c.c_void_p(-1).value):raise c.WinError(c.get_last_error())
    h=w.HANDLE(snapshot)
    try:
        item=Process()
        item.size=c.sizeof(item)
        ok=kernel.Process32FirstW(h,c.byref(item))
        while ok:
            if item.pid:
                yield dict(pid=item.pid,parent=item.parent,name=item.exe,threads=item.threads)
            ok=kernel.Process32NextW(h,c.byref(item))
        if c.get_last_error()!=18:raise c.WinError(c.get_last_error())
    finally:kernel.CloseHandle(h)

def counters(pid):
    h=kernel.OpenProcess(0x1000,False,pid)
    if not h:return None
    h=w.HANDLE(h)
    try:
        times=[c.c_uint64() for _ in range(4)]
        if not kernel.GetProcessTimes(h,*[c.byref(v) for v in times]):return None
        return times[0].value,times[2].value+times[3].value,tasks.working(h.value)
    finally:kernel.CloseHandle(h)

def tree(rows):
    """Build a bounded display tree, including orphaned processes exactly once."""
    index={r['pid']:r for r in rows}
    children={}
    for row in rows:
        parent=index.get(row['parent'])
        if parent is row or (parent and row.get('birth') and parent.get('birth')
                             and row['birth']<parent['birth']):parent=None
        row['parent']=parent['pid'] if parent else None
        children.setdefault(row['parent'],[]).append(row)
    result=[]
    seen=set()
    for root in children.get(None,[])+rows:
        stack=[(root,0)]
        while stack:
            row,depth=stack.pop()
            if row['pid'] in seen:continue
            seen.add(row['pid'])
            sub=children.get(row['pid'],[])
            result.append(dict(row,depth=depth,children=len(sub)))
            stack.extend((item,depth+1) for item in reversed(sub))
    return result

def sample(entries,read,previous,seconds,cores):
    current={}
    rows=[]
    for row in entries:
        pid=row['pid']
        cpu=mb=birth=None
        data=read(pid)
        if data:
            birth,total,mb=data
            key=(pid,birth)
            current[key]=total
            before=previous.get(key)
            if before is not None and seconds>0 and total>=before:
                cpu=min(100,round((total-before)/(seconds*100000*cores),1))
        rows.append(dict(row,birth=birth,cpu=cpu,mb=mb))
    return tree(rows),current

_lock=threading.Lock()
_previous={}
_last=None
_cached=None
_service_cache=None
_service_time=None

def snapshot(refresh=False):
    global _previous,_last,_cached,_service_cache,_service_time
    if not tasks.win:raise ValueError('Available in the Windows panel.')
    with _lock:
        now=time.monotonic()
        if not refresh and _cached is not None and now-_last<1.6:return _cached
        errors=[]
        try:
            rows,_previous=sample(process_entries(),counters,_previous,now-_last if _last else 0,os.cpu_count() or 1)
        except OSError:
            rows,_previous=[],{}
            errors.append('Windows did not return the process list.')
        if refresh or _service_time is None or now-_service_time>=6:
            try:_service_cache=services()
            except OSError:_service_cache=None
            _service_time=now
        if _service_cache is None:errors.append('Windows did not grant access to the service list.')
        windows={}
        for window in tasks.apps():
            windows.setdefault(window['pid'],[]).append(window)
        for row in rows:
            birth=row.pop('birth')
            attached=[a for a in windows.get(row['pid'],[]) if a['id']==tasks.window_id(row['pid'],birth,a['hw'])]
            row.update(windows=len(attached),hung=sum(1 for a in attached if a.get('hung')))
        _cached=dict(processes=rows,services=_service_cache or [],errors=errors)
        _last=now
        return _cached

def summary(view):
    data=snapshot()
    rows=data['processes']
    if view=='services':
        items=data['services']
        if not items:return 'Service status unavailable.'
        return f"{sum(x['state']=='Running' for x in items)} of {len(items)} visible services are running."
    if view=='hung':
        windows=tasks.apps()
        if not windows:return 'No accessible windows to check.'
        blocked=[a for a in windows if a.get('hung')]
        return ('Windows reports these windows as unresponsive: '+', '.join(a['name'] for a in blocked[:8])
                if blocked else f'Windows reports no hangs among {len(windows)} accessible windows.')
    if view=='cpu':
        ranked=sorted((r for r in rows if r['cpu'] is not None),key=lambda r:-r['cpu'])
        if not ranked:return 'Collecting CPU readings. Check Processes after the next refresh.'
        return 'Top CPU readings: '+', '.join(f"{r['name']} {r['cpu']}%" for r in ranked[:3])
    return f'{len(rows)} visible processes.' if rows else 'Process list unavailable.'

def request(goal):
    import re
    term=re.sub(r'^(?:show|list|display|check|open)(?: me)?(?: the| my)? ', '', goal.casefold())
    if term in ('processes','running processes','process tree','background processes'):return 'processes'
    if term in ('services','windows services','background services','running services'):return 'services'
    if term in ('frozen apps','frozen windows','unresponsive apps','which apps are frozen','what is frozen',"what's frozen"):return 'hung'
    if term in ('top cpu','cpu usage by app','what is using the most cpu',"what's using the most cpu"):return 'cpu'
    if term in ('installed apps','installed applications'):return 'installed'
    if term in ('open windows','running apps','running applications','what apps are running'):return 'windows'
    return None
