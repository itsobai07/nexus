"""Reading the web without a window: several pages at once for a question, and a check of one website, the way a visitor sees it.
Only public addresses, only reading, no logins, no cookies."""
import html.parser,http.client,ipaddress,re,socket,ssl,threading,time,urllib.parse,urllib.request
MOST=1_200_000
AGENT='Mozilla/5.0 (Windows NT 10.0; Win64; x64) NEXUS-Reader/1.0'
def public(host):
    """No address at home: a page must not send NYX to his router."""
    try:found={a[4][0] for a in socket.getaddrinfo(host,None)}
    except OSError:raise ValueError('There is no such address: '+host) from None
    if not found or any(not ipaddress.ip_address(a.split('%')[0]).is_global for a in found):raise ValueError(host+' is no public address.')
class Careful(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,new):
        u=urllib.parse.urlsplit(new)
        if u.scheme not in ('http','https'):raise ValueError('It leads somewhere strange.')
        public(u.hostname or '');return super().redirect_request(req,fp,code,msg,headers,new)
_open=urllib.request.build_opener(Careful)
def fetch(url,seconds=12):
    """(final address, status, headers, text, seconds it took, bytes)"""
    u=urllib.parse.urlsplit(url if '://' in url else 'https://'+url)
    if u.scheme not in ('http','https') or not u.hostname or u.username:raise ValueError('That is not a web address.')
    public(u.hostname);begun=time.monotonic()
    path=urllib.parse.quote(u.path or '/',safe='/%:@!$&\'()*+,;=~-._');request=urllib.request.Request(urllib.parse.urlunsplit((u.scheme,u.netloc,path,u.query,'')),headers={'User-Agent':AGENT,'Accept':'text/html,application/xhtml+xml,text/plain;q=.8','Accept-Language':'en'})
    try:r=_open.open(request,timeout=seconds)
    except urllib.error.HTTPError as e:r=e
    except (OSError,http.client.HTTPException) as e:raise ValueError(u.hostname+' does not answer'+(' (its certificate is not valid)' if 'CERTIFICATE' in str(e) else '')+'.') from None
    with r:
        kind=r.headers.get_content_type();raw=b''
        if not kind.startswith('text/') and 'xml' not in kind and 'json' not in kind:raise ValueError('That is no page but a file ('+kind+').')
        while len(raw)<MOST and time.monotonic()-begun<seconds:
            piece=r.read(65536)
            if not piece:break
            raw+=piece
        return r.geturl(),r.status,r.headers,raw.decode(r.headers.get_content_charset() or 'utf8','replace'),round(time.monotonic()-begun,2),len(raw)
class Page(html.parser.HTMLParser):
    SKIP={'script','style','noscript','svg','template','iframe','select'};FRAME={'nav','footer','aside','form','header'};BLOCK={'p','div','li','br','tr','h1','h2','h3','h4','section','article','td','th','pre','blockquote'}
    def __init__(self,url):super().__init__(convert_charrefs=True);self.url=url;self.title='';self.meta={};self.heads=[];self.links=[];self.images=[];self.forms=[];self.scripts=[];self.lang='';self.main=[];self.rest=[];self.off=self.frame=0;self.inside='';self.deep=0
    def handle_starttag(self,tag,attrs):
        a={k:v or '' for k,v in attrs}
        if tag=='html':self.lang=a.get('lang','')
        if tag=='script' and a.get('src'):self.scripts.append(a['src'])
        if tag in self.SKIP:self.off+=1
        if tag in self.FRAME:self.frame+=1
        if tag in ('main','article'):self.deep+=1
        if tag=='meta':
            name=(a.get('name') or a.get('property') or '').casefold()
            if name:self.meta[name]=a.get('content','')
        if tag=='link' and 'canonical' in a.get('rel',''):self.meta['canonical']=a.get('href','')
        if tag=='a' and a.get('href'):self.links.append([urllib.parse.urljoin(self.url,a['href']),''])
        if tag=='img':self.images.append('alt' in a)
        if tag=='form':self.forms.append(urllib.parse.urljoin(self.url,a.get('action','')))
        if tag in ('title','h1','h2','h3'):
            self.inside=tag
            if tag!='title':self.heads.append([tag,''])
        if tag in self.BLOCK:self.put('\n')
    def handle_endtag(self,tag):
        if tag in self.SKIP:self.off=max(0,self.off-1)
        if tag in self.FRAME:self.frame=max(0,self.frame-1)
        if tag in ('main','article'):self.deep=max(0,self.deep-1)
        if tag==self.inside:self.inside=''
        if tag in self.BLOCK:self.put('\n')
    def handle_data(self,text):
        if self.off:return
        if self.inside=='title':self.title+=text;return
        if self.inside and self.heads:self.heads[-1][1]+=text
        if self.links and text.strip() and len(self.links[-1][1])<90:self.links[-1][1]+=text.strip()+' '
        self.put(text)
    def put(self,text):
        if self.deep and not self.off:self.main.append(text)
        elif not self.frame:self.rest.append(text)
    def words(self):
        tidy=lambda l:re.sub(r'\n{2,}','\n',re.sub(r'[ \t\xa0]+',' ',re.sub(r' *\n *','\n',''.join(l)))).strip()
        main=tidy(self.main);return main if len(main)>400 else tidy(self.main+['\n']+self.rest)
