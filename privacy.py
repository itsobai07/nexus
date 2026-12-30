"""Everything about privacy in one place: what leaves this PC and to whom, what stays here, who can come in from outside, what NYX may do now, what he was allowed,
and what is stored, with one button to close every way in from outside. Also the backup of the settings and of what NYX knows. Keys, the PIN and pairings are never in it."""
import json,re,shutil,sqlite3,tempfile,threading,time,zipfile
from datetime import datetime,timedelta
from pathlib import Path
import nyx

_lock=threading.Lock()
# (id, who, what it gets, when, is it in use)
def services():
    import farline,person,phone
    p=person._prefs();mind=bool(nyx.key('deepseek')) and p.get('route')!='local';cloud=farline.facts()
    return [dict(id='mind',name='DeepSeek',on=mind,gets='Your sentence and the talk before it, the names of your apps and open windows, what you taught NYX, his notes on the subject, and the parts of files, pages and pictures he reads for your wish',when='Each time NYX thinks. Simple orders such as "volume 30" are done without it'),
        dict(id='voice',name='Fish Audio',on=bool(nyx.key('fish')) and p.get('speak') is not False,gets='The words NYX says aloud',when='When NYX speaks. Fixed lines are kept here and not asked for again'),
        dict(id='web',name='Websites',on=True,gets='What every browser sends, and what you or NYX type into them. A search goes to DuckDuckGo',when='When a page is opened in the browser of NEXUS, or NYX researches something'),
        dict(id='world',name='Live World',on=True,gets='Only the question for the public lists and cameras, nothing about you',when='While Earth, Cameras or Weak spots is open'),
        dict(id='far',name='Cloudflare',on=bool(cloud['on']),gets='All that goes between your iPhone and this PC. It could read along',when='Only while "Away from home" is on'),
        dict(id='nvidia',name='NVIDIA',on=False,gets='One picture of a window and your question',when='Only after you press the card for it')]
LOCAL=('Your voice: it becomes text on this PC','Your PIN: only a scrambled number is kept','Your files, until a wish needs one of them','The log, the notes and the settings','What other programs show, until NYX has to look for your wish')
KEPT=(('journal','The log','What you said and what NYX did, for 60 days',True),('learned.json','What you taught NYX','Goes along to DeepSeek with every sentence',True),('library.json','What NYX studied','Goes along when you speak about it',True),('memory.json','Notes about you','Stay on this PC',True),
    ('experience.json','Learned from mistakes','What went wrong and what worked then',True),('made.json','Texts of Office files','What NYX wrote for Word, Excel and PowerPoint',True),('unfinished.json','A job that was cut off','Gone when the job is done, or after 3 days',True),('voice','Spoken lines','Sound clips, so NYX answers at once',True),
    ('chrome','Browser of NEXUS','Its sign-ins, cookies and history',False),('world','Live World','Public lists',True),('backup','Backups','Copies of settings and notes',True),('phone.json','Paired iPhones','Their public keys',False),('pin.json','NEXUS PIN','A scrambled number',False),('usage.sqlite3','AI costs','Numbers only',False))
def size(path):
    try:return sum(f.stat().st_size for f in path.rglob('*') if f.is_file()) if path.is_dir() else path.stat().st_size
    except OSError:return 0
def stored():return [dict(id=n,name=name,what=what,size=s,clear=can and s>0) for n,name,what,can in KEPT if (s:=size(nyx.DATA/n)) or can and (nyx.DATA/n).is_file()]
def approvals(most=12):
    """The cards of the last days and what was pressed."""
    import journal
    out=[]
    for r in journal.rows(4):
        if r.get('how')=='card':out.append(dict(at=r['at'],title=str(r.get('card') or '')[:120],answer='Cancel' if str(r.get('answer','')).startswith('Cancel') else 'Allowed'))
        for c in r.get('cards') or []:
            if isinstance(c,dict):out.append(dict(at=r['at'],title=str(c.get('title') or '')[:120],answer={'pressed':'Allowed','Cancel':'Cancel'}.get(c.get('answer'),'No answer')))
    return [r for r in out if r['title']][-most:][::-1]
def doing(session):
    import trust
    job=session.job;now=time.monotonic();busy=bool(job) and not getattr(job,'done',True)
    return dict(job=str(getattr(job,'said',''))[:160] if busy else '',steps=len(getattr(job,'steps',[])) if busy else 0,apps=sorted({a for t in list(session.talks.values()) for a,until in list(t.allowed.items()) if type(until) in (int,float) and until>now}),always=[trust.words(n) for n in trust.allowed()],free=trust.free())
