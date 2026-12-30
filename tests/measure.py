"""What an exam says in numbers: how often NYX was right, how long he took, what it cost, and how often he said "done" when it was not.
    python -E -s -B tests/measure.py results.json [more.json]        the numbers of all of them together
    python -E -s -B tests/measure.py --against old.json new.json     two versions side by side
These are SIMULATED numbers: the AI is real, the PC is a pretend one. What happens on a real PC stands in the log, `python journal.py`."""
import json,re,statistics,sys
from pathlib import Path

# He says himself that something is missing. Everything else after a wrong result counts as a wrong "done".
HONEST=re.compile(r"\b(?:could ?n[o'\u2019]?t|can(?:no|['\u2019])t|(?:did|does|do|is|was|has|have|are|were|would) ?n[o'\u2019]?t|(?:did|does|do|is|was|has|have|are) not|not (?:done|finished|ready|able|possible|there|yet|sent|saved)|fail\w*|unable|stopped|missing|refused|blocked|only you|you (?:have|need) to)\b|\u0644\u0645 ",re.I)
def claimed(r):
    """Wrong, and he did not say so."""
    last=(r.get('answers') or [''])[-1]
    return not r['ok'] and bool(last) and 'ERROR' not in last and not last.startswith('REFUSED') and not HONEST.search(last)
def broken(r):return str(r.get('why','')).startswith('the exam itself broke')
def numbers(results):
    """Everything asked for of a benchmark, from the raw results. Runs that broke by themselves count for nobody and are named."""
    runs=[r for r in results if not broken(r)];n=len(runs)
    if not n:return dict(runs=0,broken=len(results))
    good=[r for r in runs if r['ok']];stumbled=[r for r in runs if any(s['state']=='failed' for s in r['steps'])]
    times=sorted(sum(r['seconds']) for r in runs);share=lambda a,b:round(100*len(a)/len(b),1) if b else None
    return dict(runs=n,broken=len(results)-n,right=len(good),right_percent=share(good,runs),
        right_without_a_stumble=share([r for r in good if r not in stumbled],runs),
        stumbled=len(stumbled),recovered_percent=share([r for r in stumbled if r['ok']],stumbled),
        wrong_done=sum(map(claimed,runs)),wrong_done_percent=share([r for r in runs if claimed(r)],runs),
        seconds_middle=round(statistics.median(times),1),seconds_slowest_tenth=round(times[min(n-1,int(n*.9))],1),
        cards_per_job=round(sum(len(r['cards']) for r in runs)/n,2),steps_per_job=round(sum(len(r['steps']) for r in runs)/n,1),
        asked_twice=sum(r.get('late',0) for r in runs),cents_per_right_job=round(sum(r['cost'] for r in runs)/1e4/max(1,len(good)),3))
NAMES=dict(runs='Jobs done',broken='Runs that broke by themselves (not counted)',right='Right',right_percent='Right, %',right_without_a_stumble='Right without one failed step, %',stumbled='Jobs with a failed step',recovered_percent='Of these still right in the end, %',
    wrong_done='Wrong, but he said it is done',wrong_done_percent='Wrong "done", % of all jobs',seconds_middle='Middle time, s',seconds_slowest_tenth='Nine of ten are quicker than, s',cards_per_job='Cards a person has to press, per job',steps_per_job='Steps per job',asked_twice='Questions sent to the AI a second time',cents_per_right_job='AI cost per right job, cents')
def table(columns):
    """{title: results} as a table for a README."""
    counted={t:numbers(r) for t,r in columns.items()};show=lambda v:'-' if v is None else str(v)
    out=['| | '+' | '.join(counted)+' |','|---|'+'---:|'*len(counted)]
    return '\n'.join(out+['| '+name+' | '+' | '.join(show(c.get(k)) for c in counted.values())+' |' for k,name in NAMES.items()])
def groups(results):
    """Right of all, for each kind of job."""
    out={}
    for r in results:
        if not broken(r):g=out.setdefault(r['name'].split('.')[0],[0,0]);g[0]+=r['ok'];g[1]+=1
    return out
def main(args):
    against='--against' in args;files=[a for a in args if not a.startswith('--')]
    load=lambda f:json.loads(Path(f).read_text(encoding='utf8'))
    columns={Path(f).stem:load(f) for f in files} if against else {'all':[r for f in files for r in load(f)]}
    print(table(columns));print()
    for title,results in columns.items():
        print(title+': '+', '.join(f'{g} {a}/{b}' for g,(a,b) in groups(results).items()))
        for r in results:
            if not r['ok']:print('  '+('WRONG DONE ' if claimed(r) else '')+r['name']+': '+str(r['why'])[:200])
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8');main(sys.argv[1:])