def parse(url,text):
    p=Page(url)
    try:p.feed(text)
    except (ValueError,AssertionError):pass
    p.title=' '.join(p.title.split())[:200];p.heads=[(t,' '.join(x.split())[:140]) for t,x in p.heads if x.strip()];return p
def together(jobs,seconds):
    """Several things at once: {name: result or error}"""
    out={};threads=[]
    def one(k,f):
        try:out[k]=f()
        except (ValueError,OSError,UnicodeError,http.client.HTTPException) as e:out[k]=ValueError(str(e)[:160])
    for k,f in jobs.items():t=threading.Thread(target=one,args=(k,f),daemon=True);t.start();threads.append(t)
    end=time.monotonic()+seconds
    for t in threads:t.join(max(0,end-time.monotonic()))
    return dict(out)
def closest(text,query,most):
    """The parts of a long page that speak about the question."""
    if len(text)<=most:return text
    want={w for w in re.findall(r'\w{3,}',query.casefold())};lines=[l for l in text.split('\n') if len(l)>2];rate=[sum(w in l.casefold() for w in want) for l in lines];keep=set(range(min(5,len(lines))));size=sum(len(lines[i]) for i in keep)
    for i in sorted(range(len(lines)),key=lambda i:-rate[i]):
        if not rate[i] or size>most:break
        for j in (i-1,i,i+1):
            if 0<=j<len(lines) and j not in keep:keep.add(j);size+=len(lines[j])
    return '\n'.join(lines[i][:600] for i in sorted(keep))[:most]
def research(query,found,most=4):
    """The results of a search, (title, address): the best pages are read at the same time."""
    seen,best=set(),[]
    for title,url in found:
        host=urllib.parse.urlsplit(url).hostname or ''
        if host in seen or re.search(r'youtube\.com|facebook\.com|instagram\.com|tiktok\.com|\.pdf$',url):continue
        seen.add(host);best.append((title,url))
        if len(best)==most:break
    got=together({u:lambda u=u:fetch(u,11) for _,u in best},13);parts=[]
    for n,(title,url) in enumerate(best,1):
        r=got.get(url);text='' if r is None or isinstance(r,Exception) else closest(parse(r[0],r[3]).words(),query,2600)
        parts.append(f'[{n}] {title}\n{url}\n'+(text or 'could not be read: '+str(r or 'too slow')))
    more='\n'.join(f'- {t}: {u}' for t,u in found if u not in dict((u,1) for _,u in best))[:900]
    return dict(message=f'Read {sum("could not be read" not in p for p in parts)} pages about "{query[:80]}". Name the site for each fact, and say it when they differ.',localText='\n\n'.join(parts)+('\n\nMore results:\n'+more if more else ''))
def certificate(host):
    try:
        with socket.create_connection((host,443),timeout=6) as s,ssl.create_default_context().wrap_socket(s,server_hostname=host) as t:
            c=t.getpeercert();left=round((ssl.cert_time_to_seconds(c['notAfter'])-time.time())/86400);return f'{t.version()}, certificate valid for {left} more days'
    except (OSError,ValueError,KeyError) as e:return 'no valid certificate' if 'CERT' in str(e).upper() else 'not readable'