def ways_in():
    import farline,phone,share
    f=phone.facts();far=f['far'];return dict(phone=bool(f['on']),paired=bool(f['paired']),since=f.get('day',''),far=bool(far['on']),address=far.get('host',''),farpaired=bool(far.get('paired')),here=bool(phone.here()),send=bool(share._on))
def close_all(session):
    """One button: nobody comes in from outside any more. The pairings stay, so it can be switched on again. Returns the names of what is not closed for sure."""
    import farline,phone,share
    phone.end_session();failed=set()
    for way,step in dict(far=lambda:farline.switch(False),send=lambda:share.visible(False),phone=lambda:phone.handle(session,dict(do='off'))).items():
        try:step()
        except (ValueError,OSError):failed.add(way)
    now=ways_in();left=[name for way,name in dict(far='Away from home',send='Send',phone='the iPhone at home').items() if way in failed or now[way]]
    phone.note('not closed for sure: '+', '.join(left) if left else 'all ways in from outside closed')
    return left
def clear(what):
    row=next((r for r in KEPT if r[0]==what and r[3]),None)
    if not row:raise ValueError('That can not be deleted here.')
    p=nyx.DATA/what
    if what=='journal':
        import journal
        journal.handle(dict(clear=True))
    elif p.is_dir():
        for f in sorted(p.rglob('*'),reverse=True):
            try:f.unlink() if f.is_file() else f.rmdir()
            except OSError:pass
    else:p.unlink(missing_ok=True)

# ---- Backup. Only these, so a key can not slip in by accident.
SAFE=('preferences.json','desk.json','routines.json','alarms.json','learned.json','library.json','memory.json','experience.json','trusted.json')
NAME=re.compile(r'NEXUS \d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d\.zip')
def folder():return nyx.DATA/'backup'
def backups():return sorted((p.name for p in folder().glob('*.zip') if NAME.fullmatch(p.name)),reverse=True) if folder().is_dir() else []
def backup():
    with _lock:
        folder().mkdir(parents=True,exist_ok=True);at=datetime.now()
        # Two in one second: the later one takes the next free second, so none is lost.
        while (path:=folder()/('NEXUS '+at.strftime('%Y-%m-%d %H.%M.%S')+'.zip')).exists():at+=timedelta(seconds=1)
        part=path.with_suffix('.part');n=0
        with zipfile.ZipFile(part,'w',zipfile.ZIP_DEFLATED) as z:
            for name in SAFE:
                f=nyx.DATA/name
                if f.is_file():z.write(f,name);n+=1
            for f in sorted((nyx.DATA/'journal').glob('????-??-??.jsonl')):z.write(f,'journal/'+f.name);n+=1
        part.replace(path)
        for old in backups()[10:]:(folder()/old).unlink(missing_ok=True)
        return dict(message=f'Saved {n} files in {path.name}.')
def restore(name):
    """Puts the settings and notes back. What is there now is saved first."""
    if name not in backups():raise ValueError('That backup is not there.')
    with zipfile.ZipFile(folder()/name) as z:
        files={}
        for i in z.infolist():
            if i.filename not in SAFE and not re.fullmatch(r'journal/\d{4}-\d\d-\d\d\.jsonl',i.filename) or i.file_size>50_000_000:continue
            data=z.read(i)
            if i.filename in SAFE:json.loads(data)         # a damaged one ends here, before anything is changed
            files[i.filename]=data
    if not files:raise ValueError('Nothing of NEXUS is in that file.')
    backup()
    for n,data in files.items():
        p=nyx.DATA/n;p.parent.mkdir(parents=True,exist_ok=True);t=p.with_name(p.name+'.part');t.write_bytes(data);t.replace(p)
    return dict(message=f'Put {len(files)} files back. Restart NEXUS, so all of it counts.')

def handle(session,b):
    do=b.get('do');said={}
    if do=='close':left=close_all(session);said=dict(message='Not closed for sure: '+', '.join(left)+'. It may be open still, or again after a restart. Try once more, or switch off the Wi-Fi.' if left else 'Closed. Nobody comes in from outside now.')
    elif do=='clear':clear(b.get('id'));said=dict(message='Deleted.')
    elif do=='backup':said=backup()
    elif do=='restore':said=restore(b.get('name'))
    elif do not in (None,'state'):raise ValueError('Unknown request.')
    return dict(said,services=services(),local=LOCAL,ways=ways_in(),doing=doing(session),approvals=approvals(),stored=stored(),backups=backups()[:5])
