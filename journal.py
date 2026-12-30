"""The log of what NitroCrack says and what NYX does. It stays on this PC, one file for each day, so mistakes can be found and progress measured.
Passwords and keys are hidden, and long texts from pages or files are left out. 
For every sentence it keeps three things apart: what NYX said, where the time went (AI, steps, card, voice), and what Windows itself showed afterwards.
`python journal.py` prints the report, `--last 30` the newest lines, `--slow` the slowest sentences, `--jobs` the result of the thirty jobs, `--numbers` how good each version was in real use."""
from datetime import datetime,timedelta
from pathlib import Path
import json,os,re,statistics,sys,threading,time

DAYS=60
_lock=threading.Lock()
def folder():
    import nyx
    return nyx.DATA/'journal'
def nyx_data():
    import nyx
    return nyx.DATA
def version():
    """Which NEXUS this was, so two versions can be compared."""
    root=Path(__file__).resolve().parent/'.git'
    try:
        head=(root/'HEAD').read_text().strip()
        return (root/head[5:]).read_text().strip()[:7] if head.startswith('ref: ') else head[:7]
    except OSError:return ''
BUILD=version()

def wanted():
    """His switch in Settings. On unless he turned it off."""
    import nyx
    # Checks and tests say things too. They do not belong in his log.
    if os.environ.get('NYX_NO_LOG') or 'unittest' in sys.modules and nyx.DATA==nyx.HOME_DATA:return False
    try:return json.loads((nyx.DATA/'preferences.json').read_text(encoding='utf8')).get('log') is not False
    except (OSError,ValueError,AttributeError):return True

def add(**entry):
    """One line. A problem with the log must never break an answer."""
    import brain
    try:
        base=nyx_data()
        if not wanted() or base!=nyx_data():return
        hide=lambda x:brain.clean(x,1500) if isinstance(x,str) else {k:hide(v) for k,v in x.items()} if isinstance(x,dict) else [hide(v) for v in x] if isinstance(x,list) else x
        now=datetime.now()
        line=json.dumps(dict(at=now.isoformat(timespec='seconds'),build=BUILD,**{k:hide(v) for k,v in entry.items() if v not in (None,'',[])}),ensure_ascii=False)
        with _lock:
            path=base/'journal'/(now.strftime('%Y-%m-%d')+'.jsonl')
            if not path.exists():
                path.parent.mkdir(parents=True,exist_ok=True)
                old=(now-timedelta(days=DAYS)).strftime('%Y-%m-%d')
                for f in path.parent.glob('????-??-??.jsonl'):
                    if f.stem<old:f.unlink()
            with path.open('a',encoding='utf8') as out:out.write(line+'\n')
    except (OSError,ValueError,TypeError):pass

# ---- What Windows says. NYX can be wrong about his own work, so the log looks for itself.
def scene():
    """The windows, the sound, and the files on his desktops at this moment."""
    import control,operations,run,tasks
    try:windows={r['id']:(r['name'],str(r.get('title') or '')[:90],r.get('state'),bool(r.get('active'))) for r in tasks.apps()}
    except (OSError,ValueError):windows={}
    places=[operations.HOME/'Desktop',operations.HOME/'NEXUS'/'Desktop',operations.HOME/'Documents'/'NEXUS',operations.HOME/'Downloads',operations.HOME/'NEXUS'/'Downloads',operations.HOME/'NEXUS'/'Pictures'/'Screenshots']
    files=set()
    for p in places:
        try:files|={p.name+'/'+e.name for e in os.scandir(p)}
        except OSError:pass
    try:sound=run.current_volume()
    except Exception:sound=None
    return dict(windows=windows,files=files,sound=sound,at=time.time())
def changes(a,b):
    """What is different now, in plain words."""
    out,one,two=[],a['windows'],b['windows'];name=lambda w:w[0]+(' "'+w[1]+'"' if w[1] else '')
    out+=['opened '+name(two[k]) for k in two if k not in one]+['closed '+name(one[k]) for k in one if k not in two]
    for k in one.keys()&two.keys():
        if one[k][1]!=two[k][1]:out.append(two[k][0]+' shows "'+two[k][1]+'" now')
        if one[k][2]!=two[k][2]:out.append(name(two[k])+' is '+str(two[k][2]))
    out+=['new file '+f for f in sorted(b['files']-a['files'])]+['gone '+f for f in sorted(a['files']-b['files'])]
    if a['sound']!=b['sound'] and b['sound'] is not None:out.append('sound '+str(a['sound'])+' to '+str(b['sound']))
    front=next((name(w) for w in two.values() if w[3]),'')
    return out[:14],front
