"""Did it really happen? When NYX is done with a wish, NEXUS looks for itself at every file he made or changed, and compares it with the wish and with his answer.
No AI is asked, so NYX can not talk himself out of it. What is wrong goes back to him to put right. What stays wrong is said to the user in the words of NEXUS."""
import ast,json,operator,re,time,zipfile
from pathlib import Path
import xml.etree.ElementTree as xml

BIG=40_000_000          # above that only its place and size are looked at
class Made(set):
    """The files and folders NYX made in a talk, which he may change again. It also knows when he touched one, also one that is not his."""
    def __init__(self,*a):super().__init__(*a);self.when={}
    def touch(self,path):self.when[path]=time.monotonic()
    def add(self,path):super().add(path);self.touch(path)
    def since(self,moment):return [p for p,t in self.when.items() if t>=moment]

# ---- One file
X='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
BAD=('#REF!','#NAME?','#DIV/0!','#VALUE!','#NUM!','#NULL!','#N/A')
def column(letters):
    n=0
    for c in letters:n=n*26+ord(c)-64
    return n
DO={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}
def again(formula,cells):
    """The value of a simple formula, worked out a second time in another way than the one that wrote it. None: this formula is too rich for that."""
    f=re.sub(r'(?<![A-Z\d.])(\d+(?:\.\d+)?)%',r'(\1/100)',formula.replace('$','').strip())
    if m:=re.fullmatch(r'(SUM|AVERAGE|MIN|MAX)\(([A-Z]{1,3})(\d+):([A-Z]{1,3})(\d+)\)',f,re.I):
        a,b=sorted((column(m[2].upper()),column(m[4].upper())));c,d=sorted((int(m[3]),int(m[5])))
        found=[v for (x,y),v in cells.items() if a<=x<=b and c<=y<=d and isinstance(v,float)]
        return dict(SUM=sum,AVERAGE=lambda l:sum(l)/len(l),MIN=min,MAX=max)[m[1].upper()](found) if found or m[1].upper()=='SUM' else None
    if not re.fullmatch(r'[A-Z0-9+\-*/(). ]+',f) or not re.search(r'[A-Z]{1,3}\d',f) or len(f)>120 or '**' in f or '//' in f:return None
    try:
        def work(n):
            if isinstance(n,ast.BinOp):return DO[type(n.op)](work(n.left),work(n.right))
            if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return -work(n.operand)
            if isinstance(n,ast.Constant):return float(n.value)
            m=re.fullmatch(r'([A-Z]{1,3})(\d+)',n.id);v=cells.get((column(m[1]),int(m[2])),0.0)
            if not isinstance(v,float):raise ValueError
            return v
        return work(ast.parse(f,mode='eval').body)
    except (SyntaxError,ValueError,KeyError,TypeError,AttributeError,ZeroDivisionError,RecursionError):return None
def sheet(root,shared):
    """(cells with their values, formulas, what is wrong in them)."""
    cells,formulas,wrong={},[],[]
    for c in root.iter(X+'c'):
        m=re.fullmatch(r'([A-Z]{1,3})(\d+)',c.get('r',''))
        if not m:continue
        v,f=c.find(X+'v'),c.find(X+'f');text=(v.text if v is not None else '') or ''.join(t.text or '' for t in c.iter(X+'t'))
        if c.get('t')=='s' and text.isdigit() and int(text)<len(shared):text=shared[int(text)]
        elif c.get('t') in (None,'n') and text:
            try:text=float(text)
            except ValueError:pass
        cells[column(m[1]),int(m[2])]=text
        if f is not None and f.text:formulas.append((m[0],f.text,text))
        if c.get('t')=='e' or text in BAD:wrong.append(m[0]+' shows '+str(text or 'an error'))
    return cells,formulas,wrong
