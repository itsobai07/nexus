import ctypes as c, os, sys, time, subprocess, shutil
from pathlib import Path
from ctypes import wintypes as w
win=sys.platform=='win32'
def window_id(pid,birth,hwnd):
 return f'{pid}-{birth}-{hwnd}'

def window_row(pid,birth,hwnd,name,title,cls,mb):
 exe=name.casefold()
 folder=exe=='explorer' and cls in ('CabinetWClass','ExploreWClass')
 # Store apps share this host process. Their own frame may close, the process may not be ended.
 store=exe=='applicationframehost' and cls=='ApplicationFrameWindow'
 protected=exe in {'explorer','taskmgr','vmware','vmware-vmx','vmplayer','applicationframehost','shellexperiencehost','searchhost','startmenuexperiencehost','sihost','dwm','ctfmon','securityhealthsystray','systemsettings','smartscreen','windowsterminal','conhost','msmpeng','sechealthui'} or 'NEXUS // ' in title
 ordinary=not protected or folder or store
 return dict(id=window_id(pid,birth,hwnd),pid=pid,name=name,title=title,hw=hwnd,mb=mb,cls=cls,
             canClose=ordinary,canArrange=ordinary or exe=='windowsterminal' and 'NEXUS // ' not in title,end=not protected)

def join_store_windows(rows,inside=lambda hwnd:None):
 """Windows lists a Store app as a frame plus an inner window. Show it once, under the app's name."""
 inner={}
 for r in rows:
  if r['cls']=='Windows.UI.Core.CoreWindow':inner.setdefault(r['title'],r)
 paired=set()
 for r in rows:
  if r['cls']=='ApplicationFrameWindow' and r['title'] in inner:
   r['name']=inner[r['title']]['name'];paired.add(inner[r['title']]['id'])
  elif r['cls']=='ApplicationFrameWindow':r['name']=inside(r['hw']) or r['name']
 return [r for r in rows if r['id'] not in paired and r['name'].casefold()!='textinputhost']

def group_windows(rows):
 from collections import Counter
 count=Counter(r['pid'] for r in rows)
 protected={r['pid'] for r in rows if not r['end']}
 for row in rows:
  row['count']=count[row['pid']]
  row['end']=row['count']==1 and row['pid'] not in protected
 return rows

ADMIN='This app runs as administrator. Windows does not let NYX see or control it, so use your mouse for it.'
def reserved(row):
 """Why NYX leaves this window alone."""
 if row.get('admin'):return ADMIN
 if row['name'].casefold() in ('windowsterminal','conhost'):return 'I never close a terminal window, because work may still be running in it, even NYX itself. Use its own X.'
 return 'This window belongs to Windows itself, so I leave it alone. Use its own buttons.'
