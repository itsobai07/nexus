"""Presentations and documents that look made by a designer: NYX writes simple lines, this file gives them a layout, charts, number cards, tables, steps, notes and sources.
Everything is drawn as real PowerPoint and Word objects, so he can change every word and every number of a chart afterwards."""
import re,struct
from pathlib import Path
from xml.sax.saxutils import escape as esc
import office
from office import A,HEAD,P,R,W,bare,pack,rels,settings,types,words

# paper, night and the rest: background, words, quiet words, cards, and four accents
THEMES={'paper':('FFFFFF','18211F','5B6864','F1F4F0',('D9622B','3F7D4F','C9A227','7A4B32')),'night':('0D1413','F3F7F1','A5B4AC','1A2523',('FF8F4A','BAFB82','5FC9B5','F0C04A')),
 'forest':('F7F8F3','16281F','56685D','E6ECDF',('2F6B4A','B5651D','8FA63A','5C7F73')),'sand':('FBF6EC','2C221A','75665A','F0E6D4',('A8441F','5F7336','C98F2B','6E5A4A')),'steel':('FFFFFF','1E2426','5D686C','EEF1F2',('37474B','E8703A','8FB339','A3AEB1')),'fire':('17100E','FBEFE8','C2A79B','291A16',('FF5A36','FFB84D','F6D9C6','D9402B'))}
WIDE,HIGH=12192000,6858000
DC='http://schemas.openxmlformats.org/drawingml/2006/chart';PIC='http://schemas.openxmlformats.org/drawingml/2006/picture'
NUMBER=re.compile(r'^\s*([€$£]?)\s*(-?\d[\d,]*(?:\.\d+)?)\s*(%|[a-zA-Z€$£]{0,12})\s*$')
def value(x):
    m=NUMBER.match(x) or re.match(r'^\s*[~≈]?\s*([€$£]?)\s*(-?\d[\d,]*(?:\.\d+)?)\s*(\D.{0,40})$',x)
    if not m:raise ValueError('"'+x.strip()[:30]+'" is no number for a chart. Write "Name = 12.5", or "Name = 12, 15, 19" for several lines.')
    return float(m[2].replace(',',''))
def chart_of(line,rows):
    """"chart: column Robots per year (2022, 2023)" and its rows "Asia = 380, 410"."""
    m=re.match(r'chart\s*:\s*(column|bar|line|area|pie|doughnut|donut)\s+(.*?)(?:\s*\(([^()]*[,;][^()]*)\))?\s*$',line,re.I)
    if not m:raise ValueError('Write a chart as "chart: column Its title", then one line for each bar: "Asia = 410".')
    names,sets=[],[]
    for r in rows:
        n,_,v=r.rpartition('=') if '=' in r else r.rpartition(':');vals=[value(x) for x in re.split(r'\s*[;|]\s*|,\s+',v.strip()) if x.strip()]
        names.append(n.strip(' -*•'));sets.append(vals)
    if len(names)<2:raise ValueError('The chart "'+m[2]+'" needs at least two lines such as "Asia = 410" below it.')
    n=max(map(len,sets));heads=[h.strip() for h in re.split(r'[,;]',m[3] or '') if h.strip()]
    if len(heads)!=n:heads=[m[2]] if n==1 else heads+[f'Series {i+1}' for i in range(len(heads),n)]
    kind={'donut':'doughnut'}.get(m[1].casefold(),m[1].casefold())
    return dict(kind=kind,title=m[2].strip(' :'),names=names[:24],series=[(h,[s[i] if i<len(s) else 0 for s in sets][:24]) for i,h in enumerate(heads[:n])])