def office(path,facts):
    """Can the program open it, and does it hold what it should? Returns what is wrong."""
    wrong=[]
    with zipfile.ZipFile(path) as z:
        if broken:=z.testzip():return ['its part '+broken+' is damaged']
        names=set(z.namelist());kind=path.suffix.casefold()
        main={'.docx':'word/document.xml','.xlsx':'xl/workbook.xml','.pptx':'ppt/presentation.xml'}[kind]
        if main not in names or '[Content_Types].xml' not in names:return ['its main part is missing, so it can not be opened']
        read={n:xml.fromstring(z.read(n)) for n in names if n.endswith(('.xml','.rels'))}
    for n,root in read.items():
        if not n.endswith('.rels'):continue
        base=Path(n).parent.parent
        for r in root:
            if r.get('TargetMode')=='External':continue
            to=str(r.get('Target') or '');parts=[]
            for p in (to.split('/') if to.startswith('/') else [*base.as_posix().split('/'),*to.split('/')]):
                if p=='..':parts=parts[:-1]
                elif p not in ('','.'):parts.append(p)
            if '/'.join(parts) not in names:wrong.append('its part '+'/'.join(parts)+' is missing')
    charts=[n for n in names if re.fullmatch(r'(?:xl|ppt|word)/charts/chart[^/]*\.xml',n)]
    facts.update(charts=len(charts),chart_kinds={e.tag.rpartition('}')[2] for n in charts for e in read[n].iter() if e.tag.endswith('Chart')},pictures=sum('/media/' in n for n in names))
    if kind=='.pptx':facts['slides']=sum(bool(re.fullmatch(r'ppt/slides/slide\d+\.xml',n)) for n in names)
    elif kind=='.docx':
        body=read[main];facts['tables']=sum(e.tag.endswith('}tbl') for e in body.iter());facts['words']=len(' '.join(e.text or '' for e in body.iter() if e.tag.endswith('}t')).split())
    else:
        shared=[''.join(t.text or '' for t in s.iter(X+'t')) for s in read['xl/sharedStrings.xml'].iter(X+'si')] if 'xl/sharedStrings.xml' in names else []
        pages=[n for n in names if re.fullmatch(r'xl/worksheets/sheet\d+\.xml',n)];facts.update(sheets=len(pages),formulas=0,recalculated=0,drops=0)
        for n in pages:
            cells,formulas,bad=sheet(read[n],shared);wrong+=bad[:4];facts['formulas']+=len(formulas);facts['drops']+=sum(e.tag==X+'dataValidation' for e in read[n].iter())
            for name,f,shown in formulas:
                if not isinstance(shown,float) or (real:=again(f,cells)) is None:continue
                facts['recalculated']+=1
                if abs(real-shown)>max(.011,abs(real)*1e-6):wrong.append(f'{name} shows {shown:g}, but ={f} is {real:g}')
    return wrong
def page(path,text):
    """The files a web page needs that lie beside it."""
    return ['it needs '+u+', and that is not there' for u in dict.fromkeys(re.findall(r'<(?:script|img|link)\b[^>]*?(?:src|href)\s*=\s*["\']([^"\'#?]+)',text,re.I)) if not re.match(r'(?:[a-z][a-z0-9+.-]*:|//|/)',u,re.I) and not re.search(r'[{}<>$]',u) and not (path.parent/u).exists()][:3]
