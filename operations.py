"""Shared reviewed actions, local parsing and serial execution for NYX."""
import os,re,stat,time,threading,secrets
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlsplit
import actions,catalog,commands,nyx,tasks,telemetry,organizer,file_requests,intent,errors

# Steps a task can have. Trash and restore are only created from one checked file.
REGISTRY={c.step:(c.title,c.hint) for c in commands.COMMANDS.values() if c.step and c.step not in ('trash_file','restore_file')}
WINDOWS={'focus','minimize','maximize','restore'}
LIMIT=8
HOME=Path.home()
SUFFIXES={'.txt','.md','.py','.html','.css','.js','.cpp','.json','.csv'}

def check_steps(items):
    if not isinstance(items,list) or not 1<=len(items)<=LIMIT:
        raise ValueError('Choose between one and eight steps.')
    result=[]
    for step in items:
        if not isinstance(step,dict) or set(step)!={'action','target'}:
            raise ValueError('Invalid step.')
        action,value=step['action'],step['target']
        if not isinstance(action,str) or action not in REGISTRY or not isinstance(value,str):
            raise ValueError('Unsupported step.')
        value=value.strip()
        if not REGISTRY[action][1]:
            # The AI sometimes repeats "Downloads" here. That says the same thing, anything else is refused.
            if value and not (action in ('organize_downloads','sample_downloads','side_by_side') and len(value)<80):raise ValueError('Unexpected argument.')
            value=''
        else:
            if not value or len(value)>(1200 if action=='draft' else 240) or not value.isprintable():
                raise ValueError('Check the target for '+REGISTRY[action][0]+'.')
            nyx.safe_text(value)
            if action=='save_note':
                import interaction
                if interaction.SENSITIVE.search(value) or nyx.has_secret(value):raise ValueError('Remove sensitive information before saving a note.')
        if action=='find_folder':file_requests.folder_target(value)
        if action=='volume' and not re.fullmatch(r'100|[1-9]?[0-9]',value):
            raise ValueError('Volume must be between 0 and 100.')
        if action=='brightness' and not re.fullmatch(r'100|[1-9]?[0-9]',value) or action=='media' and value.casefold() not in ('play','pause','stop','next','previous'):raise ValueError('Check the target for '+REGISTRY[action][0]+'.')
        if action=='open_url':
            u=urlsplit(value)
            if u.scheme!='https' or not u.hostname or '@' in u.netloc or '\\' in value or ' ' in value:
                raise ValueError('Use an HTTPS address without credentials.')
        if action=='new_file':
            if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_ -]{0,70}\.[a-zA-Z0-9]+',value) or Path(value).suffix.lower() not in SUFFIXES or re.match(r'^(?:con|prn|nul|aux|com\d|lpt\d) *\.',value,re.I):
                raise ValueError('Choose a simple new document or source file name.')
        result.append(dict(action=action,target=value))
    if len(result)>1 and any(s['action'] in ('sample_downloads','organize_downloads','organize_folder') for s in result):
        raise ValueError('Review folder changes separately from other actions.')
    return result

