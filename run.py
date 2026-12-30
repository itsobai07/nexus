"""Carry out one understood request. Each function does one job for one turn of the session."""
from dataclasses import dataclass
import re,secrets,time
from pathlib import Path
import share,terminal,workshop
import brain,hands,routines,store,os,commands,control,filling,goal,making,shell,phrasing,sums,device as pc,organizer,timers
import actions,catalog,diagnostics,file_requests,interaction,monitor,nyx,operations,taskman,tasks,telemetry,workspaces

@dataclass
class Turn:
    """One request from one NYX tab, and what was in use just before it."""
    session:object
    ticket:int
    tab:str
    body:dict
    live:object=None
    window:tuple=None
    view:tuple=None
    question:tuple=None
    search:object=None
    app:tuple=None
    last:object=None         # what NYX did before this
    target:object=None       # the folder, file or timer this request was about
    wants:str=''             # the sentence a bare name would complete
    depth:int=0

    def keep(self):self.session.keep_context(self.live,self.window,self.ticket)
    def stopped(self):return self.session.version!=self.ticket
    def review(self,kind,value,**extra):return self.session.review(kind,value,self.ticket,tab=self.tab,**extra)
    def remember_app(self,app,requested=False):
        with self.session.lock:
            if not self.stopped():self.session.app_reference=(self.tab,time.monotonic()+45,app,requested)
    def set_search(self,search):
        with self.session.lock:
            if not self.stopped():self.session.search_context=search

def window_back(row,op,before):
    def back(turn):
        live=next((r for r in tasks.apps() if r['id']==row['id']),None)
        if not live:raise ValueError('That window is no longer open.')
        if live.get('state')!={'minimize':'minimized','maximize':'maximized'}[op]:raise ValueError('The window has changed since then.')
        result=tasks.act(row['id'],'minimize' if before=='minimized' else 'maximize' if before=='maximized' and op!='minimize' else 'restore',row['hw'])
        if not result['ok']:raise ValueError(result['message'])
        return 'Changed the window back.'
    return back

def current_volume():
    try:return actions.windows_volume()
    except OSError:return None

def volume_back(before,after):
    if before is None:return None
    def back(turn):
        if actions.windows_volume()!=after:raise ValueError('The volume has changed since then.')
        return f'Volume is back at {actions.windows_volume(before)}%.'
    return back

def private(message,**extra):return dict(message=message,private=True,**extra)

# What an understood sentence does. None means "not this one", and the next reading is tried.
def answer(t,message,keep=False,search=None,expect_app=False,**shown):
    if keep:t.keep()
    if search:t.set_search(search)
    if expect_app:t.remember_app(None)
    return dict(message=message,**shown)

def page(t,text):
    write=None if t.body.get('route')=='local' else lambda sentence,shown:filling.ask(sentence,shown,t.stopped)
    try:return t.session.ui.handle(t.session,text,t.tab,t.ticket,t.view,t.body.get('history',[]),t.body.get('frameId'),t.live,write)
    except ValueError as error:
        t.keep()
        return private(str(error))
    except OSError:return private('Windows could not access that target.')

def task(t,steps,options=None):
    try:return t.review('plan',steps,sort_options=options)
    except ValueError as error:return private(str(error))

def show_notes(t,text):
    t.keep()
    return private(nyx.local(text))

def report(t,report):return t.session.diagnostic(report,t.ticket)

def layout(t,layout):
    try:return t.review('layout',layout)
    except ValueError as error:return private(str(error),section='workspaces')

def panel(t,panel):
    message={'windows':'Showing open windows.','installed':'Showing installed apps.'}.get(panel)
    return private(message or monitor.summary(panel),section='processes' if panel in ('cpu','hung') else panel,hung=panel=='hung',cpu=panel=='cpu')

def end_program(t,label):
    found=taskman.find(label)
    if not found:return private('I found no running program called "'+label+'".',section='processes')
    # Parts that stay do not stand in the way of the ones that may end.
    free=[g for g in found if not g['keep']] or found
    if len(free)>1:return private('Which one? '+', '.join(g['name'] for g in free[:6])+'.',section='processes')
    return t.review('end',[[p['pid'],p['birth']] for p in free[0]['procs']])
def change_service(t,what,label):
    found=taskman.service_named(label)
    if len(found)!=1:return private('Which service? '+', '.join(s['display'] for s in found[:6])+'.' if found else 'Windows has no service called "'+label+'".',section='services')
    return t.review('service',(what,found[0]['name']))

def known_window(t,op,window):
    row=next((x for x in tasks.apps() if x['id']==window),None)
    return t.session.target_window(op,row,t.ticket,t.tab) if row else private('That window closed, or another app took its place. Say the name of the window you mean.',section='windows')

def named_window(t,op,label):
    if operations.window_matches(label):return t.session.window_request(op,label,t.ticket,t.tab)
    name=catalog.norm(label)
    app=actions.APP_NAMES.get(re.sub('^the ','',name)) or getattr(catalog.find(re.sub('^the ','',name)),'name',None)
    if app:return private(app+' has no open window.',section='windows')
    if name.endswith(' folder') and len(name.split())<=5:return private('No open folder window is called "'+re.sub('^(?:the|my) | folder$','',name)+'".',section='windows')
    fixed=phrasing.correction(op+' '+label)
    # Not an app and not nearly one, so "close friends are important" is just talk.
    return suggest(t,fixed) if fixed else None

def maybe_window(t,label):
    # A document title that merely contains the word is not what "show my notes" means.
    name=catalog.norm(label)
    rows=[r for r in operations.window_matches(label) if name in actions.APP_NAMES or name in catalog.SYNONYMS or name in (catalog.norm(r['name']),catalog.norm(r['title']))
          or isinstance(catalog.find(name),catalog.App)]
    if len(rows)==1:return t.session.target_window('focus',rows[0],t.ticket,t.tab)
    if rows:return t.session.window_request('focus',label,t.ticket,t.tab)

def window_target(t,op,ref):
    """The window that shows a folder or file NYX opened."""
    rows=tasks.apps()
    name=ref.path.name
    if isinstance(ref,file_requests.FolderRef):found=operations.folder_windows(name,rows)
    else:
        starts=tuple(catalog.norm(x)+end for x in (name,ref.path.stem) for end in (' ','.'))
        found=[r for r in rows if (catalog.norm(r['title'])+' ').startswith(starts)]
    t.target=ref
    if not found:return private(f'I see no open window for "{name}". It may still be opening, or be a tab in another window.',section='windows')
    if len(found)==1:return t.session.target_window(op,found[0],t.ticket,t.tab)
    return t.session.offer_windows(op,found)

def turn_of(mind):
    """A turn for one order of the AI, with the window and lists the user is working with."""
    s=mind.session
    return Turn(s,mind.ticket,mind.tab,dict(route='flash',tab=mind.tab),s.ui.live,s.window_reference,s.ui.view,s.file_question,s.search_context,s.app_reference,depth=1)