HEADS={'.png':b'\x89PNG','.jpg':b'\xff\xd8','.jpeg':b'\xff\xd8','.gif':b'GIF8','.pdf':b'%PDF','.zip':b'PK','.webp':b'RIFF'}
def look(path):
    """dict(ok, said, wrong, facts) for one file or folder."""
    facts={};wrong=[];kind=path.suffix.casefold();told=''
    try:
        if not path.exists():return dict(ok=False,said='is not there',wrong=['it is not there'],facts=facts)
        if path.is_dir():n=sum(1 for _ in path.iterdir());return dict(ok=True,said=f'a folder with {n} things' if n else 'an empty folder',wrong=[],facts=dict(folder=True))
        size=path.stat().st_size;facts['size']=size
        if not size:return dict(ok=False,said='is empty',wrong=['it is empty'],facts=facts)
        if size>BIG:return dict(ok=True,said=f'is there, {size/2**20:.0f} MB',wrong=[],facts=facts)
        if kind in ('.docx','.xlsx','.pptx'):
            wrong=office(path,facts);many=lambda n,w:f'{n} {w}'+('' if n==1 else 's')
            told='opens, '+', '.join(filter(None,[many(facts['slides'],'slide') if 'slides' in facts else '',many(facts['words'],'word') if 'words' in facts else '',many(facts['sheets'],'sheet') if 'sheets' in facts else '',many(facts['formulas'],'formula')+(f' ({facts["recalculated"]} worked out again)' if facts.get('recalculated') else '') if facts.get('formulas') else '',many(facts['charts'],'chart') if facts['charts'] else '',many(facts['tables'],'table') if facts.get('tables') else '']))
        elif kind in HEADS:
            with path.open('rb') as f:good=f.read(8).startswith(HEADS[kind])
            told=f'is there, {max(1,size//1024)} KB'
            if not good:wrong=['it is no real '+kind[1:].upper()+' file']
        else:
            try:text=path.read_text(encoding='utf-8-sig')
            except UnicodeError:return dict(ok=True,said=f'is there, {max(1,size//1024)} KB',wrong=[],facts=facts)
            facts['words']=len(text.split());told=f'{len(text.splitlines())} lines'
            if kind=='.py':compile(text,path.name,'exec',dont_inherit=True);told+=', no mistake in its writing'
            elif kind in ('.json','.webmanifest'):json.loads(text);told+=', can be read'
            elif kind=='.svg':xml.fromstring(text)
            elif kind in ('.html','.htm'):wrong=page(path,text)
    except SyntaxError as e:wrong=[f'line {e.lineno} has a mistake: {e.msg}']
    except (zipfile.BadZipFile,xml.ParseError):wrong=['it is damaged and can not be opened']
    except (ValueError,KeyError) as e:wrong=['it has a mistake: '+str(e)[:100]]
    except OSError:wrong=['Windows does not let it be read now']
    return dict(ok=not wrong,said='; '.join(wrong) if wrong else told,wrong=wrong,facts=facts)

# ---- The wish
NUMBERS=dict(two=2,three=3,four=4,five=5,six=6,seven=7,eight=8,nine=9,ten=10,twelve=12)
KINDS=dict(pie=('pieChart','doughnutChart','pie3DChart'),doughnut=('doughnutChart','pieChart'),bar=('barChart',),column=('barChart',),line=('lineChart',))
_N='|'.join(NUMBERS);SLIDES=re.compile(r'\b(\d{1,4}|'+_N+r')(?:\s*(?:-|to|or)\s*(\d{1,4}|'+_N+r'|more))? (?:\w+ )?slides?\b')
AT_MOST=re.compile(r'\b(?:up to|at most|max(?:imum)?(?: of)?|(?:no|not) more than)\W+$'),re.compile(r'\W*(?:max(?:imum)?|at most|tops)\b')
MORE_IS_FINE=re.compile(r'\b(?:at least|min(?:imum)?(?: of)?|about|around|roughly|approximately|some|over|more than|the|these|those|his|her|my|your)\W+$'),re.compile(r'\W*(?:or (?:more|so)|and more|min(?:imum)?|at least)\b')
# A title slide besides, or a change of mind: then the number is not all he said.
NOT_ALL=re.compile(r'\b(?:title|cover|intro\w*|agenda|closing)\W+(?:slide|page)\b|\b(?:extra|another|an?|one)\W+(?:(?!(?:'+_N+r')\b)[a-z]+\W+)?slide\b(?!\W?(?:deck|show|presentation))|\band (?:one|another)\b|\bplus\b|\b(?:wait|actually|sorry|rather|i mean)\b|\b(?:no,?|make (?:it|that)) (?:\d|(?:'+_N+r')\b)|\b(?:\d+|'+_N+r') instead\b')
def slides(s,n):
    """(at least, at most) slides that fit his words, None where there is no limit or it is not clear. n: the number he named."""
    found=list(SLIDES.finditer(s));number=lambda w:int(w) if w.isdigit() else NUMBERS[w]
    if len(found)!=1:return n,None
    m=found[0];before,after=s[:m.start()],s[m.end():];most=AT_MOST[0].search(before) or AT_MOST[1].match(after)
    if not most and (not n or m[2]=='more' or MORE_IS_FINE[0].search(before) or MORE_IS_FINE[1].match(after)) or NOT_ALL.search(s):return n,None
    return None if most else n,number(m[2] or m[1])
