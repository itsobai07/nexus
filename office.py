"""Word, Excel and PowerPoint files, written complete and checked, instead of typed into a window blindly.
And small changes in a document that is open: Word, Excel and PowerPoint do them by themselves and say what is there afterwards."""
from pathlib import Path
from xml.sax.saxutils import escape as esc
import ast,csv,io,json,math,os,re,subprocess,zipfile
import xml.etree.ElementTree as xml

KINDS={'.docx':'Word','.xlsx':'Excel','.pptx':'PowerPoint'}
HEAD='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main';X='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
P='http://schemas.openxmlformats.org/presentationml/2006/main';A='http://schemas.openxmlformats.org/drawingml/2006/main';R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
def rels(*l):return HEAD+'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(f'<Relationship Id="rId{n}" Type="{R}/{kind}" Target="{to}"/>' for n,(kind,to) in enumerate(l,1))+'</Relationships>'
def types(kind,parts):return HEAD+'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+''.join(f'<Override PartName="/{name}" ContentType="application/vnd.openxmlformats-officedocument.{kind}.{what}+xml"/>' for name,what in parts)+'</Types>'
def pack(files):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,text in files.items():z.writestr(name,text)
    return out.getvalue()
def words(text):
    """**bold** and *slanted* parts of one line."""
    for part in re.split(r'(\*\*[^*]+\*\*|(?<![\w*])\*[^*\s][^*]*\*(?![\w*]))',text):
        if part:yield (part[2:-2],True,False) if part.startswith('**') and len(part)>4 else (part[1:-1],False,True) if part.startswith('*') and part.endswith('*') and len(part)>2 else (part,False,False)
def bare(text):return ''.join(t for t,_,_ in words(text))
def settings(text):
    """"size: 14" and "font: Arial" on the first lines."""
    found={}
    while m:=re.match(r'\s*(size|font)\s*:\s*([^\n]{1,40})(?:\n|$)',text,re.I):found[m[1].casefold()]=m[2].strip();text=text[m.end():]
    size=float(found['size'].split()[0]) if re.match(r'\d+(?:\.5)?(?:\s*pt)?$',found.get('size','')) else None
    return text,size if size and 6<=size<=96 else None,found.get('font') if re.fullmatch(r'[\w .-]+',found.get('font','')) else None

# ---- Excel
CELL=re.compile(r'(?<![A-Za-z$])\$?([A-Z]{1,2})\$?(\d{1,4})(?![\d(A-Za-z])')
def column(n):return (chr(64+n//26) if n>=26 else '')+chr(65+n%26)
def number(name):return (0 if len(name)==1 else (ord(name[0])-64)*26)+ord(name[-1])-65
def grid(text):
    """The lines as cells: with tabs, with | or as CSV."""
    # An empty line between two rows is a row too, or every number below it would be wrong.
    lines=[l for l in text.replace('\r','').strip('\n').split('\n') if not re.fullmatch(r'[|\s:-]*-[|\s:-]*',l)]
    if not any(l.strip() for l in lines):raise ValueError('That table would be empty. Write its rows.')
    split=(lambda l:l.split('\t')) if any('\t' in l for l in lines) else (lambda l:l.strip().strip('|').split('|')) if all('|' in l for l in lines if l.strip()) else (lambda l:next(csv.reader([l],delimiter=';' if l.count(';')>l.count(',') and '=' not in l else ',',skipinitialspace=True)))
    rows=[[c.strip() for c in split(l)] if l.strip() else [''] for l in lines]
    if len(rows)>1 and max(map(len,rows))<2 and any(re.search(r'\d',r[0]) for r in rows):raise ValueError('Every row has only one cell. Put a tab between the cells of a row.')
    return rows
MONEY=re.compile(r'([€$£]?)\s?(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?)\s?([€$£%]?)')
def worth(cell):
    """(number, sign) or None."""
    m=MONEY.fullmatch(cell)
    if not m or re.fullmatch(r'0\d+',m[2]):return None
    v=float(m[2].replace(',',''))
    return (v/100 if m[3]=='%' else v),m[1] or m[3]
def straighten(rows):
    """Counting rows is where a table goes wrong most often: "=B2*C2" in row 3. When every such formula is off by the same number, all of them move by it."""
    off=set()
    for n,r in enumerate(rows,1):
        for c in r:
            if c.startswith('=') and ':' not in c and '!' not in c:
                lines={int(m[2]) for m in CELL.finditer(c) if '$' not in m[0]}
                if len(lines)==1:off.add(n-lines.pop())
    if len(off)!=1 or not (by:=off.pop()) or abs(by)>4:return rows,0
    move=lambda m:m[0] if '$' in m[0] else m[1]+str(int(m[2])+by)
    if any(int(m[2])+by<1 for r in rows for c in r if c.startswith('=') for m in CELL.finditer(c)):return rows,0
    return [[CELL.sub(move,c) if c.startswith('=') else c for c in r] for r in rows],by
def worked(rows,loose=False):
    """The sheet with every formula tried once."""
    sheet=Sheet(rows,loose)
    for n,r in enumerate(rows,1):
        for c,x in enumerate(r):
            if x.startswith('='):sheet.work(c,n)
    return sheet
IF=re.compile(r'(SUMIF|COUNTIF|AVERAGEIF)\(\s*([A-Z]{1,2}\d+:[A-Z]{1,2}\d+)\s*,\s*([A-Z]{1,2}\d+|"[^"]*")\s*(?:,\s*([A-Z]{1,2}\d+(?::[A-Z]{1,2}\d+)?)\s*)?\)',re.I)
def split_args(text):
    """The parts between the commas of the outermost level."""
    out,deep,quoted=[''],0,False
    for ch in text:
        if ch=='"':quoted=not quoted
        elif not quoted:
            deep+=(ch=='(')-(ch==')')
            if deep<0:return []
            if ch in ',;' and not deep:out.append('');continue
        out[-1]+=ch
    return out if not deep and not quoted else []
class Sheet:
    """Works the formulas out, so a wrong one is found before he sees it."""
    DO=dict(SUM=lambda l:sum(l),AVERAGE=lambda l:sum(l)/len(l),MIN=min,MAX=max,COUNT=len,ROUND=lambda l:round(l[0]+0.0,int(l[1])),ABS=lambda l:abs(l[0]),SQRT=lambda l:math.sqrt(l[0]),PRODUCT=lambda l:math.prod(l))
    def __init__(self,rows,loose=False):self.rows,self.busy,self.known,self.loose,self.blank=rows,[],{},loose,set()       # blank: formulas that show nothing on purpose
    def raw(self,c,r):return self.rows[r-1][c] if 1<=r<=len(self.rows) and c<len(self.rows[r-1]) else ''
    def at(self,c,r,alone,by):
        """The number in a cell. Words or nothing in a calculation are a mistake."""
        name,raw=column(c)+str(r),self.raw(c,r)
        if raw.startswith('='):return self.work(c,r)
        v=worth(raw)
        if v:return v[0]
        # He fills an empty cell in later. Excel counts it as nothing until then.
        if alone and not raw and self.loose:return 0
        if alone:raise ValueError(f'{by} uses {name}, and there '+(f'stands "{raw[:30]}"' if raw else 'stands nothing')+'. The first line is row 1, so the first item under a title line is row 2.')
        return None
    def work(self,c,r):
        name=column(c)+str(r)
        if name in self.known:return self.known[name]
        if name in self.busy:raise ValueError(name+' uses itself.')
        self.busy.append(name)
        try:
            text=self.chosen(self.raw(c,r)[1:].replace('$',''),name)
            if text is None:self.blank.add(name);return self.keep(name,None)
            if m:=IF.fullmatch(text.strip()):return self.keep(name,self.matching(name,*m.groups()))
            # Another sheet, or words in the formula: Excel works that out itself.
            if '!' in text or '"' in text:raise SyntaxError
            text=re.sub(r'(?<![A-Za-z\d.])(\d+(?:\.\d+)?)\s*%',r'(\1/100)',text)       # 10% is a number too
            tree=ast.parse(re.sub(r'\b([A-Z]{1,2})(\d{1,4}):([A-Z]{1,2})(\d{1,4})\b',r'_range("\1",\2,"\3",\4)',CELL.sub(lambda m:m[0],text)).replace('^','**').replace(';',','),mode='eval').body
            v=self.value(tree,name)
            if isinstance(v,list):raise SyntaxError
            self.known[name]=v
            return v
        except (SyntaxError,KeyError,TypeError,IndexError,ZeroDivisionError,OverflowError):
            # Excel knows many more functions. It works them out itself when the file opens.
            self.known[name]=None
            return None
        finally:self.busy.pop()
    def chosen(self,text,name):
        """The branch that counts of IF(A2="","",A2*B2) and IFERROR(...). None: the cell shows nothing."""
        for _ in range(4):
            m=re.fullmatch(r'\s*(IF|IFERROR)\((.*)\)\s*',text,re.I|re.S);args=split_args(m[2]) if m else []
            if m and m[1].upper()=='IFERROR' and len(args)==2:text=args[0]
            elif len(args)==3 and (c:=re.fullmatch(r'\s*([A-Z]{1,2})(\d{1,4})\s*(=|<>)\s*""\s*',args[0])):
                x,y=number(c[1]),int(c[2]);raw=self.raw(x,y);empty=not raw
                if raw.startswith('='):empty=self.work(x,y) is None and c[1]+c[2] in self.blank
                text=args[1] if empty==(c[3]=='=') else args[2]
            else:break
            if text.strip()=='""':return None
        return text
    def keep(self,name,v):
        self.known[name]=v
        return v
    def matching(self,by,what,area,key,numbers):
        """SUMIF and its sisters with one plain condition: the usual way to add up a category."""
        cells=lambda a:[(x,y) for p in [re.fullmatch(r'([A-Z]{1,2})(\d+)(?::([A-Z]{1,2})(\d+))?',a).groups()] for y in range(int(p[1]),int(p[3] or p[1])+1) for x in range(number(p[0]),number(p[2] or p[0])+1)]
        if key.startswith('"'):wanted=key.strip('"')
        else:
            (x,y),=cells(key);wanted=self.raw(x,y)
            if not wanted:raise ValueError(f'{by} looks for what stands in {key}, and there stands nothing.')
        if re.match(r'[<>=]|=',wanted):return None
        hits=[k for k,(x,y) in enumerate(cells(area)) if self.raw(x,y).casefold()==wanted.casefold()]
        if what.upper()=='COUNTIF':return len(hits)
        places=cells(numbers or area);found=[self.at(*places[k],False,by) for k in hits if k<len(places)];found=[v for v in found if v is not None]
        return (sum(found)/len(found) if found else None) if what.upper()=='AVERAGEIF' else sum(found)
    def value(self,n,by):
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):return n.value
        if isinstance(n,ast.Name) and (m:=re.fullmatch(r'([A-Z]{1,2})(\d{1,4})',n.id)):
            v=self.at(number(m[1]),int(m[2]),True,by)
            if v is None:raise SyntaxError
            return v
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return -self.value(n.operand,by)
        if isinstance(n,ast.BinOp):
            a,b=self.value(n.left,by),self.value(n.right,by)
            if isinstance(n.op,ast.Pow) and (abs(b)>20 or abs(a)>1e9):raise SyntaxError
            return {ast.Add:lambda:a+b,ast.Sub:lambda:a-b,ast.Mult:lambda:a*b,ast.Div:lambda:a/b,ast.Pow:lambda:a**b}[type(n.op)]()
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name):
            if n.func.id=='_range':
                a,b,c,d=(x.value for x in n.args);cells=[(x,y) for y in range(b,min(d,len(self.rows)+50)+1) for x in range(number(a),number(c)+1)]
                if by in {column(x)+str(y) for x,y in cells}:raise ValueError(f'{by} adds itself up: it lies inside {a}{b}:{c}{d}.')
                if len(cells)>5000:raise SyntaxError
                found=[self.at(x,y,False,by) for x,y in cells]
                if any(v is None and self.raw(x,y).startswith('=') and column(x)+str(y) not in self.blank for v,(x,y) in zip(found,cells)):raise SyntaxError
                found=[v for v in found if v is not None]
                if not found and self.loose:return [0]
                if not found:raise ValueError(f'{by} calculates {a}{b}:{c}{d}, and there are no numbers in it.')
                return found
            # What NEXUS does not know, such as SUMIF, may well point to words. Excel works it out.
            if n.func.id.upper() not in self.DO:raise SyntaxError
            args=[]
            for a in n.args:
                v=self.value(a,by);args+=v if isinstance(v,list) else [v]
            return self.DO[n.func.id.upper()](args)
        raise SyntaxError