GUARDS=(('strict-transport-security','HSTS (always https)'),('content-security-policy','Content-Security-Policy (stops foreign scripts)'),('x-content-type-options','X-Content-Type-Options'),('referrer-policy','Referrer-Policy'))
TECH=((r'wp-content|wordpress','WordPress'),(r'cdn\.shopify|shopify','Shopify'),(r'/_next/','Next.js'),(r'data-reactroot|react(?:-dom)?[.@]','React'),(r'__nuxt','Nuxt'),(r'ng-version','Angular'),(r'wixstatic','Wix'),(r'squarespace','Squarespace'),(r'webflow','Webflow'),(r'bootstrap','Bootstrap'),(r'tailwind','Tailwind'),(r'jquery','jQuery'),(r'googletagmanager|google-analytics','Google Analytics'),(r'framer','Framer'))
def site(url,pages=5):
    """A website as a visitor, a search engine and a careful person see it. It only reads what everybody can read."""
    at,status,head,text,seconds,size=fetch(url,20);p=parse(at,text);u=urllib.parse.urlsplit(at);root=u.scheme+'://'+u.netloc;same=lambda l:urllib.parse.urlsplit(l).netloc.removeprefix('www.')==u.netloc.removeprefix('www.')
    links=list(dict.fromkeys(l.split('#')[0] for l,_ in p.links if l.startswith('http')));own=[l for l in links if same(l) and l.rstrip('/')!=at.rstrip('/') and not re.search(r'\.(?:pdf|zip|jpe?g|png|webp|mp4|svg)$',l,re.I)][:pages]
    got=together({**{l:lambda l=l:fetch(l,12) for l in own},'robots':lambda:fetch(root+'/robots.txt',8),'map':lambda:fetch(root+'/sitemap.xml',8),'tls':lambda:certificate(u.hostname)},15);ok=lambda k:isinstance(got.get(k),tuple) and got[k][1]==200
    good,bad=[],[]
    (good if u.scheme=='https' else bad).append('https' if u.scheme=='https' else 'no https: everything can be read on the way')
    for k,n in GUARDS:(good if head.get(k) else bad).append(n if head.get(k) else 'missing '+n)
    if not (head.get('x-frame-options') or 'frame-ancestors' in (head.get('content-security-policy') or '')):bad.append('missing X-Frame-Options (others can put the page into a frame)')
    if head.get('x-powered-by') or re.search(r'\d',head.get('server') or ''):bad.append('it tells its software: '+' '.join(filter(None,(head.get('server'),head.get('x-powered-by'))))[:80])
    if any(f.startswith('http:') for f in p.forms):bad.append('a form sends without https')
    if u.scheme=='https' and re.search(r'(?:src|href)="http://[^"]+\.(?:js|css|png|jpe?g)',text):bad.append('parts are loaded without https')
    h1=[x for t,x in p.heads if t=='h1'];d=p.meta.get('description','');seo=[('title',p.title,20<=len(p.title)<=65),('description',d,60<=len(d)<=165),('one main heading (h1)',' | '.join(h1[:3]) or 'none',len(h1)==1),('language of the page',p.lang or 'none',bool(p.lang)),('picture for sharing (og:image)',p.meta.get('og:image','none')[:90],bool(p.meta.get('og:image'))),('mobile view',p.meta.get('viewport','none')[:60],bool(p.meta.get('viewport'))),('robots.txt','yes' if ok('robots') else 'no',ok('robots')),('sitemap.xml','yes' if ok('map') else 'no',ok('map')),('pictures with a description',f'{sum(p.images)} of {len(p.images)}',not p.images or all(p.images))]
    lines=[f'{at}  status {status}',f'Speed: first page {seconds} s for {size//1024} KB of text, {len(p.scripts)} scripts, {len(p.images)} pictures (over his own slow line, so compare only)','Connection: '+str(got.get('tls','not read')),'Made with: '+(', '.join(n for r,n in TECH if re.search(r,text,re.I)) or 'nothing recognized'),'','SAFETY FROM OUTSIDE','good: '+', '.join(good),'weak: '+(', '.join(bad) or 'nothing found'),'','FOR SEARCH ENGINES AND PEOPLE',*[('ok   ' if k else 'weak ')+n+': '+str(v)[:170] for n,v,k in seo],'','HEADINGS',*[t+' '+x for t,x in p.heads[:22]],'','WHAT STANDS THERE',p.words()[:2600]]
    for l in own:
        r=got.get(l);q=parse(r[0],r[3]) if isinstance(r,tuple) else None
        lines+=['','PAGE '+l+(f'  status {r[1]}, {r[4]} s' if q else '  '+str(r or 'too slow')),*((['title: '+q.title,'headings: '+' | '.join(x for _,x in q.heads[:8]),q.words()[:650]]) if q else [])]
    return dict(message=f'Looked through {u.netloc}: {1+sum(isinstance(got.get(l),tuple) for l in own)} pages. This is what a visitor can see, not a test of its server.',localText='\n'.join(lines))