OWN=re.compile(r"(?:(?:please|can you|could you|nyx|now)[, ]+)*(?P<op>maximi[sz]e|full ?screen|minimi[sz]e|hide|restore|close|exit|quit|open|show|start) (?:the |your |my )?(?:nexus )?(?P<name>files|(?:file|files) explorer|explorer|apps|settings|nyx|browser|terminal|task ?manager)(?P<window> (?:window|panel))?(?: (?:inside|in|of|on) (?:of )?(?:you|nexus|here))?(?:[, ]+please)?[.! ]*",re.I)
OPS=dict(open=('open','open'),show=('open','open'),start=('open','open'),maximize=('maximize','maximized'),fullscreen=('maximize','maximized'),minimize=('minimize','minimized'),hide=('minimize','minimized'),restore=('restore','back to its size'),close=('close','closed'),exit=('close','closed'),quit=('close','closed'))
TWIN=re.compile(r'(?:open|start|launch|show) (?:the |a |an )?(?:new )?(?:windows )?(?P<name>command prompt|cmd|powershell|terminal|file explorer|explorer|task manager)(?: window)?$',re.I)
def twin(sentence,mind):
    """NEXUS has its own Terminal, Files and Task Manager. The mind may only take those of Windows when he named them himself."""
    m=TWIN.match(sentence.strip().rstrip('.'))
    if not m or not isinstance(mind.page,dict) or mind.page.get('reach') is not True or re.search(r'\bwindows\b|command prompt|\bcmd\b|powershell',mind.said,re.I):return None
    name={'file explorer':'files','explorer':'files','task manager':'task manager'}.get(m['name'].casefold(),'terminal')
    return dict(message='The '+name.title()+' of NEXUS is open. That is the one he means, do not open the one of Windows too.',ui=[dict(do='open',at=name)])
PAGE=re.compile(r"(?:(?:please|can you|could you|nyx|now)[, ]+)*(?:open|show me|show|go to|take me to) (?:the |your |my )?(?:nexus )?(?P<name>[\w ]{2,40}?) (?P<kind>panel|settings?|page|tab|section)(?: (?:inside|in|of|on) (?:of )?(?:you|nexus|here))?(?:[, ]+please)?[.! ]*",re.I)
def own_window(text,page,book=None):
    """A window inside NEXUS that is open comes before a Windows window of the same name."""
    m=OWN.fullmatch(text.strip())
    if not isinstance(page,dict):return None
    if not m:
        # A page of a window by its own name. What there is comes from the desktop itself.
        import brain
        m=PAGE.fullmatch(text.strip());where=m and page.get('reach') is True and not re.search(r'\bwindows\b',text,re.I) and brain.place(m['name']+(' settings' if m['kind'].startswith('setting') else ''),book or {},True)
        return dict(message=where[1]+' is open in '+where[0]+'.',ui=[dict(do='open',at=brain.spot(where))]) if where and where[1] else None
    name=m['name'].casefold().replace('taskmanager','task manager')
    if name.endswith('explorer'):name='files'
    op,did=OPS[m['op'].casefold().replace(' ','').replace('ise','ize')]
    # These two are made by NEXUS. The Windows ones open with their full name.
    if op=='open' and page.get('reach') is not True:
        if page.get('phone'):
            import brain
            raise ValueError(brain.CLOSED)
        return None
    if op!='open' and name not in str(page.get('open','')).casefold().split(', '):return None
    # "Close apps" can also mean all his apps.
    if name=='apps' and op=='close' and not m['window']:return None
    name='NYX' if name=='nyx' else name.title()
    return dict(message=name+' is '+did+'.',ui=[dict(do=op,at=name.casefold())])

ADDRESS=re.compile(r'(?:https?://)?((?:[\w-]+\.)+[a-z]{2,24})(?=[/:?\s]|$)',re.I)
def no_app(name):
    """What to do when no app has that name, so nobody searches the whole disk for it."""
    import difflib
    names=[a.name for a in catalog.apps().values()]
    near=[n for n in catalog.nearest(name,names)][:4] or difflib.get_close_matches(name,names,4,.5)
    return f'No installed app is called "{name}". '+('The closest names are: '+', '.join(near)+'. Open one of these if it fits. ' if near else '')+'This list is complete, so do not search for it with commands. Tell him, or look for it in the store.'

def perform(mind,sentence):
    """One order from the AI, read by the same rules as a sentence of the user. None when NEXUS does not know it."""
    # A page or title could ask for an address that carries things away. Only sites the user named open without a card.
    for site in ADDRESS.findall(sentence):
        name=site.casefold().removeprefix('www.')
        if name.split('.')[-1] in ('com','org','net','io','dev','ai','de','co','app','edu','gov','info','me','tv') and not re.match(r'type into the ',sentence,re.I) and name not in actions.SITES.values() and not mind.knows(name.split('.')[-2]):
            return mind.session.review('site',('Chrome','https://'+site),mind.ticket,tab=mind.tab,card=True)
    # When he himself said Windows, his own word decides, not how the AI wrote it down.
    named=re.search(r'\bwindows\b',sentence+' '+mind.said,re.I) and not re.search(r'\bnexus\b',sentence,re.I) and re.match(r'(?:open|show|start)\b',sentence,re.I)
    own=None if named else own_window(sentence,mind.page,mind.session.desktop['map']) or twin(sentence,mind)
    if own:
        # With the desktop there, he hears whether it really happened.
        if mind.page.get('reach') is True:return dict(mind.reach(own['ui'][0]['do'],own['ui'][0]['at']),message=own['message'])
        mind.ui+=own['ui']
        return own
    try:return mind.session.carry(turn_of(mind),sentence)
    except ValueError as error:
        if str(error)=='Unknown request.':return None
        raise

def fill_fields(mind,app,fields):
    """Texts the AI wrote, for named fields of one open window. One card shows them all."""
    ui,live=mind.session.ui,mind.session.ui.live
    row=interaction.current(live.row) if live and live.tab==mind.tab and time.monotonic()<live.expires else None
    fits=[r for r in operations.window_matches(app) if interaction.eligible(r)]
    if not row or fits and row['id'] not in [r['id'] for r in fits]:
        import hands
        if not fits and (other:=hands.where_else(app)):raise ValueError(other)
        if len(fits)!=1:return private('Which window? '+(', '.join(r['title'][:60] for r in fits[:5]) or 'No open window is called '+app)+'.')
        ui.bind(mind.session,mind.ticket,mind.tab,fits[0])
        live=ui.live
    parts=[]
    for name,text in fields:
        # An address is never the idea of the AI.
        for address in re.findall(r'[\w.+-]+@[\w.-]+\.\w+',text) if re.fullmatch(r'to|b?cc|(?:to )?recipients?',name,re.I) else ():
            if not mind.knows(address):raise ValueError('He never said the address '+address+'. Ask him for it.')
        parts.append(filling.Part(name,nyx.safe_text(text),True))
    return ui.fill_several(mind.session,live,parts,mind.tab,mind.ticket)

# Local answers that only mean "I did not get it". With the AI on, NYX thinks about the sentence instead of saying so.
LOST=re.compile(r"(?:I (?:could not|can not|couldn't|can't|found no|see no|heard|only|set reminders one|do not|need one)|No (?:matching|accessible|installed|app|open|results?|alarm is set for)|Which|What single|When\?|At what|Say (?:its|the)|Choose|Use (?:a|one)|Did you mean|Paste|Could not|That result|Name the|Your files|My files|Check the|There is nothing|Tell me|Windows has no service|Select (?:a|one))",re.I)
def lost(request,result):
    return request.command not in ('chat','note.show','note.answer','nyx.help') and not any(result.get(k) for k in ('pending','plan','job','localText','choices','windowChoices','appChoices','localTarget')) and bool(LOST.match(str(result.get('message') or '')))

ASIDE={'nyx.help','answer','suggest','chat.wrong','timer.ask','alarm.ask','open.which','open.any','goal.start'}
def think(t,text):
    """Give the sentence to NYX's mind."""
    s=t.session
    t.keep()
    with s.lock:
        if t.stopped():raise ValueError('Cancelled.')
        s.job_tab=t.tab
        s.job=brain.Mind(s,t.tab,text,t.ticket,s.talk(t.tab),t.body.get('route'),t.body.get('page'))
        return dict(job=s.job.id,version=t.ticket)