plain=lambda v:repr(int(v)) if v==int(v) and abs(v)<1e15 else repr(v)
def calculated(rows):
    """(rows, sheet). Strict first, so a formula that points one row too high is found and put right. Then empty cells count as nothing, for tables he fills in later."""
    try:return rows,worked(rows)
    except ValueError as wrong:first=wrong
    moved,by=straighten(rows)
    for r,loose in (*(((moved,False),(moved,True)) if by else ()),(rows,True)):
        try:return r,worked(r,loose)
        except ValueError as wrong:last=wrong
    raise ValueError(str(last)+' Your rows are: '+'; '.join(f'{n} '+' | '.join(r)[:60] for n,r in enumerate(rows[:9],1)))
AREA=r"([A-Z]{1,2}\d{1,4}(?::[A-Z]{1,2}\d{1,4})?)"
ORDER=re.compile(r'\s*(?:(sheet)\s*:\s*(.+)|(drop ?down)\s*:\s*'+AREA+r'\s*=\s*(.+)|(chart)\s*:\s*(column|bar|line|pie|doughnut)\s*[,|]?\s*(.*?)\s*[,|]?\s*'+AREA+r'\s*[,|]?\s*'+AREA+r')\s*',re.I)
# The easy way: he names columns, and NEXUS knows where they are. Nobody has to count rows.
NAMED=re.compile(r'\s*(?:(empty)\s*:\s*(\d{1,3})(?: rows)?|(total)\s*:\s*(.+)|(drop ?down)\s*:\s*\[?([^=\[\]]+?)\]?\s*=\s*(.+)|(chart)\s*:\s*(?:(column|bar|line|pie|doughnut)\s+)?(?:chart\s+)?(?:of\s+)?\[?([^,\[\]]+?)\]?\s+by\s+\[?([^,\[\]]+?)\]?\s*(?:,\s*(.+))?)\s*',re.I)
FIELD=re.compile(r'\[([^\[\]]{1,60})\]')
# What lifts a table to a tool: number cards, a dashboard of its own, bars in cells, colors that warn by themselves.
EXTRA=re.compile(r'\s*(?:(kpi|card)\s*:\s*([^=]{1,60}?)\s*=\s*([^|]+?)\s*(?:\|\s*(.+))?|(bars|scale)\s*:\s*\[?([^\[\]]+?)\]?|(flag|good|warn)\s*:\s*\[?([^<>=\[\]]+?)\]?\s*(<=|>=|<>|<|>|=)\s*(.+?)|(format)\s*:\s*\[?([^=\[\]]+?)\]?\s*=\s*(percent|euro|dollar|pound|number|whole|date))\s*',re.I)
KINDS_OF=dict(whole=0,number=2,percent=3,euro=4,dollar=5,pound=6,date=7)
def table_of(parts,name):
    """(the sheet, the number of the column) for "Costs.Amount", or for "Amount" when only one sheet has it."""
    name=name.strip(" []'");where,_,c=name.rpartition('!') if '!' in name else name.rpartition('.');said=(c if where else name).strip().casefold();found=[]
    if where and not any(p['name'].casefold()==where.strip(" '").casefold() for p in parts):where=''        # he forgot how he called the sheet. The column decides, when only one table has it
    for p in parts:
        if 'cols' not in p or p.get('board') or where and p['name'].casefold()!=where.strip(" '").casefold():continue
        k=p['cols'].get(said)
        if k is None:near=[n for h,n in p['cols'].items() if re.sub(r'\s*[(/].*$','',h)==said or h.startswith(said+' ')];k=near[0] if len(near)==1 else None
        if k is not None:found.append((p,k))
    if len(found)!=1:raise ValueError(('There is no column "' if not found else 'Several sheets have the column "')+name+'". Write it as Sheet.Column. There are: '+'; '.join(p['name']+': '+', '.join(h for h in p['head'] if h) for p in parts if 'cols' in p and not p.get('board'))[:300]+'.')
    return found[0]
