"""Word documents with the look of a real report: a first page, colored headings, page numbers, tables, charts, boxes, pictures, captions and sources.
NYX writes simple lines. Everything stays ordinary Word: styles, headings for the navigation, charts with their numbers."""
import re
from xml.sax.saxutils import escape as esc
import deck,office
from office import A,HEAD,P,R,W,bare,pack,rels,settings,types,words

WP='http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'
ORDER=re.compile(r'(theme|cover|subtitle|author|chart|image|box|tip|warning|source|sources|page ?break|caption|toc|contents)\s*:\s*(.*)|(page ?break|toc|contents)',re.I)
def docx(text):
    text,size,font=settings(text);theme='paper';files={};links=[('styles','styles.xml'),('numbering','numbering.xml'),('settings','settings.xml')];over=[];cover=None;charts=pics=0
    lines=text.replace('\r','').split('\n')
    if m:=next((re.match(r'\s*theme\s*:\s*(\w+)\s*$',l,re.I) for l in lines if re.match(r'\s*theme\s*:',l,re.I)),None):
        theme=m[1].casefold()
        if theme not in deck.THEMES:raise ValueError('theme is one of: '+', '.join(deck.THEMES)+'.')
    bg,ink,soft,card,tints=look=deck.THEMES[theme if theme not in ('night','fire') else 'paper'];base=size or 11
    def run(t,b=False,i=False,extra=''):return '<w:r>'+(f'<w:rPr>{"<w:b/>"*b}{"<w:i/>"*i}{extra}</w:rPr>' if b or i or extra else '')+f'<w:t xml:space="preserve">{esc(t)}</w:t></w:r>'
    def web(t,b,i):
        """Addresses in the text can be clicked."""
        for part in re.split(r'(https?://[^\s)\]>,]+)',t):
            if part.startswith('http'):links.append(('hyperlink',part));yield f'<w:hyperlink r:id="rId{len(links)}"><w:r><w:rPr><w:color w:val="{tints[0]}"/><w:u w:val="single"/></w:rPr><w:t>{esc(part)}</w:t></w:r></w:hyperlink>'
            elif part:yield run(part,b,i)
    def line(t,style='',extra=''):return '<w:p>'+(f'<w:pPr>{f"<w:pStyle w:val={chr(34)}{style}{chr(34)}/>" if style else ""}{extra}</w:pPr>' if style or extra else '')+''.join(x for w in words(t) for x in web(*w))+'</w:p>'
    space=lambda pt:f'<w:p><w:pPr><w:spacing w:before="0" w:after="{pt*20}" w:line="20" w:lineRule="exact"/></w:pPr></w:p>'
    body,table,heads=[],[],[];number=[0,0]
    def close():
        if not table:return
        rows=list(table);table.clear();wide=max(map(len,rows));rows=[r+['']*(wide-len(r)) for r in rows];weight=[min(40,max(7,max(len(bare(r[c])) for r in rows))) for c in range(wide)];full=9300;ws=[round(full*w/sum(weight)) for w in weight]
        right=[bool(c) and len(rows)>1 and all(re.match(r'^[€$£]?\s*-?[\d.,]+\s*(?:%|[A-Za-z€²³/]{0,8})?$',bare(r[c]) or '0') for r in rows[1:]) for c in range(wide)]
        def cell(t,c,n):
            last=n==len(rows)-1 and n>1 and bool(re.match(r'\**(?:total|sum)\b',rows[n][0],re.I));t='**'+t+'**' if (not n or not c or last) and t and '*' not in t else t;color=f'<w:color w:val="{bg if not n else ink}"/>'
            inner=''.join(run(x,b,i,color+f'<w:sz w:val="{round(base*2-2)}"/>') for x,b,i in words(t));back=tints[0] if not n else card if n%2==0 or last else ''
            return f'<w:tc><w:tcPr><w:tcW w:w="{ws[c]}" w:type="dxa"/>'+(f'<w:shd w:val="clear" w:color="auto" w:fill="{back}"/>' if back else '')+f'<w:vAlign w:val="center"/></w:tcPr><w:p><w:pPr>{"<w:keepNext/>" if n<len(rows)-1 else ""}<w:spacing w:before="50" w:after="50" w:line="252" w:lineRule="auto"/><w:jc w:val="{"right" if right[c] else "left"}"/></w:pPr>{inner}</w:p></w:tc>'
        border=f'<w:top w:val="nil"/><w:left w:val="nil"/><w:bottom w:val="single" w:sz="8" w:space="0" w:color="{tints[0]}"/><w:right w:val="nil"/><w:insideH w:val="single" w:sz="4" w:space="0" w:color="{card}"/><w:insideV w:val="nil"/>'
        body.append(f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{border}</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="110" w:type="dxa"/><w:right w:w="110" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>'+''.join(f'<w:gridCol w:w="{w}"/>' for w in ws)+'</w:tblGrid>'+''.join('<w:tr><w:trPr><w:cantSplit/>'+('<w:tblHeader/>' if not n else '')+'</w:trPr>'+''.join(cell(t,c,n) for c,t in enumerate(r))+'</w:tr>' for n,r in enumerate(rows))+'</w:tbl>'+space(10))
    def drawing(inner,w,h,name):
        number[0]+=1
        return f'<w:p><w:pPr><w:keepNext/><w:spacing w:before="160" w:after="80"/><w:jc w:val="center"/></w:pPr><w:r><w:drawing><wp:inline xmlns:wp="{WP}" distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{round(w)}" cy="{round(h)}"/><wp:docPr id="{number[0]}" name="{name} {number[0]}"/><wp:cNvGraphicFramePr/><a:graphic xmlns:a="{A}">{inner}</a:graphic></wp:inline></w:drawing></w:r></w:p>'
    caption=lambda t:line(t,'Caption')
    i=0;first=True
    while i<len(lines):
        raw=lines[i];s=raw.strip();i+=1
        if s.startswith('|') and s.count('|')>1:
            if not re.fullmatch(r'[|\s:-]+',s):table.append([c.strip() for c in s.strip('|').split('|')])
            continue
        close()
        if not s or re.fullmatch(r'-{3,}|={3,}',s):continue
        o=ORDER.fullmatch(s);what=re.sub(r'\s','',(o[1] or o[3])).casefold() if o else '';v=(o[2] or '').strip() if o else ''
        if what=='theme':continue
        if what in ('cover','subtitle','author'):
            cover=cover or dict(title='',more=[]);
            if what=='cover':cover['title']=v
            else:cover['more'].append(v)
            continue
        if what=='chart':
            rows=[]
            while i<len(lines) and re.match(r'\s*[^#|=:]{1,60}?\s*[=:]\s*[€$£]?-?\d',lines[i]) and not ORDER.fullmatch(lines[i].strip()):rows.append(lines[i].strip());i+=1
            c=deck.chart_of(s,rows);charts+=1;files[f'word/charts/chart{charts}.xml']=deck.chart_xml(c,look);files[f'word/charts/_rels/chart{charts}.xml.rels']=rels(('package',f'../embeddings/sheet{charts}.xlsx'));files[f'word/embeddings/sheet{charts}.xlsx']=deck.book_of(c);over.append(f'word/charts/chart{charts}.xml');links.append(('chart',f'charts/chart{charts}.xml'))
            body.append(drawing(f'<a:graphicData uri="{deck.DC}"><c:chart xmlns:c="{deck.DC}" xmlns:r="{R}" r:id="rId{len(links)}"/></a:graphicData>',5760000,2950000,'Chart'));continue
        if what=='image':
            path,_,t=v.partition('|');data,end,w,h=deck.picture(path.strip());pics+=1;files[f'word/media/image{pics}.{end}']=data;links.append(('image',f'media/image{pics}.{end}'));z=min(5760000/w,4300000/h,12700*.9);w,h=w*z,h*z
            body.append(drawing(f'<a:graphicData uri="{deck.PIC}"><pic:pic xmlns:pic="{deck.PIC}"><pic:nvPicPr><pic:cNvPr id="{pics}" name="Picture {pics}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip xmlns:r="{R}" r:embed="rId{len(links)}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{round(w)}" cy="{round(h)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData>',w,h,'Picture')+(caption(t.strip()) if t.strip() else ''));continue
        if what=='caption':body.append(caption(v));continue
        if what in ('box','tip','warning') or s.startswith('>'):
            t=v if o else s[1:].strip();color=tints[0] if what=='warning' else tints[1];side=f'<w:left w:val="single" w:sz="36" w:space="10" w:color="{color}"/>'
            body.append(line(t,'Box',f'<w:pBdr>{side}</w:pBdr><w:shd w:val="clear" w:color="auto" w:fill="{card}"/>'));continue
        if what=='pagebreak':body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>');continue
        if what in ('toc','contents'):body.append('\0');continue
        if what in ('source','sources'):body.append(line('Source: '+v,'Source'));continue
        if m:=re.match(r'(#{1,3}) +(.+)',s):
            n=len(m[1]);mark=f'h{len(heads)}';heads.append((n,bare(m[2]),mark));p=line(m[2],'Heading'+str(n));body.append(p.replace('</w:pPr>',f'</w:pPr><w:bookmarkStart w:id="{len(heads)}" w:name="{mark}"/>',1).replace('</w:p>',f'<w:bookmarkEnd w:id="{len(heads)}"/></w:p>'))
        elif m:=re.match(r'[-*•] +(.+)',s):deep=1 if re.match(r'(?:\t|  +)[-*•]',raw) else 0;body.append(line(m[1],'List',f'<w:numPr><w:ilvl w:val="{deep}"/><w:numId w:val="1"/></w:numPr>'))
        elif m:=re.match(r'(\d+)[.)] +(.+)',s):
            if m[1]=='1' or number[1]==0:number[1]+=1
            body.append(line(m[2],'List',f'<w:numPr><w:ilvl w:val="0"/><w:numId w:val="{1+number[1]}"/></w:numPr>'))
        else:body.append(line(s))
    close()
    if not body:raise ValueError('That document would be empty. Write its text.')
    if '\0' in body:
        toc=line('Contents','Heading2')+''.join(f'<w:p><w:pPr><w:pStyle w:val="List"/><w:spacing w:after="40"/><w:ind w:left="{(n-1)*340}"/></w:pPr><w:hyperlink w:anchor="{k}"><w:r><w:rPr>{"<w:b/>" if n==1 else ""}<w:color w:val="{ink if n==1 else soft}"/></w:rPr><w:t xml:space="preserve">{esc(t)}</w:t></w:r></w:hyperlink></w:p>' for n,t,k in heads if n<3)+space(12);body[body.index('\0')]=toc;body=[b for b in body if b!='\0']
    page='<w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1420" w:right="1300" w:bottom="1300" w:left="1300" w:header="620" w:footer="560" w:gutter="0"/>';rich=bool(cover or charts or pics or len(heads)>3);foot=''
    if cover:
        title=cover['title'] or (heads[0][1] if heads else 'Document');deepc=ink;para=lambda t,sz,color,b=0,before=0:f'<w:p><w:pPr><w:shd w:val="clear" w:color="auto" w:fill="{deepc}"/><w:spacing w:before="{before}" w:after="0" w:line="{round(sz*22)}" w:lineRule="exact"/><w:ind w:left="500" w:right="500"/></w:pPr><w:r><w:rPr>{"<w:b/>"*b}<w:color w:val="{color}"/><w:sz w:val="{round(sz*2)}"/></w:rPr><w:t xml:space="preserve">{esc(t)}</w:t></w:r></w:p>'
        big=40 if len(title)<34 else 32 if len(title)<60 else 26
        # A dark field over the upper half of the first page, made of one table cell, so nothing can slip.
        front=f'<w:tbl><w:tblPr><w:tblW w:w="9300" w:type="dxa"/><w:tblLayout w:type="fixed"/><w:tblCellMar><w:top w:w="700" w:type="dxa"/><w:bottom w:w="700" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid><w:gridCol w:w="9300"/></w:tblGrid><w:tr><w:trPr><w:trHeight w:val="8200" w:hRule="exact"/></w:trPr><w:tc><w:tcPr><w:tcW w:w="9300" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="{deepc}"/><w:vAlign w:val="bottom"/></w:tcPr>'+f'<w:p><w:pPr><w:spacing w:before="0" w:after="300"/><w:ind w:left="500" w:right="6900"/><w:pBdr><w:bottom w:val="single" w:sz="48" w:space="1" w:color="{tints[0]}"/></w:pBdr></w:pPr></w:p>'+''.join(f'<w:p><w:pPr><w:spacing w:before="0" w:after="{a}" w:line="252" w:lineRule="auto"/><w:ind w:left="500" w:right="500"/></w:pPr><w:r><w:rPr>{"<w:b/>"*b}<w:color w:val="{c}"/><w:sz w:val="{z*2}"/></w:rPr><w:t xml:space="preserve">{esc(t)}</w:t></w:r></w:p>' for t,z,c,b,a in [(title,big,'FFFFFF',1,240),*((t,14,'C9D3CD',0,80) for t in cover['more'][:4])])+'</w:tc></w:tr></w:tbl><w:p><w:r><w:br w:type="page"/></w:r></w:p>'
        body.insert(0,front)
    if rich:
        name=esc((cover or {}).get('title') or (heads[0][1] if heads else ''))[:80];fld=lambda k:f'<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> {k} </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
        files['word/footer1.xml']=HEAD+f'<w:ftr xmlns:w="{W}"><w:p><w:pPr><w:pStyle w:val="Footer"/><w:tabs><w:tab w:val="right" w:pos="9300"/></w:tabs></w:pPr><w:r><w:t xml:space="preserve">{name}</w:t></w:r><w:r><w:tab/></w:r>{fld("PAGE")}<w:r><w:t xml:space="preserve"> / </w:t></w:r>{fld("NUMPAGES")}</w:p></w:ftr>';files['word/footer2.xml']=HEAD+f'<w:ftr xmlns:w="{W}"><w:p/></w:ftr>'
        links+=[('footer','footer1.xml'),('footer','footer2.xml')];foot=f'<w:footerReference w:type="default" r:id="rId{len(links)-1}"/>'+(f'<w:footerReference w:type="first" r:id="rId{len(links)}"/>' if cover else '');page+='<w:titlePg/>' if cover else ''
    pt=lambda x:f'<w:sz w:val="{round(x*2)}"/><w:szCs w:val="{round(x*2)}"/>';face=esc(font or 'Calibri');facet=esc(font or ('Segoe UI Semibold' if rich else 'Calibri'))
    head=lambda n,x,color,before,after:f'<w:style w:type="paragraph" w:styleId="Heading{n}"><w:name w:val="heading {n}"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="{before}" w:after="{after}" w:line="252" w:lineRule="auto"/><w:outlineLvl w:val="{n-1}"/></w:pPr><w:rPr><w:rFonts w:ascii="{facet}" w:hAnsi="{facet}"/>{"<w:b/>" if facet==face else ""}<w:color w:val="{color}"/>{pt(base+x)}</w:rPr></w:style>'
    more=lambda i,n,p,r:f'<w:style w:type="paragraph" w:styleId="{i}"><w:name w:val="{n}"/><w:basedOn w:val="Normal"/><w:pPr>{p}</w:pPr><w:rPr>{r}</w:rPr></w:style>'
    styles=HEAD+f'<w:styles xmlns:w="{W}"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{face}" w:hAnsi="{face}" w:cs="{face}"/>{pt(base)}<w:lang w:val="en-IE"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="150" w:line="288" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'+head(1,10,ink if rich else '000000',420,140)+head(2,5,tints[0] if rich else '000000',320,100)+head(3,2,ink if rich else '000000',240,60)+more('List','List Paragraph','<w:spacing w:after="70"/><w:ind w:left="454"/>','')+more('Box','Quote','<w:keepLines/><w:spacing w:before="160" w:after="220"/><w:ind w:left="300" w:right="200"/>',f'<w:color w:val="{ink}"/>')+more('Caption','caption','<w:spacing w:after="220"/><w:jc w:val="center"/>',f'<w:color w:val="{soft}"/>{pt(base-1.5)}')+more('Source','Source','<w:spacing w:before="0" w:after="120"/>',f'<w:color w:val="{soft}"/>{pt(base-2)}')+more('Footer','footer','<w:spacing w:after="0"/>',f'<w:color w:val="{soft}"/>{pt(9)}')+'</w:styles>'
    lvl=lambda n,fmt,t,left:f'<w:lvl w:ilvl="{n}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/><w:lvlText w:val="{t}"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="{left}" w:hanging="284"/></w:pPr>'+(f'<w:rPr><w:color w:val="{tints[0]}"/><w:b/></w:rPr>' if rich else '')+'</w:lvl>'
    dots=HEAD+f'<w:numbering xmlns:w="{W}"><w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>{lvl(0,"bullet","•",454)}{lvl(1,"bullet","–",840)}</w:abstractNum><w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="hybridMultilevel"/>{lvl(0,"decimal","%1.",454)}</w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'+''.join(f'<w:num w:numId="{1+k}"><w:abstractNumId w:val="1"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>' for k in range(1,number[1]+1))+'</w:numbering>'
    count=len(re.findall(r"\w[\w'’-]*",bare(re.sub(r'(?m)^\s*(?:theme|toc|contents|page ?break)\b.*$','',text,flags=re.I))))
    kinds=types('wordprocessingml',[('word/document.xml','document.main'),('word/styles.xml','styles'),('word/numbering.xml','numbering'),('word/settings.xml','settings'),*((f'word/footer{n}.xml','footer') for n in (1,2) if rich)]).replace('<Default Extension="xml"','<Default Extension="xlsx" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"/><Default Extension="png" ContentType="image/png"/><Default Extension="jpeg" ContentType="image/jpeg"/><Default Extension="xml"').replace('</Types>',''.join(f'<Override PartName="/{p}" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>' for p in over)+'</Types>')
    outside=rels(*links)
    for n,(k,to) in enumerate(links,1):
        if k=='hyperlink':outside=outside.replace(f'<Relationship Id="rId{n}" Type="{R}/hyperlink" Target="{to}"/>',f'<Relationship Id="rId{n}" Type="{R}/hyperlink" Target="{esc(to,{chr(34):"&quot;"})}" TargetMode="External"/>')
    files.update({'[Content_Types].xml':kinds,'_rels/.rels':rels(('officeDocument','word/document.xml')),'word/document.xml':HEAD+f'<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>{"".join(body)}<w:sectPr>{foot}{page}</w:sectPr></w:body></w:document>','word/styles.xml':styles,'word/numbering.xml':dots,'word/settings.xml':HEAD+f'<w:settings xmlns:w="{W}"><w:defaultTabStop w:val="708"/><w:characterSpacingControl w:val="doNotCompress"/></w:settings>','word/_rels/document.xml.rels':outside})
    return pack(files),f'{count} words'+(f', {len(heads)} headings' if len(heads)>1 else '')+(f', {charts} charts' if charts else '')+(f', {pics} pictures' if pics else '')