def thinks(t):
    """The mind needs the cloud and permission to act."""
    return not t.depth and t.body.get('mind') is True and t.body.get('route') in ('auto','flash','pro') and t.body.get('talkOnly') is not True

def instead(t,text,undo=False,window=None):
    """Do this in place of the last action. The new sentence goes through every normal check."""
    if t.depth or window and not operations.window_matches(window):return None
    t.depth+=1
    if undo and t.session.last and t.session.last[1]:t.session.undo(t)
    try:return t.session.carry(t,text)
    finally:t.depth-=1

def wrong(t):
    t.keep()
    last=t.session.last
    if last and last[1] and time.monotonic()<=last[2]:
        with t.session.lock:
            if not t.stopped():t.session.suggestion=(t.tab,time.monotonic()+60,'undo')
        return private('Sorry. Should I undo '+last[0]+'? You can also say what you meant.',suggest='undo')
    return private('Sorry. Tell me what you meant, for example "i meant spotify".',say='Sorry. Tell me what you meant.')

def kept(names,rows):
    """The windows to leave alone. An unknown name stops everything, because the user counts on that app staying."""
    found=set()
    for name in names:
        # NEXUS itself is never closed or minimized by these orders.
        if re.fullmatch(r'(?:nexus|nyx)(?: window| app)?',name,re.I):continue
        ids={r['id'] for r in operations.window_matches(name,rows) if not r.get('loose')}
        if not ids:raise ValueError(f'I see no open window called "{name}", so I left everything as it is.')
        found|=ids
    return found

def nexus_full(t):
    import panels
    return dict(message=panels.fill())
def minimize_all(t,keep=()):
    done,rows=[],tasks.apps()
    stays=kept(keep,rows)
    for row in rows:
        if t.stopped():break
        if row['id'] not in stays and row.get('canArrange') and row.get('state')!='minimized' and not row.get('hung') and tasks.act(row['id'],'minimize',row['hw'])['ok']:done.append(row)
    def back(turn):
        live={r['id']:r for r in tasks.apps()}
        count=sum(tasks.act(r['id'],'maximize' if r.get('state')=='maximized' else 'restore',r['hw'])['ok'] for r in reversed(done) if live.get(r['id'],{}).get('state')=='minimized')
        if not count:raise ValueError('Those windows have changed since then.')
        return f'Brought back {count} windows.'
    if not done:return dict(message='No open window to minimize.')
    t.session.remember_undo('minimizing all windows',back)
    return dict(message=f'Minimized {len(done)} windows. Say "undo" to bring them back.')

def suggest(t,text):
    t.keep()
    with t.session.lock:
        if not t.stopped():t.session.suggestion=(t.tab,time.monotonic()+60,text)
    return private(f'Did you mean "{text}"?',suggest=text)

def meant(t,sentence):
    """The AI worded the wish as a command of NYX. Nothing happens before the user agrees to exactly that sentence."""
    import understand
    page=t.live.row['name'].casefold() if t.live and t.live.tab==t.tab and time.monotonic()<t.live.expires else ''
    if not understand.understood(sentence,understand.Context(t.tab,page=page)):return private('I am not sure what to do. Nothing was done. Say it in other words, or ask "what can you do?".')
    return suggest(t,sentence)

def volume(t,level):return t.review('volume',level)

def change_volume(t,step):
    now=current_volume()
    if now is None:return dict(message='Windows reports no sound device.')
    level=max(0,min(100,now+step))
    return volume(t,level) if level!=now else dict(message='The volume is already at '+('the top.' if step>0 else 'zero.'))

def mute(t,on):
    t.session.back()
    try:
        if pc.mute()==on:return dict(message='The sound is already '+('muted.' if on else 'on.'))
        pc.mute(on)
    except OSError:return dict(message='Windows reports no sound device.')
    def back(turn):
        if pc.mute()!=on:raise ValueError('The sound has changed since then.')
        pc.mute(not on)
        return 'The sound is '+('on' if on else 'muted')+' again.'
    t.session.remember_undo('mute' if on else 'unmute',back)
    return dict(message='Sound muted.' if on else 'Sound is on.')

def battery(t):
    t.session.back()
    b=pc.battery()
    if not b:return dict(message='This PC reports no battery.')
    left=f" About {timers.words(b['minutes']*60)} left." if b['minutes'] and not b['plugged'] else ''
    return dict(message=f"Battery {b['percent']}%, "+('charging.' if b['charging'] else 'plugged in.' if b['plugged'] else 'not plugged in.')+left)

def screenshot(t):
    t.session.back()
    try:path=pc.screenshot()
    except OSError:return private('Windows could not save a screenshot. Check that the disk is not full.')
    t.session.remember_undo('the screenshot')
    try:t.target=file_requests.FileRef.capture(path)
    except (OSError,ValueError):pass
    # With its path he can attach or open it, without looking for it first.
    where='Its path: '+(path.relative_to(operations.HOME).as_posix() if path.is_relative_to(operations.HOME) else str(path))
    if t.tab=='phone':
        import phone
        phone.offer(path);return private('Saved '+path.name+' in Pictures/Screenshots of Windows. He sees it on his iPhone under your answer: do not copy or send it.',say='Screenshot saved.',localText=where)
    return private('Saved '+path.name+' in Pictures/Screenshots of Windows. It stays on this PC.',say='Screenshot saved.',localText=where)

def set_timer(t,seconds,label):
    t.session.back()
    t.target=timers.add(seconds,label)['id']
    return dict(message=(label[:1].upper()+label[1:]+': timer' if label else 'Timer')+' set for '+timers.words(seconds)+'. Keep NYX open.')

def ask_timer(t,bare):
    t.keep()
    if not bare:return private('I could not read that. Try "set a timer for 10 minutes", "remind me in 20 minutes to drink water" or "remind me tomorrow at 5 to study".')
    t.wants='set a timer for {}'
    return private('For how long? For example "10 minutes".',say='For how long?')

def change_timer(t,seconds,label,timer):
    if not timers.drop(timer):return private('That timer already ended. Say "set a timer for '+timers.words(seconds)+'" for a new one.')
    set_timer(t,seconds,label)
    return dict(message='Timer changed to '+timers.words(seconds)+'.')

def drop_timer(t,timer):
    t.session.back()
    return dict(message='Timer cancelled.' if timers.drop(timer) else 'That timer already ended.')

def sum_up(t,sum,press,chain=False):
    """Work it out here, and press the keys only when the user means the Calculator."""
    try:
        result=sums.answer(sum,chain)
        # In a chain, show the last result and the new step.
        first,last=re.fullmatch(r'(.+)([-+*/][\d.]+)',sum).groups()
        said=sums.show(sums.answer(first,True)+last if chain else sum)+' = '+result+'.'
    except ValueError as error:return dict(message=str(error))
    keys=sums.keys(sum,chain) if press else None
    if not keys:
        t.keep()
        return dict(message=said+(' The Calculator app would do this from left to right, so I worked it out myself.' if press else ''))
    row=next((r for r in tasks.apps() if r['name'].casefold()=='calculatorapp' and interaction.eligible(r)),None)
    if not row:
        app=catalog.find('calculator')
        if isinstance(app,catalog.App):t.session.launch_request(app.name,t.ticket,app,tab=t.tab)
        row=next((r for r in tasks.apps() if r['name'].casefold()=='calculatorapp' and interaction.eligible(r)),None)
    if not row:return dict(message=said+' I could not open the Calculator app.')
    try:shown=sums.display(interaction.probe(row,t.stopped,keys=keys)['lines'])
    except ValueError:
        if t.stopped():raise
        return dict(message=said+' I could not press the Calculator keys. It has to be in Standard mode.')
    t.session.ui.bind(t.session,t.ticket,t.tab,next((r for r in tasks.apps() if r['id']==row['id']),row))
    t.session.remember_window(t.tab,row,t.ticket)
    return dict(message=f'Calculator shows {shown}.' if shown else 'I pressed the keys. Check the Calculator.')