def result(ok,reason):return dict(ok=bool(ok),message=reason)
if win:
 u=c.windll.user32;k=c.windll.kernel32;adv=c.windll.advapi32
 H=c.c_void_p
 u.GetForegroundWindow.restype=H
 k.OpenProcess.restype=H
 k.GetCurrentProcess.restype=H
 callback=c.WINFUNCTYPE(c.c_int,H,H)
 def owner(h):
  token=H();size=w.DWORD()
  if not adv.OpenProcessToken(H(h),8,c.byref(token)):return None
  try:
   adv.GetTokenInformation(token,1,None,0,c.byref(size))
   buf=c.create_string_buffer(size.value)
   if not adv.GetTokenInformation(token,1,buf,size,c.byref(size)):return None
   sid=H.from_buffer(buf)
   return c.string_at(sid,adv.GetLengthSid(sid))
  finally:k.CloseHandle(token)
 me=owner(k.GetCurrentProcess())
 def elevated(h):
  """True when a program runs as administrator. Windows then hides its inside from ordinary programs like NYX."""
  token=H()
  if not adv.OpenProcessToken(H(h),8,c.byref(token)):return False
  try:
   value,size=w.DWORD(),w.DWORD()
   return bool(adv.GetTokenInformation(token,20,c.byref(value),4,c.byref(size)) and value.value)
  finally:k.CloseHandle(token)
 above=not elevated(k.GetCurrentProcess())
 def identity(h):
  ts=[c.c_uint64() for _ in range(4)]
  path=c.create_unicode_buffer(32768);size=w.DWORD(len(path))
  if not k.GetProcessTimes(H(h),*[c.byref(v) for v in ts]) or not k.QueryFullProcessImageNameW(H(h),0,path,c.byref(size)):return None
  return (ts[0].value,Path(path.value))
 def name_of(pid):
  """The program behind a process number, also without a window."""
  h=k.OpenProcess(0x1000,False,pid)
  if not h:return None
  try:
   meta=identity(h)
   return meta[1].stem if meta else None
  finally:k.CloseHandle(H(h))
 def cloaked(hwnd):
  """Store apps stay "visible" after they are closed. Windows only cloaks them."""
  v=c.c_int(0)
  return c.windll.dwmapi.DwmGetWindowAttribute(H(hwnd),14,c.byref(v),4)==0 and v.value!=0
 def windows():
  rows=[]
  @callback
  def visit(hwnd,_):
   p=w.DWORD();hw=H(hwnd)
   if u.IsWindowVisible(hw) and u.GetWindowTextLengthW(hw) and not u.GetWindow(hw,4) and (u.IsIconic(hw) or not cloaked(hwnd)):
    u.GetWindowThreadProcessId(hw,c.byref(p))
    title=c.create_unicode_buffer(256);u.GetWindowTextW(hw,title,256)
    rows.append((p.value,hwnd,title.value))
   return 1
  u.EnumWindows(visit,0)
  return rows
 def focus(hwnd):
  if u.IsIconic(H(hwnd)):u.ShowWindowAsync(H(hwnd),9)
  return u.SetForegroundWindow(H(hwnd))
 def store_app(hwnd):
  """While a Store app is in use, its real process sits inside the shared frame."""
  names=[]
  @callback
  def see(child,_):
   cls=c.create_unicode_buffer(64);u.GetClassNameW(H(child),cls,64)
   if cls.value=='Windows.UI.Core.CoreWindow':
    p=w.DWORD();u.GetWindowThreadProcessId(H(child),c.byref(p))
    h=k.OpenProcess(0x1000,False,p.value)
    if h:
     try:
      meta=identity(h)
      if meta:names.append(meta[1].stem)
     finally:k.CloseHandle(H(h))
   return 1
  u.EnumChildWindows(H(hwnd),see,0)
  return names[0] if names else None
 def apps():
  rows=[]
  for pid,hwnd,title in windows():
   if not pid or pid==os.getpid():continue
   h=k.OpenProcess(0x1000,False,pid)
   if not h:continue
   try:
    meta=identity(h)
    if not meta or not me or owner(h)!=me:continue
    birth,path=meta
    cls=c.create_unicode_buffer(128)
    u.GetClassNameW(H(hwnd),cls,len(cls))
    if cls.value in {'Progman','WorkerW','Shell_TrayWnd','Shell_SecondaryTrayWnd'}:continue
    row=window_row(pid,birth,hwnd,path.stem,title,cls.value,working(h))
    if path.name.casefold()=='firefox.exe':
     row['torBrowser']=path.parent.name.casefold()=='browser' and path.parent.parent.name.casefold()=='tor browser'
    row.update(admin=above and elevated(h),hung=bool(u.IsHungAppWindow(H(hwnd))),active=u.GetForegroundWindow()==hwnd,
               state='minimized' if u.IsIconic(H(hwnd)) else 'maximized' if u.IsZoomed(H(hwnd)) else 'normal')
    rows.append(row)
   finally:k.CloseHandle(H(h))
  return group_windows(join_store_windows(rows,store_app))
 def act(key,action,expected=None):
  row=next((a for a in apps() if a['id']==key),None)
  if not row:return result(False,'App closed or changed. Refresh and try again.')
  if expected is not None and row['hw']!=expected:return result(False,'Window changed')
  if action=='force' and not row['end']:return result(False,'Process protected or shared by multiple windows.')
  if action=='close' and not row['canClose']:return result(False,reserved(row))
  if action in ('minimize','maximize','restore') and not row['canArrange']:return result(False,reserved(row))
  pid=row['pid']
  h=k.OpenProcess(0x101001 if action=='force' else 0x1000,False,pid)
  if not h:return result(False,'Windows denied access')
  try:
   meta=identity(h)
   hw=H(row['hw']);current=w.DWORD()
   u.GetWindowThreadProcessId(hw,c.byref(current))
   if not meta or key!=window_id(pid,meta[0],row['hw']) or current.value!=pid or owner(h)!=me:return result(False,'Window changed')
   if row.get('admin') and action in ('close','force'):return end_admin(row)
   if action=='focus':
    focus(row['hw'])
    for _ in range(10):
     if u.GetForegroundWindow()==row['hw'] and not u.IsIconic(hw):return result(True,'Switched window')
     time.sleep(.04)
    # Windows refuses this from the background. A window that is restored comes to the front by itself.
    if not row.get('admin') and row['canArrange']:
     big=u.IsZoomed(hw)
     u.ShowWindowAsync(hw,6)
     for _ in range(12):
      if u.IsIconic(hw):break
      time.sleep(.04)
     u.ShowWindowAsync(hw,3 if big else 9)
     for _ in range(15):
      if u.GetForegroundWindow()==row['hw'] and not u.IsIconic(hw):return result(True,'Switched window')
      time.sleep(.04)
    return result(False,ADMIN if row.get('admin') else 'Windows kept the current focus. Select the flashing taskbar icon.')
   if action in ('minimize','maximize','restore'):
    hidden=u.IsIconic(hw)
    u.ShowWindowAsync(hw,{'minimize':6,'maximize':3,'restore':9}[action])
    for _ in range(15):
     if not u.IsWindow(hw):break
     state='minimize' if u.IsIconic(hw) else 'maximize' if u.IsZoomed(hw) else 'restore'
     # Windows brings a minimized window back maximized if it was maximized before.
     if state==action or action=='restore' and hidden and state=='maximize':return result(True,{'minimize':'Window minimized.','maximize':'Window maximized.','restore':'Window restored.'}[action])
     time.sleep(.04)
    return result(False,ADMIN if row.get('admin') else 'Window did not change state.')
   if action=='close':
    if not u.PostMessageW(hw,16,0,0):return result(False,ADMIN if row.get('admin') else 'Close request failed.')
    for _ in range(25):
     if not u.IsWindow(hw) or not u.IsWindowVisible(hw):return result(True,'Window closed.')
     time.sleep(.04)
    return result(True,'Close requested. Check the app for save prompts.')
   if action=='force':
    if not k.TerminateProcess(H(h),1):return result(False,'Windows denied termination')
    ok=k.WaitForSingleObject(H(h),2000)==0
    return result(ok,'Process ended' if ok else 'Exit not yet confirmed')
   return result(False,'Unknown action')
  finally:k.CloseHandle(H(h))
 class Launch(c.Structure):
  _fields_=[('size',w.DWORD),('mask',w.ULONG),('hwnd',H),('verb',w.LPCWSTR),('file',w.LPCWSTR),('args',w.LPCWSTR),('folder',w.LPCWSTR),('show',c.c_int),('inst',H),
            ('ids',H),('cls',w.LPCWSTR),('key',H),('hot',w.DWORD),('icon',H),('process',H)]
 def elevate(file,args):
  """Start one program of Windows itself with administrator rights. Windows asks the user. Returns its exit code, or None after a No."""
  folder=c.create_unicode_buffer(260)
  if not k.GetSystemDirectoryW(folder,260):raise ValueError('Windows refused.')
  ole=c.windll.ole32;ready=ole.CoInitializeEx(None,2)
  job=Launch(verb='runas',file=folder.value+'\\'+file,args=args,folder=folder.value,hwnd=u.GetForegroundWindow(),mask=0x40)
  job.size=c.sizeof(job)
  try:
   if not c.WinDLL('shell32',use_last_error=True).ShellExecuteExW(c.byref(job)):
    if c.get_last_error()==1223:return None
    raise ValueError('Windows did not start it.')
  finally:
   if ready>=0:ole.CoUninitialize()
  code=w.DWORD()
  if job.process:
   k.WaitForSingleObject(H(job.process),30000);k.GetExitCodeProcess(H(job.process),c.byref(code));k.CloseHandle(H(job.process))
  return code.value
 NO='You said No in the Windows question, or it ran out. '
 def gone(h,seconds=3):
  """Has this process really ended?"""
  code=w.DWORD();end=time.monotonic()+seconds
  while True:
   if k.GetExitCodeProcess(H(h),c.byref(code)) and code.value!=259:return True
   if time.monotonic()>end:return False
   time.sleep(.08)
 def end_all(wanted):
  """End exactly these processes, each a pair of number and birth. Returns how many ended, how many there were, and why others did not."""
  held,strong,why=[],[],''
  try:
   for pid,birth in wanted:
    h=k.OpenProcess(0x1000,False,pid)
    if not h:continue
    # While these handles are open, Windows can not give the same number to another program.
    held.append((pid,h))
    meta=identity(h)
    if not meta or meta[0]!=birth or owner(h)!=me:raise ValueError('Something changed since the card was shown. Nothing was ended. Look again.')
   for pid,h in held:
    if above and elevated(h):strong.append(pid);continue
    kill=k.OpenProcess(1,False,pid)
    # A part can end by itself while its other parts are ended.
    if (not kill or not k.TerminateProcess(H(kill),1)) and not gone(h,.3):why='Windows denied it.'
    if kill:k.CloseHandle(H(kill))
   if strong and elevate('taskkill.exe','/F '+' '.join('/PID '+str(p) for p in strong)) is None:why=NO.strip()
   return sum(gone(h,.2 if why else 3) for _,h in held),len(held),why
  finally:
   for _,h in held:k.CloseHandle(H(h))
 def end_admin(row):
  """End one app that runs as administrator. Windows itself asks the user, and only this one job gets the rights."""
  h=k.OpenProcess(0x1000,False,row['pid'])
  if not h:return result(False,'App closed or changed. Refresh and try again.')
  try:
   # While this handle is open, Windows can not give the same number to another program.
   meta=identity(h)
   if not meta or row['id']!=window_id(row['pid'],meta[0],row['hw']) or owner(h)!=me:return result(False,'Window changed')
   try:done=elevate('taskkill.exe',f"/F /PID {row['pid']}")
   except ValueError as error:return result(False,str(error)+' '+row['name']+' is still running.')
   if done is None:return result(False,NO+row['name']+' is still running.')
   if gone(h):return result(True,row['name']+' is closed. I checked, it no longer runs.')
   return result(False,row['name']+' is still running. Windows did not end it.')
  finally:k.CloseHandle(H(h))
 def edges(hwnd):
  """How far the window reaches beyond what he sees: left, top, right, bottom."""
  out,seen=w.RECT(),w.RECT()
  if not u.GetWindowRect(H(hwnd),c.byref(out)) or c.windll.dwmapi.DwmGetWindowAttribute(H(hwnd),9,c.byref(seen),c.sizeof(seen)):return (0,0,0,0)
  found=(seen.left-out.left,seen.top-out.top,out.right-seen.right,out.bottom-seen.bottom)
  return found if all(0<=v<=24 for v in found) else (0,0,0,0)
 def dialog(row):
  """A question of the app, such as "Save as", that stands in front of its window and blocks it. None when there is none."""
  main=H(row['hw'])
  if row.get('dialog') or not u.IsWindow(main) or u.IsWindowEnabled(main):return None
  u.GetLastActivePopup.restype=H
  hw=u.GetLastActivePopup(main);p=w.DWORD()
  if not hw or hw==row['hw'] or not u.IsWindowVisible(H(hw)) or not u.IsWindowEnabled(H(hw)):return None
  u.GetWindowThreadProcessId(H(hw),c.byref(p))
  if p.value!=row['pid']:return None
  title=c.create_unicode_buffer(256);u.GetWindowTextW(H(hw),title,256)
  return dict(row,id=window_id(row['pid'],row['id'].split('-')[1],hw),hw=hw,title=title.value,dialog=row['title'] or row['name'],main=(row['id'],row['hw']),state='normal',active=u.GetForegroundWindow()==hw)
 def front_dialog(row):
  """The question comes to the front together with its app."""
  if u.GetForegroundWindow()!=row['hw']:
   u.SetForegroundWindow(H(row['hw']))
   for _ in range(12):
    if u.GetForegroundWindow()==row['hw']:break
    time.sleep(.04)
  return u.GetForegroundWindow()==row['hw']
 def lift(row):
  """Put a window above the others without taking the keyboard, so its page is visible to the user and to NYX."""
  hw=H(row['hw'])
  if row.get('admin') or not row['canArrange'] or not u.IsWindow(hw) or u.IsIconic(hw):return False
  # Above everything for a moment, then an ordinary window again.
  return bool(u.SetWindowPos(hw,H(-1),0,0,0,0,0x13) and u.SetWindowPos(hw,H(-2),0,0,0,0,0x13))
 def real_pixels():
  """Count like the screen does, also when Windows shows everything larger. Once, before the first window is measured."""
  try:u.SetProcessDpiAwarenessContext(c.c_void_p(-4))
  except AttributeError:pass
 def shortcut(origin,stop):
  import panels
  if not u.RegisterHotKey(None,44,0x4003,78):print('Ctrl+Alt+N unavailable. Use Alt+Tab.',flush=True)
  if not u.RegisterHotKey(None,45,0x4003,88):print('Ctrl+Alt+X unavailable. Use Stop on screen.',flush=True)
  msg=w.MSG()
  while u.GetMessageW(c.byref(msg),None,0,0)>0:
   if msg.message==0x312 and msg.wParam==45:
    stop()
   elif msg.message==0x312 and msg.wParam==44:
    try:
     if not any(t.startswith(panels.marker) for _,_,t in windows()):openapp(origin)
     elif not __import__('away').caged():panels.toggle()
    except OSError:print('NEXUS switch unavailable. Use Alt+Tab.',flush=True)
 def spread():
  """NEXUS fills the screen, whatever size the browser remembers."""
  import panels
  for _ in range(80):
   row=panels.panel(apps())
   if row:
    if row['state']!='maximized':u.ShowWindowAsync(H(row['hw']),3)
    return
   time.sleep(.15)
 def openapp(origin):
  edge=Path(os.environ.get('ProgramFiles(x86)','C:/Program Files (x86)'))/'Microsoft/Edge/Application/msedge.exe'
  if edge.is_file():subprocess.Popen([str(edge),'--app='+origin,'--start-maximized'])
  else:os.startfile(origin)