def missing(said,seen):
    """What he asked for in plain words and what is not in the files. seen: {path: look(path)}. Only things that can be counted, no opinions."""
    out=[];s=' '.join(said.casefold().split());files=[(p,v['facts']) for p,v in seen.items() if v['ok'] and not v['facts'].get('folder')]
    decks=[f for p,f in files if 'slides' in f];books=[f for p,f in files if 'sheets' in f];papers=[f for p,f in files if 'tables' in f]
    amount=lambda word:(m:=re.search(r'\b(\d{1,4}|'+'|'.join(NUMBERS)+r')(?:\s*(?:-|to|or)\s*\d{1,4})? (?:\w+ )?'+word,s)) and not re.search(r'\b(?:add|more|another|extra|delete|remove|first|last|only|slide(?!\W?(?:deck|show))|page)\W+(?:\w+\W+){0,2}$',s[:m.start()]) and not re.match(r'\S+ (?:more|extra|other)',s[m.start():]) and (int(m[1]) if m[1].isdigit() else NUMBERS[m[1]])
    if decks:
        low,high=slides(s,amount(r'slides?\b'));counts=[f['slides'] for f in decks];new=[f['slides'] for f in decks if f.get('new',True)]      # a deck that was there before may be longer
        for n,there in ((low,max(counts)),) if low and max(counts)<low else ((high,min(new)),) if high and new and min(new)>high else ():out.append(f"he asked for {n} slide{'s'*(n!=1)}, there are {there}")
    # A web page, a program or a picture may hold the chart in its own way.
    if (decks or books) and len(files)==len(decks)+len(books)+len(papers) and re.search(r'\b(?:chart|graph|diagram)s?\b',s) and not re.search(r'\b(?:no|without|remove|delete) (?:\w+ ){0,2}(?:chart|graph|diagram)',s):
        all_=[f for f in decks+books+papers]
        if not any(f['charts'] or f['pictures'] for f in all_):out.append('he asked for a chart, there is none')
        elif (m:=re.search(r'\b(pie|doughnut|bar|column|line) (?:chart|graph|diagram)',s)) and not any(f['pictures'] or f['chart_kinds']&set(KINDS[m[1]]) for f in all_):out.append('he asked for a '+m[1]+' chart, there is another kind')
    if books and re.search(r'\bdrop ?-?downs?\b',s) and not any(f['drops'] for f in books):out.append('he asked for a drop down, there is none')
    if papers and re.search(r'\b(?:with|and|has|have|include) (?:\w+ ){0,2}tables?\b',s) and not any(f['tables'] for f in papers):out.append('he asked for a table, there is none')
    texts=[f['words'] for p,f in files if 'words' in f and p.suffix.casefold() in ('.docx','.txt','.md')]
    if texts and (n:=amount(r'words?\b')) and n>=50 and max(texts)<.7*n:out.append(f'he asked for {n} words, there are {max(texts)}')
    return out