def note_answer(t,topic):
    found=nyx.notes_about(topic)
    if found:
        t.keep()
        return private('From your notes: '+' / '.join(found[:3]))

def show_timers(t):
    t.session.back()
    running=timers.running()
    return dict(message='\n'.join((r['label'] or 'Timer')+': '+timers.words(r['left'])+' left' for r in running) or 'No timer is running.')

def cancel_timer(t,label):
    t.session.back()
    try:count=timers.cancel(label)
    except ValueError as error:return dict(message=str(error))
    return dict(message='Timer cancelled.' if count==1 else f'{count} timers cancelled.')

def help_with(t,topic=None):
    if topic is None:
        t.keep()
        return private(commands.overview())
    found=commands.explain(topic)
    if found:
        t.keep()
        return private(found)

# Opening these shows them. Programs, scripts and unknown types could do anything, so they are never started this way.
VIEWED={e for kind in ('Documents','Images','Videos','Audio') for e in organizer.MEDIA[kind]}
def open_file_ref(t,ref):
    path=ref.path
    t.target=ref
    if file_requests.FileRef.capture(path)!=ref:raise ValueError('The file changed. Ask again.')
    if path.suffix.casefold() not in VIEWED:
        os.startfile(str(path.parent))
        return private(path.name+' could run something, so I opened its folder instead.')
    os.startfile(str(path))
    t.session.remember_undo('opening the file')
    return private('Opened '+path.name+' from '+path.parent.name+'.',say='Opened it.')

def open_file(t,name):
    try:refs,partial=file_requests.search(operations.HOME,name,t.stopped)
    except ValueError as error:return private(str(error))
    except OSError:return private('Windows could not search your files.')
    if not refs:return private(f'I found no file called "{name}" in Desktop, Documents or Downloads.'+(' The search ran out of time.' if partial else ''))
    exact=[r for r in refs if r.path.stem.casefold()==name.casefold() or r.path.name.casefold()==name.casefold()]
    if len(refs)==1 and not partial or len(exact)==1 and not partial:return open_file_ref(t,(exact or refs)[0])
    return offer_files(t,refs,'Which one should I open?')

def media(t,key):
    t.session.back()
    return dict(message=control.media_said(key,control.media(key)))

def brightness(t,level=None,step=0):
    t.session.back()
    try:
        before=control.brightness()
        after=control.brightness(before+step if level is None else level)
    except ValueError as error:return dict(message=str(error))
    def back(turn):
        if control.brightness()!=after:raise ValueError('The brightness has changed since then.')
        return f'Brightness is back at {control.brightness(before)}%.'
    if after!=before:t.session.remember_undo('the brightness',back)
    return dict(message=f'Brightness is {after}%.')

def setting(t,name):
    control.settings_page(name)
    t.keep()
    return dict(message='I opened the '+name+' setting. Windows keeps that switch for you.')

def keys(t,keys):
    row=t.live and t.live.tab==t.tab and interaction.current(t.live.row)
    if not row:return private('Which window? Open or focus it first, for example "focus chrome".')
    if keys=='close_tab' and row['name'].casefold() not in operations.BROWSERS:return private('That window has no browser tabs. Say "close it" for the whole window.')
    if keys in ('close_tab','paste'):return t.review('keys',(row['id'],keys))
    try:control.press(row,keys)
    except ValueError as error:
        t.keep()
        return private(str(error))
    t.keep()
    return dict(message={'save':'Sent Ctrl+S. If the app asks for a name, choose it there.','copy':'Copied the selection.','full_screen':'Switched full screen.','bigger':'Zoomed in.','smaller':'Zoomed out.'}.get(keys,'Scrolled.'))

def close_many(t,labels=None,task=False,keep=()):
    apps=tasks.apps()
    stays=kept(keep,apps)
    rows=[k for k in control.closable(apps,labels) if k not in stays]
    # "Them" are the windows this task opened, not others of the same app.
    mine={s['window']['id'] for s in t.session.plan.steps if s.get('window')} if task and t.session.plan else set()
    if mine:rows=[k for k in control.closable(tasks.apps()) if k in mine]
    if not rows:return private('I see no window that I may close there.',section='windows')
    return t.review('closeall',rows)

def stay(t):return dict(message='The PC stays on.' if control.stay() else 'No shutdown is running.')

def set_alarm(t,when,label,old=None):
    t.session.back()
    if old:timers.drop_alarms(old)
    row=timers.alarm(when,label)
    t.target=row['id']
    return dict(message=('I will remind you '+('about ' if re.match(r'(?:the|my|a|an|our|his|her) ',label,re.I) else 'to ')+label if label else 'Alarm set')+' at '+timers.said(when)+'. NYX has to be open then, and the PC awake.')

def ask_alarm(t,label,day):
    t.keep()
    t.wants='remind me at {}'
    return private('When? For example "in 20 minutes" or "at 5".',say='When?')

def show_alarms(t):
    t.keep()
    rows=timers.alarms()
    return private('\n'.join(timers.said(timers.datetime.fromtimestamp(r['when']))+(': '+r['label'] if r['label'] else '') for r in rows) or 'No alarm is set.')

def cancel_alarms(t,key=None,at=None,half=True):
    t.session.back()
    if at:
        def fits(row):
            clock=timers.datetime.fromtimestamp(row['when'])
            return clock.minute==at[1] and (clock.hour==at[0] or not half and clock.hour%12==at[0]%12)
        found=[r for r in timers.alarms() if fits(r)]
        if not found:return private('No alarm is set for that time. Say "show my alarms" to see them.')
        for r in found:timers.drop_alarms(r['id'])
        return dict(message='Alarm cancelled.' if len(found)==1 else f'{len(found)} alarms cancelled.')
    count=timers.drop_alarms(key)
    return dict(message='No alarm is set.' if not count else 'Alarm cancelled.' if count==1 else f'{count} alarms cancelled.')

def which(t,folder):
    t.keep()
    t.wants='open the {} folder' if folder else 'open my {}'
    ask='Which folder should I open?' if folder else 'Which file should I open?'
    return private(ask,say=ask)

def open_any(t,name,app):
    """No app is called this. Look for a folder or file with exactly this name before asking."""
    try:
        folders,_=file_requests.search_folders(operations.HOME,name,t.stopped)
        files=[r for r in file_requests.search(operations.HOME,name,t.stopped)[0] if name.casefold() in (r.path.stem.casefold(),r.path.name.casefold())]
    except (OSError,ValueError):return None
    found=folders+files
    if t.stopped():raise ValueError('Stopped.')
    if len(found)==1:return choose(t,'open',found[0])
    if found:return offer_files(t,found,'Which one should I open?')

def main_folder(refs,name):
    """One clear folder among several with the same name: directly in the named place, or the one that holds all the others."""
    place=name.split('/')[0] if '/' in name else ''
    direct=[r for r in refs if place and r.path.parent==operations.HOME/place]
    outer=[r for r in refs if all(o is r or r.path in o.path.parents for o in refs)]
    return direct if len(direct)==1 else outer or refs

