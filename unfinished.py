"""A job that was cut off by a power cut, a crash or a restart is not lost: what was done is written down at every step, and NYX can go on from there.
It asks first. What was sent, paid, deleted or published before the break, or may have been, is never done a second time by itself.
The file holds his words and what NYX read for them, so it lives only as long as the job, on this PC only."""
import json,os,re,threading,time
import nyx

DAYS=3
_lock=threading.RLock()
LINE=re.compile(r'DeepSeek|Response timed out|The AI did not answer|Cloud busy|credit|balance|network|internet',re.I)      # the job is fine, only the AI could not be reached
def _file():return nyx.DATA/'unfinished.json'
def _read():
    """The job on the disk. When nobody can go on with it, because it is too old or broken, it is deleted here: his words stand in it."""
    with _lock:
        try:_file().with_name('unfinished.part').unlink(missing_ok=True)      # left over from a write that broke off
        except OSError:pass
        try:v=json.loads(_file().read_text(encoding='utf8'))
        except OSError:return None
        except ValueError:v=None
        good=_good(v);age=time.time()-v['at'] if good else 0
        if good and 0<=age<DAYS*86400:return v
        # A clock that is behind after a power cut is no reason to throw a good job away.
        if not good or age>0:
            try:_file().unlink(missing_ok=True)
            except OSError:pass
        return None
def _good(v):
    return isinstance(v,dict) and isinstance(v.get('said'),str) and isinstance(v.get('id'),str) and all(isinstance(v.get(k),list) for k in ('lines','steps','talk','once','made')) and isinstance(v.get('at'),(int,float))
# Pressed once is enough for these. A permission or a program he may allow again.
ONCE={'web','share','power','bin','files','store','update','routine','service'}
def once(card):return card.get('kind') in ONCE and not str(card.get('title')).startswith('Open ')
def key(card):
    """The same card twice, whatever number it has."""
    d=card.get('details') or {};return card.get('title','')+' | '+json.dumps([[r.get('label'),r.get('value')] for r in d.get('rows') or []],ensure_ascii=False)
def words(m):
    """Lines without pictures."""
    return dict(m,content='(a picture that is gone)') if isinstance(m.get('content'),list) else m
def _kept(row,place):
    """Is it on the disk now?"""
    try:_write(row,place);return True
    except (OSError,TypeError,ValueError) as error:
        import errors
        errors.record('unfinished',error);return False
_next=[None];_more=threading.Event();_writer=[None]
def _write(row,place):
    place.mkdir(parents=True,exist_ok=True);part=place/'unfinished.part'
    with part.open('w',encoding='utf8') as f:f.write(json.dumps(row,ensure_ascii=False));f.flush();os.fsync(f.fileno())     # a power cut must not leave half a file
    part.replace(place/'unfinished.json')
def _work():
    """Writes the newest state beside the work, because a disk can take a fifth of a second for it."""
    while True:
        _more.wait();_more.clear()
        with _lock:
            job,_next[0]=_next[0],None
            if job:_kept(*job)
def save(mind,covered=None,now=False):
    """At the start of a step and when it is done. covered: how many steps the lines tell about already. now: it has to be on the disk before anything else happens, and the answer is whether it is."""
    if covered is not None:mind.covered=covered
    if mind.ended or mind.stopped():return
    row=dict(id=mind.id,said=mind.said,tab=mind.tab,at=time.time(),provider='auto' if mind.auto else mind.provider,lines=[words(m) for m in mind.lines],covered=mind.covered,steps=[{k:s[k] for k in ('title','state','result') if k in s} for s in mind.steps],
        talk=[words(m) for m in mind.talk.lines],made=[str(p) for p in mind.talk.made.since(mind.start) if p in mind.talk.made],once=[list(k) for k in mind.once],web=bool(getattr(mind.talk,'read_web',False)))
    if now:
        with _lock:
            _next[0]=None;return _kept(row,nyx.DATA)
    if not _writer[0]:_writer[0]=threading.Thread(target=_work,daemon=True);_writer[0].start()
    _next[0]=(row,nyx.DATA);_more.set()
def end(mind):
    """The job is over. Only when the AI could not be reached it stays, because he can go on when the line is back."""
    with _lock:
        mind.ended=True;_next[0]=None;v=_read()
        if not v or v['id']!=mind.id:return
        if mind.error and mind.steps and not mind.stop.is_set() and LINE.search(mind.error):
            # The newest state may still have been on its way to the disk.
            v['why']=mind.error[:200];_kept(v,nyx.DATA)
        else:
            try:_file().unlink(missing_ok=True)
            except OSError as error:
                import errors
                errors.record('unfinished',error)
def forget(which=None):
    with _lock:
        v=_read()
        if v and (which is None or v['id']==which) or not v:_file().unlink(missing_ok=True)
def waiting(session):
    """The job that was cut off, or None. One that runs right now is not cut off."""
    v=_read();job=session.job
    return None if not v or job is not None and getattr(job,'id',None)==v['id'] and not getattr(job,'done',True) else v
def wanted(session,which):
    v=waiting(session)
    if not v or v['id']!=which:raise ValueError('That job is not there any more.')
    return v