else:
 def name_of(pid):return None
 def dialog(row):return None
 def edges(hwnd):return (0,0,0,0)
 def apps():
  if not shutil.which('wmctrl'):return []
  rows={}
  for line in subprocess.check_output(['wmctrl','-lp'],text=True,errors='replace',timeout=2).splitlines():
   fields=line.split(None,4)
   if len(fields)<5:continue
   hw,_,pid,_,title=fields
   if not pid.isdigit() or int(pid)<2:continue
   d=Path('/proc')/pid
   try:
    if d.stat().st_uid!=os.getuid():continue
    name=(d/'comm').read_text().strip();birth=(d/'stat').read_text().rsplit(')',1)[1].split()[19]
   except (OSError,IndexError):continue
   if pid in rows:rows[pid]['count']+=1;continue
   rows[pid]=dict(id=pid+'-'+birth,pid=int(pid),name=name,hw=hw,count=1,end=False)
  return list(rows.values())
 def act(key,action,expected=None):
  row=next((a for a in apps() if a['id']==key),None)
  if not row or action!='focus':return result(False,'Use Kali Task Manager for process control')
  return result(subprocess.call(['wmctrl','-ia',row['hw']])==0,'Window focus requested')

def working(h):
 class Counters(c.Structure):
  _fields_=[('size',w.DWORD),('faults',w.DWORD),('peak',c.c_size_t),('used',c.c_size_t),('other',c.c_size_t*6)]
 p=Counters()
 if c.windll.psapi.GetProcessMemoryInfo(H(h),c.byref(p),c.sizeof(p)):return round(p.used/1048576)

def memory():
 if not win:return []
 buf=(w.DWORD*8192)();size=w.DWORD();rows=[]
 if not c.windll.psapi.EnumProcesses(buf,c.sizeof(buf),c.byref(size)):return []
 for pid in buf[:size.value//4]:
  h=k.OpenProcess(0x1000,False,pid)
  if not h:continue
  try:
   if not me or owner(h)!=me:continue
   meta=identity(h);mb=working(h)
   if meta and mb:rows.append((mb,meta[1].stem))
  finally:k.CloseHandle(H(h))
 return sorted(rows,reverse=True)