def similar(t,name,near):
    if len(near)==1:return dict(suggest(t,'open the '+near[0].path.name+' folder'))
    return offer_files(t,near,f'I found no folder called "{name}". Did you mean one of these?')

def known_folder(t,name):
    path=operations.HOME/name
    try:ref=file_requests.FolderRef(path,organizer.identity(path,True))
    except (OSError,ValueError):return private('Windows keeps your '+name+' folder somewhere else. Try "open file explorer".')
    return choose(t,'open',ref)

device_fans=lambda:tasks.win and pc.fans_known()
def heat(t,fans):
    t.keep()
    degrees=None if fans else pc.gpu_temperature()
    start=f'Your graphics card is at {degrees} °C. ' if degrees else ''
    wall=('Only administrator programs may read '+('the fan speed' if fans else 'the CPU temperature')+', and I run without those rights.')
    if fans and device_fans():return t.review('fans','read')
    if not isinstance(catalog.find('gcc'),catalog.App):return dict(message=start+wall)
    with t.session.lock:
        if not t.stopped():t.session.suggestion=(t.tab,time.monotonic()+60,'open gcc')
    # Nothing private here, so it is spoken as it is.
    text=start+wall+' GCC shows it. Should I open GCC?'
    return dict(message=text,suggest='open gcc',say=text)

def storage(t):
    t.keep()
    free=telemetry.snapshot().get('free')
    return dict(message='Windows did not report the free space.' if free is None else f'{free} GB free on your main drive.')

def offer_files(t,refs,message,notes=(),**extra):
    options={secrets.token_hex(12):r for r in refs}
    with t.session.lock:
        if t.stopped():raise ValueError('Stopped.')
        t.session.file_question=(t.tab,time.monotonic()+120,options,'open')
    return private(message,choices=[dict(id=k,path=str(r.path),**({'note':notes[i]} if notes else {})) for i,(k,r) in enumerate(options.items())],purpose='open',**extra)

NAMED=re.compile(r'(?:pdf|video|movie|clip|picture|photo|image|screenshot|song|recording|document|presentation|slide|spreadsheet|archive|installer)s?')
ORDER_WORDS={'big':('biggest','The biggest'),'small':('smallest','The smallest'),'old':('oldest','The oldest'),'new':('newest','The newest')}
def list_files(t,endings,label,place,order):
    """Read only: names, sizes and dates. Nothing of it leaves this PC."""
    try:rows,count,total,late=file_requests.listed(operations.HOME,endings,place,order,t.stopped)
    except OSError:return private('Windows could not read that folder.')
    if t.stopped():raise ValueError('Stopped.')
    where=('on your ' if place=='Desktop' else 'in ')+place if place else 'in your folders'
    # "3 videos", but "3 word files".
    if label:label=label.removesuffix('s')+('' if count==1 else 's') if NAMED.fullmatch(label) else label.removesuffix('s')+(' file' if count==1 else ' files')
    if not rows:return private(f'I found no {label or "files"} {where}.')
    t.target=rows[0][2]
    notes=[file_requests.size(size)+', '+timers.datetime.fromtimestamp(when).strftime('%d %b %Y').lstrip('0') for size,when,_ in rows]
    return offer_files(t,[r[2] for r in rows],f'{count} '+(label or ('file' if count==1 else 'files'))+f' {where}, {file_requests.size(total)}'+('.' if count==1 else ' together.')
        +(f' The {len(rows)} {ORDER_WORDS[order][0]}:' if count>len(rows) else '' if count==1 else f' {ORDER_WORDS[order][1]} first:')+(' There may be more, because time ran out.' if late else ''),notes,say='The results are on the screen.')

def chain(t,first,then):
    """Open or focus one window, wait for it, and then do one thing in it with the usual checks and card."""
    if t.depth:return None
    t.depth+=1
    opened=t.session.carry(t,first)
    if opened and (opened.get('pending') or {}).get('kind')=='interaction':
        # The first step has a card. Its approval brings the next step, with a card of its own.
        with t.session.lock:t.session.after=(opened['pending']['id'],time.monotonic()+180,t.body,then)
        opened['pending']['details']['rows'].append(dict(label='After this',value=then))
        return opened
    if opened is None or opened.get('pending') or not opened.get('localTarget'):
        return opened and dict(opened,message=(opened.get('message') or '')+' Then say "'+then+'".')
    s=t.session
    with s.lock:
        if t.stopped():raise ValueError('Stopped.')
        t.live,t.window,t.view=s.ui.live,s.window_reference,None
        # Cancel on the card returns to this window, not to the one before it.
        s.before=(t.live,t.window,None,None,None)
    for _ in range(18):
        done=page(t,then)
        # A page needs a moment before its buttons exist.
        waiting=done and not done.get('pending') and str(done.get('message')).startswith(('No matching','I see no','Windows could not'))
        if not waiting:break
        if t.stopped():raise ValueError('Stopped.')
        time.sleep(.5)
    done=done or s.carry(t,then)
    return dict(opened,message=opened['message']+' I did not understand "'+then+'".') if done is None else done if done.get('pending') else dict(done,message=opened['message']+' '+(done.get('message') or ''))

def open_folder(t,name):
    near=[]
    try:refs,partial=file_requests.search_folders(operations.HOME,name,t.stopped,near=near)
    except ValueError as error:return private(str(error))
    if not refs and '/' in name:
        # "I think it is in Documents" can be wrong. Look in the other places too.
        name,near=name.split('/',1)[1],[]
        refs,partial=file_requests.search_folders(operations.HOME,name,t.stopped,near=near)
    if not refs and near:return similar(t,name,near)
    if len(refs)>1:refs=main_folder(refs,name)
    if not refs:return private(f'I found no folder called "{name}" in Desktop, Documents or Downloads.')
    if len(refs)==1 and not partial:
        t.target=refs[0]
        return show_folder(refs[0])
    return offer_files(t,refs,'Which folder should I open?')

def show_folder(ref):
    """On the desktop of NEXUS a folder opens in its own Files window, otherwise in the one of Windows."""
    if not actions.is_home():return private(ref.open(),say='Opening the folder.')
    return private('It is open in Files.',ui=[dict(do='folder',at=str(ref.verify()))],say='Opening the folder.')

def choose(t,action,ref):
    t.target=ref
    folder=isinstance(ref,file_requests.FolderRef)
    if action in ('organize','organise'):
        return t.review('plan',[dict(action='organize_folder',target=str(ref.verify()))]) if folder else private('Select a folder to organize.')
    if folder:return show_folder(ref) if action=='open' else private('This result is a folder. Nothing was removed.')
    if action=='open':return open_file_ref(t,ref)
    try:return t.session.review_file(file_requests.to_trash(ref),t.ticket,t.tab)
    except ValueError as error:return private(str(error))

def removal(t,change=None,number=None):
    s=t.session
    try:
        if number is not None:
            options=list(t.question[2].values())
            if not 0<=number<len(options):raise file_requests.ChooseFile('Choose a number from the list.',options)
            return s.review_file(file_requests.to_trash(options[number]),t.ticket,t.tab)
        if change[0]=='restore' and not s.last_removal and change[1] is None:
            if s.last and s.last[1] and time.monotonic()<=s.last[2]:return s.undo(t)
            return private('There is no recent removal to undo. For a window, say its name, for example "restore chrome".')
        prior=s.last_removal if change[0]=='restore' else s.plan
        return s.review_file(file_requests.prepare(*change,prior,t.tab,operations.HOME,t.stopped),t.ticket,t.tab)
    except file_requests.ChooseFile as error:
        options={secrets.token_hex(12):r for r in error.refs}
        with s.lock:
            if t.stopped():raise ValueError('Stopped.')
            s.file_question=(t.tab,time.monotonic()+120,options)
        return private(str(error),choices=[dict(id=k,path=str(r.path)) for k,r in options.items()])
    except OSError:return private('The file or folder is unavailable. Nothing changed.')
    except ValueError as error:return private(str(error))

