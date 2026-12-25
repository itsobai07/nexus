"""Read-only local reports. No arbitrary commands, paths, or filters cross into the service."""
import json,os,subprocess,tempfile,time,threading,re
from pathlib import Path
import actions,tasks,telemetry,monitor,file_requests

TITLES={
    'health':'System health','hardware':'Hardware','events':'System events','defender':'Defender status and detections',
    'network':'TCP connections','startup':'Startup applications','tasks':'Scheduled tasks',
    'origins':'Process origins','services':'Windows services'}
ALIASES={
    'health':('laptop health','system health','pc health','computer health','my laptop health','health report'),
    'events':('system events','event logs','event log','windows errors','system errors','windows event logs'),
    'defender':('defender','defender status','windows defender','windows defender status','scan results','defender scan results'),
    'network':('network connections','active connections','tcp connections'),
    'hardware':('hardware','hardware info','hardware information','laptop specs','pc specs'),
    'tasks':('scheduled tasks','windows scheduled tasks'),
    'startup':('startup apps','startup programs','startup applications'),
    'origins':('process origins','process paths','running process origins'),
    'services':('services','windows services')}
SOURCE=Path(__file__).resolve().parent/'admin'/'Diagnostics.cs'
_build=threading.Lock()
_temp=None

def request(text):
    goal=file_requests.clean(text).casefold()
    goal=re.sub(r'^(?:open|run|show|list|check|display)(?: me)?(?: the| my)? ','',goal)
    if goal in ('diagnostics','admin diagnostics','system diagnostics','admin panel','file integrity','file hash'):
        return {'key':'panel'}
    admin=goal.endswith((' as administrator',' as admin'))
    if admin:goal=re.sub(r' as (?:administrator|admin)$','',goal)
    for key,names in ALIASES.items():
        if goal in names and (admin or key!='services'):return dict(key=key,admin=admin)

def checked(value):
    if (not isinstance(value,dict) or set(value)!={'key','admin'} or type(value['admin'])!=bool
        or not isinstance(value['key'],str) or value['key'] not in TITLES or
        (value['key']=='health' and value['admin'])):raise ValueError('Choose a listed diagnostics report.')
    return value['key'],value['admin']

def installed():
    if not tasks.win:return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Services\Nexus05Diagnostics') as k:
            path=winreg.QueryValueEx(k,'ImagePath')[0]
        return bool(re.fullmatch(r'"[^"]+\\Nexus05Diagnostics\\Diagnostics.exe" --service S-1-[0-9-]+',path,re.I))
    except OSError:return False

def health():
    stats=telemetry.snapshot()
    data=monitor.snapshot()
    def read(key,suffix):
        v=stats.get(key)
        return 'Unavailable' if v is None else str(v)+suffix
    rows=[['CPU',read('cpu','%')],['Memory',read('ram','%')],['Installed memory',read('rammax',' GiB')],
          ['Free on home drive',read('free',' GiB')],['Uptime',read('up',' seconds')],
          ['Network traffic',read('network',' KiB/s')],['Visible processes',str(len(data['processes'])) if data['processes'] else 'Unavailable']]
    if stats.get('apps'):
        blocked=[a['name'] for a in stats['apps'] if a.get('hung')]
        rows.append(['Unresponsive windows',', '.join(blocked[:10]) or 'None observed'])
    for p in sorted((p for p in data['processes'] if p.get('mb')!=None),key=lambda p:-p['mb'])[:3]:
        rows.append(['Memory / '+p['name'],str(p['mb'])+' MiB'])
    return dict(rows=rows,errors=data['errors'],limited=False)

def build():
    global _temp
    with _build:
        if _temp:return Path(_temp.name)/'Diagnostics.exe'
        directory=tempfile.TemporaryDirectory(prefix='nyx-diagnostics-')
        exe=Path(directory.name)/'Diagnostics.exe'
        fw=actions.SYS.parent/'Microsoft.NET'/'Framework64'/'v4.0.30319'
        try:
            subprocess.run([str(fw/'csc.exe'),'/nologo','/target:exe','/r:System.ServiceProcess.dll',
                '/r:System.Management.dll','/r:System.Web.Extensions.dll','/out:'+str(exe),str(SOURCE)],
                cwd=directory.name,capture_output=True,check=True,timeout=10,creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError,subprocess.SubprocessError):
            directory.cleanup()
            raise ValueError('Could not build the local reader. Check Windows .NET Framework 4.8 and the admin folder.') from None
        _temp=directory
        return exe

def decode(raw):
    try:
        report=json.loads(raw)
        def valid(s):return isinstance(s,str) and len(s)<=1600
        if (isinstance(report,dict) and set(report)=={'rows','errors','limited'} and type(report['limited'])==bool
            and isinstance(report['errors'],list) and len(report['errors'])<=20 and all(valid(s) for s in report['errors'])
            and isinstance(report['rows'],list) and len(report['rows'])<=1024
            and all(isinstance(row,list) and len(row)==2 and all(valid(s) for s in row) for row in report['rows'])):
            return report
    except (ValueError,TypeError):pass
    raise ValueError('No valid Windows report was received.')

def collect(key,admin,stopped):
    checked(dict(key=key,admin=admin))
    if not tasks.win:raise ValueError('Requires Windows.')
    if key=='health':return health()
    if admin and not installed():raise ValueError('Diagnostics service is not installed.')
    exe=build()
    if stopped():raise ValueError('Stopped.')
    with subprocess.Popen([str(exe),'--admin' if admin else '--local',key],cwd=exe.parent,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW) as p:
        end=time.monotonic()+(48 if admin else 18)
        while True:
            if stopped() or time.monotonic()>end:
                p.kill()
                p.communicate()
                raise ValueError('Stopped. Dismiss any open Windows prompt.' if stopped() else 'Windows report timed out.')
            try:raw=p.communicate(timeout=.2)[0];break
            except subprocess.TimeoutExpired:continue
    if p.returncode==4:raise ValueError('Windows elevation cancelled.')
    if p.returncode:raise ValueError('Windows reader unavailable. Check access or wait for the previous report to finish.')
    return decode(raw)

def answer(key,admin,stopped):
    data=collect(key,admin,stopped)
    if stopped():raise ValueError('Stopped.')
    title=TITLES[key]
    count=len(data['rows'])
    message=f'{title} / {count} entries.' if count else f'{title} / No entries returned.'
    if data['errors']:message=title+(' / Partial results.' if count else ' / Data unavailable.')+' See Diagnostics.'
    return dict(private=True,section='diagnostics',message=message,report=dict(data,key=key,admin=admin,title=title))