def chart_xml(c,look,book=True):
    """A chart with its own small table inside, so "Edit data" works."""
    bg,ink,soft,card,tints=look;fill=lambda t:f'<a:solidFill><a:srgbClr val="{t}"/></a:solidFill>';round_=c['kind'] in ('pie','doughnut');line=c['kind']=='line';flat=c['kind']=='bar';n=len(c['names'])
    font=lambda size,color,b=0:f'<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="{size}" b="{b}">{fill(color)}</a:defRPr></a:pPr><a:endParaRPr lang="en-US"/></a:p></c:txPr>'
    col=lambda k:chr(66+k);cache=lambda l:f'<c:ptCount val="{len(l)}"/>'+''.join(f'<c:pt idx="{i}"><c:v>{esc(str(x))}</c:v></c:pt>' for i,x in enumerate(l));plain=lambda v:int(v) if v==int(v) else v
    ser=''
    for k,(name,vals) in enumerate(c['series']):
        t=tints[k%len(tints)];one=len(c['series'])==1
        shape=f'<c:spPr><a:ln w="38100" cap="rnd">{fill(t)}<a:round/></a:ln></c:spPr><c:marker><c:symbol val="circle"/><c:size val="7"/><c:spPr>{fill(t)}<a:ln><a:noFill/></a:ln></c:spPr></c:marker>' if line else '' if round_ else f'<c:spPr>{fill(t)}</c:spPr>'+('' if c['kind']=='area' else '<c:invertIfNegative val="0"/>')
        # With one row of bars the largest one carries the color, the others step back.
        top=vals.index(max(vals)) if one and not round_ and not line and c['kind']!='area' and n>2 else None
        points=''.join(f'<c:dPt><c:idx val="{i}"/>'+('<c:bubble3D val="0"/>' if round_ else '<c:invertIfNegative val="0"/><c:bubble3D val="0"/>')+f'<c:spPr>{fill((tints+(soft,card))[i%6] if round_ else t if i==top else soft)}'+(f'<a:ln w="19050">{fill(bg)}</a:ln>' if round_ else '')+'</c:spPr></c:dPt>' for i in range(n)) if round_ or top is not None else ''
        show=round_ or one or len(c['series'])<3 and n<7;labels=f'<c:dLbls>{font(1200,ink if not round_ or c["kind"]=="doughnut" else ink,1)}'+('' if round_ or line else '<c:dLblPos val="outEnd"/>' if c['kind']!='area' else '')+('<c:dLblPos val="t"/>' if line else '<c:dLblPos val="outEnd"/>' if c['kind']=='pie' else '')+f'<c:showLegendKey val="0"/><c:showVal val="{int(not round_)}"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="{int(round_)}"/><c:showBubbleSize val="0"/></c:dLbls>' if show and c['kind']!='area' else ''
        ser+=f'<c:ser><c:idx val="{k}"/><c:order val="{k}"/><c:tx><c:strRef><c:f>Sheet1!${col(k)}$1</c:f><c:strCache>{cache([name])}</c:strCache></c:strRef></c:tx>{shape}{points}{labels}<c:cat><c:strRef><c:f>Sheet1!$A$2:$A${n+1}</c:f><c:strCache>{cache(c["names"])}</c:strCache></c:strRef></c:cat><c:val><c:numRef><c:f>Sheet1!${col(k)}$2:${col(k)}${n+1}</c:f><c:numCache><c:formatCode>General</c:formatCode>{cache([plain(v) for v in vals])}</c:numCache></c:numRef></c:val>'+('<c:smooth val="0"/>' if line else '')+'</c:ser>'
    ax='<c:axId val="11"/><c:axId val="12"/>'
    body={'pie':f'<c:pieChart><c:varyColors val="1"/>{ser}<c:firstSliceAng val="0"/></c:pieChart>','doughnut':f'<c:doughnutChart><c:varyColors val="1"/>{ser}<c:firstSliceAng val="0"/><c:holeSize val="62"/></c:doughnutChart>','line':f'<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>{ser}<c:marker val="1"/>{ax}</c:lineChart>','area':f'<c:areaChart><c:grouping val="standard"/><c:varyColors val="0"/>{ser}{ax}</c:areaChart>'}.get(c['kind']) or f'<c:barChart><c:barDir val="{"bar" if flat else "col"}"/><c:grouping val="clustered"/><c:varyColors val="0"/>{ser}<c:gapWidth val="{55 if len(c["series"])==1 else 70}"/>{ax}</c:barChart>'
    if not round_:
        hide=len(c['series'])==1 and not line and c['kind']!='area'
        body+=f'<c:catAx><c:axId val="11"/><c:scaling><c:orientation val="{"maxMin" if flat else "minMax"}"/></c:scaling><c:delete val="0"/><c:axPos val="{"l" if flat else "b"}"/><c:numFmt formatCode="General" sourceLinked="0"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="low"/><c:spPr><a:ln w="9525">{fill(soft)}</a:ln></c:spPr>{font(1200,ink)}<c:crossAx val="12"/></c:catAx><c:valAx><c:axId val="12"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="{int(hide)}"/><c:axPos val="{"b" if flat else "l"}"/>'+('' if hide else f'<c:majorGridlines><c:spPr><a:ln w="6350">{fill(card)}</a:ln></c:spPr></c:majorGridlines>')+f'<c:numFmt formatCode="#,##0.##" sourceLinked="0"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:spPr><a:ln><a:noFill/></a:ln></c:spPr>{font(1100,soft)}<c:crossAx val="11"/></c:valAx>'
    legend=f'<c:legend><c:legendPos val="{"r" if round_ else "b"}"/><c:overlay val="0"/>{font(1200,ink)}</c:legend>' if round_ or len(c['series'])>1 else ''
    title=f'<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="1400" b="1"/></a:pPr><a:r><a:rPr lang="en-US" sz="1400" b="1">{fill(ink)}</a:rPr><a:t>{esc(c["title"])}</a:t></a:r></a:p></c:rich></c:tx><c:overlay val="0"/></c:title>'
    return HEAD+f'<c:chartSpace xmlns:c="{DC}" xmlns:a="{A}" xmlns:r="{R}"><c:roundedCorners val="0"/><c:chart>{title}<c:autoTitleDeleted val="0"/><c:plotArea><c:layout/>{body}</c:plotArea>{legend}<c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/></c:chart><c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>'+('<c:externalData r:id="rId1"><c:autoUpdate val="0"/></c:externalData>' if book else '')+'</c:chartSpace>'