def parse(text):
    """Local commands are whole clauses. Leave less structured requests to Flash."""
    folder=file_requests.folder_command(text)
    if folder:return [dict(action=folder[0],target=folder[1])]
    if re.match(r'^(?:please )?save note[: ]',text.strip(),re.I):
        return [dict(action='save_note',target=re.sub(r'^(?:please )?save note[: ]+','',text.strip(),flags=re.I))]
    pieces=intent.clauses(text)
    browser=None
    if len(pieces)>2 and intent.browser_pair(pieces):
        browser=actions.parse_launch(pieces[0].casefold())[1]
        pieces=pieces[1:]
    steps=[]
    for clause in pieces:
        t=clause.strip().rstrip('.!').strip()
        low=t.casefold()
        step=None
        folder_search=file_requests.folder_lookup(t)
        lookup=file_requests.find_command(t)
        level=intent.volume(t)
        if folder_search:step=('find_folder',folder_search)
        elif folder_search=='':return None
        elif level is not None:step=('volume',str(level))
        elif lookup:step=('find_file',lookup)
        elif lookup=='':return None
        elif low in ('system stats','system vitals','show system stats','check system stats'):
            step=('stats','')
        elif actions.parse(t)==('memory',''):step=('memory','')
        else:
            m=re.fullmatch(r'(?:please )?(minimize|maximize|restore|switch to|focus|save note|create file|open website|search youtube for|search for)[: ]+(.+)',t,re.I)
            if m:
                verb=m[1].lower()
                action={'switch to':'focus','save note':'save_note','create file':'new_file',
                        'open website':'open_url','search youtube for':'youtube','search for':'search'}.get(verb,verb)
                step=(action,m[2].strip())
            elif len(pieces)>1:
                name=catalog.requested(t)
                if name:step=('open',name)
        if not step:return None
        if step[0]=='open' and step[1] in ('it','that','that file'):
            raise ValueError('Search first, then choose the exact result in Tasks. Nothing was opened.')
        if step[0] in ('search','youtube') and intent.device_query(t):
            raise ValueError('Is this a local file or a web search? Nothing was sent.')
        if browser=='Edge' and not steps and step[0] in ('search','youtube'):
            step=('edge_'+step[0],step[1])
        steps.append(dict(action=step[0],target=step[1]))
    if len(steps)==1 and steps[0]['action'] in ('memory','volume','search','youtube'):return None
    return steps

def window_goal(text):
    goal=file_requests.clean(text)
    goal=re.sub(r'^(?:can|could|would|will) u (?:please )?', '',goal,flags=re.I)
    return re.sub(r'(?: for me)?(?:,? please)?$', '',goal,flags=re.I)

def window_command(text):
    m=re.fullmatch(r'(close|focus|switch to|minimize|maximize|restore) (.+)',window_goal(text),re.I)
    if not m:return None
    label=m[2].strip('"')
    if label.casefold() in ('it','this','that','that file','the deleted file','last deleted file'):return None
    if re.search(r'\b(?:then|and|instead|except|unless|but)\b',label,re.I):return None
    return ('focus' if m[1].casefold()=='switch to' else m[1].casefold()),label

BROWSERS={'chrome','msedge','firefox','brave','opera'}
def folder_title(title):
    """The folder a File Explorer window shows. Windows 11 adds its own name and the number of other tabs."""
    name=re.sub(r'(?: and \d+ more tabs?)?(?: [-–—] (?:file|windows) explorer)?$','',catalog.norm(title))
    return re.split(r'[\\/]',name.rstrip('\\/'))[-1]

def folder_windows(name,rows):
    """Open folder windows with this name. A shortened name counts when nothing has the full one."""
    key=file_requests.folder_key
    folders=[(r,key(folder_title(r.get('title','')))) for r in rows if r['name'].casefold()=='explorer' and r.get('canClose')]
    wanted=key(name)
    return ([r for r,k in folders if k in (wanted,wanted+'folder')] or [r for r,k in folders if len(wanted)>=3 and wanted in k]
            or [r for r,k in folders if len(wanted)>=4 and SequenceMatcher(None,wanted,k).ratio()>=.8])