CRASH=re.compile(r'<Provider Name=.([^\'"]+).*?<EventID[^>]*>(\d+)<.*?<EventData>(.*?)</EventData>',re.S)
def crashes(seconds):
    """Programs that crashed or hung in the meantime, from the event log of Windows."""
    import subprocess,tasks
    if not tasks.win:return []
    query='*[System[Provider[@Name="Application Error" or @Name="Application Hang" or @Name=".NET Runtime"] and (EventID=1000 or EventID=1002 or EventID=1026) and TimeCreated[timediff(@SystemTime)<='+str(int(seconds*1000))+']]]'
    try:raw=subprocess.run(['wevtutil','qe','Application','/q:'+query,'/c:5','/rd:true','/f:xml'],capture_output=True,timeout=8,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout.decode('utf8','replace')
    except (OSError,subprocess.SubprocessError):return []
    out=[]
    for source,number,data in CRASH.findall(raw):
        parts=[p.strip() for p in re.findall(r'<Data[^>]*>([^<]*)</Data>',data) if p.strip()]
        out.append((parts[0].split('\n')[0][:80] if parts else source)+{'1000':' crashed','1002':' did not answer any more'}.get(number,' had an error')+(' in '+parts[3][:60] if number=='1000' and len(parts)>3 else ''))
    return out
def after(before,said,wait=1.6):
    """A moment after NYX is done: did it really happen? Runs beside everything, so no answer waits for it."""
    if not before or not wanted() or 'unittest' in sys.modules:return
    def look():
        try:
            time.sleep(wait)
            found,front=changes(before,scene())
            add(how='windows',said_to=said[:80],changed=found or ['nothing changed'],front=front,crashed=crashes(time.time()-before['at']+2))
        except Exception as error:
            import errors
            errors.record('journal',error)
    threading.Thread(target=look,daemon=True).start()
def before():
    """Only when the log is on."""
    try:return scene() if wanted() else None
    except Exception:return None

def mind(m):
    """A sentence NYX thought about."""
    import brain
    add(how='mind',via='phone' if m.tab=='phone' else None,resumed=m.resumed or None,job=m.trial,said=m.said,answer=brain.face(m.text)[1],mood=m.mood,error=m.error,steps=[{k:s[k] for k in ('title','state','result','ms') if s.get(k)} for s in m.steps],
        cards=m.asked,seconds=round(time.monotonic()-m.start,1),ai=m.thoughts,again=m.late or None,sent_back=m.proved or None,card_wait=round(m.slept,1) or None,cost=m.cost,model=m.model)
    after(m.scene,m.said)
def rules(said,result,seconds,running=None,job=None,scene=None):
    """A sentence the rules did alone. A task is written down when it has ended."""
    plan=result.get('plan') if running else None
    entry=dict(how='rules',job=job,said=said,seconds=round(seconds,1),answer=result.get('message'),card=(result.get('pending') or {}).get('title'),failed=result.get('failed') or None)
    if not plan:add(**entry);return after(scene,said)
    def wait():
        end=time.monotonic()+900
        while time.monotonic()<end:
            seen=running.read()
            if seen['done']:return after(scene,said) if add(**dict(entry,answer=seen.get('outcome'),steps=[dict(title=s.get('title') or s.get('label') or '',state=s.get('state'),result=str(s.get('result') or s.get('detail') or '')[:220]) for s in seen.get('steps',())])) is None else None
            time.sleep(.5)
    threading.Thread(target=wait,daemon=True).start()

def handle(b):
    """From the page: how long the voice needed, or his order to delete the log."""
    whole=lambda k,most=600000:b[k] if type(b.get(k)) is int and 0<=b[k]<most else None
    if whole('voice') is not None:
        long=whole('long');add(how='voice',seconds=round(b['voice']/1000,1),long=round(long/1000,1) if long else None,letters=whole('letters',20000),holes=whole('holes',100) or None,trouble=str(b['trouble'])[:40] if isinstance(b.get('trouble'),str) else None)
    if isinstance(b.get('page'),str):add(how='page',answer=b['page'][:300])
    if b.get('clear') is True:
        with _lock:
            for f in folder().glob('????-??-??.jsonl'):f.unlink()
    return {}

# He has to say it again or put it right: the best sign that NYX was wrong.
FIX=re.compile(r"(?!no,? (?:just|thanks|thank|need|problem|worries|its fine|that'?s all))(?:no+|nope|but|wrong|not that|again|i (?:mean|meant|said|told)|that'?s not|why did(?:n'?t)?)\b|.*\b(?:i meant|still (?:running|open|playing|there)|did(?:n'?t| not) (?:work|do)|by my ?self|forget (?:about )?it)\b",re.I)
# The thirty jobs of docs/thirty-jobs.md. A job counts when one of its first three tries worked.
TRIAL=re.compile(r'\s*job (?:number )?([1-9]|[12]\d|30)\s*[:,.;-]?\s+(\S.*)',re.I|re.S)
TRIES,NEEDED=3,24
def rows(days=DAYS):
    found=[]
    for f in sorted(folder().glob('????-??-??.jsonl'))[-days:]:
        for line in f.read_text(encoding='utf8').splitlines():
            try:found.append(json.loads(line))
            except ValueError:pass
    return found
def trouble(row,after=None):
    """What went wrong with one sentence, or ''."""
    if row.get('error'):return 'error: '+row['error']
    if row.get('failed'):return 'failed: '+row.get('answer','')
    bad=[s['title'] for s in row.get('steps',()) if s.get('state')=='failed']
    if after and FIX.match(after['said']):return 'he corrected it: '+after['said'][:80]
    return 'did not work: '+'; '.join(bad)[:160] if bad else ''
def report(found):
    """Numbers for each day and version, then every sentence that had trouble."""
    out,groups,wrong=[],{},[]
    for r in found:groups.setdefault((r['at'][:10],r.get('build','')),[]).append(r)
    out.append('day         version  sentences  fine  corrected  errors  median s  voice s  cost')
    for (day,build),rows_ in groups.items():
        said=[r for r in rows_ if r.get('said')]
        pairs=list(zip(said,said[1:]+[None]))
        bad=[(r,t) for r,n in pairs if (t:=trouble(r,n))]
        wrong+=bad
        time_=lambda how:[r['seconds'] for r in rows_ if (r['how']=='voice')==how and 'seconds' in r]
        middle=lambda x:f'{statistics.median(x):.1f}' if x else '-'
        if said:out.append(f"{day}  {build or '-':7}  {len(said):9}  {round(100*(len(said)-len(bad))/len(said)):3}%  {sum('he corrected' in t for _,t in bad):9}  {sum('error' in r for r in said):6}  {middle(time_(False)):>8}  {middle(time_(True)):>7}  ${sum(r.get('cost',0) for r in said)/1e6:.4f}")
    if wrong:out+=['','Trouble:']+[r['at'][5:16].replace('T',' ')+'  "'+r['said'][:90]+'"  ->  '+t for r,t in wrong[-40:]]
    return '\n'.join(out)
def numbers(found):
    """REAL use in numbers, for each version: the same things the exam measures on the pretend PC (tests/measure.py). Corrections by him count as wrong, whatever NYX said."""
    out=['version  sentences  fine %  stumbled  of these well %  corrected  errors  cards each  asked twice  sent back  check failed  middle s  cents each'];groups={}
    said=[r for r in found if r.get('said')]
    for r,n in zip(said,said[1:]+[None]):groups.setdefault(r.get('build') or '-',[]).append((r,trouble(r,n)))
    for build,rows_ in groups.items():
        minds=[(r,t) for r,t in rows_ if r['how']=='mind']
        if not minds:continue
        n=len(rows_);bad=lambda s:s.get('state')=='failed';stumbled=[(r,t) for r,t in minds if any(map(bad,r.get('steps',())))]
        well=[1 for r,t in stumbled if not r.get('error') and not t.startswith('he corrected') and not bad(r['steps'][-1])]
        out.append(f"{build:7}  {n:9}  {100*sum(not t for _,t in rows_)//n:6}  {len(stumbled):8}  {100*len(well)//len(stumbled) if stumbled else 0:15}  {sum(t.startswith('he corrected') for _,t in rows_):9}  {sum(bool(r.get('error')) for r,_ in rows_):6}  {sum(len(r.get('cards',())) for r,_ in minds)/len(minds):10.1f}  {sum(r.get('again',0) for r,_ in minds):11}  {sum(r.get('sent_back',0) for r,_ in minds):9}  {sum(1 for r,_ in minds for s in r.get('steps',())[-1:] if s.get('title','').startswith('Check what I') and bad(s)):12}  {statistics.median(r.get('seconds',0) for r,_ in minds):8.1f}  {sum(r.get('cost',0) for r,_ in minds)/1e4/len(minds):10.2f}")
    return '\n'.join(out)
def jobs(found):
    """The result of the test: every job with its tries. NYX finding another way after a failed step is fine, a last step that failed is not."""
    tries={}
    for i,r in enumerate(found):
        if not r.get('job') or not r.get('said'):continue
        later=found[i+1:]
        said=next((x for x in later if x.get('said')),None)
        card=next((x for x in later[:later.index(said)] if x['how']=='card') if said else (x for x in later if x['how']=='card'),None) if r.get('card') else None
        steps=r.get('steps',())
        why=('error: '+r['error'] if r.get('error') else 'failed: '+r.get('answer','') if r.get('failed') else 'last step: '+steps[-1].get('result','') if steps and steps[-1].get('state')=='failed'
             else 'you said: '+said['said'] if said and not said.get('job') and FIX.match(said['said']) else 'the card was not pressed' if r.get('card') and (not card or not card['answer'].startswith('pressed'))
             else 'after the card: '+card['answer'] if card and re.search(r'still running|did not|You said No|Not |went wrong',card['answer']) else '')
        tries.setdefault(r['job'],[]).append((r,why))
    good={n for n,l in tries.items() if any(not why for _,why in l[:TRIES])}
    first=sum(not l[0][1] for l in tries.values())
    out=[f'{len(good)} of 30 jobs work, {NEEDED} are needed. {first} worked at the first try, {30-len(tries)} are not tried yet.']
    for n,l in sorted(tries.items()):
        out.append(f"{'OK  ' if n in good else 'BAD '}{n:2}. "+' | '.join('"'+r['said'][:70]+'"'+(' -> '+why[:110] if why else '') for r,why in l[:TRIES]))
    return '\n'.join(out)
def spent(r):
    """Where the time of one sentence went."""
    if not r.get('ai'):return ''
    ai=sum(r['ai']);steps=sum(s.get('ms',0) for s in r.get('steps',()))/1000;card=r.get('card_wait',0)
    return f"AI {ai:.1f} s in {len(r['ai'])} thoughts (slowest {max(r['ai']):.1f} s"+(f", {r['again']} asked twice" if r.get('again') else '')+f"), steps {steps:.1f} s"+(f', your card {card:.1f} s' if card else '')+f", rest {max(0,r.get('seconds',0)-ai-steps-card):.1f} s"
def slow(found):
    """The slowest sentences first, with the reason."""
    out=[]
    for r in sorted((r for r in found if r.get('ai')),key=lambda r:-r.get('seconds',0))[:15]:
        worst=max(r.get('steps',()),key=lambda s:s.get('ms',0),default={})
        out.append(f"{r['seconds']:6} s  \"{r.get('said','')[:70]}\"\n          {spent(r)}"+(f"\n          slowest step: {worst['title'][:80]}, {worst['ms']/1000:.1f} s" if worst.get('ms',0)>1500 else ''))
    return '\n'.join(out) or 'No times yet. They are written since the version of 25 December 2026.'
def talk(found):
    """The conversation as it was."""
    out=[]
    for r in found:
        if r['how']=='voice':out.append(f"      voice: first sound after {r['seconds']} s"+(f", spoke {r['long']} s" if r.get('long') else '')+(f", {r['letters']} letters" if r.get('letters') else '')+(f", {r['holes']} holes" if r.get('holes') else '')+(' TROUBLE '+r['trouble'] if r.get('trouble') else ''));continue
        if r['how']=='windows':out.append('      WINDOWS: '+'; '.join(r.get('changed',()))+(' | in front: '+r['front'] if r.get('front') else '')+(' | CRASHED: '+'; '.join(r['crashed']) if r.get('crashed') else ''));continue
        if r['how']=='heard':out.append(f"      microphone: {r['seconds']} s to understand"+(', not sure' if r.get('unsure') else ''));continue
        if r['how']=='page':out.append(f"{r['at'][5:16].replace('T',' ')}  page error: {r.get('answer','')}");continue
        if r['how'] in ('card','button'):
            out.append(f"{r['at'][5:16].replace('T',' ')}  {r['how']}: {r.get('card','')} -> {r.get('answer','')}")
            continue
        out.append(f"{r['at'][5:16].replace('T',' ')}  HIM: {r.get('said','')}")
        for s in r.get('steps',()):out.append('      * '+s['title']+' ['+str(s.get('state'))+(', '+str(round(s['ms']/1000,1))+' s' if s.get('ms') else '')+'] '+s.get('result','').replace('\n',' ')[:200])
        for c in r.get('cards',()):out.append('      # card: '+c['title']+' -> '+c['answer'])
        if r.get('card'):out.append('      # card: '+r['card'])
        out.append(f"      NYX ({r['how']}, {r.get('seconds','?')} s): {r.get('answer') or ''}{' ERROR '+r['error'] if r.get('error') else ''}")
        if where:=spent(r):out.append('      time: '+where)
    return '\n'.join(out)
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    found=rows()
    print(jobs(found) if sys.argv[1:2]==['--jobs'] else numbers(found) if sys.argv[1:2]==['--numbers'] else slow(found) if sys.argv[1:2]==['--slow'] else talk(found[-int(sys.argv[2]):]) if sys.argv[1:2]==['--last'] else report(found) if found else 'The log is empty.')