def device(t,kind,value):
    if kind=='vault':value=t.body.get('drive','')
    if kind=='closeName':
        matches=[app for app in tasks.apps() if app['name'].casefold().removesuffix('.exe')==value]
        if len(matches)!=1:raise ValueError('Choose a specific window to close in Apps.')
        kind,value='close',matches[0]['id']
    if kind=='memory':t.keep()
    if kind in ('memory','focusName'):return dict(message=actions.perform(kind,value))
    return t.review(kind,value)

def web_search(t,browser,site,query):
    result=actions.browser_search(browser,site,nyx.safe_text(query))
    t.session.remember_undo('the search')
    t.remember_app(browser,True)
    return t.session.opened(result,t.ticket,t.tab)

def play(t,query):
    """Find it and start it, as two visible steps, because the page needs a while."""
    if not actions.is_home():return web_search(t,'Chrome','youtube',query)
    import browser
    nyx.safe_text(query)
    with t.session.lock:
        if t.stopped():raise ValueError('Stopped.')
        if t.session.running():raise ValueError(t.session.TASK_RUNNING)
        def go(step,cancelled):
            said=browser.play(query,cancelled);browser.shown+=1
            if not said.startswith('It plays'):raise ValueError(said)
            return said
        t.session.plan=operations.Run([dict(action='make',target='',label='Play '+query[:60]+' on YouTube',do=go)],t.tab,t.session.remember_undo)
        t.session.plan.start()
        return dict(plan=t.session.plan.read())

def make_file(t,wish):
    if t.body.get('route')=='local':return private('Writing a file needs Flash. Choose Flash next to the box and ask again.')
    return t.review('make',wish)

def keep_answer(t,name,app,code):
    """Save the last answer of the AI as a new file and show it."""
    history=t.body.get('history',[])
    try:body=interaction.last_code(history)+'\n'
    except ValueError as error:
        if code or not (isinstance(history,list) and history):return private(str(error))
        body=interaction.last_reply(history).strip()+'\n';code=False
    else:code=True
    label=re.search(r'```(\S+)',history[-1]) if code else None
    ending,language=making.LANGUAGES.get(label[1].casefold() if label else '',('.txt','plain text'))
    if name:
        if Path(name).suffix.casefold() not in operations.SUFFIXES|{e for e,_ in making.LANGUAGES.values()}:return private('Choose an ending such as .cpp, .py or .txt.')
    else:name=making.title(history[-2])+ending
    ref=making.save(body,name)
    t.session.remember_undo('the new file',making.remove(ref,body))
    t.target=ref
    editor=making.EDITORS.get(app.casefold(),'') or ('Visual Studio Code' if code else 'Notepad')
    t.session.made=(t.tab,ref,making.Wish(history[-2][:300],ref.path.suffix,language,editor,ref.path.name))
    return dict(t.session.opened(making.show(ref,editor,t.stopped),t.ticket,t.tab),private=True,say='Saved and opened it.')

def start_goal(t,text,app=''):
    """One card for the whole goal, in the window the user named or is using."""
    if t.body.get('route')=='local':return private('A goal needs Flash. Choose Flash next to the box and ask again.')
    live=t.live and t.live.tab==t.tab and interaction.current(t.live.row)
    if not app:
        m=re.search(r'\b(?:in|on|inside|using|with) (?:the |my )?([\w .+-]{2,30}?)(?=[,.:]| and | with | to | then |$)',text,re.I)
        app=m[1] if m and operations.window_matches(m[1]) else ''
    rows=[r for r in operations.window_matches(app) if interaction.eligible(r)] if app else [live] if live else []
    if live and any(r['id']==live['id'] for r in rows):rows=[live]
    if not rows:return private('Which window should I work in? Open it first'+(f', for example "open {app}"' if app else '')+', then ask again.',section='windows')
    if len(rows)>1:return private(f'{len(rows)} windows match "{app}". Say "focus" and the title of the right one, then ask again.',section='windows')
    try:return t.review('goal',(text,rows[0]['id']))
    except ValueError as error:return private(str(error))

def resume_goal(t,note):
    plan=t.session.plan
    if not plan.resume(note):return private('That goal is over. Say it again to start a new one.')
    return dict(plan=plan.read())

def powershell(s,command,said,ticket,tab):
    """Reading runs at once, everything else shows the exact command first."""
    try:checked=shell.check(command)
    except ValueError as error:return private(str(error),say="I can't run that command.",failed=True)
    if checked.level=='ask':return s.review('shell',(checked,said),ticket,tab=tab)
    return run_shell(s,checked,ticket,tab)

def run_shell(s,checked,ticket,tab):
    output,note=shell.run(checked,lambda:s.version!=ticket)
    # Silence after a change says nothing about whether it worked.
    if output=='No output.' and checked.level=='ask':return private('The command ran and answered nothing. That is no proof that it worked. Check it before you say so.',say='The command ran. Windows said nothing back.')
    # A command that was ended says nothing about what is there.
    if output=='No output.' and note:return private(note+' It found nothing until then, and that does not mean there is nothing. Use a faster way, such as files find.',failed=True)
    if output=='No output.':return private('PowerShell found nothing for: '+checked.command)
    return private('PowerShell: '+checked.command+('\n'+note if note else ''),localText=output)

def newest(t,kind,place,show):
    try:found=file_requests.newest(operations.HOME,kind,place,t.stopped)
    except (OSError,ValueError):found=None
    if t.stopped():raise ValueError('Stopped.')
    if not found:return private('I found no '+(kind or 'file')+(' in '+place if place else '')+'.')
    if show:return open_file_ref(t,found[1])
    t.target=found[1]
    return private(f'The newest {kind or "file"} is {found[1].path.name} in {found[1].path.parent.name}, from '+timers.said(timers.datetime.fromtimestamp(found[0]))+'. Say "open it" to see it.')

def new_folder(t,name,place):
    t.session.back()
    root=operations.HOME/place
    if not file_requests.plain_name(name) or len(name)>80:return private('Use a simple folder name without \\ / : * ? " < > |.')
    try:
        if not operations.ordinary(root):raise OSError
        path=root/name
        path.mkdir()
        ref=file_requests.FolderRef(path,organizer.identity(path,True))
    except FileExistsError:return private(f'{place} already has something called "{name}".')
    except (OSError,ValueError):return private('Windows could not create that folder.')
    def back(turn):
        ref.verify()
        try:path.rmdir()
        except OSError:raise ValueError('The folder is not empty any more, so I left it.') from None
        return 'Removed the empty folder '+name+'.'
    t.target=ref
    t.session.remember_undo('the new folder',back)
    return private(f'Created the folder "{name}" in {place}. Say "open it" to see it.',say='Created the folder.')

