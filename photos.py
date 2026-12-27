"""Eyes for his files: a photo, a drawing, a screenshot or one page of a PDF goes to NYX as a picture, with what the file itself tells (size, camera, time, place).
Windows does the work, nothing is installed. The picture goes to the AI, the file stays where it is."""
import base64,json,os,re,subprocess,tempfile
from pathlib import Path
KINDS={'.png','.jpg','.jpeg','.bmp','.gif','.tif','.tiff','.webp','.heic','.heif','.jfif','.ico'}
WIDE=1400
SCRIPT=(Path(__file__).with_name('Photo.ps1'))
def look(path,page=0,crop=None,wide=WIDE):
    """(the picture as JPEG, facts)"""
    with tempfile.TemporaryDirectory() as t:
        to=Path(t)/'p.jpg';ask=dict(file=str(path),to=str(to),page=page,crop=crop,wide=wide)
        try:r=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-STA','-EncodedCommand',base64.b64encode(SCRIPT.read_text(encoding='utf8').encode('utf-16-le')).decode()],capture_output=True,timeout=45,env=dict(os.environ,NYX_PHOTO=base64.b64encode(json.dumps(ask).encode()).decode()),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except (OSError,subprocess.TimeoutExpired):raise ValueError('Windows could not open that picture.') from None
        said=r.stdout.decode('utf8','replace')
        try:facts=json.loads(said[said.index('{'):])
        except ValueError:facts=dict(failed='no answer')
        if not to.is_file():raise ValueError('That page is not in the PDF, it has '+str(facts.get('pages'))+'.' if 'nopage' in str(facts.get('failed')) else 'Windows can not read that picture'+('. For HEIC photos it needs the free "HEIF Image Extensions" from the Store.' if path.suffix.casefold() in ('.heic','.heif') else '.'))
        return to.read_bytes(),facts
def drawn(path,to,wide=1200,high=0):
    """A vector drawing or a page of his own as a picture: Edge draws it, without a window and without his profile."""
    exe=next((p for p in (Path(os.environ.get(k,'C:/x'))/'Microsoft'/'Edge'/'Application'/'msedge.exe' for k in ('ProgramFiles(x86)','ProgramFiles')) if p.is_file()),None)
    if not exe:raise ValueError('Edge is missing, so I can not draw it.')
    if not high:
        m=re.search(r'viewBox="\s*[-\d.]+[ ,]+[-\d.]+[ ,]+([\d.]+)[ ,]+([\d.]+)',path.read_text(encoding='utf8',errors='replace')[:4000]) if path.suffix.casefold()=='.svg' else None;high=round(wide*float(m[2])/float(m[1])) if m and float(m[1]) else round(wide*.7)
    high=max(100,min(4000,high))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        page=path
        if path.suffix.casefold()=='.svg':page=Path(t)/'p.html';page.write_text('<style>html,body{margin:0;background:transparent}img{display:block;width:100vw;height:100vh;object-fit:contain}</style><img src="'+path.as_uri()+'">',encoding='utf8')
        try:subprocess.run([str(exe),'--headless=new','--disable-gpu','--no-first-run','--hide-scrollbars','--user-data-dir='+t+'\\u','--default-background-color=00000000',f'--window-size={wide},{high}','--virtual-time-budget=4000','--screenshot='+str(to),page.as_uri()],capture_output=True,timeout=40,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except (OSError,subprocess.TimeoutExpired):pass
    if not Path(to).is_file():raise ValueError('That could not be drawn. Look whether the file has a mistake.')
def see(mind,path,text):
    """For NYX. text: the page of a PDF, a part of the picture as "x,y to x,y" in thousandths to see it closer, or more pictures to compare, one path in each line."""
    import file_requests,hands,study
    if path.suffix.casefold() in ('.svg','.html','.htm') and path.is_file():
        # His own drawing: look at it, or keep it as a PNG for a website or a shirt.
        m=re.match(r'\s*save\s*:\s*(\S.*?\.png)(?:\s+(\d{2,4}))?\s*$',text,re.I);wide=int(m[2] or 1600) if m else 1200
        with tempfile.TemporaryDirectory() as t:
            shot=Path(t)/'p.png';drawn(path,shot,wide);raw=shot.read_bytes();data,facts=look(shot)
        if m:
            to=hands.place(m[1])
            if to.exists() and to not in mind.talk.made:raise ValueError(f'"{to.name}" is already there and is not from me. Use another name.')
            to.parent.mkdir(parents=True,exist_ok=True);to.write_bytes(raw);mind.talk.made.add(to)
        mind.picture='data:image/jpeg;base64,'+base64.b64encode(data).decode()
        return dict(message='The picture is in the next message.'+(' It is saved as '+hands.inside(to)+', '+str(facts.get('width'))+' x '+str(facts.get('height'))+'.' if m else ''),localText=path.name)
    if study.private(path):raise ValueError('That looks private, so I do not look at it.')
    if path.is_dir():
        found=sorted((p for p in path.iterdir() if p.suffix.casefold() in KINDS),key=lambda p:-p.stat().st_mtime)
        return dict(message=f'{len(found)} pictures in {path.name}. Look at one of them, or at up to 4 with the other paths in text, one in each line.',localText='\n'.join(p.name+', '+file_requests.size(p.stat().st_size) for p in found[:60]) or 'None.')
    m=re.fullmatch(r'\s*(\d{1,4})\s*,\s*(\d{1,4})\s*to\s*(\d{1,4})\s*,\s*(\d{1,4})\s*',text,re.I);crop=[int(v) for v in m.groups()] if m else None;page=0
    if crop and not (0<=crop[0]<crop[2]<=1000 and 0<=crop[1]<crop[3]<=1000):raise ValueError('Give the part as "left,top to right,bottom", each from 0 to 1000.')
    if path.suffix.casefold()=='.pdf':page=int(re.search(r'\d+',text)[0]) if re.search(r'\d',text) and not crop else 1
    elif path.suffix.casefold() not in KINDS:raise ValueError('That is no picture. Use files read for its text.')
    more=[hands.near(mind,hands.meant(mind,l)) for l in text.splitlines() if l.strip()][:3] if not crop and not page and re.search(r'\.\w{3,4}\s*$',text) else []
    pictures,facts=[],[]
    for f in [path,*more]:
        if f.suffix.casefold() not in KINDS|{'.pdf'} or study.private(f):raise ValueError(f'"{f.name}" is no picture for this.')
        data,x=look(f,page if f==path else 0,crop if f==path else None,WIDE if not more else 1000);pictures.append('data:image/jpeg;base64,'+base64.b64encode(data).decode())
        facts.append(f.name+': '+', '.join(filter(None,(f"{x.get('width')} x {x.get('height')}",file_requests.size(f.stat().st_size),f'page {page} of {x["pages"]}' if x.get('pages') else '','taken '+x['taken'] if x.get('taken') else '','camera '+x['camera'] if x.get('camera') else '','place '+x['place'] if x.get('place') else ''))))
    mind.picture=pictures if len(pictures)>1 else pictures[0]
    return dict(message=('The pictures are' if len(pictures)>1 else 'The picture is')+' in the next message.',localText='\n'.join(facts))