def window_matches(label,rows=None):
    token=catalog.norm(label).removesuffix('.exe')
    token=re.sub(r'^(?:all (?:of )?)?(?:the |my )?(?:open )?| windows?$','',token).strip()
    if not token:return []
    if rows is None:rows=tasks.apps()
    app=actions.APP_NAMES.get(token)
    explorer=re.fullmatch(r'(?:(?:file|windows) )?explorer(?: window)? (?:showing |named |for )?(?:the )?(.+)',token)
    if app in ('Files','Downloads') or token in ('explorer','folder','folders') or explorer or token.endswith(' folder'):
        if app=='Files' or token in ('explorer','folder','folders'):return [r for r in rows if r['name'].casefold()=='explorer' and r.get('canClose')]
        return folder_windows((explorer[1] if explorer else token).removesuffix(' folder'),rows)
    if app:
        cmd=actions.LAUNCH.get(app)
        token=actions.WINDOW_NAMES.get(app,cmd[0].stem.casefold() if cmd else app.casefold())
        return [r for r in rows if r['name'].casefold()==token and (app!='Tor' or r.get('torBrowser'))]
    if token in ('vs code','vscode','visual studio code'):
        return [r for r in rows if r['name'].casefold()=='code']
    exact=[r for r in rows if token in (r['name'].casefold(),catalog.norm(r.get('title','')))]
    if exact and not (token=='code' and catalog.norm(label).startswith('the ')):return exact
    # A web page chooses its own title, so a match there is only ever a suggestion.
    named=re.compile(r'(?<!\w)'+re.escape(token)+r'(?!\w)')
    found=[dict(r,loose=r['name'].casefold() in BROWSERS) for r in rows if len(token)>=3 and named.search(catalog.norm(r.get('title','')))
            and not (token=='code' and catalog.norm(label).startswith('the '))]
    if token=='code':return found
    # "The untitled notepad window": some words name the app and others its title.
    words={w for w in token.split() if w not in ('window','app','the','a','my','one','with','called','named')}
    both=[r for r in rows if r['name'].casefold() not in BROWSERS and words<=set(catalog.norm(r['name']+' '+r.get('title','')).split())] if len(words)>1 else []
    if both and all(r['loose'] for r in found):return both
    if found:return found
    # "chat gpt", "gcc" or "vsc": compare the way a person would. A browser counts only by its own name, because pages choose their titles.
    names={}
    for r in rows:
        own={'chrome':'Google Chrome','msedge':'Microsoft Edge','code':'Visual Studio Code'}.get(r['name'].casefold())
        for n in {r['name'],own or ''}|(set() if r['name'].casefold() in BROWSERS else {re.split(r' [-|\u2013\u2014] ',r.get('title') or '')[-1][:60]}):
            if n:names.setdefault(n,{})[r['id']]=r
    best=catalog.nearest(token,names)
    return list({k:r for n in best for k,r in names[n].items()}.values())

def window(label):
    matches=window_matches(label)
    if len(matches)!=1 or matches[0].get('loose'):raise ValueError('Choose a specific window under Apps for '+label+'.')
    return matches[0]

class NoChanges(ValueError):pass

def prepare(items,sort_options=organizer.SortOptions()):
    steps=check_steps(items)
    goal=steps[0]['action']
    if goal in ('sample_downloads','organize_downloads','organize_folder'):
        if goal=='organize_folder':root=file_requests.resolve_folder(HOME,steps[0]['target'])
        else:root=organizer.SAMPLE if goal=='sample_downloads' else HOME/'Downloads'
        if goal=='sample_downloads' and not ordinary(root.parent):raise ValueError('Check the test-sandbox folder.')
        moves,report=organizer.propose(root,LIMIT,options=sort_options)
        if not moves:raise NoChanges(report)
        if sort_options.preview:
            raise NoChanges('Preview only. No files moved. '+report+'\n'+'\n'.join(m.label() for m in moves))
        return [dict(action=goal,target='',move=m,report=report) for m in moves]
    active=None
    opened=set()
    rows=tasks.apps() if any(s['action'] in WINDOWS for s in steps) else []
    for s in steps:
        action,value=s['action'],s['target']
        if action in WINDOWS and value.casefold() in ('it','that','that window','that app'):
            if not active:raise ValueError('Which app or window should I use?')
            s.update(target=active,follow=True)
        elif action in WINDOWS and rows and catalog.norm(value) not in opened and not window_matches(value,rows):
            # Find this out now, before an earlier step has already run.
            raise ValueError('No open window matches "'+value+'". Nothing was run.')
        if action=='open':
            name=actions.APP_NAMES.get(catalog.norm(value))
            if name:s['target']=name
            else:
                app=catalog.find(value)
                if not app:raise ValueError('No installed app is called '+value+'. Check Apps or add an alias.')
                if isinstance(app,list):raise ValueError('Which app do you mean: '+', '.join(a.name for a in app[:4])+'? Nothing was run.')
                s.update(app=app,target=app.name)
            active=s['target']
            opened|={catalog.norm(value),catalog.norm(active)}
        elif action in WINDOWS:active=s['target']
        elif action in ('search','youtube'):active='Chrome'
        elif action in ('edge_search','edge_youtube'):active='Edge'
        else:active=None
    return steps