# ---- His answer
ENDS=r'\.(?:docx|xlsx|pptx|pdf|md|txt|py|js|html|csv|json|ino|cpp|png|jpe?g|svg|zip)\b'
SAYS=re.compile(r"\b(?:saved|created|made|wrote|written|put|stored|exported|ready|done|is (?:in|on|at)|it'?s (?:in|on|at))\b",re.I)
SENT=re.compile(r"\b(?:i(?:'ve| have)? (?:just |now |already )?(?:sent|mailed|e-?mailed)|(?:it|mail|e-?mail|message|letter)(?:'s| is| was| has been)? (?:now |already )?(?:sent|on its way))\b(?! (?:earlier|before|yesterday))",re.I)
NOT_SENT=re.compile(r"\b(?:not|never|n[o'\u2019]t|once|before|until|when|if|after|as soon as|ready to be|can be|to be)\b[^.!?]{0,40}$",re.I)
ACTED=re.compile(r"\bi(?:'ve| have)? (?:just |now |already |also )?(?:saved|installed|deleted|removed|moved|renamed|opened|closed|started|stopped|turned|switched|changed|set|muted|copied|downloaded|locked|added|updated|fixed|scheduled|created)\b|^\W*(?:all )?done\b|\b(?:is|are|it['\u2019]s|now) (?:now |all )?(?:ready|open|saved|set|running|closed|gone|installed|muted|locked|in place|written)\b",re.I)
MONEY=re.compile(r'[€$£]\s?(\d+(?:\.\d{1,2})?)\b|\b(\d+(?:\.\d{1,2})?)\s?(?:€|euros?\b|dollars?\b)',re.I)
QUESTION=re.compile(r"\s*(?:(?:hey|hi|bro|ok|okay|nyx|and|so|but|well|wait)[ ,]+)*(?:did|have|has|had|was|were|what|which|why|when|where|who|how|is|are|do|does)\b",re.I)
DENIED=re.compile(r"\b(?:not|no|never|without|missing|refus\w*|block\w*|fail\w*|cannot|left out|to do|instead)\b|n['\u2019]t\b",re.I)
KIND={'.yml':'.yaml','.htm':'.html','.jpeg':'.jpg'}
def alike(p,full):
    """Is p the refused file under another right name? docker-compose.yml and "compose 2.yaml" are for compose.yaml, compose-notes.txt and compose.example.yaml are not."""
    words=lambda q:set(re.findall(r'[^\W_]+',q.stem.casefold()));kind=lambda q:KIND.get(q.suffix.casefold(),q.suffix.casefold());a,b=words(full),words(p)
    return kind(p)==kind(full) and a-{'docker'}<=b and all(re.fullmatch(r'v?\d+|docker|new|final|copy',w) for w in b-a)
def refused(mind,text):
    """Files he wanted to write in this wish, that are not there, and that the answer speaks of without saying so."""
    import explorer,hands
    out=[];parts=re.split(r'[.:;!?]\s|[\u2013\u2014\n]|,? but ',text.casefold());touched=mind.talk.made.since(mind.start);made=[p for p in touched if p.exists()]
    for c in (c['function'] for m in mind.lines for c in m.get('tool_calls') or [] if c['function']['name']=='files'):
        try:
            args=json.loads(c['arguments'])
            if args.get('action')!='new_file':continue
            full=hands.place(args['path']);beside=list(full.parent.iterdir()) if full.parent.is_dir() else []
        except (ValueError,KeyError,OSError):continue
        # A file he made and threw away was not refused. Another place counts inside the same project, or when it was refused right on the Desktop or in Documents.
        near=[p for p in made if p.is_relative_to(full.parent) or full.parent.name in explorer.SHELVES]+beside
        if full in touched or any(alike(p,full) for p in near):continue
        stem,name=full.stem.casefold().strip('.'),full.name.casefold();word=stem if len(stem)>3 else name
        speaks=lambda w,part:re.search(r'(?<![\w-])'+re.escape(w)+r'(?![\w-])',part)
        # "Your ideas are in fresh ideas.txt" speaks of that file, not of the refused ideas.txt.
        others=[p.name.casefold() for p in near if p.suffix.casefold()==full.suffix.casefold() and word in p.name.casefold()]
        told=[]
        for part in parts:
            rest=part
            for o in others:rest=rest.replace(o,' ')
            if speaks(name,rest) or rest==part and speaks(word,part):told.append(part)
        if told and not any(DENIED.search(p) for p in told):out.append(f'{full.name} was not written in {full.parent.name} and is not there')
    return list(dict.fromkeys(out))