def write_in_app(t,app,what):
    known=actions.APP_NAMES.get(app.casefold())
    if known:t.session.launch_request(known,t.ticket,tab=t.tab)
    else:
        found=catalog.find(app)
        app=found.name
        t.session.launch_request(app,t.ticket,found,tab=t.tab)
    text='write '+what
    with t.session.lock:
        if not t.stopped():t.session.suggestion=(t.tab,time.monotonic()+60,text)
    return dict(message=(known or app)+" is open. I can't write inside it by myself yet. Should I write it here in the chat, so you can copy it?",suggest=text,say="It is open, but I can't write inside it yet. Should I write it here?")

def open_app(t,app):
    result=t.session.launch_request(app,t.ticket,tab=t.tab)
    t.session.remember_undo('opening the app')
    t.remember_app(app,True)
    return result

def find_app(t,name):
    app=catalog.find(name)
    if isinstance(app,catalog.App):return t.review('indexed',app.launchers[0].key)
    if app:return t.session.offer_apps(app,'Which installed app do you mean?',t.ticket)

def chat(t,text,raw,talking):
    if thinks(t):return think(t,raw)
    mentioned=None if talking else actions.single_app(text)
    if mentioned:t.remember_app(mentioned)
    t.keep()
    reply=nyx.local(text)
    if reply:return dict(message=reply)
    s,body=t.session,t.body
    route=body.get('route','local')
    if route=='auto':route='flash'
    if route=='local':return s.begin({'text':text,'history':body.get('history',[]),'model':body.get('model')},False,t.ticket)
    if route not in ('flash','pro','nvidia'):raise ValueError('Unknown route.')
    history=nyx.conversation_history(body.get('history',[]))
    if route!='flash':return t.review('cloud',dict(text=text,provider=route,**({'history':history} if history else {})))
    # Screen-derived text must not supply arguments to model tools.
    screen=any(line.startswith('[Earlier snapshot] ') for line in history[1::2])
    request=dict(text=raw,provider='flash',history=history,talkOnly=talking or screen)
    if not request['talkOnly'] and t.app and t.app[2]:request['lastApp']=t.app[2]
    if not request['talkOnly'] and t.last and t.last.command in commands.COMMANDS:request['lastAction']=commands.get(t.last.command).title
    with s.lock:
        s.job_tab=t.tab
        if history and body.get('previousProvider')=='nvidia':return t.review('cloud',request,transfer=True)
        return s.begin(request,True,t.ticket)

RUN={'web.play':play,'process.end':end_program,'service.change':change_service,'chain':chain,'file.list':list_files,'file.newest':newest,'goal.start':start_goal,'goal.resume':resume_goal,'folder.create':new_folder,'pc.shell':lambda t,command:powershell(t.session,command,'',t.ticket,t.tab),'file.make':make_file,'file.keep':keep_answer,'pc.media':media,'pc.brightness':brightness,'pc.page':setting,'pc.power':lambda t,kind:t.review('power',kind),'pc.stay':stay,'pc.bin':lambda t:t.review('bin',None),
     'page.keys':keys,'window.close_many':close_many,'alarm.set':set_alarm,'alarm.ask':ask_alarm,'alarm.show':show_alarms,'alarm.cancel':cancel_alarms,'pc.heat':heat,'app.compose':write_in_app,'folder.known':known_folder,'pc.storage':storage,'instead':instead,'chat.wrong':wrong,'window.target':window_target,'timer.ask':ask_timer,'timer.change':change_timer,'timer.drop':drop_timer,'calc.sum':sum_up,
     'note.answer':note_answer,'open.which':which,'open.any':open_any,'window.maybe':maybe_window,'window.minimize_all':minimize_all,'nexus.full':nexus_full,'suggest':suggest,'volume.change':change_volume,'volume.mute':mute,'pc.battery':battery,'pc.screenshot':screenshot,'timer.set':set_timer,'timer.show':show_timers,
     'timer.cancel':cancel_timer,'nyx.help':help_with,'file.open':open_file,'folder.open':open_folder,'chat.undo':lambda t:t.session.undo(t),'answer':answer,'page':page,'task':task,'note.show':show_notes,'pc.reports':report,'layout':layout,'panel':panel,
     'window.known':known_window,'window.named':named_window,'volume.set':volume,'choose':choose,'removal':removal,'device':device,
     'web.search':web_search,'app.open':open_app,'app.find':find_app,'chat':chat}

# What a button in the page does. The value is whatever that button sent.
def window_frame(t,value):
    with t.session.lock:
        if t.stopped():raise ValueError('Cancelled.')
        t.session.ui.frame=None
    return t.session.ui.capture(t.session,value,t.tab,t.ticket)

def snapshot_local(t,value):
    frame=t.session.ui.linked(value,t.tab)
    return t.session.ui.list_frame(t.session,frame,frame['items'],t.ticket,'Snapshot ready. Name a button or an empty field to fill.')

def screen_text(t,value):
    import screen_text as reader
    text=reader.read(value,t.stopped)
    if t.stopped():raise ValueError('Stopped.')
    return private('Text read locally on Windows.',localText=text)

def search_result(t,value,kind):
    plan=t.session.plan
    if (not plan or not isinstance(value,dict) or value.get('plan')!=plan.id or plan.tab!=t.tab
            or not plan.read()['done'] or time.monotonic()-plan.started>300):
        raise ValueError('This search expired. Search again to review the file.')
    i,j=value.get('step'),value.get('index')
    if type(i)!=int or type(j)!=int or not 0<=i<len(plan.steps) or plan.rows[i]['state']!='done':
        raise ValueError('Choose a current search result.')
    refs=plan.steps[i].get('matches' if kind=='review_match' else 'folders',[])
    if not 0<=j<len(refs):raise ValueError('Choose a current search result.')
    if kind=='organize_match':return t.review('plan',[dict(action='organize_folder',target=str(refs[j].verify()))])
    if kind=='open_folder_match':return show_folder(refs[j])
    return t.session.review_file(file_requests.to_trash(refs[j]),t.ticket,t.tab)

def choose_file(t,value):
    ref=t.question[2].get(value) if t.question and isinstance(value,str) else None
    if not ref:raise ValueError('This selection expired. Ask again with the full path.')
    if len(t.question)>3:return choose(t,'open',ref)
    return t.session.review_file(file_requests.to_trash(ref),t.ticket,t.tab)

def window_button(op):return lambda t,value:t.session.target_window(op,actions.target(value),t.ticket,t.tab)

def close_button(t,value):
    """The user's own click. The app itself asks about unsaved work."""
    if actions.target(value).get('admin'):return t.review('close',value)
    value,_,_=t.session.prepare('close',value,False,False,None,None)
    return carry_out(t.session,'close',value,t.ticket,t.tab)

PRESSED={'close':close_button,'window_frame':window_frame,'snapshot_local':snapshot_local,'screen_text':screen_text,'choose_file':choose_file,
         **{k:(lambda t,value,k=k:search_result(t,value,k)) for k in ('review_match','open_folder_match','organize_match')},
         **{op:window_button(op) for op in ('minimize','restore','maximize','focus')},
         'diagnostic':lambda t,value:t.session.diagnostic(value,t.ticket),
         'launch':lambda t,value:t.session.launch_request(value,t.ticket,tab=t.tab),
         'memory':lambda t,value:device(t,'memory',value),'focusName':lambda t,value:device(t,'focusName',value),
         'closeName':lambda t,value:device(t,'closeName',value),'stop':lambda t,value:dict(message='Stopped.')}

# What happens after an approval, or at once when the command needs none.
def approved_plan(s,value,ticket,tab):
    with s.lock:
        if s.version!=ticket:raise ValueError('Stopped.')
        if s.running():raise ValueError(s.TASK_RUNNING)
        s.plan=operations.Run(value,tab,s.remember_undo)
        if value[0]['action']=='trash_file':s.last_removal=s.plan
        s.search_context=s.plan if value[-1]['action'] in ('find_file','find_folder') else None
        s.plan.start()
        return dict(plan=s.plan.read())