def describe(step):
    if 'transfer' in step:
        transfer=step['transfer']
        return str(transfer.ref.path)+' -> '+str(transfer.dest)
    if 'move' in step:return step['move'].label()
    if 'do' in step:return step['label']
    label=REGISTRY[step['action']][0]
    if step['target']:label+='  /  '+step['target']
    if step['action']=='new_file':label+='  in Documents/NEXUS'
    return label

def ordinary(path):
    try:return not (getattr(path.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT or path.is_symlink())
    except OSError:return False

def note_back(value):
    def back(turn):
        with nyx.memory_lock:
            data=nyx.memory({})
            if value not in data.get('facts',[]):raise ValueError('That note was already changed.')
            data['facts'].remove(value)
            nyx.memory({'save':data})
        return 'Removed that note.'
    return back

def file_back(path,identity):
    def back(turn):
        if organizer.identity(path)!=identity or path.stat().st_size:raise ValueError('The file has changed since then, so I left it.')
        path.unlink()
        return 'Removed the empty file '+path.name+'.'
    return back

def trash_back(turn):
    """Moving a file asks first, in both directions."""
    s=turn.session
    return s.review_file(file_requests.prepare('restore',None,s.last_removal,turn.tab,HOME,turn.stopped),turn.ticket,turn.tab)

def execute(step,cancelled):
    op,value=step['action'],step['target']
    if cancelled():raise ValueError('Stopped.')
    if 'transfer' in step:
        done=step['transfer'].apply(cancelled)
        if not step['transfer'].restoring:step['undo']=('moving the file to NYX Trash',trash_back)
        return done
    if 'move' in step:return step['move'].apply(cancelled)
    if op=='make':return step['do'](step,cancelled)
    if op=='open':
        result=catalog.launch_app(step['app'],cancelled) if 'app' in step else actions.launch(value,cancelled)
        # An app that is already open is as good as opened.
        if not getattr(result,'verified',True) and not getattr(result,'window',None):raise ValueError(str(result))
        return result
    if op in WINDOWS:
        opened=step.get('opened')
        row=next((r for r in tasks.apps() if r['id']==opened['id']),None) if opened else window(value)
        if not row:raise ValueError('That window closed.')
        import panels
        r=panels.manage(row,op)
        if not r['ok']:raise ValueError(r['message'])
        return r['message']
    if op in ('search','youtube','edge_search','edge_youtube'):
        browser='Edge' if op.startswith('edge_') else 'Chrome'
        return actions.browser_search(browser,'youtube' if op.endswith('youtube') else 'google',value)
    if op=='open_url':
        os.startfile(value)
        return 'Address handed to the default browser.'
    if op=='stats':
        data=telemetry.snapshot()
        details=' / '.join(f"{k.upper()} {data[k]}%" for k in ('cpu','ram','disk') if data.get(k) is not None)
        if not details:raise ValueError('Stats unavailable.')
        return details
    if op=='memory':
        detail=actions.perform('memory','')
        if detail=='Memory readings unavailable.':raise ValueError(detail)
        return detail
    if op=='find_folder':
        refs,partial=file_requests.search_folders(HOME,value,cancelled)
        step.update(folders=refs,partial=partial)
        place,name=file_requests.folder_target(value)
        if not refs:
            if partial:raise ValueError('The folder search timed out. Try a more specific location.')
            return f'No folder named "{name}" found in '+(place or 'the local search locations')+'.'
        return '\n'.join(str(ref.path) for ref in refs)
    if op=='find_file':
        similar=[]
        refs,partial=file_requests.search(HOME,value,cancelled,similar=similar)
        step.update(matches=refs,partial=partial,scoped=file_requests.scoped_path(HOME,value) is not None)
        if not refs:
            if partial and not similar:raise ValueError('The search timed out. Try the full path.')
            if similar:
                closest=max(similar,key=lambda name:SequenceMatcher(None,value.casefold(),name.casefold()).ratio())
                step['suggestion']=closest
                step['hint']=f'I found the same name with a different extension. Did you mean {closest}?'
            status='Search timed out before I found' if partial else 'No matches for'
            return f'{status} "{value}". '+step.get('hint','Check the spelling or paste the full path.')
        return '\n'.join(str(r.path) for r in refs)
    if op=='save_note':
        with nyx.memory_lock:
            data=nyx.memory({})
            facts=data.setdefault('facts',[])
            if value not in facts:
                facts.append(value)
                step['undo']=('the note',note_back(value))
            nyx.memory({'save':data})
            if value not in nyx.memory({})['facts']:raise ValueError('Note not verified.')
        return 'Saved in local memory.'
    if op=='new_file':
        folder=HOME/'Documents'/'NEXUS'
        folder.parent.mkdir(exist_ok=True)
        if not ordinary(folder.parent):raise ValueError('Choose a local Documents folder.')
        folder.mkdir(exist_ok=True)
        if not ordinary(folder):raise ValueError('Choose a local Documents folder.')
        path=folder/value
        with path.open('x',encoding='utf8'):pass
        if not path.is_file():raise ValueError('File not verified.')
        step['undo']=('the new file',file_back(path,organizer.identity(path)))
        return 'Created '+str(path)
    if op=='draft':
        import automation
        return automation.draft(value,cancelled)
    if op=='side_by_side':
        import workspaces
        ids=list(dict.fromkeys(step.get('windows',())))
        if len(ids)<2:raise ValueError('Open two apps first, then I can put them side by side.')
        time.sleep(.4)
        return workspaces.execute(workspaces.prepare(dict(mode='tile',ids=ids,screen=1))[0],cancelled)
    if op in ('media','brightness'):
        import control
        if op=='media':
            key={'stop':'pause'}.get(value.casefold(),value.casefold())
            return control.media_said(key,control.media(key))
        return f'Brightness {control.brightness(int(value))}%.'
    if op=='volume':
        import run
        before=run.current_volume()
        level=actions.windows_volume(int(value))
        if level!=int(value):raise ValueError('Volume change not verified.')
        step['undo']=('the volume',run.volume_back(before,level))
        return f'Volume {level}%.'
    raise ValueError('Unsupported step.')

class Run:
    def __init__(self,steps,tab=None,undo=lambda *a:None):
        self.undo=undo
        self.tab=tab
        self.started=time.monotonic()
        self.id=secrets.token_hex(12)
        self.steps=steps
        self.report=steps[0].get('report','')
        self.stop=threading.Event()
        self.lock=threading.Lock()
        self.rows=[dict(label=describe(s),action=s['action'],state='waiting',detail='') for s in steps]
        self.done=False
    def read(self):
        with self.lock:
            return dict(id=self.id,report=self.report,steps=[dict(row) for row in self.rows],
                        done=self.done,outcome=self.outcome() if self.done else '')
    def outcome(self):
        complete=[row for row in self.rows if row['state']=='done']
        if len(complete)!=len(self.rows):
            failure=next((row for row in self.rows if row['state']=='failed'),None)
            reason=(failure['label']+' failed. '+failure['detail']) if failure else 'Stopped.'
            return reason+f' Finished {len(complete)} of {len(self.rows)} steps.'
        if 'move' in self.steps[0]:
            from collections import Counter
            groups=Counter(s['move'].destination.parent.name for s in self.steps)
            destinations=' and '.join(f'{n} to {k}' for k,n in groups.items())
            return 'Moved '+destinations+'. Verified every file in '+str(self.steps[0]['move'].source.parent)+'.'
        def result(row,step):
            if step.get('folders'):
                refs=step['folders']
                if step.get('partial')=='time':return f'Search timed out. Showing {len(refs)} folder matches in Tasks.'
                if step.get('partial')=='limit':return f'Showing the first {len(refs)} matching folders in Tasks.'
                if len(refs)==1:return 'Found the folder at '+str(refs[0].path)
                return f'Found {len(refs)} matching folders. Check the paths in Tasks.'
            if row['action']!='find_file' or not step.get('matches'):return row['detail']
            refs=step['matches']
            if step.get('partial')=='limit':return f'More than {len(refs)} files match. Showing the first {len(refs)} in Tasks. Choose a path to continue.'
            if step.get('partial'):return f'Search timed out. Showing {len(refs)} matches in Tasks. Choose a path to continue.'
            if len(refs)==1:return 'Found 1 matching file. '+str(refs[0].path)
            return f'Found {len(refs)} matching files. Check the paths in Tasks.'
        return ' '.join(result(row,step) for row,step in zip(complete,self.steps))
    def start(self):
        threading.Thread(target=self.work,daemon=True).start()
    def work(self):
        opened,windows=None,[]
        for step,row in zip(self.steps,self.rows):
            if self.stop.is_set():break
            if step.get('follow') and opened:step['opened']=opened
            if step['action']=='side_by_side':step['windows']=windows
            with self.lock:row['state']='running'
            try:
                with actions.stoppable(self.stop.is_set):detail=execute(step,self.stop.is_set)
                opened=getattr(detail,'window',None) or opened
                step['window']=getattr(detail,'window',None)
                if step['window'] and step['action']=='open':windows.append(step['window']['id'])
                state='done'
                if step.get('undo') or step['action'] not in ('stats','memory','find_file','find_folder','make'):self.undo(*step.get('undo',('the last step',)))
            except FileExistsError:state,detail='failed','File already exists. No overwrite.'
            except ValueError as e:state,detail=('stopped' if self.stop.is_set() else 'failed'),str(e)
            except Exception as e:
                state,detail='failed','Windows could not complete this step.'
                errors.record('task '+step['action'],e)
            with self.lock:
                row.update(state=state,detail=detail)
                if state=='done' and step.get('folders'):
                    row['paths']=[str(ref.path) for ref in step['folders']]
                if state=='done' and step.get('matches'):
                    row['paths']=[str(ref.path) for ref in step['matches']]
            if state!='done':break
        with self.lock:
            for row in self.rows:
                if row['state']=='waiting':row['state']='skipped'
            self.done=True

def review_details(steps):
    first=steps[0]
    count=len(steps)
    if 'transfer' in first:
        item=first['transfer']
        action='Restore file' if item.restoring else 'Move to NYX Trash'
        return dict(title='Restore this file?' if item.restoring else 'Move this file to NYX Trash?',
                    scope='Local file',button=action,warning=not item.restoring,
                    explanation=('The file will return to its original folder.' if item.restoring else
                       'You can restore this file with "undo delete" for five minutes, or move it back manually.'),
                    rows=[dict(label='File',value=item.ref.path.name),dict(label='From',value=str(item.ref.path.parent)),
                          dict(label='To',value=str(item.dest.parent))])
    if 'move' in first:
        root=first['move'].source.parent
        scope={'sample_downloads':'SAMPLE Downloads','organize_downloads':'REAL Downloads'}.get(first['action'],root.name)
        action=f'Move {count} file'+('s' if count!=1 else '')
        rows=[]
        for step in steps:
            move=step['move']
            dest=move.destination.parent.name
            if move.source.name!=move.destination.name:dest+='/'+move.destination.name
            rows.append(dict(label=move.source.name,value=dest))
        return dict(title=f'{action} in {scope}?',scope='Folder review',button=action,folder=str(root),
                    explanation='Only the listed files will move. Existing files will stay intact.',
                    columns=['File','Move to'],rows=rows)
    rows=[]
    for s in steps:
        label,hint=REGISTRY[s['action']]
        target=s['target']
        if s['action']=='new_file':target='Documents/NEXUS/'+target
        rows.append(dict(label=label,value=target))
    if count==1 and first['action']=='find_folder':
        place,name=file_requests.folder_target(first['target'])
        return dict(title='Search for a folder?',button='Search folders',scope='Read only',
                    explanation='Look for folders on this computer. Spaces, dashes and underscores can differ.',
                    rows=[dict(label='Folder name',value=name),dict(label='Search in',value=place or 'Desktop, Documents and Downloads')])
    only_search=count==1 and first['action']=='find_file'
    if only_search:
        target=first['target']
        label=file_requests.search_label(HOME,target)
        return dict(title='Check this path?' if label=='File path' else 'Search for files?',
                    button='Search files',scope='Read only',
                    explanation='Check this location without changing any files.' if label=='File path' else
                                'Search Desktop, Documents and Downloads. No files will change.',
                    rows=[dict(label=label,value=target)])
    return dict(title='Run this step?' if count==1 else f'Run these {count} steps in order?',
                button=rows[0]['label'] if count==1 else f'Run {count} steps',scope='Windows tasks',
                explanation='NYX will stop if a step fails. Completed changes will remain.' if count>1 else 'Review the action below.',
                rows=rows)