def named(parts,name,here=None):
    """One cell with a name beside it, such as "Tax rate: 23%" above a table or "Total due" below it."""
    name=name.strip(" []'");where,_,c=name.rpartition('.');said=(c if where else name).strip().casefold()
    found=[(p,p['named'][said]) for p in parts if said in p.get('named',{}) and (not where or p['name'].casefold()==where.strip(" '").casefold())]
    if not found:
        # "Assumptions.Tax rate" as a row of a table or a line with a note behind it: the first number in that row.
        plain_=lambda x:re.sub(r'\s*\([^()]*\)\s*$','',x.strip(' :').casefold())
        for p in parts:
            if p.get('board') or where and p['name'].casefold()!=where.strip(" '").casefold() or not any(l.strip() for l in p['text']):continue
            rows,first=(p.get('data',[]),p['first']) if 'cols' in p else (grid('\n'.join(p['text']).strip('\n')),1)
            for n,r in enumerate(rows):
                k=next((k for k,c in enumerate(r) if k and (c.startswith('=') or worth(c))),None)
                if k is not None and r[0] and plain_(r[0])==plain_(said):found.append((p,(k,first+n)))
    if len(found)!=1:return None
    p,(k,row)=found[0];return p,k,("'"+p['name']+"'!" if p is not here else '')+f'${column(k)}${row}'
def span(p,k):return ("'"+p['name']+"'!" if p else '')+f"${column(k)}${p['first']}:${column(k)}${max(p['first'],p['end'])}"
def board(part,parts):
    """A dashboard: cards with the numbers that matter, and the charts of the other sheets below them."""
    out=[]
    for label,formula,hint in part['kpis']:
        f=formula.strip().lstrip('=').strip();sign=0
        # "[Costs.Amount]" alone means its sum.
        if '(' not in f:f=FIELD.sub(lambda m:'SUM('+m[0]+')',f)
        def one(name):
            try:return table_of(parts,name)+(None,)
            except ValueError:
                if spot:=named(parts,name):return spot
                raise
        for m in FIELD.finditer(f):
            p,k,_=one(m[1]);sign=sign or p['forms'].get(k,0) or next((SIGNS[v[1]] for r in p.get('data',()) if k<len(r) and (v:=worth(r[k])) and v[1] in SIGNS),0) or next((SIGNS[v[1]] for r in p.get('data',()) if k<len(r) and r[k].startswith('=') for c in r if (v:=worth(c)) and v[1] in SIGNS and v[1]!='%'),0)
        f=FIELD.sub(lambda m:(lambda p,k,cell:cell or span(p,k))(*one(m[1])),f)
        if re.match(r'\s*(?:COUNT|ROWS)',f,re.I):sign=0
        elif '%' in label+(hint or '') or '/' in f and sign!=3 and re.fullmatch(r'[^/]+/[^/]+',f) and re.search(r'share|rate|part|ratio|used|margin|progress|of ',label,re.I):sign=3
        out.append((label.strip(),f,(hint or '').strip(),sign))
    part['cards']=out
    for kind,value,by,title in part.pop('wishes'):
        p,b=table_of(parts,by);count=value.strip().casefold() in ('count','number','how many','rows','entries');v='count' if count else p['head'][table_of(parts,value)[1]]
        if not count and table_of(parts,value)[0] is not p:raise ValueError('The chart takes '+value+' and '+by+' from two different sheets. Both have to stand in one.')
        p['away'].append((len(p['wishes']),part));p['wishes'].append((kind,v,p['head'][b],title or (value.split('.')[-1].strip(' []').capitalize()+' by '+p['head'][b])))
    part['wishes']=[]
