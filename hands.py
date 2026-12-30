"""NYX's hands and eyes in any ordinary app: look at the controls, press them, type, use shortcuts, look at a picture of the window,
and make or arrange files. The user allows an app once for a job. Sending, buying, deleting and the like get their own card every time."""
from pathlib import Path
import json,re,time
import control,file_requests,interaction,nyx,operations,tasks,trust

ALLOWED=600             # seconds one yes for an app lasts
SHOWN,LINES=130,45
# Buttons that act on the world outside, cost something or cannot be taken back.
YOURS=re.compile(r'\b(?:send|post|submit|publish|share|tweet|reply all|forward|buy|pay|purchase|order now|place order|check ?out|donate|transfer|subscribe|unsubscribe|delete|remove|discard|trash|erase|clear all|clear data|empty|block|report|'
                 r'sign (?:out|up)|log ?out|register|create (?:an )?account|install|uninstall|accept|agree|authori[sz]e|grant|call|dial|join (?:now|meeting|call)|leave|reset|shut ?down|deploy|merge|push|force)\b',re.I)
SECRET_PAGE=re.compile(r'\b(?:sign in|log ?in|checkout|payment|billing|bank|password|two-factor|captcha|user account control)\b',re.I)
CHATS=re.compile(r'whatsapp|discord|telegram|slack|teams|signal|messenger|outlook|gmail|\bmail\b|instagram',re.I)

def find(app):
    """The one open window he means."""
    rows=[r for r in operations.window_matches(app) or [r for r in tasks.apps() if r['name'].casefold()==called.get(app.casefold())] if not str(r.get('title','')).startswith('NEXUS // ')]
    if not rows:raise ValueError(where_else(app) or f'No window of {app} is open. Open it first with do("open {app}").')
    good=[r for r in rows if interaction.eligible(r) or r.get('state')=='minimized' and interaction.eligible(dict(r,state='normal'))]
    if not good:raise ValueError(tasks.ADMIN if rows[0].get('admin') else f'I may not work in {app}. Terminals, password managers and Windows security stay with him.')
    row=next((r for r in good if r.get('active')),good[0])
    # A question of the app stands in front and blocks the rest. Then that is the window to work in.
    return tasks.dialog(row) or row

def where_else(app):
    """Windows of NEXUS and pages in its browser are no apps of Windows. He gets the right tool named."""
    import brain,browser
    name=app.casefold().replace('nexus','').strip()
    if name in brain.OWN and name!='browser':return f'{app} is a window of NEXUS. Use the tool nexus: open, look, press and type with its numbers.'
    if name in ('browser','gmail','mail','youtube') or browser.running() and any(name and name in (t.title+' '+t.url).casefold() for t in browser._tabs.values()):return f'{app} stands in the browser of NEXUS. Use the tool web: look, click and type with its numbers.'
    return ''
called={}       # the name he or NYX used for an app: its program. "X-11 PRO Gaming mouse" opens a window called "Mouse Drive Beta" 

def front(row,stopped):
    """Bring it forward, so he can watch and the keys reach the right window."""
    if row.get('dialog'):
        if not tasks.front_dialog(row):raise ValueError('The question "'+(row['title'] or row['dialog'])[:60]+'" in front of '+row['name']+' did not come to the front. Look again.')
        if stopped():raise ValueError('Stopped.')
        return row
    if row.get('state')=='minimized' or not row.get('active'):
        seen=tasks.act(row['id'],'focus',row['hw'])
        if not seen['ok']:raise ValueError(seen['message'])
        time.sleep(.5)
    if stopped():raise ValueError('Stopped.')
    now=next((r for r in tasks.apps() if r['id']==row['id'] and r['hw']==row['hw']),None)
    if not now:raise ValueError('That window closed.')
    return now

def look(mind,app):
    """The controls and texts that are there now, with numbers."""
    row=front(find(app),mind.stopped)
    try:items,lines,partial=interaction.scan(row,mind.stopped)
    except ValueError:items,lines,partial=[],[],True
    seen,rows=set(),[]
    for item in items:
        name=' '.join(item['name'].split())
        key=(item['role'],name,item.get('area'))
        if not name or key in seen:continue
        seen.add(key);rows.append(item)
    if len(rows)>SHOWN:rows=sorted(sorted(rows,key=lambda i:(i['op']!='fill',i['role'] not in ('Button','MenuItem','TabItem','ListItem','Hyperlink','ComboBox','CheckBox')))[:SHOWN],key=items.index)
    mind.seen[row['name'].casefold()]=(row,rows)
    out=dict(window=row['title'][:120],**(dict(question='This window stands in front of '+row['dialog'][:80]+' and blocks it. Answer it first.') if row.get('dialog') else {}),controls=[f"{n} {i['role']} {' '.join(i['name'].split())[:70]}"+(' (field, has text)' if i['op']=='fill' and i.get('full') else ' (empty field)' if i['op']=='fill' else '') for n,i in enumerate(rows,1)],texts=[l[:140] for l in lines[:LINES]])
    if len(rows)<4:out['hint']='This app shows few controls. Use shortcuts and typing, or action "see" for a picture.'
    return out

def permit(mind,row):
    """None when he already allowed this app for this job, else a card."""
    if SECRET_PAGE.search(row['title']):raise ValueError('This page is about signing in or paying. That part is his.')
    if trust.free() or mind.talk.allowed.get(row['name'].casefold(),0)>time.monotonic():return None
    return mind.session.review('hands',(row['name'],row['title'],mind.said),mind.ticket,tab=mind.tab)

def press(mind,app,number):
    row,items=mind.seen.get(find(app)['name'].casefold(),(None,[]))
    if not row or not 1<=number<=len(items):raise ValueError('Look at the app first, then use a number from that list.')
    row,item=front(find(app),mind.stopped),items[number-1]
    if item['op']=='fill':raise ValueError('That is a field. Use action type with its number.')
    name=' '.join(item['name'].split())
    if YOURS.search(name):return mind.session.ui.review_control(mind.session,row,item,'',mind.tab,mind.ticket,automatic=True)
    interaction.probe(row,mind.stopped,dict(item=item,text=''))
    return after(mind,app,'Pressed "'+name[:60]+'".')