def close_window(kind):
    def close(s,value,ticket,tab):
        key,hw,title=value
        current=actions.target(key)
        if current['hw']!=hw or current.get('title')!=title:raise ValueError('Window changed. Select again.')
        with s.lock:
            if ticket!=s.version:raise ValueError('Stopped.')
            if kind=='force':s.check_force(key,current)
        result=tasks.act(key,kind,hw)
        if kind=='close' and result['ok']:
            with s.lock:
                if ticket==s.version:s.closed={key:(hw,time.monotonic()+120,title)}
        return dict(message=result['message'],**({} if result['ok'] else dict(failed=True)))
    return close

def draft(s,value,ticket,tab):
    import automation
    return dict(message=automation.draft(value,lambda:s.version!=ticket))

def inferred(s,value,ticket,tab):
    name,args,owner=value
    return s.run_tool(name,args,{},ticket,owner,approved=True)

def power(s,kind,ticket,tab):
    control.power(kind)
    if ' ' in kind:return dict(message=f'It will {"shut down" if kind.startswith("shutdown") else "restart"} in {timers.words(int(kind.split()[1]))}. Say "cancel the shutdown" to stop it.')
    return dict(message={'shutdown':'Shutting down in 30 seconds. Say "cancel" to stop it.','restart':'Restarting in 30 seconds. Say "cancel" to stop it.','sign_out':'Signing out.','sleep':'Good night.'}[kind])

def empty_bin(s,value,ticket,tab):
    # Something may have been thrown away since the card was shown.
    if control.bin_size()!=value:raise ValueError('The Recycle Bin has changed since then. Nothing was deleted. Ask again.')
    control.empty_bin()
    return dict(message='The Recycle Bin is empty.')

def tab_keys(s,value,ticket,tab):
    key,hw,title,keys=value
    row=next((r for r in tasks.apps() if r['id']==key),None)
    if not row or row['hw']!=hw or row['title']!=title:raise ValueError('That window changed. Nothing was pressed.')
    control.press(row,keys)
    return dict(message='Closed the tab.' if keys=='close_tab' else 'Pasted.')

def make(s,wish,ticket,tab):
    """Write, save and open, as three visible steps."""
    def saved(ref):
        with s.lock:s.made=(tab,ref,wish)
    with s.lock:
        if s.version!=ticket:raise ValueError('Stopped.')
        if s.running():raise ValueError(s.TASK_RUNNING)
        s.plan=operations.Run(making.steps(wish,saved),tab,s.remember_undo)
        s.plan.start()
        return dict(plan=s.plan.read())

def work_goal(s,value,ticket,tab):
    said,row=value
    def hand_over(row,item):
        # The last step is the user's. It gets an ordinary card, if nothing else happened since.
        try:s.ui.review_control(s,row,item,'',tab,s.version,automatic=True) if not s.pending else None
        except ValueError:pass
    now=next((r for r in tasks.apps() if r['id']==row['id']),None)
    # The card was about the page it showed. Another page needs another card.
    if not now or now['title']!=row['title']:raise ValueError('That window shows something else now. Nothing was started. Ask again.')
    # "Click next" afterwards still means this window.
    s.ui.bind(s,ticket,tab,row)
    with s.lock:
        if s.version!=ticket:raise ValueError('Stopped.')
        if s.running():raise ValueError(s.TASK_RUNNING)
        s.plan=goal.Goal(said,row,tab,hand_over)
        s.plan.start()
        return dict(plan=s.plan.read())

def let_work(s,value,ticket,tab):
    s.talk(tab).allowed[value[0].casefold()]=time.monotonic()+hands.ALLOWED
    return dict(message='He allowed it.')
def press_shortcut(s,value,ticket,tab):
    key,hw,app,title,names=value
    row=next((r for r in tasks.apps() if r['id']==key and r['hw']==hw and r['title']==title),None)
    if not row:raise ValueError('That window changed. Nothing was pressed.')
    control.combo(hands.front(row,lambda:s.version!=ticket),list(names))
    return dict(message='Pressed '+'+'.join(names)+'.')
APPROVED={'hands':let_work,'shortcut':press_shortcut,'files':lambda s,v,ticket,tab:hands.approved(s,v,s.talk(tab).made),'goal':work_goal,'shell':run_shell,'make':make,'power':power,'bin':empty_bin,'keys':tab_keys,'closeall':lambda s,v,ticket,tab:private(control.close_all(v,lambda:s.version!=ticket)),
          'interaction':lambda s,v,ticket,tab:dict(s.ui.execute(v,tab,s,ticket),localTarget=True),
          'diagnostic':lambda s,v,ticket,tab:diagnostics.answer(*diagnostics.checked(v),lambda:s.version!=ticket),
          'layout':lambda s,v,ticket,tab:private(workspaces.execute(v,lambda:s.version!=ticket),section='workspaces'),
          'plan':approved_plan,'close':close_window('close'),'force':close_window('force'),
          'indexed':lambda s,v,ticket,tab:s.launch_request(v.name,ticket,v,tab=tab),
          'site':lambda s,v,ticket,tab:s.opened(actions.browse(*v,'',lambda:s.version!=ticket),ticket,tab),
          'cloud':lambda s,v,ticket,tab:s.begin(v,True,ticket),'inferred':inferred,'draft':draft}

def set_volume(s,value,ticket,tab):
    before=current_volume()
    with actions.stoppable(lambda:s.version!=ticket):message=actions.perform('volume',value)
    s.remember_undo('the volume',volume_back(before,current_volume()))
    return dict(message=message)
APPROVED['volume']=set_volume
APPROVED['fans']=lambda s,v,ticket,tab:dict(message=pc.fans())
APPROVED['web']=lambda s,v,ticket,tab:hands.web_do(v,lambda:s.version!=ticket)
APPROVED['work']=lambda s,v,ticket,tab:workshop.approved(s,v,ticket)
APPROVED['term']=lambda s,v,ticket,tab:terminal.enter_now(v) if isinstance(v,tuple) else terminal.run_line(v)
APPROVED['share']=lambda s,v,ticket,tab:share.approved(v)
APPROVED['end']=lambda s,v,ticket,tab:taskman.end(v)
APPROVED['service']=lambda s,v,ticket,tab:taskman.change_service(v)
APPROVED['store']=APPROVED['update']=lambda s,v,ticket,tab:store.carry_out(v)
def add_routine(s,value,ticket,tab):
    r=routines.add(value)
    s.remember_undo('the routine',lambda t:(routines.remove(r['id']),'Removed the routine.')[1])
    return dict(message=r['title']+': '+r['does'].rstrip('.')+'. You find it in Settings > Routines.')
APPROVED['routine']=add_routine
def go_on(s,v,ticket,tab):
    import unfinished
    return unfinished.start(s,v,ticket,tab)
APPROVED['resume']=go_on

def carry_out(s,kind,value,ticket,tab):
    # These change nothing about the window in use, so "click next" still works afterwards.
    if kind=='volume' or kind=='plan' and all(x['action'] in ('save_note','stats','memory','volume') for x in value):s.back()
    if kind not in ('volume','plan','diagnostic','cloud','inferred'):s.remember_undo('the last action')
    if kind in APPROVED:return APPROVED[kind](s,value,ticket,tab)
    with actions.stoppable(lambda:s.version!=ticket):return dict(message=actions.perform(kind,value))