def board_page(part):
    """The XML of a dashboard."""
    head=[l.strip() for l in part['text'] if l.strip()];title=bare(re.sub(r'^#+ *','',head[0])) if head else part['name'];rows={1:[(0,16,'s',title)]};merges=['A1:L1'];heights={1:34}
    for n,l in enumerate(head[1:3]):rows[2+n]=[(0,33,'s',bare(re.sub(r'^#+ *','',l)))];merges.append(f'A{2+n}:L{2+n}')
    y=2+len(head[1:3])+1;each=3 if len(part['cards']) in (1,2,3,4) else 2;line=12//each
    for i,(label,f,hint,sign) in enumerate(part['cards']):
        r,c=y+(i//line)*4,(i%line)*each
        for d,style,kind,v in ((0,25,'s',label),(1,26+sign,'f',f),(2,34,'s',hint)):
            rows.setdefault(r+d,[]).append((c,style,kind,v));rows[r+d]+=[(c+k,style,'',None) for k in range(1,each)];merges.append(f'{column(c)}{r+d}:{column(c+each-1)}{r+d}')
        heights[r],heights[r+1],heights[r+2]=22,36,20
    part['below']=y+(-(-len(part['cards'])//line))*4
    cell=lambda n,c,s,k,v:f'<c r="{column(c)}{n}" s="{s}"'+('/>' if v is None or v=='' else f' t="inlineStr"><is><t xml:space="preserve">{esc(v)}</t></is></c>' if k=='s' else f'><f>{esc(v)}</f></c>')
    data=''.join(f'<row r="{n}"'+(f' ht="{heights[n]}" customHeight="1"' if n in heights else '')+'>'+''.join(cell(n,*x) for x in sorted(l,key=lambda x:x[0]))+'</row>' for n,l in sorted(rows.items()))
    return HEAD+f'<worksheet xmlns="{X}" xmlns:r="{R}"><sheetPr><tabColor rgb="FFD9622B"/><pageSetUpPr fitToPage="1"/></sheetPr><sheetViews><sheetView showGridLines="0" workbookViewId="0"/></sheetViews><cols><col min="1" max="12" width="12.5" customWidth="1"/></cols><sheetData>{data}</sheetData><mergeCells count="{len(merges)}">'+''.join(f'<mergeCell ref="{m}"/>' for m in merges)+'</mergeCells><pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.3" footer="0.3"/><pageSetup paperSize="9" orientation="landscape" fitToHeight="1"/>'+('<drawing r:id="rId1"/>' if part['got'] else '')+'</worksheet>'
def rules(part):
    """Colors that follow the numbers by themselves."""
    if 'cols' not in part:return ''
    first,end,n,out=part['first'],max(part['first'],part['end']),0,[];wide=len(part['head'])
    for kind,name,op,v in part['marks']:
        k=next((i for h,i in part['cols'].items() if h==name.strip().casefold() or re.sub(r'\s*[(/].*$','',h)==name.strip().casefold()),None)
        if k is None:k=part['cols'].get(name.strip().casefold().rpartition('.')[2].strip())
        if k is None:part['skipped'].append(kind+': '+name.strip());continue
        area=f'{column(k)}{first}:{column(k)}{end}';n+=1
        if kind=='bars':body=f'<cfRule type="dataBar" priority="{n}"><dataBar><cfvo type="num" val="0"/><cfvo type="max"/><color rgb="FFF0B48F"/></dataBar></cfRule>'
        elif kind=='scale':body=f'<cfRule type="colorScale" priority="{n}"><colorScale><cfvo type="min"/><cfvo type="percentile" val="50"/><cfvo type="max"/><color rgb="FFF6D5C6"/><color rgb="FFFFFFFF"/><color rgb="FFCFE3C6"/></colorScale></cfRule>'
        else:
            w=worth(v.strip().strip('"'));f=plain(w[0]) if w else FIELD.sub(lambda m:'$'+column(part['cols'].get(m[1].strip().casefold(),0))+str(first),v.strip()) if '[' in v else '"'+v.strip().strip('"').replace('"','')+'"';sign={'<':'<','>':'>','=':'=','<=':'<=','>=':'>=','<>':'<>'}[op]
            body=f'<cfRule type="expression" dxfId="{dict(flag=1,good=2,warn=3)[kind]}" priority="{n}"><formula>{esc(f"AND(${column(k)}{first}<>{chr(34)*2},${column(k)}{first}{sign}{f})")}</formula></cfRule>'
        out.append(f'<conditionalFormatting sqref="{area}">{body}</conditionalFormatting>')
    if end-first>=3:out.append(f'<conditionalFormatting sqref="A{first}:{column(wide-1)}{end}"><cfRule type="expression" dxfId="0" priority="{n+1}"><formula>MOD(ROW()-{first},2)=1</formula></cfRule></conditionalFormatting>')
    return ''.join(out)
def layout(part):
    """Where the table of a sheet stands: its title line, its rows and the rows that stay empty for him."""
    rows=grid('\n'.join(part['text']).strip('\n'));full=lambda r:[c for c in r if c]
    heads=[n for n,r in enumerate(rows) if len(full(r))>1 and not any(worth(c) or c.startswith('=') for c in r)]
    # Lines such as "Bill to: Sara" may stand above the table. Its real head has the names that the formulas use.
    used={m[1].strip().casefold() for m in FIELD.finditer('\n'.join(part['text']))};t=max(heads,key=lambda n:(len(used&{c.strip().casefold() for c in rows[n]}),-n),default=None)
    def label(rows,first):
        for n,r in enumerate(rows,first):
            k=next((k for k in range(len(r)-1,-1,-1) if r[k]),0);name=next((c for c in r[:k] if c and not c.startswith('=')),'')
            if name:part['named'][name.strip(' :').casefold()]=(k,n)
    part['named']={};label([r if len(full(r))==2 else [] for r in rows[:t]],1)
    if t is None:raise ValueError('The table needs a line with the names of its columns first, such as Item, Category, Cost.')
    end=t+1
    while end<len(rows) and full(rows[end]):end+=1
    data,last=rows[t+1:end],None
    # An invoice: Subtotal, tax and total are sums below the items, not more items. The empty rows belong above them.
    cut=next((n for n,r in enumerate(data) if any(re.match(r'(?:\w+ ){0,2}(?:sub|net) ?-?total\b',c.strip(),re.I) for c in r[:-1])
        or n<len(data)-1 and re.match(r'(?:total|sum)\b',r[0].strip(),re.I) and any(re.match(r'=\s*SUM\(\s*\[',c,re.I) for c in r)),len(data));sums=data[cut:];data=data[:cut]
    if data and re.match(r'(?:grand )?(?:total|sum)\b',data[-1][0],re.I):last=data.pop()
    while data and not full(data[-1]):data.pop()
    head=[c.strip() for c in rows[t]];label(sums+rows[end:],t+2+len(data)+part['empty']+bool(last or part['totals']));part.update(rows=rows,title=t,data=data,last=last,after=sums+rows[end:],head=head,first=t+2,end=t+1+len(data)+part['empty'],cols={h.casefold():n for n,h in enumerate(head) if h})
def compose(part,parts):
    """The rows with real cells in every formula, and the drop downs, totals, small sums and charts he asked for."""
    head,cols,first,end=part['head'],part['cols'],part['first'],part['end']
    def col(name,where=part):
        said=name.strip().casefold();k=where['cols'].get(said)
        if k is None and '.' in said:k=where['cols'].get(said.rpartition('.')[2].strip())      # "Plan.Subject" on the sheet Plan itself
        if k is None:
            # "Weight" for the column "Weight (kg)"
            near=[n for h,n in where['cols'].items() if re.sub(r'\s*[(/].*$','',h)==said or h.startswith(said+' ')]
            k=near[0] if len(near)==1 else None
        if k is None:raise ValueError('There is no column "'+name.strip()+'"'+(' in '+where['name'] if where is not part else '')+'. The columns are: '+', '.join(h for h in where['head'] if h)+'.')
        return k
    def area(name):
        where,_,c=name.rpartition('!') if '!' in name else name.rpartition('.') if name.casefold() not in cols else ('','',name)
        other=next((p for p in parts if p['name'].casefold()==where.strip(" '").casefold()),None) if where else part
        if other is not None and c.strip().casefold() not in other.get('cols',{}) and (one:=named([other],c,part)):return one[2]
        if other is None or 'cols' not in other:
            fits=[p for p in parts if c.strip().casefold() in p.get('cols',{})]
            if len(fits)!=1:raise ValueError('There is no sheet "'+where+'" with a table.')
            other=fits[0]
        k=column(col(c,other));return ("'"+other['name']+"'!" if other is not part else '')+f"${k}${other['first']}:${k}${max(other['first'],other['end'])}"
    def real(cell,row,own=''):
        """[Cost] is the cell of this row, [Cost above] everything above it. In a total, or from another sheet, it is the whole column."""
        if not cell.startswith('='):return cell
        def spot(m):
            n=m[1].strip().casefold()
            if n==own or row is not None and n in cols:return m[0]
            return ('$'+column(part['named'][n][0])+'$'+str(part['named'][n][1])) if n in part['named'] else m[0]
        cell=FIELD.sub(spot,cell)
        def above(m):
            if row is None:return area(m[1])      # below the items: all of them
            if row<=first:raise ValueError('['+m[1]+' above] needs a row with something above it.')
            k=column(col(m[1]));return f'{k}{first}:{k}{row-1}'
        cell=re.sub(r'\[([^\[\]]{1,60}?) above\]',above,cell,flags=re.I)
        return FIELD.sub(lambda m:area(m[1]) if row is None or '!' in m[1] or '.' in m[1] and m[1].casefold() not in cols else column(col(m[1]))+str(row),cell)
    out=[[real(c,None) for c in x] for x in part['rows'][:part['title']+1]];same={}
    for n,x in enumerate(part['data']):
        x=x+['']*(len(head)-len(x));out.append([real(c,first+n) for c in x])
        for k,c in enumerate(x):
            if c.startswith('=') and FIELD.search(c):same.setdefault(k,c)
    for n in range(part['empty']):out.append([real(same.get(k,''),first+len(part['data'])+n) for k in range(len(head))])
    totals=[col(c) for c in part['totals']]
    if part['last'] or totals:
        line=[real(c,None) for c in part['last'] or []]+['']*(len(head)-len(part['last'] or []))
        line[0]=line[0] or 'Total'
        for k in totals:line[k]='=SUM('+area(head[k])+')'
        out.append(line)
    for x in part['after']:
        own=next((c.strip(' :').casefold() for c in x if c and not c.startswith('=')),'');out.append([real(c,None,own) for c in x])
    choices={}
    for name,l in part['lists']:k=col(name);choices[k]=l;part['drops'].append((f'{column(k)}{first}:{column(k)}{max(first,end)}',l))
    at=max(len(head),max(map(len,out)))+1;line=part['title'];made={}
    def cell(x,y,v):
        while len(out)<=y:out.append([])
        out[y]+=['']*(x+1-len(out[y]));out[y][x]=v
    for kind,value,by,title in part['wishes']:
        b=col(by);count=value.strip().casefold() in ('count','number','how many','rows','entries') and value.strip().casefold() not in cols;v=None if count else col(value);names=[x[b] if b<len(x) else '' for x in part['data']];title=title or value.strip()[:1].upper()+value.strip()[1:]+' by '+head[b]
        blank=not any(names) and part['empty']      # an empty table he fills in: the chart looks at the rows themselves
        if b not in choices and not count and (len(set(names))==len(names) and names and not part['empty'] or blank):part['charts'].append((kind,title,f'{column(b)}{first}:{column(b)}{end}',f'{column(v)}{first}:{column(v)}{end}'));continue
        if (b,v) not in made:
            # The same category comes several times, so a small table beside the big one adds it up.
            l=choices.get(b) or list(dict.fromkeys(n for n in names if n))
            if not l:raise ValueError('There is nothing in '+head[b]+' yet. Give it a drop down or example rows first.')
            cell(at,line,head[b]);cell(at+1,line,'Count' if count else head[v])
            for k,n in enumerate(l,1):y=line+k;cell(at,y,n);cell(at+1,y,f'=COUNTIF({area(head[b])},{column(at)}{y+1})' if count else f'=SUMIF({area(head[b])},{column(at)}{y+1},{area(head[v])})')
            made[(b,v)]=(f'{column(at)}{line+2}:{column(at)}{line+1+len(l)}',f'{column(at+1)}{line+2}:{column(at+1)}{line+1+len(l)}');at+=3
        part['charts'].append((kind,title,*made[(b,v)]))
    part['text']=['\t'.join(x) for x in out]
def sheets(text):
    """The parts of a workbook: every sheet with its rows, drop downs and charts."""
    new=lambda name:dict(name=name,text=[],drops=[],charts=[],empty=0,totals=[],lists=[],wishes=[],kpis=[],marks=[],forms={},away=[],got=[],wants=[],skipped=[])
    out=[new('')]
    for line in text.replace('\r','').split('\n'):
        # "format: Jan = euro, Feb = euro" are two orders in one line.
        if re.match(r'\s*format\s*:.*=.*=',line,re.I) and '\t' not in line:
            many=[EXTRA.fullmatch('format: '+x.strip()) for x in re.sub(r'^\s*format\s*:','',line,flags=re.I).split(',') if x.strip()]
            if all(many):out[-1]['wants']+=[(m[12].strip().casefold(),KINDS_OF[m[13].casefold()]) for m in many];continue
        if '\t' not in line and not line.lstrip().startswith('|') and (m:=EXTRA.fullmatch(line)):
            p=out[-1]
            if m[1]:p['kpis'].append((m[2],m[3],m[4]))
            elif m[5]:p['marks']+=[(m[5].casefold(),c,'','') for c in m[6].split(',') if c.strip()]
            elif m[7]:p['marks'].append((m[7].casefold(),m[8],m[9],m[10]))
            else:p['wants']+=[(c.strip().casefold(),KINDS_OF[m[13].casefold()]) for c in m[12].split(',') if c.strip()]
            continue
        m=ORDER.fullmatch(line)
        if not m and (m:=NAMED.fullmatch(line)):
            if m[1]:out[-1]['empty']=min(500,int(m[2]))
            elif m[3]:out[-1]['totals']+=[c.strip(' []') for c in m[4].split(',') if c.strip(' []')]
            elif m[5]:
                l=[c.strip().strip('"') for c in m[7].split(',') if c.strip()]
                if not l or len(','.join(l))>250:raise ValueError('A drop down needs one to about twenty short choices.')
                out[-1]['lists'].append((m[6].strip(),l))
            else:out[-1]['wishes'].append(((m[9] or 'column').lower(),m[10],m[11],(m[12] or '').strip(' "')))
            continue
        if not m:
            if re.match(r'\s*(?:bars|flag|good|warn|scale|format)\s*:',line,re.I) and '\t' not in line:out[-1]['skipped'].append(line.strip()[:60]);continue
            if re.match(r'\s*(?:drop ?down|chart|sheet|empty|total|kpi|bars|flag|good|warn|scale|format)\s*:',line,re.I) and '\t' not in line:raise ValueError('I do not understand "'+line.strip()[:80]+'". Write "sheet: Name", "empty: 20", "total: Cost", "dropdown: Category = Food, Rent, Other", "chart: pie Cost by Category", "kpi: Spent = SUM([Costs.Amount])", "bars: Cost", "flag: Left < 0", "good: Status = Paid" or "format: Share = percent".')
            out[-1]['text'].append(line)
        elif m[1]:
            name=re.sub(r'[\[\]:*?/\\\']','',m[2]).strip()[:31] or 'Sheet'
            if not any(l.strip() for l in out[-1]['text']) and not out[-1]['kpis']:out.pop()
            if name.casefold() in [x['name'].casefold() for x in out]:raise ValueError('Two sheets are called "'+name+'".')
            out.append(new(name))
        elif m[3]:
            choices=[c.strip().strip('"') for c in m[5].split(',') if c.strip()]
            if not choices or len(','.join(choices))>250:raise ValueError('A drop down needs one to about twenty short choices.')
            out[-1]['drops'].append((m[4].upper(),choices))
        else:out[-1]['charts'].append((m[7].lower(),m[8].strip(' ,|"') or 'Chart',m[9].upper(),m[10].upper()))
    for n,x in enumerate(out,1):x['name']=x['name'] or 'Sheet'+str(n)
    for p in out:
        # Only a title, cards and charts: that is a dashboard.
        p['board']=bool(p['kpis']) and not any('\t' in l or l.count('|')>1 for l in p['text'])
    # Number cards below a table: they get the sheet of their own that they need.
    for p in [p for p in out if p['kpis'] and not p['board']]:
        home=next((b for b in out if b['board']),None)
        if not home:home=new(next(n for n in ('Dashboard','Overview','Numbers','Cards') if n.casefold() not in [x['name'].casefold() for x in out]));home['board']=True;home['text']=['# '+home['name']];out.insert(0,home)
        home['kpis']+=p['kpis'];p['kpis']=[]
    boards=[p for p in out if p['board']]
    easy=[p for p in out if not p['board'] and (p['empty'] or p['marks'] or p['wants'] or boards or p['totals'] or p['lists'] or p['wishes'] or any(l.startswith('=') or '\t=' in l or '|' in l for l in p['text']) and FIELD.search('\n'.join(p['text'])))]
    for p in out:
        if p in easy:
            try:layout(p)
            except ValueError:
                # Only names with a number beside them, such as assumptions: that is a fine sheet without a head.
                if any(p[k] for k in ('empty','marks','wants','totals','lists','wishes')) or not any(len(c)>1 and c[0].strip() and worth(c[1].strip()) for c in (l.split('\t') for l in p['text'])):raise
                easy.remove(p)
        elif easy and not p['board']:
            # A formula of another sheet may point to this table too.
            try:layout(p)
            except ValueError:pass
    for p in easy:
        for name,kind in p['wants']:
            k=next((i for h,i in p['cols'].items() if h==name or re.sub(r'\s*[(/].*$','',h)==name),None)
            if k is None and name in p['named']:continue      # one cell shows its own kind
            if k is None and '.' in name:k=p['cols'].get(name.rpartition('.')[2].strip())
            if k is None:p['skipped'].append('format: '+name);continue
            p['forms'][k]=kind
    for p in boards:board(p,out)
    for p in easy:p['before']=len(p['charts']);compose(p,out)
    return out
FORMATS=['General','0.00','#,##0.00','0%','"€"#,##0.00','"$"#,##0.00','"£"#,##0.00'];SIGNS={'€':4,'$':5,'£':6,'%':3}
def serial(x):
    """2027-01-31 as the number Excel uses for a day, or None."""
    from datetime import date
    try:return (date.fromisoformat(x)-date(1899,12,30)).days
    except ValueError:return None
def page(part):
    """One sheet: its XML and what it adds up to."""
    if part['board']:return board_page(part),[[]],12,[],None
    rows=grid('\n'.join(part['text']).strip('\n'))
    if len(rows)>2000 or max(map(len,rows))>60:raise ValueError('That table is too big for one file.')
    rows=[[re.sub(r'\{\s*r\s*([+-]\s*\d+)?\s*\}',lambda m:str(n+int((m[1] or '0').replace(' ',''))),c) if c.startswith('=') else c for c in r] for n,r in enumerate(rows,1)]
    for n,r in enumerate(rows,1):
        for c,x in enumerate(r):
            # A made up name such as "Amounts" shows #NAME? in Excel.
            if x.startswith('=') and (odd:=[w for w in re.findall(r"(?<![\w.!'$])([A-Za-z_][\w.]*)(?![\w.!(']|\s*\()",re.sub(r'"[^"]*"|\'[^\']*\'!|\b\w+!',' ',x[1:])) if not re.fullmatch(r'[A-Za-z]{1,3}\d{1,7}|[A-Za-z]{1,3}|TRUE|FALSE',w,re.I)]):raise ValueError(f'{column(c)}{n} uses the name "{odd[0]}", and nothing is called that. Write the cells themselves, like B$5:B$40.')
    rows,sheet=calculated(rows)
    for kind,name,names,numbers in part['charts']:
        for area,what in ((names,'names'),(numbers,'numbers')):
            p=re.fullmatch(r'([A-Z]+)(\d+)(?::([A-Z]+)(\d+))?',area);cells=[sheet.raw(x,y) for y in range(int(p[2]),int(p[4] or p[2])+1) for x in range(number(p[1]),number(p[3] or p[1])+1)]
            if not any(cells) and not part.get('empty'):raise ValueError(f'The chart "{name}" takes its {what} from {area}, and nothing stands there.')
            if what=='numbers' and (wrong:=next((x for x in cells if x and not worth(x) and not x.startswith('=')),'')):raise ValueError(f'The chart "{name}" takes its numbers from {area}, and there stands "{wrong[:30]}". Begin below the title line.')
    full=lambda r:[c for c in r if c]
    # The title line of the table is the first one with several words beside each other. What stands alone above it is a heading or a hint.
    title=next((n for n,r in enumerate(rows,1) if len(full(r))>1 and not any(worth(c) or c.startswith('=') for c in r)),0) if len(rows)>1 else 0
    if not title and len(rows)>1 and len(rows[0])==1 and full(rows[0]) and not worth(rows[0][0]) and not rows[0][0].startswith('='):title=1
    wide=max(map(len,rows));width=[0]*wide;out=[];totals=[];money=[0]*wide
    for r in rows[title:]:
        for c,x in enumerate(r):
            if v:=worth(x):money[c]=money[c] or SIGNS.get(v[1]) or ('.' in x)
    for c,kind in part['forms'].items():
        if c<wide and kind!=7:money[c]=kind
    for n,r in enumerate(rows,1):
        cells='';waiting=any(c.startswith('=') for c in r) and not any(c and not c.startswith('=') for c in r);last=n==len(rows) and n>2 and any(c.startswith('=') for c in r);alone=len(full(r))==1 and n!=title and not full(r)[0].startswith('=')
        for c,x in enumerate(r):
            if not x:
                # A row he fills in later: what he types gets the money sign by itself.
                if waiting and n>title and money[c]:cells+=f'<c r="{column(c)}{n}" s="{2+int(money[c])}"/>'
                continue
            if x.startswith('='):
                v=sheet.work(c,n);kind=money[c] or max((int(money[number(m[1])]) for m in CELL.finditer(x) if number(m[1])<wide),default=0) or (1 if isinstance(v,float) and v!=int(v) else 0)
                money[c]=money[c] or kind;shown=f'{v:.2f}' if v is not None else ''
                if (last or re.match(r'total|sum',r[0],re.I)) and v is not None:totals.append(f'{column(c)}{n} is {shown.removesuffix(".00")}')
                cells+=f'<c r="{column(c)}{n}" s="{17+int(kind) if waiting and not v else 2+int(kind)+7*last}"><f>{esc(x[1:])}</f>'+(f'<v>{plain(v)}</v>' if v is not None else '')+'</c>'
            elif day:=re.fullmatch(r'(\d{4})-(\d\d)-(\d\d)',x) and serial(x):shown=x;cells+=f'<c r="{column(c)}{n}" s="24"><v>{day}</v></c>'
            elif v:=worth(x):shown=x;cells+=f'<c r="{column(c)}{n}" s="{2+int(money[c])+7*last}"><v>{plain(v[0])}</v></c>'
            else:
                m=re.match(r'(#{1,3}) +(.+)',x);words_=bare(m[2] if m else x).lstrip('#').strip() if m or re.fullmatch(r'#+',x) else bare(x);shown='' if alone else words_
                cells+=f'<c r="{column(c)}{n}" s="{1 if n==title else 16 if m and len(m[1])==1 else 9 if m or last else 35 if len(full(r))>1 else 0}" t="inlineStr"><is><t xml:space="preserve">{esc(words_)}</t></is></c>'
            width[c]=max(width[c],len(shown))
        out.append(f'<row r="{n}">{cells}</row>')
    cols=''.join(f'<col min="{i}" max="{i}" width="{min(60,max(11,w+4))}" customWidth="1"/>' for i,w in enumerate(width,1))
    view='<sheetViews><sheetView workbookViewId="0">'+(f'<pane ySplit="{title}" topLeftCell="A{title+1}" activePane="bottomLeft" state="frozen"/>' if 0<title<12 else '')+'</sheetView></sheetViews>'
    drops=''.join(f'<dataValidation type="list" allowBlank="1" showErrorMessage="1" sqref="{area}"><formula1>"{esc(",".join(l).replace(chr(34),""))}"</formula1></dataValidation>' for area,l in part['drops'])
    drops=f'<dataValidations count="{len(part["drops"])}">{drops}</dataValidations>' if drops else ''
    # Filter buttons, stripes and a page that prints on one width.
    table='cols' in part and part['end']-part['first']>=4;filter_=f'<autoFilter ref="A{title}:{column(len(part["head"])-1)}{part["end"]}"/>' if table and title else ''
    away={part.get('before',0)+k for k,_ in part['away']};stay=[c for k,c in enumerate(part['charts']) if k not in away]
    for k,b in part['away']:b['got'].append((*part['charts'][part['before']+k],part['name']))
    return HEAD+f'<worksheet xmlns="{X}" xmlns:r="{R}"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>{view}<cols>{cols}</cols><sheetData>{"".join(out)}</sheetData>{filter_}{rules(part)}{drops}<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/><pageSetup paperSize="9" orientation="landscape" fitToHeight="0"/>'+('<drawing r:id="rId1"/>' if stay else '')+'</worksheet>',rows,wide,totals,sheet
C='http://schemas.openxmlformats.org/drawingml/2006/chart';SD='http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing'
TINTS=('E8703A','8FB339','3C4F4B','C9A227','A5A5A5','8C3B1F','5F8A7D','D9A08A','6B6B6B','B7C98B')
def chart(kind,title,names,numbers,name):
    """One chart that follows its cells."""
    at=lambda a:esc("'"+name+"'!"+':'.join('$'+re.sub(r'(\d)',r'$\1',p,count=1) for p in a.split(':')));round_=kind in ('pie','doughnut');fill=lambda t:f'<a:solidFill><a:srgbClr val="{t}"/></a:solidFill>'
    a,b=(re.fullmatch(r'([A-Z]+)(\d+)(?::([A-Z]+)(\d+))?',x) for x in (names,numbers));count=abs(int(b[4] or b[2])-int(b[2]))+abs(number(b[3] or b[1])-number(b[1]))+1
    points=''.join(f'<c:dPt><c:idx val="{i}"/><c:bubble3D val="0"/><c:spPr>{fill(TINTS[i%len(TINTS)])}</c:spPr></c:dPt>' for i in range(min(count,40))) if round_ else ''
    labels='<c:dLbls><c:showLegendKey val="0"/><c:showVal val="0"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="1"/><c:showBubbleSize val="0"/></c:dLbls>' if round_ else ''
    shape=f'<c:spPr><a:ln w="28575">{fill(TINTS[0])}</a:ln></c:spPr>' if kind=='line' else '' if round_ else f'<c:spPr>{fill(TINTS[0])}</c:spPr><c:invertIfNegative val="0"/>'
    ser=f'<c:ser><c:idx val="0"/><c:order val="0"/><c:tx><c:v>{esc(title)}</c:v></c:tx>{shape}{points}{labels}<c:cat><c:strRef><c:f>{at(names)}</c:f></c:strRef></c:cat><c:val><c:numRef><c:f>{at(numbers)}</c:f></c:numRef></c:val></c:ser>'
    axes='<c:axId val="11"/><c:axId val="12"/>';flat=kind=='bar'
    body={'pie':f'<c:pieChart><c:varyColors val="1"/>{ser}<c:firstSliceAng val="0"/></c:pieChart>','doughnut':f'<c:doughnutChart><c:varyColors val="1"/>{ser}<c:firstSliceAng val="0"/><c:holeSize val="58"/></c:doughnutChart>','line':f'<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>{ser}<c:marker val="1"/>{axes}</c:lineChart>'}.get(kind) or f'<c:barChart><c:barDir val="{"bar" if flat else "col"}"/><c:grouping val="clustered"/><c:varyColors val="0"/>{ser}<c:gapWidth val="60"/>{axes}</c:barChart>'
    if not round_:body+=f'<c:catAx><c:axId val="11"/><c:scaling><c:orientation val="{"maxMin" if flat else "minMax"}"/></c:scaling><c:delete val="0"/><c:axPos val="{"l" if flat else "b"}"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:crossAx val="12"/></c:catAx><c:valAx><c:axId val="12"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="{"b" if flat else "l"}"/><c:majorGridlines><c:spPr><a:ln w="6350">{fill("E3E3E3")}</a:ln></c:spPr></c:majorGridlines><c:numFmt formatCode="General" sourceLinked="1"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:crossAx val="11"/></c:valAx>'
    head=f'<c:title><c:tx><c:rich><a:bodyPr/><a:p><a:pPr><a:defRPr sz="1300" b="1"/></a:pPr><a:r><a:rPr lang="en-US" sz="1300" b="1"/><a:t>{esc(title)}</a:t></a:r></a:p></c:rich></c:tx><c:overlay val="0"/></c:title>'
    return HEAD+f'<c:chartSpace xmlns:c="{C}" xmlns:a="{A}" xmlns:r="{R}"><c:chart>{head}<c:autoTitleDeleted val="0"/><c:plotArea><c:layout/>{body}</c:plotArea>'+('<c:legend><c:legendPos val="r"/><c:overlay val="0"/></c:legend>' if round_ else '')+'<c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/></c:chart></c:chartSpace>'
def drawing(ids,wide,below=None):
    """Where the charts lie: beside the table, below each other. On a dashboard two beside each other, below the cards."""
    spot=lambda k:(wide+1,1+k*17,wide+9,16+k*17) if below is None else ((k%2)*6,below+(k//2)*17,(k%2)*6+6,below+(k//2)*17+16)
    place=lambda k,i:f'<xdr:twoCellAnchor><xdr:from><xdr:col>{spot(k)[0]}</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{spot(k)[1]}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from><xdr:to><xdr:col>{spot(k)[2]}</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{spot(k)[3]}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to><xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="{k+2}" name="Chart {k+1}"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr><xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm><a:graphic><a:graphicData uri="{C}"><c:chart xmlns:c="{C}" r:id="rId{i}"/></a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>'
    return HEAD+f'<xdr:wsDr xmlns:xdr="{SD}" xmlns:a="{A}" xmlns:r="{R}">'+''.join(place(k,i) for k,i in enumerate(ids))+'</xdr:wsDr>'
def xlsx(text):
    parts=sheets(settings(text)[0]);names={p['name'].casefold() for p in parts};done={id(p):page(p) for p in sorted(parts,key=lambda p:p['board'])};done=[done[id(p)] for p in parts]
    if len(parts)>12 or sum(len(p['charts']) for p in parts)>12:raise ValueError('At most twelve sheets and twelve charts in one file.')
    for p,(_,rows,_,_,_) in zip(parts,done):
        for r in rows:
            for c in r:
                for m in re.finditer(r"(?:'([^']+)'|\b([A-Za-z_]\w*))!",c) if c.startswith('=') else ():
                    if (m[1] or m[2]).casefold() not in names:raise ValueError('A formula asks the sheet "'+(m[1] or m[2])+'", and there is none with that name.')
    files={};over=[('xl/workbook.xml','spreadsheetml.sheet.main'),('xl/styles.xml','spreadsheetml.styles')];made=0;said=[]
    for n,(p,(sheet_xml,rows,wide,totals,_)) in enumerate(zip(parts,done),1):
        files[f'xl/worksheets/sheet{n}.xml']=sheet_xml;over.append((f'xl/worksheets/sheet{n}.xml','spreadsheetml.worksheet'))
        away={p.get('before',0)+k for k,_ in p['away']};draws=p['got'] or [(*c,p['name']) for k,c in enumerate(p['charts']) if k not in away]
        if draws:
            ids=[]
            for k,(kind,title,a,b,at_) in enumerate(draws,1):
                made+=1;files[f'xl/charts/chart{made}.xml']=chart(kind,title,a,b,at_);over.append((f'xl/charts/chart{made}.xml','drawingml.chart'));ids.append(made)
            files[f'xl/drawings/drawing{n}.xml']=drawing(range(1,len(ids)+1),wide,p['below'] if p['board'] else None);over.append((f'xl/drawings/drawing{n}.xml','drawing'))
            files[f'xl/worksheets/_rels/sheet{n}.xml.rels']=rels(('drawing',f'../drawings/drawing{n}.xml'));files[f'xl/drawings/_rels/drawing{n}.xml.rels']=rels(*(('chart',f'../charts/chart{i}.xml') for i in ids))
        if p['board']:said.append(p['name']+f': a dashboard with {len(p["cards"])} cards and {len(draws)} charts');continue
        said.append((p['name']+': ' if len(parts)>1 else '')+f'{len(rows)} rows, {wide} columns'+(f', {len(p["drops"])} drop downs' if p['drops'] else '')+(f', {len(p["charts"])} charts' if p['charts'] else '')+('. '+', '.join(totals[:3]) if totals else ''))
    xf=lambda num,font,fill=0:f'<xf numFmtId="{num}" fontId="{font}" fillId="{fill}" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1"/>'
    ids=[0,2,4,9,170,171,172];card=lambda num,font:f'<xf numFmtId="{num}" fontId="{font}" fillId="3" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyAlignment="1"><alignment horizontal="left" vertical="center" indent="1"/></xf>'
    files['xl/styles.xml']=HEAD+f'<styleSheet xmlns="{X}"><numFmts count="10">'+''.join(f'<numFmt numFmtId="{170+i}" formatCode="{esc(f,{chr(34):"&quot;"})}"/>' for i,f in enumerate([*FORMATS[4:],*(f+';-'+f+';' for f in FORMATS)]))+'</numFmts><fonts count="8"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="18"/><color rgb="FF18211F"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font><font><sz val="11"/><color rgb="FF5B6864"/><name val="Calibri"/></font><font><b/><sz val="20"/><color rgb="FFD9622B"/><name val="Calibri"/></font><font><sz val="9"/><color rgb="FF5B6864"/><name val="Calibri"/></font><font><i/><sz val="11"/><color rgb="FF5B6864"/><name val="Calibri"/></font></fonts><fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF22302C"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFF1F4F0"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="36">'+xf(0,0)+xf(0,3,2)+''.join(xf(i,0) for i in ids)+''.join(xf(i,1) for i in ids)+xf(0,2)+''.join(xf(173+i,0) for i in range(7))+xf(14,0)+card(0,4)+''.join(card(i,5) for i in ids)+xf(0,7)+card(0,6)+'<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment horizontal="left" indent="1"/></xf>'+'</cellXfs><dxfs count="4">'+''.join(f'<dxf><font><color rgb="FF{a}"/></font><fill><patternFill><bgColor rgb="FF{b}"/></patternFill></fill></dxf>' for a,b in (('18211F','F6F8F5'),('9C1C0B','FBDDD5'),('235C36','D9EBD9'),('7A5200','FCEFC9')))+'</dxfs></styleSheet>'
    files['xl/workbook.xml']=HEAD+f'<workbook xmlns="{X}" xmlns:r="{R}"><sheets>'+''.join(f'<sheet name="{esc(p["name"])}" sheetId="{n}" r:id="rId{n}"/>' for n,p in enumerate(parts,1))+'</sheets><calcPr calcId="0" fullCalcOnLoad="1"/></workbook>'
    files['xl/_rels/workbook.xml.rels']=rels(*(('worksheet',f'worksheets/sheet{n}.xml') for n in range(1,len(parts)+1)),('styles','styles.xml'));files['_rels/.rels']=rels(('officeDocument','xl/workbook.xml'))
    files['[Content_Types].xml']=types('',over).replace('officedocument..','officedocument.')
    skipped=[x for p in parts for x in p['skipped']]
    return pack(files),'; '.join(said)+(' (Left out, because no column has that name or the word is unknown: '+'; '.join(skipped[:6])+'. The rest is complete.)' if skipped else '')

# Documents and presentations have their own designers.
def docx(text):
    import paper
    return paper.docx(text)
def pptx(text):
    import deck
    return deck.pptx(text)
MAKE={'.docx':docx,'.xlsx':xlsx,'.pptx':pptx}
def make(kind,text):
    """(the finished file, what is in it). Every part is read once, so a broken file is never saved."""
    text=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]','',text)
    data,said=MAKE[kind](text)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if name.endswith(('.xml','.rels')):xml.fromstring(z.read(name))
    return data,said
def read(path):
    """The words in such a file."""
    kind,out=path.suffix.casefold(),[]
    try:
        with zipfile.ZipFile(path) as z:
            part=lambda n:xml.fromstring(z.read(n)) if z.getinfo(n).file_size<30_000_000 else xml.Element('x')
            names=z.namelist();by=lambda n:int(re.search(r'(\d+)\.xml$',n)[1])
            if kind=='.docx':
                for p in part('word/document.xml').iter(f'{{{W}}}p'):out.append(''.join(t.text or '' for t in p.iter(f'{{{W}}}t')))
            elif kind=='.pptx':
                for i,n in enumerate(sorted((n for n in names if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)),key=by),1):
                    out.append(f'Slide {i}');out+=[''.join(t.text or '' for r in p.iter(f'{{{A}}}r') for t in r.iter(f'{{{A}}}t')) for p in part(n).iter(f'{{{A}}}p')]
            else:
                shared=[''.join(t.text or '' for t in s.iter(f'{{{X}}}t')) for s in part('xl/sharedStrings.xml').iter(f'{{{X}}}si')] if 'xl/sharedStrings.xml' in names else []
                for n in sorted((n for n in names if re.fullmatch(r'xl/worksheets/sheet\d+\.xml',n)),key=by)[:5]:
                    for row in part(n).iter(f'{{{X}}}row'):
                        cells=[]
                        for c in row.iter(f'{{{X}}}c'):
                            v,f=c.find(f'{{{X}}}v'),c.find(f'{{{X}}}f');t=''.join(x.text or '' for x in c.iter(f'{{{X}}}t')) or (v.text if v is not None else '') or ''
                            if c.get('t')=='s' and t.isdigit() and int(t)<len(shared):t=shared[int(t)]
                            if t or f is not None:cells.append(c.get('r','')+': '+t+(' (='+f.text+')' if f is not None and f.text else ''))
                        if cells:out.append('  '.join(cells))
                        if len(out)>400:break
    except (OSError,KeyError,zipfile.BadZipFile,xml.ParseError):raise ValueError('That file can not be read.') from None
    return '\n'.join(l for l in out if l.strip())

def as_csv(path):
    """The first sheet as comma separated lines, for calculating."""
    rows={}
    for line in read(path).split('\n'):
        for m in re.finditer(r'(?:^|  )([A-Z]{1,2})(\d+): (.*?)(?: \(=.*?\))?(?=  [A-Z]{1,2}\d+: |$)',line):
            if m[1] in rows.setdefault(int(m[2]),{}):break       # the next sheet begins
            rows[int(m[2])][m[1]]=m[3]
    if not rows:return ''
    wide=max(number(c) for r in rows.values() for c in r)+1;out=io.StringIO();w=csv.writer(out,lineterminator='\n')
    # Headings above the table would be taken for the names of the columns.
    start=next((n for n in sorted(rows) if len(rows[n])>1),min(rows))
    for n in sorted(rows):
        if n>=start:w.writerow([rows[n].get(column(k),'') for k in range(wide)])
    return out.getvalue()

# ---- A document that is open. The app itself does it, so no window, no cursor and no dialog is in the way.
PROG={'winword':'Word','excel':'Excel','powerpnt':'PowerPoint'}
OPS=('read','check','close','size','font','bold','italic','cell','add','replace','save')
SCRIPT=r"""$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::UTF8
$q=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($env:NYX_OFFICE))|ConvertFrom-Json;$v=[string]$q.value
function Say($o){[Console]::Write((ConvertTo-Json $o -Compress -Depth 4));exit}
try{$a=[Runtime.InteropServices.Marshal]::GetActiveObject($q.app+'.Application')}catch{Say @{failed='closed'}}
try{
$inv=[Globalization.CultureInfo]::InvariantCulture
if($q.app -eq 'Word'){$d=$a.ActiveDocument;$n=$d.Name;$s=$a.Selection;$r=if($s.Type -ge 2 -and $s.Text.Length -gt 1){$s.Range}else{$d.Content}
 switch($q.op){'size'{$r.Font.Size=[single]::Parse($v,$inv);$r.Font.SizeBi=$r.Font.Size;$o='The text has size '+$r.Font.Size.ToString($inv)+' now.'}'font'{$r.Font.Name=$v;$o='The text is in '+$r.Font.Name+' now.'}
 'bold'{$r.Font.Bold=[int]($v -ne 'off');$o='Bold is '+$(if($r.Font.Bold){'on'}else{'off'})+' now.'}'italic'{$r.Font.Italic=[int]($v -ne 'off');$o='Italic is '+$(if($r.Font.Italic){'on'}else{'off'})+' now.'}
 'add'{$d.Content.InsertAfter("`r"+($v -replace "`r?`n","`r"));$o='Added to the end.'}'replace'{$old,$new=$v -split ' => ',2;$hit=$d.Content.Find.Execute($old,$true,$false,$false,$false,$false,$true,0,$false,$new,2);if(-not $hit){Say @{failed='That text is not in the document.'}};$o='Replaced it.'}
 'read'{$o='Read it.';$t=$d.Content.Text -replace "`r","`n"}'save'{$o=''}'close'{}'check'{$o='Fine.'}default{Say @{failed='That is only for Excel.'}}}}
elseif($q.app -eq 'Excel'){$d=$a.ActiveWorkbook;$n=$d.Name;$w=$a.ActiveSheet;$r=$w.UsedRange;if($a.Selection.Count -gt 1){$r=$a.Selection}
 switch($q.op){'check'{$o='Fine.';$l=@();foreach($z in $d.Worksheets){foreach($c in $z.UsedRange.Cells){if($l.Count -lt 8 -and $c.Text -match '^#(NAME|REF|VALUE|DIV|N/A|NUM|NULL)'){$l+=$z.Name+' '+$c.Address($false,$false)+' '+$c.Text}}};if($v -eq 'fresh'){$d.Saved=$true};$t=$l -join ', '}
 'cell'{$at,$new=$v -split '=',2;$c=$w.Range($at.Trim());if($c.Count -ne 1){Say @{failed='Name one cell.'}};$c.Formula=$new.Trim();$o=$at.Trim()+' shows '+$c.Text+' now.'}
 'size'{$r.Font.Size=[double]::Parse($v,$inv);$o='The cells have size '+$r.Font.Size+' now.'}'font'{$r.Font.Name=$v;$o='The cells are in '+$r.Font.Name+' now.'}'bold'{$r.Font.Bold=($v -ne 'off');$o='Bold is '+$r.Font.Bold+' now.'}'italic'{$r.Font.Italic=($v -ne 'off');$o='Italic is '+$r.Font.Italic+' now.'}
 'read'{$o='Read it.';$l=@();$u=$w.UsedRange;for($i=1;$i -le [math]::Min(60,$u.Rows.Count);$i++){$z=@();for($j=1;$j -le [math]::Min(14,$u.Columns.Count);$j++){$c=$u.Cells.Item($i,$j);if($c.Text -ne ''){$z+=$c.Address($false,$false)+': '+$c.Text+$(if($c.HasFormula){' ('+$c.Formula+')'})}};if($z){$l+=$z -join '  '}};$t=$l -join "`n"}'save'{$o=''}'close'{}default{Say @{failed='Use cell for Excel.'}}}}
else{$d=$a.ActivePresentation;$n=$d.Name;$f=@();foreach($s in $d.Slides){foreach($h in $s.Shapes){if($h.HasTextFrame){$f+=,@($s.SlideIndex,$h)}}}
 switch($q.op){'read'{$o='Read it.';$t=($f|%{'Slide '+$_[0]+': '+$_[1].TextFrame.TextRange.Text -replace "`r"," / "}) -join "`n";$t=[string]$d.Slides.Count+" slides`n"+$t}
 'size'{foreach($x in $f){if($x[1].Name -notlike 'Title*' -and $x[1].TextFrame.HasText){$x[1].TextFrame.TextRange.Font.Size=[single]::Parse($v,$inv)}};$o='The text of every slide has size '+$v+' now. The titles stay.'}'font'{foreach($x in $f){$x[1].TextFrame.TextRange.Font.Name=$v};$o='Every slide is in '+$v+' now.'}'add'{$l=@($v -split "`r?`n"|%{$_.Trim()}|?{$_});$k=$d.Slides.Count;$n2=$d.Slides.AddSlide($k+1,$d.Slides.Item($k).CustomLayout);$h=@($n2.Shapes|?{$_.HasTextFrame});if($h.Count -lt 2){Say @{failed='This design has no place for a title and text.'}}
  $h[0].TextFrame.TextRange.Text=$l[0] -replace '^#+ *','';$h[1].TextFrame.TextRange.Text=(@($l|select -Skip 1)|%{$_ -replace '^[-*] *',''}) -join "`r";$w=@($d.Slides.Item($k).Shapes|?{$_.HasTextFrame});for($i=0;$i -lt 2 -and $i -lt $w.Count;$i++){$h[$i].TextFrame.TextRange.Font.Size=$w[$i].TextFrame.TextRange.Font.Size;$h[$i].TextFrame.TextRange.Font.Bold=$w[$i].TextFrame.TextRange.Font.Bold}
  $o='Slide '+$n2.SlideIndex+' is there: '+$h[0].TextFrame.TextRange.Text+'.'}
 'replace'{$old,$new=$v -split ' => ',2;$c=0;foreach($x in $f){$r=$x[1].TextFrame.TextRange.Replace($old,$new);if($r){$c++}};if(-not $c){Say @{failed='That text is on no slide.'}};$o='Replaced it on '+$c+' places.'}
 'save'{$o=''}'close'{}'check'{$o='Fine.'}default{Say @{failed='That does not work on slides.'}}}}
if($q.op -eq 'close'){$n=[string]$q.value;$d=@($(if($q.app -eq 'Word'){$a.Documents}elseif($q.app -eq 'Excel'){$a.Workbooks}else{$a.Presentations})|?{$_.FullName -eq $n -or $_.Name -eq [IO.Path]::GetFileName($n)})[0];if(-not $d){Say @{failed='gone'}};if(-not $d.Saved){Say @{failed='unsaved'}};if($q.app -eq 'Word'){$d.Close([ref]0)}elseif($q.app -eq 'Excel'){$d.Close($false)}else{$d.Close()};Say @{said='Closed.';name=$n}}
if($q.op -eq 'save'){if($d.Path){$d.Save()}else{if(Test-Path -LiteralPath $v){Say @{failed='There is already a file with that name.'}};if($q.app -eq 'Word'){$d.SaveAs2($v,16)}elseif($q.app -eq 'Excel'){$d.SaveAs($v,51)}else{$d.SaveAs($v,24)}};$o='Saved as '+$d.Name+'.';if(-not $d.Saved){Say @{failed='It is not saved.'}}}
Say @{said=$o;text=[string]$t;name=[string]$n}
}catch{Say @{failed='busy';why=[string]$_.Exception.Message}}"""
def ask(app,op,value='',seconds=20):
    """One small change, or a look at what is really in the document."""
    import base64
    exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:r=subprocess.run([str(exe),'-NoProfile','-NonInteractive','-Command',SCRIPT],env={**os.environ,'NYX_OFFICE':base64.b64encode(json.dumps(dict(app=app,op=op,value=value)).encode()).decode()},capture_output=True,timeout=seconds,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));out=json.loads(r.stdout.decode('utf8'))
    except (OSError,ValueError,subprocess.SubprocessError):raise ValueError(app+' does not answer. A question of it may stand in front: look at the window.') from None
    if out.get('failed'):raise ValueError({'closed':'No document is open in '+app+'.','busy':app+' refused that. A question of it may stand in front: look at the window.','gone':'It is not open in '+app+'.'}.get(out['failed'],out['failed']))
    return out