# In a code editor a terminal may have the cursor, and typing there would run commands. So text goes only into its command box.
CODE={'code','cursor','devenv','rider64','pycharm64','idea64','windsurf','antigravity'}
BOX=(['ctrl','shift','p'],['f1'],['ctrl','p'],['ctrl','g'],['ctrl','f'],['ctrl','n'])
RUNS=re.compile(r'terminal|\brun\b|debug|\btask\b|\bexec|install|uninstall|trust|sign|settings sync|developer',re.I)
def write(mind,app,number,text):
    nyx.safe_text(text)
    if interaction.tells_secret(text):raise ValueError('This text tells a password, a code or a card number. Write it without that. Passwords he types himself.')
    row=front(find(app),mind.stopped)
    chat=CHATS.search(row['name']+' '+row['title'])
    if number:
        old,items=mind.seen.get(row['name'].casefold(),(None,[]))
        if not old or number>len(items) or items[number-1]['op']!='fill':raise ValueError('That number is no field. Look again.')
        item=items[number-1]
        if item.get('full') and not row.get('dialog'):raise ValueError('That field already has text. I do not overwrite his words.')
        interaction.probe(row,mind.stopped,dict(item=item,text=text))
        interaction.remember_typed(row['id'],item['name'],text)
        return after(mind,app,'Typed into "'+item['name'][:50]+'".')
    if row['name'].casefold() in CODE and (not mind.box or '\n' in text or len(text)>120 or RUNS.search(text)):raise ValueError('In a code editor I type only into the command box: keys ctrl+shift+p first, then one command such as "View: Close All Editors", then enter. Code belongs in a file: use files new_file and open it there. Running things is his.')
    if row['name'].casefold() in ('excel','powerpnt') and not row.get('dialog') and re.search(r'[\n\t]',text):raise ValueError('Do not type whole tables or slides. Write the finished file with files new_file, like Desktop/Costs.xlsx or Desktop/Robot.pptx, and open it. Single cells: app set "cell: B2 = 5".')
    if chat and '\n' in text:raise ValueError('In a chat a new line sends the message. Type one line.')
    control.write(row,text)
    out=after(mind,app,'Typed '+str(len(text))+' characters where the cursor is.')
    seen=' '.join(' '.join([*(out.get('now') or {}).get('texts',[]),*(out.get('now') or {}).get('controls',[])]).split())
    if ' '.join(text.split())[:18] not in seen:out['message']+=' NEXUS can not see it in the window. Check with see (or app set "read" in Word, Excel and PowerPoint) before you say that it is there.'
    return out

def shortcut(mind,app,text):
    names=control.combination(text)
    row=front(find(app),mind.stopped)
    outside=CHATS.search(row['name']+' '+row['title'])
    # These send, delete or close. A card asks for exactly this one.
    if names==['alt','f4'] or 'delete' in names or names in (['ctrl','enter'],['enter']) and outside:return mind.session.review('shortcut',(row['id'],row['hw'],row['name'],row['title'],tuple(names)),mind.ticket,tab=mind.tab)
    if row['name'].casefold() in CODE:
        if names[-1] in ('f5','backquote'):return mind.session.review('shortcut',(row['id'],row['hw'],row['name'],row['title'],tuple(names)),mind.ticket,tab=mind.tab)
        mind.box=names in BOX or mind.box and names[-1] not in ('enter','esc')
    control.combo(row,names)
    return after(mind,app,'Pressed '+'+'.join(names)+'.')

def point(mind,app,text):
    """A place in the last picture, in thousandths of its width and height."""
    m=re.fullmatch(r'\s*(?:(click|double|right|move|drag|scroll)\s*:?\s+)?(\d{1,4})\s*[, ]\s*(\d{1,4})(?:\s*(?:to|>|-)\s*(\d{1,4})\s*[, ]\s*(\d{1,4})|\s+(up|down)(?:\s+(\d{1,2}))?)?\s*',text,re.I);kind=(m[1] or 'click').casefold() if m else ''
    if not m or max(int(v or 0) for v in (m[2],m[3],m[4],m[5]))>1000 or (kind=='drag')!=bool(m[4]) or (kind=='scroll')!=bool(m[6]):raise ValueError('Give the place as "x,y", each from 0 to 1000. Also: "double x,y", "right x,y", "move x,y", "drag x,y to x,y", "scroll x,y down 5".')
    row=front(find(app),mind.stopped)
    if mind.pictured!=row['hw']:raise ValueError('Use action "see" first, then point into that picture.')
    at=lambda a,b:(int(a)/1000,int(b)/1000)
    if kind=='click':control.click(row,*at(m[2],m[3]))
    else:control.mouse(row,kind,at(m[2],m[3]),at(m[4],m[5]) if m[4] else None,(1 if (m[6] or '').casefold()=='up' else -1)*min(30,int(m[7] or 5)))
    return after(mind,app,{'click':'Clicked there.','double':'Double clicked there.','right':'Right clicked there. Its menu may be open: see.','move':'The mouse rests there.','drag':'Dragged it.','scroll':'Scrolled.'}[kind])

def see(mind,app):
    row=front(find(app),mind.stopped)
    if interaction.SENSITIVE.search(row['title']) or SECRET_PAGE.search(row['title']):raise ValueError('I do not take a picture of that window.')
    picture=interaction.probe(row,mind.stopped,capture='small').get('image')
    if not picture:raise ValueError('Windows gave no picture of that window.')
    mind.picture=picture if picture.startswith('data:') else 'data:image/png;base64,'+picture
    mind.pictured=row['hw']
    return dict(message='The picture of "'+row['title'][:80]+'" is in the next message.')

def after(mind,app,done):
    """What changed. Saves a second question."""
    time.sleep(.7)
    if mind.stopped():raise ValueError('Stopped.')
    try:now=look(mind,app)
    except ValueError as error:return dict(message=done+' '+str(error))
    return dict(message=done,now=now)

def change(mind,app,text):
    """Word, Excel and PowerPoint change the open document themselves, and say what is there afterwards."""
    import office
    row=find(app);name=office.PROG.get(row['name'].casefold())
    if not name:raise ValueError('set works in Word, Excel and PowerPoint. In other apps use look, press, type and keys.')
    m=re.fullmatch(r'\s*([a-z]+)\s*[:=]?\s*(.*)',text,re.I|re.S);op,value=(m[1].casefold(),m[2].strip()) if m else ('','')
    # Several orders in one text, such as "size: 16" and "save" below it.
    many=[l for l in text.strip().split('\n') if l.strip()]
    if len(many)>1 and op not in ('cell','add','replace') and all(re.match(r'\s*(?:'+'|'.join(office.OPS)+r')\b',l,re.I) for l in many):return dict(message=' '.join(change(mind,app,l)['message'] for l in many)[:900])
    if op not in office.OPS:raise ValueError('set knows: '+', '.join(office.OPS)+'. Like "size: 16" or "cell: B2 = 5".')
    if op=='size' and not (re.fullmatch(r'\d{1,3}(?:\.5)?(?: ?pt)?',value) and 1<=float(value.split('p')[0])<=400):raise ValueError('Give a size such as "size: 16".')
    if op=='font' and not re.fullmatch(r'[\w .-]{2,40}',value):raise ValueError('Give a font such as "font: Arial".')
    if op=='cell' and len(several:=[c for c in re.split(r'[;,]?\s*(?:\n\s*(?:cell\s*:)?|\bcell\s*:)\s*',value) if c.strip()])>1:
        # Many cells in one order, one after the other.
        if len(several)>60:raise ValueError('At most 60 cells at once. For more write the whole file again.')
        return dict(message=' '.join(change(mind,app,'cell: '+c)['message'] for c in several)[:900])
    if op=='cell' and not re.fullmatch(r'\s*[A-Za-z]{1,3}\d{1,6}\s*=.*',value,re.S):raise ValueError('Write it as "cell: B2 = 5" or "cell: B2 = =SUM(B3:B9)".')
    if op=='replace' and (' => ' not in value or not value.split(' => ')[0].strip()):raise ValueError('Write it as "replace: old words => new words".')
    if op in ('cell','add','replace') and nyx.has_secret(value):raise ValueError('That looks private.')
    if op=='size':value=value.split('p')[0].strip()
    if op=='save':
        kind=next(k for k,v in office.KINDS.items() if v==name)
        full=place(value or 'Desktop/'+(re.sub(r'[^\w -]','',re.sub(r'\.\w{3,4}$','',(row.get('dialog') or row['title']).split(' - ')[0].strip())).strip() or name)+kind)
        value=str(full if full.suffix.casefold()==kind else full.with_name(full.name+kind))
    if mind.stopped():raise ValueError('Stopped.')
    out=office.ask(name,op,value)
    return dict(message=out['said'],**(dict(localText=out['text'][:9000]) if out.get('text') else {}))

