"""The clever part of Files: the own storage of NEXUS, finding by plain words, tidying up and double files.
All of it works on this PC without AI. What it does not understand goes to NYX."""
import hashlib,heapq,os,re,subprocess,threading,time
from pathlib import Path
import explorer,hands,operations,organizer,tasks

SKIP={'node_modules','__pycache__','appdata','$recycle.bin','site-packages','venv','.venv','nyx trash'}
def roots():
    """His own folders and the storage of NEXUS, never the whole drive."""
    home=operations.HOME
    return [p for p in (explorer.storage(),*(home/n for n in hands.ROOTS),*(home/'OneDrive'/n for n in ('Desktop','Documents','Pictures'))) if p.is_dir()]
def walk(bases,seconds,depth=12):
    """Every visible file and folder below. It stops when the time is over; walk.whole says if it saw all."""
    end,stack,seen=time.monotonic()+seconds,[(Path(b),0) for b in bases],set()
    walk.whole=False
    while stack:
        folder,deep=stack.pop(0)
        key=os.path.normcase(str(folder))
        if key in seen:continue
        seen.add(key)
        if time.monotonic()>end:return
        try:
            with os.scandir(folder) as rows:
                for e in rows:
                    row=explorer.entry(e)
                    if not row or row['h']:continue
                    yield folder,e,row
                    if row['d'] and deep<depth and e.name.casefold() not in SKIP and not explorer.link(Path(e.path)):stack.append((Path(e.path),deep+1))
        except OSError:continue
    walk.whole=True

# The names of all his files stay in memory. So a search answers at once and the disk is read again behind it.
_shelf,_fill=dict(at=0,cost=9,rows=[],whole=False,home=None),threading.Lock()
def refill(limit=20):
    with _fill:
        if time.monotonic()-_shelf['at']<2 and _shelf['home']==operations.HOME:return
        begin=time.monotonic()
        rows=[(folder,row) for folder,e,row in walk(roots(),limit)]
        _shelf.update(at=time.monotonic(),cost=time.monotonic()-begin,rows=rows,whole=walk.whole,home=operations.HOME)
def names():
    """Every file as (folder, row). Fresh when that takes less than a second, otherwise the last look while a new one runs."""
    age=time.monotonic()-_shelf['at']
    if _shelf['home']!=operations.HOME or not _shelf['at']:refill(6)
    elif age>3 and _shelf['cost']<.9:refill()
    elif age>15:threading.Thread(target=refill,daemon=True).start()
    return _shelf['rows']

def shelves():
    """The own place of NEXUS. The folders are made when he opens it the first time."""
    out=[]
    for name in explorer.SHELVES:
        where=explorer.storage()/name
        where.mkdir(parents=True,exist_ok=True)
        rows=[r for r in map(explorer.entry,os.scandir(where)) if r and not r['h']]
        out.append(dict(name=name,path=str(where),count=len(rows),size=sum(r['s'] for r in rows)))
    return out
def home(s,b):
    # The start page must not wait for the disk.
    if not _shelf['at']:threading.Thread(target=refill,daemon=True).start()
    rows=_shelf['rows'] if _shelf['at'] and _shelf['home']==operations.HOME else ((folder,row) for folder,e,row in walk(roots(),.7,2))
    new=[dict(row,at=str(folder)) for folder,row in heapq.nlargest(12,((f,r) for f,r in rows if not r['d']),key=lambda x:x[1]['m'])]
    return dict(shelves=shelves(),newest=new,downloads=str(operations.HOME/'Downloads'),drives=explorer.drives())
def desk(s,b):
    """What lies on the desktop of NEXUS."""
    where=explorer.storage()/'Desktop'
    if not where.is_dir():return dict(path=str(where),items=[])
    rows=[r for r in map(explorer.entry,os.scandir(where)) if r and not r['h']]
    return dict(path=str(where),items=sorted(rows,key=lambda r:(-r['d'],r['n'].casefold()))[:40])