def book_of(c):
    """The little table behind a chart."""
    num=lambda v:f'{v:g}' if abs(v)<1e15 else str(v);cell=lambda a,x,s=False:f'<c r="{a}" t="inlineStr"><is><t>{esc(str(x))}</t></is></c>' if s else f'<c r="{a}"><v>{x!r}</v></c>'
    rows='<row r="1">'+cell('A1',c['title'][:60],True)+''.join(cell(f'{chr(66+k)}1',n,True) for k,(n,_) in enumerate(c['series']))+'</row>'+''.join(f'<row r="{i+2}">'+cell(f'A{i+2}',n,True)+''.join(cell(f'{chr(66+k)}{i+2}',v[i]) for k,(_,v) in enumerate(c['series']))+'</row>' for i,n in enumerate(c['names']))
    return pack({'[Content_Types].xml':types('spreadsheetml',[('xl/workbook.xml','sheet.main'),('xl/worksheets/sheet1.xml','worksheet')]),'_rels/.rels':rels(('officeDocument','xl/workbook.xml')),'xl/workbook.xml':HEAD+f'<workbook xmlns="{office.X}" xmlns:r="{R}"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>','xl/_rels/workbook.xml.rels':rels(('worksheet','worksheets/sheet1.xml')),'xl/worksheets/sheet1.xml':HEAD+f'<worksheet xmlns="{office.X}"><sheetData>{rows}</sheetData></worksheet>'})
def picture(path):
    """(bytes, ending, width, height) of one of his pictures."""
    import hands
    f=hands.place(path)
    if not f.is_file() or f.suffix.casefold() not in ('.png','.jpg','.jpeg') or f.stat().st_size>15_000_000:raise ValueError('image: takes a .png or .jpg of his folders, like NEXUS/Pictures/robot.png. "'+path[:60]+'" is none.')
    raw=f.read_bytes()
    if raw[:4]==b'\x89PNG':w,h=struct.unpack('>II',raw[16:24]);return raw,'png',w,h
    i=2
    while i<len(raw)-9:
        if raw[i]!=0xff:i+=1;continue
        if raw[i+1] in (0xc0,0xc1,0xc2):h,w=struct.unpack('>HH',raw[i+5:i+9]);return raw,'jpeg',w,h
        i+=2+struct.unpack('>H',raw[i+2:i+4])[0] if raw[i+1] not in (0xd8,0x01) and not 0xd0<=raw[i+1]<=0xd7 else 2
    raise ValueError('That picture can not be read: '+f.name)