def work(mind,app,action,number,text):
    if action=='set':return change(mind,app,text)
    if action=='look':return dict(message='Looked.',now=look(mind,app))
    if action=='see':return see(mind,app)
    return {'press':lambda:press(mind,app,number),'type':lambda:write(mind,app,number,text),'keys':lambda:shortcut(mind,app,text),'point':lambda:point(mind,app,text)}[action]()

# ---- Files. Only inside his own folders, and never over something that is already there.
ROOTS=('Desktop','Documents','Downloads','Pictures','Music','Videos','NEXUS')       # NEXUS is the storage of NEXUS itself
DOTTED=re.compile(r'\.[A-Za-z][\w-]*(?:\.[\w-]+)*')      # .gitignore, .claude-plugin, .env.example belong to many projects
def place(path,must=None):
    """A path like Desktop/David/main.py, checked part by part."""
    parts=[p for p in re.split(r'[\\/]+',path.strip().strip('"')) if p]
    home=[p for p in str(operations.HOME).replace('\\','/').split('/') if p]
    if len(parts)>len(home) and [p.casefold() for p in parts[:len(home)]]==[p.casefold() for p in home]:parts=parts[len(home):]
    root=next((r for r in ROOTS if parts and r.casefold()==parts[0].casefold()),None)
    if not root or any(not (file_requests.plain_name(p) or DOTTED.fullmatch(p) and p.casefold() not in ('.git','.ssh')) or len(p)>120 for p in parts[1:]):raise ValueError('Give a path inside '+', '.join(ROOTS)+', like Desktop/David/main.py.')
    full=operations.HOME/root
    for part in parts[1:]:
        if full.exists() and not operations.ordinary(full):raise ValueError('I do not follow links or special folders.')
        full=full/part
    if must is True and not full.exists():raise ValueError(f'"{full.name}" is not in {full.parent.name}.')
    if must is False and full.exists():raise ValueError(f'{full.parent.name} already has "{full.name}". I do not write over it. Use another name.')
    return full
RISKY=re.compile(r'\.(?:exe|com|scr|msi|bat|cmd|ps1|psm1|vbs|vbe|js|jse|wsf|wsh|hta|reg|lnk|url|pif|cpl|dll|sys|jar|scf|inf)$',re.I)
def inside(path):return str(path.relative_to(operations.HOME)).replace('\\','/')

def starts(full):
    """A file that Windows would start by a double click. A .js inside a project folder of NEXUS is the code of a page or an extension."""
    return bool(RISKY.search(full.name)) and not (full.suffix.casefold()=='.js' and free_place(full.parent))
def free_place(full):
    """The storage of NEXUS: NYX may arrange everything there. Undo and the Recycle Bin stay behind it."""
    import explorer
    return explorer.within(full,explorer.storage()) and not explorer.same(full,explorer.storage()) and all(not explorer.same(full,explorer.storage()/n) for n in explorer.SHELVES)
def mistakes(full,text):
    """A look at new code without running it."""
    try:
        if full.suffix=='.py':compile(text,full.name,'exec')
        elif full.suffix=='.json':json.loads(text)
        else:return ''
    except SyntaxError as e:return f' It has a mistake in line {e.lineno}: {e.msg}. Correct it now.'
    except ValueError as e:return ' It has a mistake: '+str(e)[:120]+'. Correct it now.'
    return ' No mistakes in it.'
def meant(mind,path,beside=None):
    """"Downloads" and "Desktop" alone mean the ones of NEXUS, when something is in there or the thing beside it is from there."""
    import explorer
    first,_,rest=path.strip().replace('\\','/').partition('/')
    name=next((n for n in explorer.SHELVES if n.casefold()==first.casefold()),None)
    if not name or re.search(r'\bwindows\b',getattr(mind,'said',''),re.I):return path
    shelf=explorer.storage()/name
    inside=(shelf/rest).exists() and not (operations.HOME/name/rest).exists() if rest else shelf.is_dir() and any(shelf.iterdir())
    return 'NEXUS/'+name+('/'+rest if rest else '') if inside or beside and explorer.within(beside,explorer.storage()) and shelf.is_dir() else path
def near(mind,path):
    """The thing he means, also when the name is not exact or it lies on the other desktop: he has one in Windows and one in NEXUS."""
    try:return place(path,True)
    except ValueError:
        import difflib,explorer
        parts=[p for p in re.split(r'[\\/]+',path.strip()) if p]
        if parts and parts[0].casefold()=='nexus':parts=parts[1:]
        name=next((n for n in explorer.SHELVES if parts and n.casefold()==parts[0].casefold()),None)
        # The same place on the other side: Pictures/Screenshots exists in Windows and in NEXUS.
        for other in ('/'.join(parts),'NEXUS/'+'/'.join(parts)) if name else ():
            try:return place(other,True)
            except ValueError:pass
        if not name or len(parts)!=2:raise
        plain=lambda n:re.sub(r'[\W_]+','',n.casefold())
        both={plain(p.name):p for base in (operations.HOME/'OneDrive'/name,operations.HOME/name,explorer.storage()/name) if base.is_dir() for p in base.iterdir()}
        found=difflib.get_close_matches(plain(parts[1]),both,1,.7) or [k for k in both if plain(parts[1]) and plain(parts[1]) in k][:2]
        if len(found)!=1:raise
        return place(inside(both[found[0]]),True)
def content(full):
    """The text of a file, for reading and calculating."""
    import office
    if not full.is_file():raise ValueError('That is a folder, not a file.' if full.is_dir() else 'That file is not there.')
    if full.suffix.casefold() in office.KINDS:return office.as_csv(full) if full.suffix.casefold()=='.xlsx' else office.read(full)
    if full.stat().st_size>2_000_000:raise ValueError('That file is too big for this.')
    try:return full.read_text(encoding='utf-8-sig')
    except UnicodeError:raise ValueError('That is not a text file.') from None
def calculate(mind,code,path):
    import reckon
    text=content(near(mind,meant(mind,path))) if path.strip() else ''
    return dict(message='Calculated.',localText=reckon.run(code,text))
def changed(old,text):
    """The new text of a file: every old part has to stand there exactly once."""
    new=old
    for part in re.split(r'\n\s*-{3,}\s*\n',text.replace('\r\n','\n').strip('\n')):
        a,mark,b=('\n'+part+'\n').partition('\n=>\n')
        if not mark:a,mark,b=part.partition(' => ')
        a,b=a.strip('\n'),b.strip('\n')
        if not mark or not a.strip():raise ValueError('For edit write the exact old lines, then a line with only =>, then the new lines.')
        if new.count(a)>1:raise ValueError('These lines are there several times, take more lines around them: '+a[:160])
        if not new.count(a):
            # A wrong number of spaces at the start of the lines is the usual reason.
            loose=[m for m in re.finditer(r'(?m)^[ \t]*'+r'[ \t]*\n[ \t]*'.join(re.escape(l.strip()) for l in a.split('\n'))+r'[ \t]*$',new)]
            if len(loose)!=1:raise ValueError(('These lines are not in the file: ' if not loose else 'These lines are there several times, take more lines around them: ')+a[:160]+'. Read the file and copy them exactly.')
            m=loose[0];gap=re.match(r'[ \t]*',m[0])[0];first=re.match(r'[ \t]*',a)[0];b='\n'.join(gap+l.removeprefix(first) if l.strip() else l for l in b.split('\n'));new=new[:m.start()]+b+new[m.end():]
        else:new=new.replace(a,b)
    if new==old:raise ValueError('That changes nothing.')
    return new
