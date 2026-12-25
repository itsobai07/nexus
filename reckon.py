"""A calculator for NYX. An AI is bad at adding up tables in its head, so it writes a few lines of Python and gets the exact result.
The code only calculates: it is checked first, it runs in a process of its own without files, internet or the system, and it ends after eight seconds."""
import ast,json,os,re,subprocess,sys

FINE={'math','statistics','datetime','collections','itertools','functools','re','string','decimal','fractions','random','json','csv','io','textwrap','operator','bisect','heapq','calendar','base64','binascii','hashlib','zlib','struct'}
NOT_ALLOWED={'eval','exec','compile','open','input','globals','locals','vars','breakpoint','getattr','setattr','delattr','memoryview','exit','quit','help','type','object','super','classmethod','staticmethod','property'}
def check(code):
    """Raises when the code does more than calculate."""
    if not isinstance(code,str) or not code.strip():raise ValueError('Write a few lines of Python that print the result.')
    if len(code)>6000:raise ValueError('That is too long for a calculation.')
    try:tree=ast.parse(code)
    except SyntaxError as e:raise ValueError(f'The calculation has a mistake in line {e.lineno}: {e.msg}.') from None
    for n in ast.walk(tree):
        for m in [a.name for a in n.names] if isinstance(n,ast.Import) else [n.module or ''] if isinstance(n,ast.ImportFrom) else []:
            if m.split('.')[0] not in FINE:raise ValueError('A calculation may not use '+m+'. It has no files and no system: the file is in text and rows already.')
        name=n.id if isinstance(n,ast.Name) else n.attr if isinstance(n,ast.Attribute) else ''
        if isinstance(n,ast.Name) and name in NOT_ALLOWED or name.startswith('_') and name!='_' or name in ('modules','sys','os','builtins','codecs','f_globals','gi_frame','cr_frame','tb_frame','func_globals','mro','format_map') or isinstance(n,(ast.AsyncFunctionDef,ast.Await,ast.ClassDef)):raise ValueError('A calculation may not use '+(name or 'classes')+'.')
        # A text such as "{0.__class__}" would reach inside of things.
        if isinstance(n,ast.Constant) and isinstance(n.value,str) and '__' in n.value and '{' in n.value:raise ValueError('That text looks strange for a calculation.')
    return code
WRAP='''import sys,json,io
sys.stdin.reconfigure(encoding='utf8');sys.stdout.reconfigure(encoding='utf8')
box=json.loads(sys.stdin.read());text=box['text'];code=box['code'];rows=[]
if text:
    import csv
    first=text.lstrip('\\ufeff').splitlines()[0] if text.strip() else ''
    mark=max(',;\\t|',key=first.count)
    if first.count(mark):rows=[{(k or '').strip():(v or '').strip() if isinstance(v,str) else v for k,v in r.items()} for r in csv.DictReader(io.StringIO(text.lstrip('\\ufeff')),delimiter=mark)]
import builtins
safe={k:getattr(builtins,k) for k in dir(builtins) if k not in set(box['no']) and not k.startswith('_')}
real=builtins.__import__
def some(name,*a,**k):
    if name.split('.')[0] not in box['fine']:raise ImportError(name+' is not here')
    return real(name,*a,**k)
safe['__import__']=some
for m in box['fine']:real(m)
sys.addaudithook(lambda event,args:(_ for _ in ()).throw(PermissionError('A calculation has no '+event)) if event.split('.')[0] in ('open','os','subprocess','socket','shutil','ctypes','winreg','urllib','http','ftplib','smtplib','sqlite3','webbrowser','glob','tempfile') else None)
exec(compile(code,'calculation','exec'),{'__builtins__':safe,'text':text,'rows':rows})
'''
def run(code,text=''):
    """What the code printed."""
    check(code)
    keep={k:os.environ[k] for k in ('SYSTEMROOT','WINDIR') if k in os.environ}
    p=subprocess.Popen([sys.executable,'-I','-S','-B','-c',WRAP],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=keep,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:out,wrong=p.communicate(json.dumps(dict(code=code,text=text[:2_000_000],fine=sorted(FINE),no=sorted(NOT_ALLOWED))).encode(),timeout=8)
    except subprocess.TimeoutExpired:
        p.kill();p.communicate();raise ValueError('The calculation took longer than eight seconds, so it was ended.') from None
    said=out.decode('utf8','replace').strip()
    if p.returncode:raise ValueError('The calculation stopped: '+(wrong.decode('utf8','replace').strip().splitlines() or ['no reason'])[-1][:220]+(' It printed before: '+said[:300] if said else ''))
    if not said:raise ValueError('The calculation printed nothing. Use print() for the result.')
    return said[:4000]