ORDER=re.compile(r'(chart|big|quote|steps|image|note|notes|source|sources|section|left|right|theme|subtitle|kicker)\s*:\s*(.*)',re.I)
def slides_of(text):
    """[dict(title, blocks, note, source, kind)] and the theme."""
    theme='paper';out=[];column=''
    lines=text.replace('\r','').split('\n');i=0
    while i<len(lines):
        s=lines[i].strip();i+=1
        if not s or re.fullmatch(r'-{3,}|={3,}',s):column='' if s else column;continue
        if m:=re.match(r'#{1,3} +(.+)',s):out.append(dict(title=bare(m[1]),blocks=[],note='',source='',kind=''));column='';continue
        o=ORDER.fullmatch(s);what=o[1].casefold() if o else ''
        if what=='theme':
            if o[2].strip().casefold() not in THEMES:raise ValueError('theme is one of: '+', '.join(THEMES)+'.')
            theme=o[2].strip().casefold();continue
        if what=='section':out.append(dict(title=o[2].strip(),blocks=[],note='',source='',kind='section'));continue
        if not out:out.append(dict(title=bare(s),blocks=[],note='',source='',kind=''));continue
        now=out[-1];put=lambda kind,v:now['blocks'].append((kind,v,column))
        if what in ('note','notes'):now['note']+=('\n' if now['note'] else '')+o[2]
        elif what in ('source','sources'):now['source']+=('; ' if now['source'] else '')+o[2]
        elif what in ('subtitle','kicker'):put('text',[(False,o[2])])
        elif what in ('left','right'):
            column=what
            if o[2]:put('head',o[2])
        elif what=='big':
            v,_,t=o[2].partition('|');now['blocks'].append(('big',[(v.strip(),t.strip())],'')) if not now['blocks'] or now['blocks'][-1][0]!='big' else now['blocks'][-1][1].append((v.strip(),t.strip()))
        elif what=='steps':put('steps',[tuple(x.strip() for x in p.partition('|')[::2]) for p in re.split(r'\s*(?:>|→|;)\s*',o[2]) if p.strip()][:6])
        elif what=='image':put('image',o[2].strip())
        elif what=='chart':
            rows=[]
            while i<len(lines) and re.match(r'\s*[^#|=:]{1,60}?\s*[=:]\s*[€$£]?-?\d',lines[i]) and not ORDER.fullmatch(lines[i].strip()):rows.append(lines[i].strip());i+=1
            put('chart',chart_of(s,rows))
        elif what=='quote' or s.startswith('>'):put('quote',(o[2] if o else s[1:]).strip())
        elif s.startswith('|') and s.count('|')>1:
            row=[c.strip() for c in s.strip('|').split('|')]
            if re.fullmatch(r'[|\s:-]+',s):continue
            now['blocks'][-1][1].append(row) if now['blocks'] and now['blocks'][-1][0]=='table' else put('table',[row])
        else:
            deep=bool(re.match(r'(?:\t|  +)[-*•]',lines[i-1]));one=((2 if deep else 1) if re.match(r'(?:[-*•]|\d+[.)]) +',s) else 0,re.sub(r'^[-*•] +','',s))
            now['blocks'][-1][1].append(one) if now['blocks'] and now['blocks'][-1][0]=='text' and now['blocks'][-1][2]==column else put('text',[one])
    if not out:raise ValueError('That presentation would be empty. Start every slide with "# its title".')
    empty=[s['title'] for n,s in enumerate(out) if n and not s['blocks'] and s['kind']!='section']
    if empty:raise ValueError('These slides have a title and nothing else: '+', '.join(empty[:5])+'. Write lines with "- " below each title.')
    if len(out)>60:raise ValueError('At most 60 slides in one file.')
    return out,theme