def edit(mind,full,new):
    """Changes a file. His own files show a card with the lines first, and undo brings the old text back."""
    if starts(full):raise ValueError('I do not write files that Windows starts by a double click, such as '+full.suffix+'. In a project use .py, or .js in its own folder.')
    if nyx.has_secret(new) and not nyx.has_secret(content(full)):raise ValueError('That text looks like it holds a key or password.')
    if full in mind.talk.made or free_place(full):return write_over(mind.session,full,content(full),new,mind.talk.made)
    return mind.session.review('files',('edit',str(full),new,content(full)),mind.ticket,tab=mind.tab)
def write_over(session,full,old,new,mine=None):
    if content(full)!=old:raise ValueError('The file changed in the meantime. Read it again.')
    before=full.read_bytes();ends='\r\n' if b'\r\n' in before else '\n'
    full.write_bytes((b'\xef\xbb\xbf' if before.startswith(b'\xef\xbb\xbf') else b'')+new.replace('\r\n','\n').replace('\n',ends).encode('utf8'))
    if hasattr(mine,'touch'):mine.touch(full)
    session.remember_undo('the file '+full.name,lambda t:(full.write_bytes(before),'Put the old text of '+full.name+' back.')[1])
    return dict(message='Changed '+inside(full)+'.'+mistakes(full,new))
def difference(old,new,most=14):
    """The lines that go and come, for the card."""
    import difflib
    out=[l for l in difflib.unified_diff(old.splitlines(),new.splitlines(),lineterm='',n=0) if not l.startswith(('---','+++','@@'))]
    return out[:most]+([f'and {len(out)-most} more lines'] if len(out)>most else [])
# What NYX wrote for Word, Excel and PowerPoint, so he can change it later instead of clicking around in the program.
def own_texts():
    import json
    try:return json.loads((nyx.DATA/'made.json').read_text(encoding='utf8'))
    except (OSError,ValueError):return {}
def keep_text(full,text):
    import json
    found=own_texts();found.pop(str(full),None);found[str(full)]=[round(full.stat().st_mtime,2),text[:30000]]
    nyx.DATA.mkdir(parents=True,exist_ok=True);(nyx.DATA/'made.json').write_text(json.dumps(dict(list(found.items())[-40:]),ensure_ascii=False),encoding='utf8')
def files(mind,action,path,text):
    s,mine=mind.session,mind.talk.made
    if action not in ('new_folder','new_file','find','doubles'):path=meant(mind,path)
    if action in ('find','doubles'):
        import finder
        if action=='doubles':
            r=finder.copies(s,{});return dict(message=f"{len(r['groups'])} files are there more than once, {file_requests.size(r['free'])} could be freed.",localText='\n'.join(g['name']+', '+file_requests.size(g['size'])+': '+g['keep']+' | '+' | '.join(g['extra']) for g in r['groups'][:20]) or 'None.')
        r=finder.ask(s,dict(text=text or path));return dict(message=f"{len(r['items'])} found, {r['said']}.",localText='\n'.join(i['at']+'\\'+i['n']+', '+(file_requests.size(i['s']) if not i['d'] else 'folder')+', '+time.strftime('%d %b %Y',time.localtime(i['m'])) for i in r['items'][:25]) or 'Nothing. Try other words.')
    if action=='new_folder':
        full=place(path,False)
        full.mkdir(parents=True)
        mine.add(full)
        s.remember_undo('the new folder',lambda t,f=full:(f.rmdir(),'Removed the empty folder '+f.name+'.')[1])
        return dict(message='Created the folder '+inside(full)+'.')
    if action=='new_file':
        full=place(path)
        if starts(full):raise ValueError('I do not write files that Windows starts by a double click, such as '+full.suffix+'. In a project use .py, or .js in its own folder.')
        import office
        if full.exists() and full not in mine and str(full) not in own_texts():
            if full.is_dir() or full.suffix.casefold() in office.KINDS or not text.strip():raise ValueError(f'"{full.name}" is already there and is not from me. Use another name.')
            return edit(mind,full,text if text.endswith('\n') else text+'\n')
        if nyx.has_secret(text):raise ValueError('That text looks like it holds a key or password.')
        if not text.strip() and not re.search(r'\b(?:empty|blank)\b',mind.said,re.I):raise ValueError('That file would be empty. When you offered him something before, write exactly that now, complete. When nothing says what belongs in it, ask him in one short question and do nothing else.')
        import office
        kind=full.suffix.casefold()
        if kind in ('.doc','.xls','.ppt'):raise ValueError('Use the new kind: '+kind+'x.')
        data,inside_it=office.make(kind,text) if kind in office.KINDS else (text.replace('\r\n','\n').encode('utf8'),f'{len(text.splitlines())} lines')
        full.parent.mkdir(parents=True,exist_ok=True)
        before=full.read_bytes() if full.exists() else None
        again=''
        try:full.write_bytes(data)
        except PermissionError:
            # It is open. When he changed nothing in it, it is closed, written and opened again. What he typed is never lost.
            try:
                if kind not in office.KINDS:raise ValueError('open')
                office.ask(office.KINDS[kind],'close',str(full));time.sleep(.5);full.write_bytes(data);again=' It was open and unchanged, so the old one was closed. Open it again now.'
            except (ValueError,PermissionError) as error:
                if str(error)=='unsaved':raise ValueError(f'"{full.name}" is open and he has typed something in it that is not saved. Save it first with app set "save", or write the new one under another name.') from None
                raise ValueError(f'"{full.name}" is open in another app right now. Change it there with app set, or write a new file.') from None
        mine.add(full)
        if kind in office.KINDS:keep_text(full,text)
        s.remember_undo('the file '+full.name,lambda t,f=full,b=before:((f.unlink(),'Removed '+f.name+'.') if b is None else (f.write_bytes(b),'Put the old text back.'))[1])
        return dict(message=('Changed ' if before is not None else 'Created ')+inside(full)+', '+inside_it+'.'+again+mistakes(full,text))
    full=near(mind,path)
    if action=='see':
        import photos
        return photos.see(mind,full,text)
    if action=='edit':
        import office
        # A Word file is no text file: words written over it would destroy it. His own one is made again from its text, any other is changed in its program.
        if full.suffix.casefold() in office.KINDS:
            own=own_texts().get(str(full))
            if not own or abs(own[0]-full.stat().st_mtime)>=2:raise ValueError(f'"{full.name}" is not from you, or he changed it since. Open it and change it with app set (replace, add, cell), or write a new file.')
            return files(mind,'new_file',inside(full),changed(own[1],text))
        if full.suffix.casefold() in ('.pdf','.png','.jpg','.jpeg','.gif','.webp','.zip','.exe','.mp3','.mp4','.doc','.xls','.ppt'):raise ValueError('That is no text file. edit works on text and code.')
        return edit(mind,full,changed(content(full),text))
    if action=='tidy':
        import finder
        if free_place(full) or full.parent.name=='NEXUS':return finder.tidy(s,dict(path=str(full),go=True))
        plan=finder.tidy(s,dict(path=str(full)))
        if not plan['count']:return dict(message='It is tidy already.')
        return s.review('files',('tidy',str(full),', '.join(g['name']+' '+str(g['count']) for g in plan['groups'])),mind.ticket,tab=mind.tab)
    if action=='list':
        if not full.is_dir():raise ValueError('That is a file, not a folder.')
        found=sorted(full.iterdir(),key=lambda p:-p.stat().st_mtime)[:60]
        # "My desktop" can be the one of NEXUS or the one of Windows. He sees both, so NYX does too.
        import explorer
        twin=explorer.storage()/full.name if full.parent==operations.HOME else operations.HOME/full.name if full.parent==explorer.storage() else None
        other='\n\nAnd in '+inside(twin)+' ('+('the storage of NEXUS' if explorer.within(twin,explorer.storage()) else 'Windows')+'): '+', '.join(p.name for p in sorted(twin.iterdir(),key=lambda p:-p.stat().st_mtime)[:40]) if twin and full.name in explorer.SHELVES and twin.is_dir() and any(twin.iterdir()) else ''
        if not found and not other:return dict(message=inside(full)+' is empty. That is a sure answer: do not look for it another way, tell him.')
        return dict(message=f'{len(found)} things in {inside(full)}.',localText='\n'.join('[folder] '+p.name if p.is_dir() else p.name+', '+file_requests.size(p.stat().st_size)+', '+time.strftime('%d %b %H:%M',time.localtime(p.stat().st_mtime)) for p in found)+other)
    if action=='read':
        import office
        own=own_texts().get(str(full))
        if own and full.is_file() and abs(own[0]-full.stat().st_mtime)<2:return dict(message='This is your own text of '+full.name+'. To change it, write the whole text with the change to the same path with new_file, then open it.',localText=own[1][:9000])
        if full.suffix.casefold() in office.KINDS and full.is_file() and full.stat().st_size<30_000_000:return dict(message='Read '+full.name+'.',localText=office.read(full))
        if full.suffix.casefold()=='.pdf' or full.is_file() and full.stat().st_size>200000:
            import study
            return study.read(full)
        if not full.is_file():raise ValueError('That is no file.')
        words=content(full)
        return dict(message='Read '+full.name+('.' if words.strip() else '. It is empty.'),localText=words)
    if action=='open':return open_in(mind,full,text)
    if action=='delete' and free_place(full):return arrange(s,'delete',full,None)
    if action=='delete':return s.review('files',('delete',str(full),''),mind.ticket,tab=mind.tab)
    target=place(meant(mind,text,full)) if action in ('move','copy') else full.with_name(text.strip())
    if action=='rename' and not file_requests.plain_name(text.strip()):raise ValueError('Use a simple new name.')
    if target.is_dir() and action!='rename':target=target/full.name
    # A text file must not become a program by a new name, no matter with which order.
    if full.is_file() and starts(target) and full.suffix.casefold()!=target.suffix.casefold():raise ValueError('I do not turn a file into one that Windows starts by a double click, such as '+target.suffix+'.')
    if target.exists():raise ValueError(f'"{target.name}" is already there.')
    if action!='copy' and full not in mine and not (free_place(full) and explorer_free(target)):return s.review('files',(action,str(full),str(target)),mind.ticket,tab=mind.tab)
    return arrange(s,action,full,target,mine)