def card(v):
    done=[s for s in v['steps'] if s.get('state')=='done'];last=v['steps'][-1] if v['steps'] else {}
    return v,'Go on with your job?',dict(scope='NYX',button='Go on',explanation='It was cut off'+(' because the AI could not be reached' if v.get('why') else '')+'. NYX looks first what is really done, and nothing is sent twice. Cancel throws it away.',
        rows=[dict(label='You said',value=v['said'][:300]),dict(label='When',value=time.strftime('%d %b, %H:%M',time.localtime(v['at']))),dict(label='Done',value=', '.join(s['title'][:70] for s in done[-4:]) or 'Nothing yet'),*([dict(label='Cut off at',value=last['title'][:120])] if last.get('state') in ('now','asks') else [])])
def note(v):
    """What NYX has to know about the break."""
    rest=v['steps'][v.get('covered',0):];tell=dict(done='was done',failed='did not work',now='had begun, nobody knows whether it worked',asks='waited for his button and was not done')
    return ('(NEXUS: this job was cut off here'+(' and NEXUS started again' if not v.get('why') else '')+'. He wants you to go on with it now. '+('After the lines above: '+'; '.join('"'+s['title'][:100]+'" '+tell.get(s.get('state'),'is unclear') for s in rest[-8:])+'. ' if rest else '')
        +'Windows, pages and programs may be closed and every number of a button is old: look first at what is really there. Do not make again what is there. '
        +('He pressed the button for these before the break, so they are done or may be done. Never do them again, look or tell him: '+'; '.join(k.split(' | ')[0]+(' (it is not sure that it worked)' if not sure else '') for k,sure in v['once'][-8:])+'. ' if v['once'] else '')+'Then do what is still open and answer.)')
def restore(mind,v):
    """Give a new mind everything the old one had."""
    from pathlib import Path
    import operations
    mind.lines=[m for m in v['lines'] if isinstance(m,dict) and m.get('role') in ('assistant','tool','user')]+[dict(role='user',content=note(v))]
    mind.steps=[dict(title=str(s.get('title'))[:160],state='failed' if s.get('state') in ('now','asks') else s.get('state','done'),result='Cut off here.' if s.get('state') in ('now','asks') else str(s.get('result',''))[:220]) for s in v['steps'] if isinstance(s,dict)]
    mind.covered=len(mind.steps);mind.once=[k for k in v['once'] if isinstance(k,list) and len(k)==2]
    if not mind.talk.lines:mind.talk.lines=[m for m in v['talk'] if isinstance(m,dict) and m.get('role') in ('assistant','tool','user')]
    if v.get('web'):mind.talk.read_web=True
    for p in map(Path,v['made']):
        # Only inside his own folders, whatever stands in the file.
        if p.exists() and p.resolve().is_relative_to(Path(operations.HOME).resolve()):mind.talk.made.add(p)
def twice(mind,pending):
    """Was exactly this card pressed before the break?"""
    k=key(pending);return next((sure for old,sure in mind.before if old==k),None)

GO=re.compile(r'(?:(?:hey|ok|okay|yes|please|nyx|bro)[, ]+)*(?:go on|carry on|continue|keep going|resume(?= )|finish (?:it|that|the job|my job|what you started|your job))(?: (?:with )?(?:it|that|the job|my job|your job|where (?:you|we) (?:stopped|left off)))?(?:[, ]+(?:please|bro|now))*[.! ]*',re.I)
ASKS=re.compile(r'(?:(?:hey|ok|okay|nyx|bro)[, ]+)*(?:where did (?:we|you) (?:stop|leave off)|what (?:were you|was i|were we) (?:doing|working on)(?: before)?|what was (?:left|unfinished|cut off))[?.! ]*',re.I)
def said(session,turn,text):
    """"Go on" after a break. None when it is about something else."""
    go,asks=GO.fullmatch(text.strip()),ASKS.fullmatch(text.strip())
    if not go and not asks or not (v:=waiting(session)):return None
    # When NYX has just asked or offered something, "go on" is the answer to that.
    if go and not v.get('why') and '?' in next((str(m.get('content')) for m in reversed(session.talk(turn.tab).lines) if m.get('role')=='assistant' and not str(m.get('content')).startswith('A card asks')),''):return None
    return start(session,v,turn.ticket,turn.tab,turn.body) if go else session.review('resume',v['id'],turn.ticket,tab=turn.tab,card=True)
def start(session,v,ticket,tab,body=None):
    import brain
    body=body or {};route=body.get('route');route=route if route in ('auto','flash','pro') else v.get('provider','auto')
    with session.lock:
        if session.version!=ticket:raise ValueError('Cancelled.')
        session.job_tab=tab;session.job=brain.Mind(session,tab,v['said'],ticket,session.talk(tab),route,body.get('page') or dict(session.desktop['page'],reach=True) if session.living() else body.get('page'),saved=v)
        return dict(job=session.job.id,version=ticket)
def handle(session,b):
    """The page asks after the login."""
    if isinstance(b.get('forget'),str):forget(b['forget']);return {}
    v=waiting(session)
    if not v or session.pending or session.job and not session.job.read().get('done') or session.running():return {}
    return session.review('resume',v['id'],session.version,tab=b.get('tab'),card=True)