# ---- Finding by plain words
EXT=dict(pdf='.pdf',pdfs='.pdf',word='.docx .doc',excel='.xlsx .xls .csv',spreadsheet='.xlsx .xls .csv',powerpoint='.pptx .ppt',presentation='.pptx .ppt',slides='.pptx .ppt',zip='.zip .rar .7z',python='.py',ino='.ino',installer='.exe .msi',installers='.exe .msi',setup='.exe .msi',iso='.iso',text='.txt .md',notes='.txt .md .docx .pdf .one')
KIND={w:k for k,words in dict(picture='picture pictures photo photos image images screenshot screenshots',video='video videos movie movies clip clips film films recording recordings',music='song songs music audio mp3',document='document documents doc docs paper papers',archive='archive archives',code='code script scripts program-code',program='program programs app apps',folder='folder folders').items() for w in words.split()}
EMPTY=set('''a an the my me i you we it is are was were that this these those of on at to for from in inside with and or all any some every file files find show where search look looking looks did do does have has had put saved save made make get got want need please can could which what named called name
about contains containing something things stuff one ones there here old new newest latest recent recently last big biggest large largest huge small than older bigger larger more over under ago since before after today yesterday week weeks month months year years day days gb mb nexus pc computer much space changed downloaded opened used created edited'''.split())
MONTHS={m:i+1 for i,m in enumerate('january february march april may june july august september october november december'.split())}
def understand(text,now=None):
    """Plain words to a search: kinds, time, size, place and the words of the name."""
    t=' '.join(re.sub(r"[^\w.\s'-]",' ',str(text).casefold()).split())[:160]
    now=now or time.time()
    today=time.mktime((*time.localtime(now)[:3],0,0,0,0,0,-1))
    day=86400
    words=t.split()
    q=dict(ext=set(),kind=set(),since=None,until=None,least=0,order='new',place='',words=[],said=[])
    for w in words:
        if w in EXT:q['ext'].update(EXT[w].split())
        elif w in KIND:q['kind'].add(KIND[w])
    if q['ext'] or q['kind']:q['said'].append(', '.join([w for w in dict.fromkeys(words) if w in EXT or w in KIND]))
    span=lambda n,unit:n*{'day':1,'week':7,'month':30,'year':365}[unit]*day
    n=lambda x:dict(a=1,an=1,one=1,two=2,three=3,four=4,six=6).get(x) or (int(x) if x.isdigit() else 1)
    if m:=re.search(r'\b(?:older than|not (?:used|opened|changed) (?:for|in)|before) (\w+) (day|week|month|year)s?\b',t):q['until']=now-span(n(m[1]),m[2]);q['said'].append('older than '+m[1]+' '+m[2]+('s' if n(m[1])>1 else ''))
    elif re.search(r'\bold\b',t):q['until']=now-90*day;q['said'].append('older than 3 months')
    elif m:=re.search(r'\b(?:last|past) (\d+|two|three|four|six) (day|week|month|year)s?\b',t):q['since']=now-span(n(m[1]),m[2]);q['said'].append('from the last '+m[1]+' '+m[2]+'s')
    elif 'yesterday' in words:q['since'],q['until']=today-day,today;q['said'].append('from yesterday')
    elif 'today' in words:q['since']=today;q['said'].append('from today')
    elif m:=re.search(r'\b(this|last) (week|month|year)\b',t):
        l=time.localtime(now)
        start=dict(week=today-l.tm_wday*day,month=time.mktime((l.tm_year,l.tm_mon,1,0,0,0,0,0,-1)),year=time.mktime((l.tm_year,1,1,0,0,0,0,0,-1)))[m[2]]
        if m[1]=='this':q['since']=start
        else:
            back=time.localtime(start-1)
            q['since'],q['until']=dict(week=start-7*day,month=time.mktime((back.tm_year,back.tm_mon,1,0,0,0,0,0,-1)),year=time.mktime((back.tm_year,1,1,0,0,0,0,0,-1)))[m[2]],start
        q['said'].append('from '+m[1]+' '+m[2])
    elif m:=re.search(r'\bin ('+'|'.join(MONTHS)+r')\b(?: (20\d\d))?',t):
        l=time.localtime(now)
        year=int(m[2]) if m[2] else l.tm_year-(MONTHS[m[1]]>l.tm_mon)
        q['since']=time.mktime((year,MONTHS[m[1]],1,0,0,0,0,0,-1));q['until']=time.mktime((year+MONTHS[m[1]]//12,MONTHS[m[1]]%12+1,1,0,0,0,0,0,-1));q['said'].append('from '+m[1].title()+' '+str(year));words=[w for w in words if w not in (m[1],m[2])]
    if m:=re.search(r'\b(?:over|more than|bigger than|larger than|above) (\d+(?:\.\d+)?) ?(mb|gb)\b',t):q['least']=float(m[1])*(2**30 if m[2]=='gb' else 2**20);q['order']='big';q['said'].append('bigger than '+m[1]+' '+m[2].upper());words=[w for w in words if not w.startswith(m[1])]
    elif re.search(r'\b(?:big|biggest|large|largest|huge|space)\b',t):q['least']=50*2**20;q['order']='big';q['said'].append('the biggest first')
    for name in explorer.SHELVES:
        if name in ('Desktop','Downloads') and name.casefold() in words or re.search(r'\b(?:in|on|from|inside) (?:my |the )?(?:nexus )?'+name.casefold()+r'\b',t):
            q['place']=name;q['said'].append('in '+name);q['kind']-={KIND.get(name.casefold())} if len([w for w in words if KIND.get(w)==KIND.get(name.casefold())])<2 else set()
            words=[w for w in words if w!=name.casefold()]
    if 'nexus' in words:q['said'].append('of NEXUS')
    q['nexus']='nexus' in words
    if 'screenshot' in t:q['words'].append('screenshot')
    q['words']+=[w.strip(".'-") for w in words if w not in EMPTY and w not in EXT and w not in KIND and not re.fullmatch(r'\d+(?:mb|gb)?|two|three|four|six',w) and w.strip(".'-")]
    if q['words']:q['said'].append('with "'+' '.join(q['words'])+'"')
    return q
INSIDE=r"""$ErrorActionPreference='Stop'
$c=New-Object -ComObject ADODB.Connection;$c.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
$r=$c.Execute("SELECT TOP 40 System.ItemPathDisplay FROM SystemIndex WHERE SCOPE='file:"+$env:NYX_SCOPE+"' AND CONTAINS(System.Search.Contents,'"+$env:NYX_WORDS+"')")
[Console]::OutputEncoding=[Text.Encoding]::UTF8
while(-not $r.EOF){[string]$r.Fields.Item(0).Value;$r.MoveNext()}"""
def inside(words):
    """Files with these words in their text, from the index Windows keeps on this PC."""
    words=[w for w in words if re.fullmatch(r'\w{3,40}',w)][:5]
    if not tasks.win or not words:return []
    exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:out=subprocess.run([str(exe),'-NoProfile','-NonInteractive','-Command',INSIDE],env={**os.environ,'NYX_SCOPE':str(operations.HOME).replace('\\','/'),'NYX_WORDS':' AND '.join('"'+w+'"' for w in words)},capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=8,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except (OSError,subprocess.SubprocessError):return []
    return [Path(line.strip()) for line in out.stdout.splitlines() if line.strip()] if out.returncode==0 else []
def ask(s,b):
    text=str(b.get('text') or '').strip()
    if not text:raise ValueError('Say what you are looking for.')
    q=understand(text)
    bases=roots()
    if q['nexus']:bases=[explorer.storage()]
    if q['place']:bases=[p for p in ([] if q['nexus'] else [operations.HOME/q['place'],operations.HOME/'OneDrive'/q['place']])+[explorer.storage()/q['place']] if p.is_dir()]
    def fits(row,named=True):
        if q['ext'] or q['kind']:
            if not (os.path.splitext(row['n'])[1].casefold() in q['ext'] or row['k'] in q['kind']):return False
        elif row['d'] and (q['since'] or q['until'] or q['least']):return False
        return (q['since'] is None or row['m']>=q['since']) and (q['until'] is None or row['m']<q['until']) and row['s']>=q['least'] and (not named or all(w in re.sub(r'[_.-]+',' ',row['n'].casefold()) or w in row['n'].casefold() for w in q['words']))
    all_names=names()
    whole=_shelf['whole']
    if q['nexus'] or q['place']:
        near=[os.path.normcase(str(p)) for p in bases]
        here=lambda folder:any(f==n or f.startswith(n+os.sep) for f in (os.path.normcase(str(folder)),) for n in near)
        all_names=[x for x in all_names if fits(x[1]) and here(x[0])]
    found=[dict(row,at=str(folder)) for folder,row in all_names if fits(row)]
    # The words inside the files take a second longer, so the page asks for them after the names.
    deep=bool(q['words'] and len(found)<30)
    if deep and b.get('names') is not True:
        have={os.path.normcase(os.path.join(r['at'],r['n'])) for r in found}
        for path in inside(q['words']):
            if os.path.normcase(str(path)) in have or explorer.guarded(path) or not any(explorer.within(path,x) for x in bases):continue
            try:
                with os.scandir(path.parent) as rows:row=next((explorer.entry(e) for e in rows if e.name==path.name),None)
            except OSError:continue
            if row and fits(row,False):found.append(dict(row,at=str(path.parent),inside=True))
    found.sort(key=lambda r:(bool(r.get('inside')),-(r['s'] if q['order']=='big' else r['m'])))
    return dict(items=found[:300],said=' '.join(q['said']) or 'everything, newest first',size=sum(r['s'] for r in found),done=whole,order=q['order'],deep=deep and b.get('names') is True)

# ---- Tidy up one folder
SHELF=dict(picture='Pictures',video='Videos',music='Music',archive='Archives',code='Code',document='Documents',program='Programs')
def groups(where):
    out={}
    for e in os.scandir(where):
        row=explorer.entry(e)
        if not row or row['h'] or row['d'] or row['n'].casefold().endswith(('.crdownload','.part','.tmp','.lnk')):continue
        found=organizer.classify(Path(e.path))
        name={'Images':'Pictures','Audio':'Music','Programming':'Code'}.get(found[0],found[0]) if found else SHELF.get(row['k'],'')
        if name:out.setdefault(name,[]).append(row['n'])
    return dict(sorted(out.items(),key=lambda g:-len(g[1])))
def tidy(s,b):
    """First the plan. Only with go it moves, and undo puts everything back."""
    where=explorer.full(b.get('path'))
    explorer.change(where,False)
    if explorer.same(where,operations.HOME):raise ValueError('Open Downloads, Desktop or another folder first.')
    plan=groups(where)
    if b.get('go') is not True:return dict(path=str(where),groups=[dict(name=n,count=len(l),names=l[:4]) for n,l in plan.items()],count=sum(map(len,plan.values())))
    only=b.get('only') if isinstance(b.get('only'),list) else list(plan)
    moved,made,failed=[],[],0
    for name,files in plan.items():
        if name not in only:continue
        target=where/name
        if target.exists() and (not target.is_dir() or explorer.link(target)):failed+=len(files);continue
        if not target.exists():target.mkdir();made.append(target)
        for f in files:
            try:
                new=explorer.free_name(target/f);(where/f).rename(new);moved.append((where/f,new))
            except (OSError,ValueError):failed+=1
    def back(turn):
        left=0
        for old,new in reversed(moved):
            if os.path.lexists(new) and not os.path.lexists(old):new.rename(old)
            else:left+=1
        for folder in made:
            try:folder.rmdir()
            except OSError:pass
        return 'Put everything back.' if not left else f'Put back {len(moved)-left} of {len(moved)}.'
    if moved:s.remember_undo('the tidying',back,1800)
    return dict(message=f'Sorted {len(moved)} files into {len({n.parent for _,n in moved})} folders.'+(f' {failed} stayed, they are in use.' if failed else ''),undo=bool(moved),done=len(moved))

# ---- The same file twice
def print_of(path,size):
    h=hashlib.blake2b(digest_size=16)
    with path.open('rb') as f:
        while part:=f.read(1048576):h.update(part)
    return h.digest()
def copies(s,b):
    """Files with exactly the same content. The oldest one is the original, the others are offered for the Recycle Bin."""
    end=time.monotonic()+20
    by={}
    for folder,e,row in walk(roots(),6):
        if not row['d'] and row['s']>=20000:by.setdefault(row['s'],{})[os.path.normcase(e.path)]=(Path(e.path),row)
    out,whole=[],walk.whole
    for size,same in sorted(by.items(),key=lambda g:-g[0]):
        if len(same)<2:continue
        if time.monotonic()>end or len(out)>=60:whole=False;break
        if size>2*2**30:continue
        prints={}
        for path,row in same.values():
            try:prints.setdefault(print_of(path,size),[]).append((path,row))
            except OSError:continue
        for l in prints.values():
            if len(l)<2:continue
            l.sort(key=lambda x:(x[1]['m'],len(x[0].name)))
            out.append(dict(name=l[0][0].name,size=size,kind=l[0][1]['k'],keep=str(l[0][0]),extra=[str(p) for p,_ in l[1:]]))
    return dict(groups=out,free=sum(g['size']*len(g['extra']) for g in out),done=whole)
DO=dict(home=home,desk=desk,ask=ask,tidy=tidy,copies=copies)