def explorer_free(target):
    import explorer
    return explorer.within(target,explorer.storage())
def approved(session,v,mine):
    """The button of a card about files."""
    return write_over(session,Path(v[1]),v[3],v[2],mine) if v[0]=='edit' else arrange(session,v[0],Path(v[1]),Path(v[2]),mine)
def arrange(session,action,full,target,mine=None):
    import shutil
    if action=='tidy':
        import finder
        return finder.tidy(session,dict(path=str(full),go=True))
    if action=='delete':
        import explorer
        return explorer.delete(session,dict(paths=[str(full)]))
    if not full.exists() or target.exists():raise ValueError('Something changed there. Nothing was moved.')
    if action=='copy':
        shutil.copytree(full,target) if full.is_dir() else shutil.copy2(full,target)
    else:full.rename(target)
    if mine is not None:mine.add(target);mine.discard(full) if action!='copy' else None
    def away(t):
        import explorer
        explorer.recycle([target]);return 'The copy is in the Recycle Bin.'
    session.remember_undo({'copy':'the copy','move':'the move','rename':'the new name'}[action],(lambda t:(target.rename(full),'Put it back.')[1]) if action!='copy' else away)
    return dict(message={'copy':'Copied to ','move':'Moved to ','rename':'Renamed to '}[action]+inside(target)+'.')