def pptx(text):
    text,size,font=settings(text);slides,theme=slides_of(text);bg,ink,soft,card,tints=look=THEMES[theme];face=esc(font or 'Segoe UI');faceb=esc(font or 'Segoe UI Semibold')
    ns=f'xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}"';fill=lambda t:f'<a:solidFill><a:srgbClr val="{t}"/></a:solidFill>';files={};over=[];extra=[];charts=pics=0
    def run(t,pt,color,b=False,i=False):return f'<a:r><a:rPr lang="en-US" sz="{round(pt*100)}"{" b=chr(34)" if False else ""}{" i="+chr(34)+"1"+chr(34) if i else ""} dirty="0">{fill(color)}<a:latin typeface="{faceb if b else face}"/><a:cs typeface="{face}"/></a:rPr><a:t>{esc(t)}</a:t></a:r>'
    def para(t,pt,color,b=False,align='l',bullet=0,gap=0,space=100):
        mark=f'<a:buClr><a:srgbClr val="{tints[0]}"/></a:buClr><a:buFont typeface="Arial"/><a:buChar char="{"•" if bullet==1 else "–"}"/>' if bullet else '<a:buNone/>';left=bullet*285750
        return f'<a:p><a:pPr marL="{left}" indent="{-285750 if bullet else 0}" algn="{align}"><a:lnSpc><a:spcPct val="{space*1000}"/></a:lnSpc><a:spcBef><a:spcPts val="{round(gap*100)}"/></a:spcBef>{mark}</a:pPr>'+''.join(run(x,pt,color,b or bb,ii) for x,bb,ii in words(t))+'</a:p>'
    count=[10]
    def shape(x,y,w,h,paras='',back='',anchor='t',form='rect',inset=0,name='Text',ph='',line=''):
        count[0]+=1;x,y,w,h=map(round,(x,y,w,h))
        return f'<p:sp><p:nvSpPr><p:cNvPr id="{count[0]}" name="{name} {count[0]}"/><p:cNvSpPr/><p:nvPr>{ph}</p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="{form}"><a:avLst>'+('<a:gd name="adj" fmla="val 7000"/>' if form=='roundRect' else '')+f'</a:avLst></a:prstGeom>{fill(back) if back else "<a:noFill/>"}<a:ln>{fill(line) if line else "<a:noFill/>"}</a:ln></p:spPr><p:txBody><a:bodyPr wrap="square" lIns="{inset}" tIns="{inset}" rIns="{inset}" bIns="{inset}" anchor="{anchor}"><a:normAutofit/></a:bodyPr><a:lstStyle/>{paras or "<a:p><a:endParaRPr lang=" + chr(34) + "en-US" + chr(34) + "/></a:p>"}</p:txBody></p:sp>'
    title_ph='<p:ph type="title"/>'
    lines=lambda t,pt,w:max(1,-(-len(bare(t))*pt*6350*1.02//w))
    def fits(items,w,h,most=22,least=11):
        """The largest size at which the text has room."""
        for pt in range(int(most*2),int(least*2)-1,-1):
            pt/=2
            if sum(lines(t,pt*(.9 if b==2 else 1),w-b*285750)*pt*12700*1.22+pt*.62*12700 for b,t in items)<=h:return pt
        return least
    def block(kind,v,x,y,w,h,n):
        nonlocal charts,pics
        if kind=='text':
            pt=min(size or 99,fits(v,w,h,27 if sum(len(t) for _,t in v)<260 else 22));return shape(x,y,w,h,''.join(para(t,pt*(.9 if b==2 else 1),ink if b!=2 else soft,bullet=b,gap=pt*(.62 if k else 0)*(.5 if b==2 else 1),space=104) for k,(b,t) in enumerate(v)),name='Content')
        if kind=='head':return shape(x,y,w,h,para(v,20,tints[0],True),name='Heading')
        if kind=='quote':
            pt=fits([(0,v)],w-500000,h*.7,38,16);who='';m=re.match(r'(.+?)\s+(?:-|–|—)\s+([^-–—]{2,80})$',v)
            if m:v,who=m[1],m[2]
            return shape(x,y,60000,h,back=tints[0],name='Line')+shape(x+330000,y,w-330000,h,para(v.strip('"“”'),pt,ink,space=108)+(para(who,17,soft,gap=16) if who else ''),anchor='ctr',name='Quote')
        if kind=='big':
            k=len(v);gap=230000;cw=(w-gap*(k-1))/k;out=''
            for j,(num,t) in enumerate(v):
                pt=min(44,max(20,cw/12700/max(3,len(num))*1.55));out+=shape(x+j*(cw+gap),y,cw,h,back=card,form='roundRect',name='Card')+shape(x+j*(cw+gap),y,cw,h,para(num,pt,tints[0 if j%2==0 else 1],True)+para(t,fits([(0,t)],cw-400000,h*.42,16,10.5),soft,gap=4),anchor='ctr',inset=200000,name='Number')
            return out
        if kind=='steps':
            k=len(v);gap=260000;cw=(w-gap*(k-1))/k;y+=min(700000,max(0,h-3000000)/2);h=min(h,3300000);out=shape(x,y+330000,w,25400,back=soft,name='Line')
            for j,(a_,b_) in enumerate(v):
                X=x+j*(cw+gap);out+=shape(X,y,680000,680000,para(str(j+1),22,bg,True,'ctr'),back=tints[0],anchor='ctr',form='ellipse',name='Step')+shape(X,y+900000,cw,max(500000,h-900000),para(a_,fits([(0,a_)],cw,800000,26,12),ink,True)+(para(b_,fits([(0,b_)],cw,max(700000,h-1700000),18,10.5),soft,gap=7) if b_ else ''),name='Step text')
            return out
        if kind=='table':
            cols=max(map(len,v));rows=[r+['']*(cols-len(r)) for r in v][:16];weight=[min(34,max(6,max(len(bare(r[c])) for r in rows))) for c in range(cols)];total=sum(weight);ws=[round(w*k/total) for k in weight];pt=min(19 if cols<5 else 16,max(9.5,h/12700/len(rows)/2.3));rh=round(min(h/len(rows),pt*12700*3.1));count[0]+=1
            def cell(t,c,r):
                right=c and all(re.match(r'^[€$£]?\s*-?[\d.,]+\s*(?:%|[A-Za-z€²³/]{0,8})?$',bare(q[c]) or '0') for q in rows[1:]);edge=lambda s,t,wd=9525:f'<a:{s} w="{wd}">{fill(t)}</a:{s}>'
                return '<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>'+para(t,pt,ink if r else bg,not r or not c,'r' if right else 'l')+f'</a:txBody><a:tcPr marL="110000" marR="110000" marT="45000" marB="45000" anchor="ctr">'+'<a:lnL><a:noFill/></a:lnL><a:lnR><a:noFill/></a:lnR><a:lnT><a:noFill/></a:lnT>'+edge('lnB',card if r else tints[0])+(fill(tints[0]) if not r else fill(card) if r%2==0 else '<a:noFill/>')+'</a:tcPr></a:tc>'
            return f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{count[0]}" name="Table {count[0]}"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="{round(x)}" y="{round(y)}"/><a:ext cx="{sum(ws)}" cy="{rh*len(rows)}"/></p:xfrm><a:graphic><a:graphicData uri="{A.rsplit("/",1)[0]}/table"><a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>'.replace(A.rsplit('/',1)[0]+'/table','http://schemas.openxmlformats.org/drawingml/2006/table')+''.join(f'<a:gridCol w="{q}"/>' for q in ws)+'</a:tblGrid>'+''.join(f'<a:tr h="{rh}">'+''.join(cell(t,c,r) for c,t in enumerate(row))+'</a:tr>' for r,row in enumerate(rows))+'</a:tbl></a:graphicData></a:graphic></p:graphicFrame>'
        if kind=='chart':
            charts+=1;count[0]+=1;files[f'ppt/charts/chart{charts}.xml']=chart_xml(v,look);files[f'ppt/charts/_rels/chart{charts}.xml.rels']=rels(('package',f'../embeddings/sheet{charts}.xlsx'));files[f'ppt/embeddings/sheet{charts}.xlsx']=book_of(v);over.append((f'ppt/charts/chart{charts}.xml','chart'));links[n].append(('chart',f'../charts/chart{charts}.xml'))
            return f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{count[0]}" name="Chart {count[0]}" descr="{esc(v["title"],{chr(34):"&quot;"})}"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="{round(x)}" y="{round(y)}"/><a:ext cx="{round(w)}" cy="{round(h)}"/></p:xfrm><a:graphic><a:graphicData uri="{DC}"><c:chart xmlns:c="{DC}" r:id="rId{len(links[n])}"/></a:graphicData></a:graphic></p:graphicFrame>'
        raw,end,pw,ph_=picture(v);pics+=1;count[0]+=1;files[f'ppt/media/image{pics}.{end}']=raw;links[n].append(('image',f'../media/image{pics}.{end}'));z=min(w/pw,h/ph_);W_,H_=pw*z,ph_*z
        return f'<p:pic><p:nvPicPr><p:cNvPr id="{count[0]}" name="Picture {count[0]}" descr="{esc(Path(v).stem)}"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="rId{len(links[n])}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm><a:off x="{round(x+(w-W_)/2)}" y="{round(y+(h-H_)/2)}"/><a:ext cx="{round(W_)}" cy="{round(H_)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
    def flow(blocks,x,y,w,h,n):
        """Blocks below each other, each as high as it needs."""
        need={'head':.35,'big':1.25,'steps':1.6,'quote':1.3,'text':1.5,'table':1.9,'chart':3,'image':2.6};gap=230000
        want=[need[k] if k!='text' else .35+.3*sum(lines(t,16,w) for _,t in v) if len(blocks)>1 else 9 for k,v,_ in blocks]
        want=[.4+.36*len(v) if k=='table' and len(blocks)>1 else z for z,(k,v,_) in zip(want,blocks)];free=h-gap*(len(blocks)-1);fixed=sum(430000 for k,_,_ in blocks if k=='head');rest=[0 if b[0]=='head' else z for z,b in zip(want,blocks)];out='';at=y
        for z,(k,v,_) in zip(rest,blocks):
            bh=430000 if k=='head' else (free-fixed)*z/(sum(rest) or 1)
            if k=='big':bh=min(bh,1750000)
            out+=block(k,v,x,at,w,bh,n);at+=bh+(80000 if k=='head' else gap)
        return out
    L=760000;FULL=WIDE-2*L;links={};made=[]
    for n,s in enumerate(slides,1):
        links[n]=[('slideLayout','../slideLayouts/slideLayout1.xml')];blocks=s['blocks'];first=n==1 and all(k=='text' and not any(b for b,_ in v) for k,v,_ in blocks);inner=''
        if first or s['kind']=='section':
            sub=[t for k,v,_ in blocks if k=='text' for _,t in v];tp=min(size or 99,fits([(0,s['title'])],7300000,2300000,50 if first else 42,26))
            # A quiet drawing of rings on the right gives the first page its weight.
            back,front=(ink if theme in ('paper','forest','sand','steel') else card),(bg if theme in ('paper','forest','sand','steel') else ink)
            inner=shape(0,0,WIDE,HIGH,back=back,name='Ground')+''.join(shape(9500000-r,3429000-r,2*r,2*r,form='ellipse',name='Ring',line=tints[k%2]) for k,r in enumerate((900000,1500000,2150000,2850000)))+shape(9500000-330000,3429000-330000,660000,660000,back=tints[0],form='ellipse',name='Sun')+shape(L,1500000,7300000,2400000,para(s['title'],tp,front,True,space=92),anchor='b',name='Title',ph=title_ph)+shape(L,4080000,900000,50800,back=tints[0],name='Line')+shape(L,4330000,6900000,1300000,''.join(para(t,18 if not k else 14,'C9D3CD' if back!='FFFFFF' else soft,gap=5 if k else 0) for k,t in enumerate(sub)),name='Subtitle')
        else:
            tp=min(32,fits([(0,s['title'])],FULL,900000,32,22));inner=shape(L,430000,FULL,900000,para(s['title'],tp,ink,True,space=92),anchor='ctr',name='Title',ph=title_ph)+shape(0,560000,170000,640000,back=tints[0],name='Mark');top,bottom=1560000,6180000;h=bottom-top
            left,right,none=([b for b in blocks if b[2]==c] for c in ('left','right',''));visual=[b for b in none if b[0] in ('chart','image','table') ];texts=[b for b in none if b[0] in ('text','quote','head')];bigs=[b for b in none if b[0]=='big']
            if left or right:
                if none:part=1500000 if none[0][0] in ('big','steps') else 900000;inner+=flow(none,L,top,FULL,part,n);top+=part+250000;h=bottom-top
                half=(FULL-300000)/2;solo=all(b[0] in ('text','head','quote') for b in left+right);pad=280000 if solo else 0;tall=min(h,3900000) if solo else h;inner+=''.join((shape(X,top,half,tall,back=card,form='roundRect',name='Card') if solo else '')+flow(b,X+pad,top+pad,half-2*pad,tall-2*pad,n) for X,b in ((L,left),(L+half+300000,right)))
            else:
                if bigs and len(none)>1:inner+=block('big',bigs[0][1],L,top,FULL,1450000,n);none=[b for b in none if b is not bigs[0]];top+=1700000;h=bottom-top
                if len(visual)==1 and texts and len(visual)+len(texts)==len(none) and not (visual[0][0]=='table' and max(map(len,visual[0][1]))>3):
                    part=.4 if visual[0][0]!='table' else .44;a_=FULL*part;inner+=flow(texts,L,top,a_,h,n)+flow(visual,L+a_+420000,top,FULL-a_-420000,h,n)
                elif len(visual)==2 and len(none)==2:half=(FULL-400000)/2;inner+=flow(visual[:1],L,top,half,h,n)+flow(visual[1:],L+half+400000,top,half,h,n)
                elif none:inner+=flow(none,L,top,FULL if none[0][0]!='text' or len(none)>1 else FULL*.86,h,n)
            if s['source']:inner+=shape(L,6330000,FULL-900000,300000,para('Source: '+s['source'],9.5,soft),anchor='ctr',name='Source')
            inner+=shape(WIDE-L-700000,6330000,700000,300000,para(str(n),10,soft,align='r').replace('<a:r>','<a:fld id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}" type="slidenum">').replace('</a:r>','</a:fld>'),anchor='ctr',name='Number of the page')
        if s['note']:extra.append(n);links[n].append(('notesSlide',f'../notesSlides/notesSlide{n}.xml'))
        files[f'ppt/slides/slide{n}.xml']=HEAD+f'<p:sld {ns}><p:cSld><p:bg><p:bgPr>{fill(bg)}<a:effectLst/></p:bgPr></p:bg><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>{inner}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr><p:transition spd="med"><p:fade/></p:transition></p:sld>';files[f'ppt/slides/_rels/slide{n}.xml.rels']=rels(*links[n]);made.append(s['title'])
    N=len(slides);tree=lambda name,inner:f'<p:cSld{name}><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>{inner}</p:spTree></p:cSld>'
    hold=lambda i,kind,y,h,t:f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{t}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="{kind}"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="{L}" y="{y}"/><a:ext cx="{FULL}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="en-US"/><a:t>{t}</a:t></a:r></a:p></p:txBody></p:sp>'
    base=hold(2,'title',430000,900000,'Title')+hold(3,'body',1560000,4600000,'Text');clr=lambda k,v:f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>';dark=theme in ('night','fire')
    fills='<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'*3;theme_=HEAD+f'<a:theme xmlns:a="{A}" name="NEXUS {theme}"><a:themeElements><a:clrScheme name="{theme}">'+''.join(clr(*x) for x in (('dk1','111111' if dark else ink),('lt1','FFFFFF' if dark else bg),('dk2',card if dark else soft),('lt2',ink if dark else card),*((f'accent{i+1}',t) for i,t in enumerate((*tints,soft,card))),('hlink',tints[0]),('folHlink',soft)))+f'</a:clrScheme><a:fontScheme name="NEXUS"><a:majorFont><a:latin typeface="{faceb}"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="{face}"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme><a:fmtScheme name="NEXUS"><a:fillStyleLst>{fills}</a:fillStyleLst><a:lnStyleLst>'+'<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'*3+'</a:lnStyleLst><a:effectStyleLst>'+'<a:effectStyle><a:effectLst/></a:effectStyle>'*3+f'</a:effectStyleLst><a:bgFillStyleLst>{fills}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>'
    ground='<p:bg><p:bgPr>'+fill(bg)+'<a:effectLst/></p:bgPr></p:bg>';map_='<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
    parts=[('ppt/presentation.xml','presentation.main'),('ppt/slideMasters/slideMaster1.xml','slideMaster'),('ppt/slideLayouts/slideLayout1.xml','slideLayout'),*((f'ppt/slides/slide{i}.xml','slide') for i in range(1,N+1))];themes=[1]
    top=[('slideMaster','slideMasters/slideMaster1.xml'),*(('slide',f'slides/slide{i}.xml') for i in range(1,N+1)),('theme','theme/theme1.xml')];notes=''
    if extra:
        parts+=[('ppt/notesMasters/notesMaster1.xml','notesMaster'),*((f'ppt/notesSlides/notesSlide{n}.xml','notesSlide') for n in extra)];themes.append(2);top.append(('notesMaster','notesMasters/notesMaster1.xml'));notes=f'<p:notesMasterIdLst><p:notesMasterId r:id="rId{len(top)}"/></p:notesMasterIdLst>'
        pic='<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide"/><p:cNvSpPr><a:spLocks noGrp="1" noRot="1" noChangeAspect="1"/></p:cNvSpPr><p:nvPr><p:ph type="sldImg"/></p:nvPr></p:nvSpPr><p:spPr>{}</p:spPr></p:sp>';txt=lambda t,at:f'<p:sp><p:nvSpPr><p:cNvPr id="3" name="Notes"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr>{at}</p:spPr><p:txBody><a:bodyPr/><a:lstStyle/>'+''.join(f'<a:p><a:r><a:rPr lang="en-US"/><a:t>{esc(l)}</a:t></a:r></a:p>' for l in t.split('\n'))+'</p:txBody></p:sp>';xf=lambda y,h,x=685800,w=5486400:f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        files['ppt/notesMasters/notesMaster1.xml']=HEAD+f'<p:notesMaster {ns}>'+tree('',pic.format(xf(1143000,3086100))+txt('Notes',xf(4400550,3600450)))+map_+'</p:notesMaster>';files['ppt/notesMasters/_rels/notesMaster1.xml.rels']=rels(('theme','../theme/theme2.xml'));files['ppt/theme/theme2.xml']=theme_
        for n in extra:files[f'ppt/notesSlides/notesSlide{n}.xml']=HEAD+f'<p:notes {ns}>'+tree('',pic.format('')+txt(slides[n-1]['note'],''))+'<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>';files[f'ppt/notesSlides/_rels/notesSlide{n}.xml.rels']=rels(('notesMaster','../notesMasters/notesMaster1.xml'),('slide',f'../slides/slide{n}.xml'))
    head=types('presentationml',parts).replace('<Default Extension="xml"','<Default Extension="xlsx" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"/><Default Extension="png" ContentType="image/png"/><Default Extension="jpeg" ContentType="image/jpeg"/><Default Extension="xml"').replace('</Types>',''.join(f'<Override PartName="/ppt/theme/theme{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>' for i in themes)+''.join(f'<Override PartName="/{p}" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>' for p,_ in over)+'</Types>')
    files.update({'[Content_Types].xml':head,'_rels/.rels':rels(('officeDocument','ppt/presentation.xml')),'ppt/theme/theme1.xml':theme_,'ppt/_rels/presentation.xml.rels':rels(*top),
        'ppt/presentation.xml':HEAD+f'<p:presentation {ns}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>{notes}<p:sldIdLst>'+''.join(f'<p:sldId id="{255+i}" r:id="rId{i+1}"/>' for i in range(1,N+1))+'</p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>',
        'ppt/slideMasters/slideMaster1.xml':HEAD+f'<p:sldMaster {ns}>'+tree('',base).replace('<p:spTree>',ground+'<p:spTree>')+map_+'<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>','ppt/slideMasters/_rels/slideMaster1.xml.rels':rels(('slideLayout','../slideLayouts/slideLayout1.xml'),('theme','../theme/theme1.xml')),
        'ppt/slideLayouts/slideLayout1.xml':HEAD+f'<p:sldLayout {ns} type="obj">'+tree(' name="Title and text"',base)+'<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>','ppt/slideLayouts/_rels/slideLayout1.xml.rels':rels(('slideMaster','../slideMasters/slideMaster1.xml'))})
    return pack(files),f'{N} slides'+(f', {charts} charts' if charts else '')+(f', notes on {len(extra)}' if extra else '')+': '+', '.join(t[:40] for t in made[:14])
