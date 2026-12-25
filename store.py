"""Install and remove apps with winget, the app manager of Windows. Each one is shown on a card first."""
import os,re,shutil,subprocess,threading
import routines

ID=re.compile(r'[A-Za-z0-9][\w.+-]{1,120}')
_busy=threading.Lock()
def run(*words,seconds=60):
    exe=shutil.which('winget')
    if not exe:raise ValueError('winget is missing. It comes with "App Installer" from the Microsoft Store.')
    try:out=subprocess.run([exe,*words,'--accept-source-agreements','--disable-interactivity'],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=seconds,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except subprocess.TimeoutExpired:raise ValueError('winget took too long.') from None
    return out.returncode,out.stdout

def table(text,new=False):
    """winget prints columns. Their places come from the headline."""
    lines=[l.split('\r')[-1].rstrip() for l in text.splitlines()]
    at=next((i for i,l in enumerate(lines) if re.fullmatch(r'-{8,}',l.strip()) and i),None)
    if at is None:return []
    starts=[m.start() for m in re.finditer(r'\S+(?: \S+)*',lines[at-1])]
    out=[]
    for line in lines[at+1:]:
        cells=[line[a:b].strip() for a,b in zip(starts,starts[1:]+[None])]
        if len(cells)>=3 and ID.fullmatch(cells[1]):out.append(dict(name=cells[0],id=cells[1],version=cells[2],**(dict(new=cells[3].split()[0]) if new and len(cells)>3 and cells[3] else {})))
    return out if new else out[:12]

def updates():
    """Every program with a newer version in the catalog."""
    code,text=run('upgrade','--include-unknown','--source','winget',seconds=90)
    clean=lambda n:re.sub(r'(?:\s+(?:version\s+)?v?\d[\d.]*|\s*\([^)]*\)|\s+for '+re.escape(os.environ.get('USERNAME','?'))+r'|\s+-)+$','',n,flags=re.I) or n
    return [dict(r,name=clean(r['name'])) for r in table(text,True) if r.get('new')]

def find(name,installed=False):
    name=' '.join(name.split())
    if not re.fullmatch(r"[\w .+&'()-]{2,60}",name) or name.startswith('-'):raise ValueError('Give the name of one app.')
    code,text=run(*(['list','--query',name] if installed else ['search','--query',name,'--source','winget']),seconds=45)
    found=table(text)
    if not found:raise ValueError(('No installed app' if installed else 'No app in the Windows catalog')+' has the name '+name+'.')
    exact=[a for a in found if name.casefold() in (a['name'].casefold(),a['id'].casefold(),a['id'].split('.')[-1].casefold())]
    return exact[:1] or found[:6]

def card(value):
    what,app=value
    if what=='update':return value,'Update '+app['name']+'?',dict(scope='Apps',button='Update',warning=False,explanation='winget downloads the new version from its maker. Close the program first, if it is open. Windows may ask for permission.',rows=[dict(label='App',value=app['name']),dict(label='Name in the catalog',value=app['id']),dict(label='Now',value=app['version'] or 'unknown'),dict(label='New',value=app.get('new') or 'the newest')])
    new=what=='install'
    return value,('Install ' if new else 'Remove ')+app['name']+'?',dict(scope='Apps',button='Install' if new else 'Remove',warning=not new,
        explanation='winget downloads it from its maker and accepts the maker\'s license. Windows may ask for permission.' if new else 'Its settings may go too. This cannot be undone, only installed again.',
        rows=[dict(label='App',value=app['name']),dict(label='Name in the catalog',value=app['id']),dict(label='Version',value=app['version'])])

def carry_out(value):
    what,app=value
    if not _busy.acquire(blocking=False):raise ValueError('Another app is being installed or removed right now.')
    def work():
        try:
            words=['upgrade','--id',app['id'],'--exact','--silent','--include-unknown','--accept-package-agreements','--source','winget'] if what=='update' else ['install','--id',app['id'],'--exact','--silent','--accept-package-agreements','--source','winget'] if what=='install' else ['uninstall','--id',app['id'],'--exact','--silent']
            code,text=run(*words,seconds=1500)
            last=next((l.strip() for l in reversed(text.splitlines()) if re.search(r'[a-z]{3}',l)),'')
            if code==0 and what!='install':
                import watch
                watch.updated(app['id'])
            routines.tell(app['name']+{'install':' is installed.','update':' is up to date.','uninstall':' is removed.'}.get(what,' is removed.') if code==0 else app['name']+': winget could not finish. '+last[:140])
        except ValueError as error:routines.tell(app['name']+': '+str(error))
        finally:_busy.release()
    threading.Thread(target=work,daemon=True).start()
    return dict(message={'install':'Installing ','update':'Updating '}.get(what,'Removing ')+app['name']+'. I tell you when it is done.')