def open_in(mind,full,app):
    """Open a file or folder in the app he named, or in its usual app."""
    import actions,making,organizer
    name=actions.APP_NAMES.get(app.strip().casefold(),app.strip())
    if name.casefold() in ('vs code','vscode','visual studio code','code'):
        exe=making.editor('VS Code')
        if not exe:raise ValueError('VS Code is not installed.')
        import subprocess
        subprocess.Popen([str(exe),str(full)],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return dict(message=shown(full.name,'VS Code',mind.stopped,'code'))
    if RISKY.search(full.name):raise ValueError('I do not start programs from a file. He can open it himself.')
    if name.casefold()=='notepad' and full.is_file():return dict(message=str(making.show(file_requests.FileRef.capture(full),'Notepad',mind.stopped)))
    import os
    # A folder opens in the Files window of NEXUS, not in the one of Windows.
    if full.suffix.casefold() in ('.html','.htm') and not app.strip() and isinstance(mind.page,dict) and mind.page.get('reach') is True:return surf(mind,'open',0,str(full))
    if full.is_dir() and isinstance(mind.page,dict) and mind.page.get('reach') is True and not re.search(r'\bwindows\b|\bexplorer\b',mind.said,re.I):return mind.reach('folder',str(full))
    # Windows can hold this call for half a minute while a big program starts. He must be able to stop it.
    import threading
    fresh='' if any(full.stem.casefold() in str(r.get('title','')).casefold() for r in tasks.apps()) else 'fresh'       # only a file that was just opened counts as unchanged
    threading.Thread(target=lambda:os.startfile(full),daemon=True).start()
    import office
    app=office.KINDS.get(full.suffix.casefold(),'');said=shown(full.name,app,mind.stopped)
    if app=='Excel' and ' is open' in said:
        # Excel itself says whether every cell works. NEXUS can not know all its functions.
        for wait in (.8,2):
            time.sleep(wait)
            try:bad=office.ask(app,'check',fresh,12);break
            except ValueError:bad=None
        if bad and bad.get('name')==full.name and bad.get('text'):said+=' But these cells show an error: '+bad['text']+'. Put that right now: write the file again.'
    return dict(message=said)

def shown(name,app,stopped,program=''):
    """Opened is what stands on the screen, not what was asked for. Waits for the window with this name."""
    stem=Path(name).stem.casefold() if '.' in name else name.casefold();end=time.monotonic()+(14 if tasks.win else 0)
    while True:
        row=next((r for r in tasks.apps() if stem in str(r.get('title','')).casefold() and (not program or r['name'].casefold()==program)),None)
        if row:
            if app:called[app.casefold()]=row['name'].casefold()
            return name+' is open'+(' in '+app if app else '')+'.'
        if stopped():raise ValueError('Stopped.')
        if time.monotonic()>end:return 'Windows was asked to open '+name+(' in '+app if app else '')+'. Its window is not there yet, it may still load or open under another name.'
        time.sleep(.2)

# ---- What the cards say
def card(kind,value):
    if kind=='hands':
        app,title,job=value
        return value,f'Let NYX work in {app}?',dict(scope='One job',button='Let him work',explanation='He sees the buttons and texts of this window through DeepSeek and uses mouse and keyboard there for up to ten minutes. Sending, buying and deleting still ask you each time. Stop ends it at once.',
            rows=[dict(label='Job',value=job[:600]),dict(label='Window',value=title or app)])
    if kind=='shortcut':
        _,_,app,title,names=value
        return value,'Press '+'+'.join(names)+' in '+app+'?',dict(scope='One key',button='Press it',warning=True,explanation='This can send, delete or close something.',rows=[dict(label='Window',value=title or app)])
    if value[0]=='edit':
        _,full,new,old=value
        return value,'Change '+Path(full).name+'?',dict(scope='Files',button='Change it',explanation='"Undo" brings the old text back. Lines with - go, lines with + come.',rows=[dict(label='File',value=full),dict(label='Lines',value='\n'.join(difference(old,new)))])
    action,full,target=value
    if action=='delete':return value,'Delete '+Path(full).name+'?',dict(scope='Files',button='Delete',warning=True,explanation='It goes to the Recycle Bin. "Undo" brings it back.',rows=[dict(label='File',value=full)])
    if action=='tidy':return value,'Tidy up '+Path(full).name+'?',dict(scope='Files',button='Tidy up',explanation='Every group goes into a folder of its own in there. "Undo" puts everything back.',rows=[dict(label='Folder',value=full),dict(label='Groups',value=target)])
    return value,{'move':'Move this?','rename':'Rename this?'}[action],dict(scope='Files',button='Move' if action=='move' else 'Rename',explanation='"Undo" puts it back.',rows=[dict(label='From',value=full),dict(label='To',value=target)])

# ---- The browser of NEXUS. Reading and links are free. Buttons need one yes for the job, and what sends, buys or deletes gets its own card.
READS=24000             # letters of a page he reads in one step
def surf(mind,action,number,text):
    import browser
    text=text.strip()
    def there(t,said,wait=True):
        if wait:browser.settle(t)
        mind.talk.read_web=True
        end=time.monotonic()+35
        while True:
            if mind.stopped():raise ValueError('Stopped.')
            try:return dict(message=said,now=browser.look(t))
            except ValueError as error:
                # A heavy page such as Gmail answers nothing while it loads on a slow line. That is no failure yet.
                if 'does not answer' not in str(error) or time.monotonic()>end:raise
                time.sleep(1)
    if action=='play':
        said=browser.play(nyx.safe_text(text),mind.stopped);browser.shown+=1
        return dict(message=said)
    if action=='open' and re.search(r'\.(?:html?|svg)$',text,re.I) and (text.casefold().startswith('file:') or not re.match(r'https?:',text,re.I)):
        page_=re.sub(r'^file:/*','',browser.urllib.parse.unquote(text),flags=re.I)
        try:full=near(mind,meant(mind,page_))
        except ValueError:full=None
        if full and full.is_file():t=browser.open_tab(browser.own_page(full));browser.shown+=1;return there(t,'Opened '+full.name+' in the browser of NEXUS.')
    if action=='mail':return letter(mind,text)
    if action=='site':
        import webread
        mind.talk.read_web=True;return webread.site(browser.address(text))
    if action=='open' and ' ' in text and '://' not in text:action='search'       # words, no address
    if action in ('open','search','research'):
        url='https://duckduckgo.com/?'+browser.urllib.parse.urlencode({'q':nyx.safe_text(text)}) if action!='open' else browser.address(text)
        # After reading a page, an address nobody named could carry something away. Links on a page are pressed, not opened by address.
        host=browser.site(url)
        if action=='open' and getattr(mind.talk,'read_web',False) and not mind.knows(host.split('.')[-2] if '.' in host else host) and host not in {browser.site(t.url) for t in browser._tabs.values()} and host not in {browser.site(u) for u in __import__('actions').SITES.values()}:
            # A bare address carries nothing away. One with a long tail could.
            if not (trust.free() and len(url)<=len(host)+60 and '?' not in url and '@' not in url):return mind.session.review('web',('open','',url,0,host),mind.ticket,tab=mind.tab)
        t=browser._tabs.get(browser._active.get('browser')) if browser.running() else None
        if t and browser.site(t.url)==host or t and action!='open':browser.go(t,url)
        else:t=browser.open_tab(url)
        browser.shown+=1;out=there(t,'Opened '+host+'.')
        if action!='research':return out
        import webread
        end=time.monotonic()+12
        while True:
            seen,found=set(),[]
            for i in t.items:
                to=browser.urllib.parse.urlsplit(i['href']);q=browser.urllib.parse.parse_qs(to.query).get('uddg');link=q[0] if q else i['href']
                if i['kind']=='link' and link.startswith('http') and not re.search(r'(?:^|\.)duck(?:duckgo|\.ai|\.com)',browser.site(link)) and len(i['name'])>14 and link.split('#')[0] not in seen:seen.add(link.split('#')[0]);found.append((i['name'],link))
            if len(found)>3 or time.monotonic()>end:break
            if mind.stopped():raise ValueError('Stopped.')
            time.sleep(.6);browser.look(t)
        if not found:return dict(out,message='The search shows no results yet. This is the page now.')
        return webread.research(text,found)
    t=browser.current()
    if action=='look':return there(t,'Looked.',False)
    if action=='see':
        if any(i['secret'] for i in t.items):raise ValueError('I do not take a picture of a page about signing in.')
        mind.picture=browser.picture(t)
        # With the numbers of the controls, so the next step can press what he sees.
        now=browser.look(t);now.pop('text',None);now.pop('text_is',None)
        return dict(message='The picture of the page is in the next message.',now=now)
    if action=='downloads':return dict(message='Downloads go to '+str(browser.loads())+'.',localText='\n'.join(d['name']+', '+{'done':'loaded','loading':str(d['part'])+'%','stopped':'stopped'}[d['state']]+', '+d.get('where','') for d in browser.downloads[:12]) or 'Nothing was loaded yet.')
    if action=='save_to':return dict(message='New downloads go to '+browser.save_to(str(place(text)))+' now.')
    if action in ('back','forward'):browser.step(t,-1 if action=='back' else 1);return there(t,'Done.')
    if action=='reload':browser.tell(t,'Page.reload');return there(t,'Loaded again.')
    if action in ('down','up'):
        # "end", "top" or words to go to. Otherwise one screen.
        far=text.casefold().strip('. ') in ('end','bottom','top','start','beginning');way=action if not far else 'end' if text.casefold()[:1] in 'eb' and not text.casefold().startswith('beg') else 'top'
        return there(t,browser.scroll(t,way,'' if far else text),False)
    if action=='read':
        seen=there(t,'',False)['now']
        if seen.get('note'):return dict(message=seen['note'],now=seen)
        save=re.match(r'save\s*(?:as|to|in)?\s*:\s*(.+)',text,re.I);old=getattr(mind,'whole',None)
        # The next part of the same page needs no second look.
        if old and old[0]==(t.id,t.url) and (number>1 or save or text):words,all_=old[1:]
        else:words,all_=browser.whole(t,mind.stopped);words=browser.nyx_clean(words);mind.whole=((t.id,t.url),words,all_)
        if not words.strip():return dict(message='This page has no words. Use "see" for a picture.')
        name='"'+str(seen.get('page') or browser.site(t.url))[:80]+'"';open_end='' if all_ else ' The page goes on without an end, this is what came until now.'
        if save:
            path=save[1].strip().strip('"')
            if not re.search(r'\.(?:md|txt)$',path,re.I):path+='.md'
            out=files(mind,'new_file',path,'# '+str(seen.get('page') or 'Page')+'\n'+t.url+'\n'+time.strftime('%Y-%m-%d %H:%M')+'\n\n'+words)
            if out.get('message'):out['message']+=f' All {len(words)} letters of the page are in it. So that you find it again, keep a short note with study: what it is about, the main facts and this path.'+open_end
            return out
        parts=-(-len(words)//READS)
        if parts>1 and text:
            import webread
            return dict(message='What '+name+f' says about "{text[:60]}". The whole page has {parts} parts, number gives one.'+open_end,localText=webread.closest(words,text,READS))
        n=min(parts,max(1,number))
        return dict(message=(f'The whole text of {name}.' if parts==1 else f'{name}, part {n} of {parts}. Number gives another part, text only what speaks about these words.')+open_end,localText=words[(n-1)*READS:n*READS])
    if action=='close':browser.close(t);return dict(message='Closed the tab.')
    if action=='tab':
        tabs=[x for x in browser._tabs.values() if x.key=='browser']
        if not 1<=number<=len(tabs):return dict(message='These tabs are open.',localText='\n'.join(f'{n} {x.title} ({browser.site(x.url)})' for n,x in enumerate(tabs,1)))
        browser._active['browser']=tabs[number-1].id
        with browser._lock:browser.arrange()
        return there(tabs[number-1],'This tab is in front now.',False)
    page=dict(name='NEXUS Browser',title=browser.site(t.url))
    if action=='attach':
        import study
        chosen=[near(mind,meant(mind,p)) for p in text.splitlines() if p.strip()]
        if not 1<=len(chosen)<=10:raise ValueError('Give the path of the file, one in each line, up to 10.')
        for f in chosen:
            if not f.is_file():raise ValueError(f'"{f.name}" is a folder. Give files.')
            if study.private(f):raise ValueError(f'"{f.name}" looks private. He attaches that himself.')
        if not t.chooser and not 1<=number<=len(t.items):return there(t,'Nothing was attached. Give the number of the attach or upload button from this list.',False)
        name='' if t.chooser else t.items[number-1]['name']
        return mind.session.review('web',('attach',t.id,t.url,number,name,tuple((f,f.stat().st_size,f.stat().st_mtime_ns) for f in chosen)),mind.ticket,tab=mind.tab)
    if action in ('type','click') and not 1<=number<=len(t.items):return there(t,'Nothing was pressed, that number is not on the page. This is the page now, choose from this list.',False)
    if action=='type':
        nyx.safe_text(text)
        if interaction.tells_secret(text):raise ValueError('This text tells a password, a code or a card number. Write it without that. Passwords he types himself.')
        one=browser.item(t,number)
        for address in re.findall(r'[\w.+-]+@[\w.-]+\.\w+',text):
            if not mind.knows(address):raise ValueError('He never said the address '+address+'. Ask him for it.')
        if not one['search']:
            ask=permit(mind,page)
            if ask:return ask
        browser.write(t,number,text);mind.field=one
        return dict(message='Typed into "'+one['name'][:50]+'". Press enter or the button when it has to be sent.')
    if action=='enter':
        one=getattr(mind,'field',None)
        # In the line of the receivers, Enter only confirms the address.
        if one and re.match(r'(?:to|b?cc)\b.*recipients?$|recipients?$',one['name'],re.I):browser.enter(t);return dict(message='The address stands there.')
        if not one or not one['search']:return mind.session.review('web',('enter',t.id,t.url,0,'Enter'),mind.ticket,tab=mind.tab)
        browser.enter(t);return there(t,'Pressed Enter.')
    if action!='click':raise ValueError('Unknown action.')
    one=browser.item(t,number)
    if one['secret']:raise ValueError('That is his.')
    if one['kind']!='link' or YOURS.search(one['name']):
        if YOURS.search(one['name']) or one['sends'] and not one['search']:return mind.session.review('web',('click',t.id,t.url,number,one['name']),mind.ticket,tab=mind.tab)
        if one['kind'] not in ('video','link') and not one['search']:
            ask=permit(mind,page)
            if ask:return ask
    before={d['id'] for d in browser.downloads}
    browser.press(t,number,one['name'])
    out=there(t,'Pressed "'+one['name'][:60]+'".')
    new=[d for d in browser.downloads if d['id'] not in before]
    if t.chooser:out['message']+=' It asks for a file now. Use attach with number 0 and the path.'
    if new:out['message']+=' The download of '+new[0]['name']+' has started. It goes to '+str(browser.loads())+'.'
    return out
# ---- A whole mail in one step. He sees all of it on one card, NEXUS fills it in, attaches the files, waits for them and sends it once.
def letter(mind,text):
    import browser,study
    head,mark,body=text.replace('\r','').partition('\n---\n');said={k:[] for k in ('to','cc','bcc','subject','attach')};draft=False
    for l in head.split('\n'):
        m=re.fullmatch(r'\s*(to|cc|bcc|subject|attach|draft)\s*:?\s*(.*?)\s*',l,re.I)
        if not m:
            if l.strip():raise ValueError('Write the mail as lines "to: ...", "subject: ...", "attach: path" (one line for each file), then a line with only ---, then the text. Not understood: '+l.strip()[:60])
            continue
        if m[1].casefold()=='draft':draft=True
        elif m[2]:said[m[1].casefold()].append(m[2])
    people={k:[a.strip(' <>') for l in said[k] for a in re.split(r'[,;\s]+',l) if a.strip(' <>')] for k in ('to','cc','bcc')}
    if not mark or not body.strip() or not people['to']:raise ValueError('A mail needs "to:", a line with only ---, and its text below.')
    for a in [a for l in people.values() for a in l]:
        if not re.fullmatch(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+',a):raise ValueError('"'+a[:60]+'" is no address.')
        if not mind.knows(a):raise ValueError('He never said the address '+a+'. Ask him for it.')
    subject=' '.join(' '.join(said['subject']).split())[:200]
    if interaction.tells_secret(subject+'\n'+body):raise ValueError('This text tells a password, a code or a card number. Write it without that.')
    files=[near(mind,meant(mind,p)) for p in said['attach']]
    for f in files:
        if not f.is_file():raise ValueError(f'"{f.name}" is a folder. Give files, or make a zip first.')
        if study.private(f):raise ValueError(f'"{f.name}" looks private. He attaches that himself.')
    if sum(f.stat().st_size for f in files)>25*2**20:raise ValueError('Gmail takes at most 25 MB in one mail.')
    draft=draft or bool(re.search(r"\b(?:do ?n.?t|not|without) (?:\w+ ){0,2}send|\bdraft\b|before (?:it is |you )?sen[dt]|let me (?:check|see|read)",mind.said,re.I))
    v=('draft' if draft else 'mail','','https://mail.google.com/',0,subject,(people,body.strip(),tuple((f,f.stat().st_size,f.stat().st_mtime_ns) for f in files)))
    if draft and trust.free():return web_do(v,mind.stopped)
    return mind.session.review('web',v,mind.ticket,tab=mind.tab)
def field_named(t,pattern,seconds,stopped=lambda:False,kinds=('field',)):
    """(number, control) once it stands there. Gmail needs its time on a slow line."""
    import browser
    end=time.monotonic()+seconds
    while True:
        if stopped():raise ValueError('Stopped.')
        try:
            seen=browser.look(t);found=next(((n,i) for n,i in enumerate(t.items,1) if i['kind'] in kinds and re.search(pattern,i['name'],re.I)),None)
            if found:return found
            if 'accounts.google' in t.url or 'signing in' in str(seen.get('note')):raise PermissionError
        except ValueError:pass
        except PermissionError:raise ValueError('Gmail is not signed in in the browser of NEXUS. He does that once: menu of the browser, Sign in to Google.') from None
        if time.monotonic()>end:raise ValueError('Gmail did not show the new mail in time. The internet may be slow. Look at the page.')
        time.sleep(.5)
def fill_letter(v,stopped=lambda:False):
    import browser
    act,_,_,_,subject,(people,body,files)=v
    for f,size,when in files:
        if not f.is_file() or (f.stat().st_size,f.stat().st_mtime_ns)!=(size,when):raise ValueError(f'"{f.name}" changed since the card was shown. Nothing was sent.')
    url='https://mail.google.com/mail/?'+browser.urllib.parse.urlencode(dict(view='cm',fs='1',tf='cm',to=','.join(people['to']),**({'cc':','.join(people['cc'])} if people['cc'] else {}),**({'bcc':','.join(people['bcc'])} if people['bcc'] else {}),su=subject))
    t=browser.open_tab(url,show=True);browser.settle(t);n,_=field_named(t,r'message body|^body',75,stopped);browser.write(t,n,body)
    if files:
        n,i=field_named(t,r'^attach files',20,stopped,('button',));browser.press(t,n,i['name']);browser.give(t,[f for f,*_ in files]);end=time.monotonic()+60+sum(s for _,s,_ in files)/20000
        while True:
            if stopped():raise ValueError('Stopped.')
            time.sleep(1)
            # Loaded up means: every name stands there, and no bar runs any more.
            try:there=browser.run(t,'''(()=>{const s=(document.body.innerText||'')+[...document.querySelectorAll('[aria-label]')].map(e=>e.getAttribute('aria-label')).join(' ');return{text:s.slice(0,60000),busy:!!document.querySelector('[role=progressbar]:not([aria-valuenow="100"])')||/Uploading|Attaching/i.test(s)}})()''') or {}
            except ValueError:there={}
            if not there.get('busy') and all(f.name in there.get('text','') for f,*_ in files):break
            if time.monotonic()>end:raise ValueError('The files did not finish loading up in time. The mail stands in the browser as a draft, nothing was sent.')
    return t
def web_card(value):
    import browser
    if value[0] in ('mail','draft'):
        import file_requests
        people,body,files=value[5];return value,'Send this mail?' if value[0]=='mail' else 'Write this mail?',dict(scope='Gmail in NEXUS',button='Send it' if value[0]=='mail' else 'Write it',warning=value[0]=='mail',explanation='NEXUS fills it in, loads the files up and sends it once, from the Gmail account that is signed in in the browser of NEXUS.' if value[0]=='mail' else 'It is only written, not sent.',rows=[dict(label=k.capitalize(),value=', '.join(l)) for k,l in people.items() if l]+[dict(label='Subject',value=value[4] or '(none)'),dict(label='Text',value=body)]+[dict(label='File',value=f.name+', '+file_requests.size(s)) for f,s,_ in files])
    act,tab,url,number,name,*more=value
    where=browser.site(url)
    if act=='attach':
        one=len(more[0])==1
        return value,'Put '+(more[0][0][0].name if one else str(len(more[0]))+' files')+' on '+where+'?',dict(scope='NEXUS Browser',button='Attach',warning=False,explanation='The file leaves this PC and goes to that site.' if one else 'The files leave this PC and go to that site.',rows=[dict(label='File',value=inside(f)+', '+(f'{size/2**20:.1f} MB' if size>=2**20 else f'{max(1,size//1024)} KB')) for f,size,_ in more[0]]+[dict(label='Page',value=url[:200])])
    title={'open':'Open '+where+'?','enter':'Send this on '+where+'?','click':'Press "'+name[:60]+'" on '+where+'?'}[act]
    return value,title,dict(scope='NEXUS Browser',button={'open':'Open it','enter':'Send it','click':'Press it'}[act],warning=act!='open',explanation='You did not name this site.' if act=='open' else 'This can send, buy, change or delete something. Look at the page first.',rows=[dict(label='Page',value=url[:200])])
def web_do(value,stopped=lambda:False):
    import browser
    if value[0] in ('mail','draft'):
        t=fill_letter(value,stopped);own=re.search(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+',t.title);whose=' From the account '+own[0]+'.' if own else ''
        if value[0]=='draft':return dict(message='The mail stands in the browser, filled in completely, with '+str(len(value[5][2]))+' files. It is not sent.'+whose)
        n,i=field_named(t,r'^send\b',15,stopped,('button',));r=web_do(('click',t.id,t.url,n,i['name']));return dict(r,message=r['message']+whose)
    act,tab,url,number,name,*more=value
    if act=='open':browser.settle(browser.open_tab(url,show=True));return dict(message='Opened '+browser.site(url)+'.')
    t=browser.current(tab)
    # A mail program changes the end of its address each time it saves the draft. For a file only the page itself has to be the same.
    if t.url!=url and not (act=='attach' and t.url.split('#')[0]==url.split('#')[0]):raise ValueError('The page changed since the card was shown. Nothing was pressed.')
    if act=='attach':
        for f,size,when in more[0]:
            if not f.is_file() or (f.stat().st_size,f.stat().st_mtime_ns)!=(size,when):raise ValueError(f'"{f.name}" changed since the card was shown. Nothing was attached.')
        if name:browser.press(t,number,name)
        browser.give(t,[f for f,*_ in more[0]]);browser.settle(t)
        return dict(message='The page has '+', '.join(f.name for f,*_ in more[0])+' now and loads it up. Look at the page: only when its name stands there without a progress bar it may be sent.')
    if act=='enter':browser.enter(t)
    else:browser.press(t,number,name)
    browser.settle(t)
    if SENDS.search(name) or act=='enter':
        # Sent twice is worse than sent late. So he learns what became of it, and is told not to press again.
        for _ in range(8):
            try:seen=browser.look(t)
            except ValueError:seen={}
            told=SENT.search(str(seen.get('text',''))[:6000]);gone=act=='click' and t.items and not any(i['name']==name for i in t.items)
            if told or gone:return dict(message='It is sent'+(': the page says "'+told[0][:60]+'"' if told else ', its button is gone')+'. Do not send it again.')
            time.sleep(.5)
        return dict(message='Pressed "'+name[:60]+'". Nothing on the page confirms it yet. It may still be on its way: look once, and never press it a second time. If it stays unclear, tell him so.')
    return dict(message='Pressed "'+name[:60]+'". The page is now "'+t.title[:80]+'".')
SENDS=re.compile(r'^\W*(?:send|submit|post|publish|reply)\b',re.I)
SENT=re.compile(r'\b(?:message|e?-?mail|reply|form|answer|comment|post)\s+(?:was |has been |is )?(?:sent|submitted|posted)\b|\b(?:sent|submitted|posted) successfully|\bsuccessfully (?:sent|submitted|posted)|\bthank you for (?:your|signing)[^.\n]{0,40}',re.I)