def claims(mind,answer):
    """Things the answer says that no step shows. [(strong, what)]: only a strong one is certain enough to be told to the user."""
    import brain
    text=brain.face(answer)[1];done=[s for s in mind.steps if s['state']=='done'];facts=' '.join(s['title']+' '+str(s.get('result',''))+' '+str(s.get('details',''))[:2000] for s in done).casefold()
    before=' '.join(str(m.get('content')) for m in mind.talk.lines)[-20000:].casefold();out=[]
    if (m:=SENT.search(text)) and not NOT_SENT.search(text[max(0,m.start()-60):m.start()]) and not re.search(r'\bsent\b|send|message|mail',facts) and not re.search(r'it is sent|sent to|message sent',before):out.append((True,'the answer says something was sent, and no step sent anything'))
    out+=[(True,w) for w in refused(mind,text)]
    known=facts+' '+before+' '+mind.said.casefold()+' '+' '.join(p.name for p in mind.talk.made.when).casefold()+' '+json.dumps([m.get('content') for m in mind.lines if m['role']=='tool'],ensure_ascii=False).casefold()
    for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z"])|\n',text):
        for name in re.findall(r'[\w()\-]+'+ENDS,sentence):
            if SAYS.search(sentence) and name.casefold() not in known:out.append((False,'the answer speaks of the file '+name+', and no step made or saw it'))
    if not done and ACTED.search(text) and not QUESTION.match(mind.said):out.append((False,'the answer says something was done, and in this sentence no step did anything'))
    # The biggest sum he names has to stand in the workbook he made, not only in his answer. Smaller ones may be parts he explains.
    books=[p for p in mind.talk.made.since(mind.start) if p.suffix.casefold()=='.xlsx' and p.is_file()]
    if books and (told:={float(m[1] or m[2]) for m in MONEY.finditer(text.replace(',',''))}):
        there=set()
        for p in books:
            try:
                with zipfile.ZipFile(p) as z:there|={round(float(v),2) for n in z.namelist() if n.startswith('xl/worksheets/') for v in re.findall(r'<v>(-?[\d.]+(?:E-?\d+)?)</v>',z.read(n).decode('utf8'))}
            except (OSError,ValueError,zipfile.BadZipFile):return out[:3]
        top=max(told)
        if round(top,2) not in there and f'{top:g}' not in mind.said:out.append((False,f'the answer names {top:g}, and that number stands nowhere in '+books[-1].name+'. Put it in, or say where it comes from'))
    return out[:3]

# ---- All of it
def inspect(mind):
    """{path: look} for everything he made or changed in this wish, the newest state."""
    empty=re.search(r'\b(?:empty|blank)\b',mind.said,re.I);gone={p for p in mind.talk.made.when if not p.exists()} if mind.steps and re.search(r'\b(?:delete|remove|throw|undo|back)',' '.join(s['title'] for s in mind.steps)+' '+mind.said,re.I) else set()
    seen={p:look(p) for p in mind.talk.made.since(mind.start) if p not in gone}
    for p,v in seen.items():v['facts']['new']=any(str(s.get('result','')).startswith('Created ') and p.name in s['result'] for s in mind.steps)
    if empty:
        for v in seen.values():
            if v['wrong']==['it is empty']:v.update(ok=True,said='is empty, as he wanted',wrong=[])
    return seen
def wrong(mind,answer):
    """Everything that is not right, for NYX. Nothing: []."""
    seen=inspect(mind)
    return [f'{p.name}: '+'; '.join(v['wrong'][:3]) for p,v in seen.items() if v['wrong']][:5]+missing(mind.said,seen)+[w for strong,w in claims(mind,answer) if strong or not mind.proved]
def note(found):
    return '(NEXUS: he has not seen this answer yet. NEXUS looked for itself, and this is not right: '+'. '.join(found)+'. Put it right now with a tool. If it was done in an earlier sentence or can not be done, say exactly that. Never say it is done when it is not. Do not mention this note.)'
def last_word(mind):
    """At the end of a wish: a row that shows what was checked, and for the user a plain sentence when something is still wrong."""
    seen=inspect(mind);bad=[f'{p.name}: '+'; '.join(v['wrong'][:2]) for p,v in seen.items() if v['wrong']]+missing(mind.said,seen)
    lies=[w for strong,w in claims(mind,mind.text) if strong] if mind.text else []
    if not seen and not lies:return
    row=mind.step('Check what I made' if seen else 'Check what I said');files=[(p,v) for p,v in seen.items()]
    row.update(state='failed' if bad or lies else 'done',result=('Not right yet: '+'. '.join(bad+lies) if bad or lies else ', '.join(p.name+' '+v['said'] for p,v in files[:3])+(f' and {len(files)-3} more' if len(files)>3 else ''))[:220],ms=0,proof=True)
    if files:row['details']='\n'.join(('OK   ' if v['ok'] else 'BAD  ')+p.name+': '+v['said'] for p,v in files)
    if (bad or lies) and mind.text and not re.search(r'\bNEXUS checked\b',mind.text):mind.text=mind.text.rstrip()+'\n\nNEXUS checked this and it is not right yet: '+'. '.join(bad[:3]+lies)+'.'
