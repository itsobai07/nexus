"""User-directed, local, short-lived Windows accessibility sessions."""
import os,re,secrets,subprocess,tempfile,threading,time,json
from pathlib import Path
from dataclasses import dataclass
import tasks,operations,file_requests,nyx,organizer,snapshot_click,errors,making,filling

_BUILD=threading.Lock()
_temp=None

def helper():
    global _temp
    with _BUILD:
        if _temp:return Path(_temp.name)/'WindowProbe.exe'
        framework=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319'
        tmp=tempfile.TemporaryDirectory(prefix='NYX-UI-')
        exe=Path(tmp.name)/'WindowProbe.exe'
        refs=['/r:'+str(framework/'WPF'/(x+'.dll')) for x in
              ('WindowsBase','UIAutomationClient','UIAutomationTypes')]
        try:
            subprocess.run([framework/'csc.exe','/nologo','/target:exe','/r:System.Web.Extensions.dll','/r:System.Drawing.dll',
                *refs,'/out:'+str(exe),Path(__file__).with_name('WindowProbe.cs')],
                creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True,timeout=10,check=True)
        except Exception:
            tmp.cleanup()
            raise
        _temp=tmp
        return exe

_typed={}
def typed_in(window):return [text for _,text in _typed.get(window,[])]
def remember_typed(window,name,text):
    """NYX may change its own text later. Kept in memory only."""
    _typed[window]=[*_typed.get(window,[]),(name,text)][-12:]
    while len(_typed)>20:_typed.pop(next(iter(_typed)))

def probe(window,stop,action=None,capture=False,keys=None):
    if not tasks.win or stop():raise ValueError('Windows interaction unavailable or stopped.')
    if window.get('admin'):raise ValueError(tasks.ADMIN)
    payload=dict(capture=bool(capture),small=capture=='small',dialog=bool(window.get('dialog')),browser=window['name'].casefold() in ('chrome','msedge'),
                 hw=window['hw'],pid=window['pid'],id=window['id'],title=window['title'],action=action,keys=keys,known=typed_in(window['id']))
    try:
        exe=helper()
        if stop():raise ValueError('Stopped.')
        with subprocess.Popen([exe],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            data=json.dumps(payload).encode()
            deadline=time.monotonic()+7
            try:
                while not stop() and time.monotonic()<deadline:
                    try:
                        out,_=proc.communicate(data,timeout=.08)
                        break
                    except subprocess.TimeoutExpired:data=None
                else:raise ValueError('Stopped or timed out. Check the window before retrying.')
            finally:
                if proc.poll() is None:proc.kill()
        if stop():raise ValueError('Stopped.')
        result=json.loads(out)
        if not isinstance(result,dict) or result.get('error'):
            if isinstance(result,dict):errors.note('window '+str(result.get('stage')),str(result.get('type')))
            raise ValueError('Windows could not verify that control. Inspect the window again.')
        return result
    except (OSError,subprocess.SubprocessError,json.JSONDecodeError,UnicodeError,KeyError) as exc:
        errors.record('window reader',exc)
        raise ValueError('Windows accessibility unavailable. Check the window before retrying.') from None

def private(message,**extra):
    return dict(message=message,private=True,**extra)

def norm(s):return ' '.join(s.split()).casefold()

def eligible(row):
    name=row['name'].casefold()
    return (row.get('canArrange') and not row.get('hung') and row.get('state')!='minimized'
        and name not in {'powershell','pwsh','cmd','windowsterminal','conhost','consent','credentialuibroker','regedit','mmc','keepass','1password','bitwarden'}
        and not re.search(r'password manager|windows security|user account control|private browsing|incognito|inprivate',row['title'],re.I))

def target(label):
    label=re.sub(r'^(?:my |(?:the )?window (?:called|named) )','',label,flags=re.I)
    matches=[r for r in operations.window_matches(label) if eligible(r)]
    if not matches:raise ValueError('No accessible, restored window matched. Use its title or restore it first.')
    if len(matches)>1:
        raise ValueError('Which window? Use a unique title.\n'+'\n'.join(r['title'] for r in matches[:8]))
    return matches[0]

def current(row):
    if row.get('dialog'):
        main=next((r for r in tasks.apps() if (r['id'],r['hw'])==tuple(row['main'])),None);now=main and tasks.dialog(main)
        return now if now and now['hw']==row['hw'] and now['title']==row['title'] else None
    return next((r for r in tasks.apps() if r['id']==row['id'] and r['title']==row['title']
                 and r['hw']==row['hw'] and eligible(r)),None)

SENSITIVE=re.compile(r'password|passcode|passphrase|\bpin\b|secret|token|api[ _-]?key|one.time|verification code|security code|credit card|card number|\bcvv\b|\botp\b|address (?:and search )?bar|omnibox|command palette|terminal',re.I)
def private_text(text):
    """Words like "pin board" are harmless. A secret word with a number, or "my ...", is not."""
    found=SENSITIVE.search(text)
    return bool(found and (re.search(r'\d',text) or not re.fullmatch(r'pin|token|secret|terminal',found[0],re.I) or re.search(r'\bmy (?:\w+ )?(?:pin|token|secret)',text,re.I)))

WORD_=r'(?:password|passcode|passphrase|\bpin|secret|token|api[ _-]?key|access code|verification code|security code|card number|\bcvv|\botp)'
GIVES=re.compile(WORD_+r'''(?:\s+(?:for|of)(?:\s+\w+){1,3})?\s*(?:\s(?:is|was)\b\s*:?|[:=]+)?\s*["'(]?(?=[^\s"')]*\d)[^\s"')]{4,}|\bmy (?:\w+ )?'''+WORD_+r'\s+(?:is|was)\s+(?!not\b|safe\b|secret\b|only\b|never\b)\S+|\b(?:\d[ -]?){13,19}\b',re.I)
def tells_secret(text):
    """A mail about keys and passwords is fine. One that tells a password, a code or a card number is not."""
    return bool(nyx.has_secret(text) or GIVES.search(text))

def usable(item,row):
    return (item.get('op') in ('invoke','expand','select','fill') and item.get('key')
            and not item.get('password') and (not SENSITIVE.search(item['name']) or
                snapshot_click.new_tab(row) and snapshot_click.address(item)))

def scan(row,stop):
    data=probe(row,stop)
    if stop():raise ValueError('Stopped.')
    items=[i for i in data['items'] if usable(i,row)]
    lines=[line for line in data['lines'] if not SENSITIVE.search(line)]
    if data.get('moreText'):lines.append('More text not shown.')
    return items,lines,data.get('partial',False)

SHOWN=25
def render(items,lines,partial,errors,every=False):
    if errors:
        lines=[s for s in lines if re.search(r'\b(?:error|failed|failure|denied|warning|exception|unavailable|cannot|could not|[45]\d\d)\b',s,re.I)]
    numbered=[] if errors else list(enumerate(items,1))
    if not every and len(numbered)>SHOWN:
        # A busy page repeats controls. Show each once, fields first. Numbers still match the full list.
        first={}
        for n,i in numbered:first.setdefault((i['role'],i['name']),(n,i))
        best=sorted(first.values(),key=lambda pair:pair[1].get('op')!='fill')[:SHOWN]
        numbered=sorted(best,key=lambda pair:pair[0])
        lines=[*lines[:5],f'{len(items)-len(numbered)} more not shown. Say the name of what you want.']
    content=[f"{n}. {i['role']} / {i['name']}"+(' / '+i['area'] if i.get('area') else '') for n,i in numbered]
    content.extend(lines)
    if not content:content.append('No matching visible text exposed. Try Share snapshot.')
    if partial:content.append('Partial view. Some controls may be missing.')
    return '\n'.join(content)[:12000]

def split_target(value):
    m=re.fullmatch(r'("[^"]+"|.+?) (?:in|on|inside) (.+)',value,re.I)
    return (m[1].strip('"'),m[2]) if m else (value.strip('"'),'')

SECRET_TEXT='That looks like a real password or key, so nothing was typed.'

def last_code(history):
    if isinstance(history,list) and len(history)>=2 and len(history)%2==0:
        reply=history[-1]
        if isinstance(reply,str) and len(reply)<=16000 and not reply.startswith('[Earlier snapshot]'):
            fences=list(re.finditer(r'^[ \t]*(\x60{3,}|~{3,})[^\n]*$',reply,re.M))
            if len(fences)==2 and fences[0][1]==fences[1][1] and fences[1][0].strip()==fences[1][1]:
                code=reply[fences[0].end()+1:fences[1].start()].removesuffix('\n').removesuffix('\r')
                if code.strip():
                    if nyx.has_secret(code):raise ValueError(SECRET_TEXT)
                    if len(code)>3000:raise ValueError('Use up to 3000 characters.')
                    return code
    raise ValueError('Use one complete code block from the last answer, or type the text directly.')

def last_reply(history):
    reply=history[-1] if isinstance(history,list) and len(history)>=2 and len(history)%2==0 else ''
    if not isinstance(reply,str) or not reply.strip() or reply.startswith('[Earlier snapshot]'):
        raise ValueError('Ask me to write it first, then say where it should go.')
    if nyx.has_secret(reply):raise ValueError(SECRET_TEXT)
    return reply.strip()

BOX=r'(?: (?:text )?(?:box|field|bar|line|input))'
FIELD=r'(?:the |my )?(?:(.{1,60}?)'+BOX+r'|(subject|message(?: body)?|body|(?:e-?mail )?draft|e-?mail(?: body)?|to|cc|bcc|search))(?: of (?:the |this |my )?(?:e-?mail|gmail|mail|message|draft))?'
WRITE=r'(?:fill(?: it)?(?: in)? with|type(?: in)?|write|put|enter|insert)'
# "a message you generate about..." describes text that does not exist yet.
DESCRIBED=re.compile(r'(?:(?:a|an|some|your) )?(?:\w+ ){0,2}(?:message|e-?mail|text|reply|letter|paragraph|note|answer|sentence)\b.*'
                     r'\b(?:you (?:can )?(?:generate|write|make|create)|saying|that says|about|telling|asking)\b',re.I|re.S)
WANTED=re.compile(r'(?:(?:an?|some|your|the|any)\b|something|anything|whatever).{0,80}?\byou (?:can |will |should |would )?(?:generate|write|make|create|come up with|think of|invent|compose)\b|(?:something|anything) \w+',re.I|re.S)
TOLD=re.compile(r'(?:me )?(?:an?|some|your|another) (?:[\w-]+,? ){0,7}?'+making.PROSE+r'\b(?: ?$|,? (?:about|saying|that|telling|asking|for|to|of|on|with|as|where|which|in|from|explaining|inviting|thanking)\b)',re.I)
def described(text,field):
    """Does the user describe text that still has to be written? A subject can really be "A story about my trip"."""
    text=' '.join(text.split())
    return bool(DESCRIBED.match(text) or WANTED.match(text) or (snapshot_click.body(field) or norm(field) in ('editor','notepad','it','selected','this','that')) and TOLD.match(text))

def parse(text):
    # Text after a colon is literal, including punctuation and indentation.
    goal=file_requests.clean(text)
    if re.fullmatch(r'(?:stop|cancel) (?:watching|monitoring)(?: (?:my |the )?(?:downloads?|installation|installer))?',goal,re.I):
        return ('stop_watch','','','')
    draft=re.fullmatch(r'(?:open|start) (?:a )?new notepad(?: window)? (?:and|then|and then) (?:type|paste|write) (?:in it|into it) (.+)',goal,re.I|re.S)
    if draft:
        body=re.split(r' (?:type|paste|write) (?:in it|into it) ',text,maxsplit=1,flags=re.I)[-1]
        return ('draft','','',body)
    code=re.fullmatch(r'(?:type|paste|insert) (?:that|the|this|your) (?:last )?code (?:into|in) (?:a )?(new )?notepad(?: window)?',goal,re.I)
    if code:return ('code','new' if code[1] else 'Notepad','Editor','')
    said=re.fullmatch(r'(?:type|paste|insert|put|write) (?:it|that|(?:that|your|the|your last|the last) (?:message|answer|reply|text)) (?:in|into) '+FIELD,goal,re.I)
    if said:return ('reply','',said[1] or said[2],'')
    inside=re.fullmatch(r'search(?: for)? (.+?) (?:in|on|inside) (?:the |this )?(?:search (?:box|bar|field)|page|site|website)',goal,re.I|re.S)
    if inside:return ('fill','','Search',inside[1])
    named=re.fullmatch(r'(?:in|on|inside|into) '+FIELD+r',? (?:please )?'+WRITE+r' (.+)',goal,re.I|re.S)
    if named:return ('fill','',named[1] or named[2],re.split(r'\b'+WRITE+' ',text,maxsplit=1,flags=re.I)[-1])
    placed=re.fullmatch(r'(?:type|write|put|enter|insert) ([^"].*) (?:in|into|inside|on) '+FIELD,goal,re.I|re.S)
    if placed:return ('fill','',placed[2] or placed[3],placed[1])
    find=re.fullmatch(r'(?:where is|locate|show me where|find) (?:the )?(.+?) (button|link|field|tab|menu|menu item)(?: is)? (?:in|on) (.+)',goal,re.I)
    if find:return ('locate',find[3],find[1].strip('"'),find[2].lower())
    error=re.fullmatch(r'what does (?:the |this )?error(?: message)? (?:in|on) (.+?) say',goal,re.I)
    if error:return ('errors',error[1],'','')
    m=re.fullmatch(r'(?:watch|monitor|track)(?: the| my)? (downloads?|installer|installation)(?: (?:of |for )?(.+))?',goal,re.I)
    if m:return ('download' if m[1].lower().startswith('download') else 'installer',m[2] or '','','')
    m=re.fullmatch(r'(?:inspect|read|scan|show(?: me)?|list|what (?:buttons|controls) (?:are|can you see)) (?:the )?(?:(?:visible )?(buttons|controls|text|errors?|error message|menus|links|fields) (?:in|on|from|of) |(?:in|on) )?(.+)',goal,re.I)
    if m and (m[1] or re.match(r'inspect ',goal,re.I) or re.match(r'what (buttons|controls) ',goal,re.I)):
        return ('errors' if (m[1] or '').lower().startswith('error') else 'inspect',m[2].strip('"'),'','')
    m=re.fullmatch(r'(?:click(?: on)?|press|select|tap|open|switch to) (?:the )?(.+)',goal,re.I)
    if m:
        name,app=split_target(re.sub(r',? please$','',m[1],flags=re.I))
        ordinal=re.fullmatch(r'([a-z]+)(?: one| control| item)?',name,re.I)
        if ordinal and ordinal[1].lower() in file_requests.ORDINALS:
            name='#'+str(file_requests.ORDINALS.index(ordinal[1].lower())+1)
        role=re.fullmatch(r'(.+?) (button|link|tab|menu|menu item)',name,re.I)
        if re.match('(?:open|switch to) ',goal,re.I) and not role:return None
        if not role and re.match('(?:press|select|tap) ',goal,re.I) and not app:return None
        return ('click',app,role[1].strip('"') if role else name,role[2].lower() if role else '')
    head,sep,body=text.partition(':')
    m=re.fullmatch(r'(?:type|paste|insert)(?: code| text)? (?:into|in) (.+)',file_requests.clean(head),re.I) or filling.LITERAL.match(file_requests.clean(head)+':') and re.fullmatch(r'\w+ (?:into|inside|in) (.+)',file_requests.clean(head),re.I)
    if sep and m:
        name,app=split_target(m[1])
        known=not app and re.fullmatch(FIELD,name,re.I)
        if known:return ('fill','',known[1] or known[2],body.removeprefix(' ').removeprefix('\n'))
        if not app:app,name=name,'Editor'
        return ('fill',app,name,body.removeprefix(' ').removeprefix('\n'))
    m=re.fullmatch(r'fill (?:in )?(?:the )?(.+?)(?: (?:in|on) (.+?))? with (.+)',goal,re.I|re.S)
    if m:
        literal=re.split(r' with ',text,maxsplit=1,flags=re.I)[1]
        if len(literal)>=2 and literal[0]==literal[-1] and literal[0] in ('"',"'"):
            literal=literal[1:-1]
        if not m[2] and norm(m[1])=='notepad':return ('fill','','Notepad',literal)
        return ('fill',m[2] or '',re.sub(BOX+'$','',m[1],flags=re.I),literal)
    m=re.fullmatch(r'(?:type|paste|write|put|enter|insert) "([^"]+)" (?:in|into|inside) '+FIELD,goal,re.I|re.S)
    if m:return ('fill','',m[2] or m[3],m[1])
    m=re.fullmatch(r'(?:type|paste) "([^"]+)" (?:in|into) (.+)',goal,re.I|re.S)
    if m:
        name,app=split_target(m[2])
        if not app and snapshot_click.search_label(re.sub('^the ','',name,flags=re.I)):
            return ('fill','',re.sub('^the ','',name,flags=re.I),m[1])
        return ('fill',app or name,name if app else 'Editor',m[1])
    if re.match(r'(?:click|fill|inspect|watch (?:the )?download|type into|paste into)\b',goal,re.I):
        raise ValueError('Name the window and control, or inspect the window first.')
    return None

ROLES={'field':'Edit','button':'Button','link':'Hyperlink','tab':'TabItem','menu':'MenuItem','menu item':'MenuItem'}

@dataclass
class LiveWindow:
    tab:str
    row:dict
    expires:float
    cache:tuple=None
    choices:tuple=None
    before_profiles:set=None

    def resolve(self):
        rows=tasks.apps()
        original=next((r for r in rows if r['id']==self.row['id']),None)
        if self.before_profiles is not None:
            # The Chrome picker can close and create a new browser HWND.
            # Never fall back to an existing browser or choose between two new ones.
            opened=[r for r in rows if r['name'].casefold()=='chrome' and r['id'] not in self.before_profiles]
            if len(opened)>1:raise ValueError('Several Chrome windows opened. Focus the one you want.')
            if opened and (not original or opened[0].get('active')):original=opened[0]
        if not original or not eligible(original) or original['name']!=self.row['name']:
            raise ValueError('That window is unavailable. Open or focus the app again.')
        return original

def choice_number(text):
    m=re.fullmatch(r'(?:(?:click|press|choose|tap|select) )?(?:the )?(?:number )?#?(\d{1,3}|'+
                   '|'.join(file_requests.ORDINALS)+r')(?: one| button)?(?: please)?',file_requests.clean(text),re.I)
    if m:return int(m[1])-1 if m[1].isdigit() else file_requests.ORDINALS.index(m[1].lower())

class Controller:
    def __init__(self):
        self.live=None
        self.view=None
        self.watch=None
        self.frame=None
        self.clicked=(None,0)      # the window of the last click, and when
        self.shown=None            # (tab, time, window, [(field, text)]) of the last text on a card

    def bind(self,session,ticket,tab,row,warm=False,before_profiles=None):
        if not tab or not row or not row.get('id') or not eligible(row):return False
        ctx=LiveWindow(tab,dict(row),time.monotonic()+120,before_profiles=before_profiles)
        with session.lock:
            if session.version!=ticket:return False
            self.live=ctx
            self.frame=None
        if warm:
            # Keep launch and speech responsive during the first UIA scan.
            # Cache controls only, never pixels or text from the page.
            def preload():
                stopped=lambda:session.version!=ticket or self.live is not ctx
                try:
                    if stopped():return
                    items,_,partial=scan(ctx.row,stopped)
                    if items and not stopped():ctx.cache=(time.monotonic(),items,partial)
                except (ValueError,OSError,subprocess.SubprocessError):pass
            threading.Thread(target=preload,daemon=True).start()
        return True

    def choose_live(self,session,ctx,row,items,text,ticket,message):
        with session.lock:
            if session.version!=ticket:raise ValueError('Stopped.')
            self.live=LiveWindow(ctx.tab,row,time.monotonic()+60,choices=(items,text))
        return private(message,inspection=True,localText=render(items,[],False,False,every=True))

    def automatic(self,session,ctx,text,tab,ticket,parsed,writing=None):
        stop=lambda:session.version!=ticket
        index=choice_number(text) if ctx.choices else None
        if not ctx.choices and re.fullmatch(r'\d{1,3}',snapshot_click.whole(text)):
            # A page can have a button that is simply called "2".
            row=ctx.resolve()
            named=[i for i in scan(row,stop)[0] if i['op']!='fill' and i['name'].strip()==snapshot_click.whole(text)]
            if len(named)==1:return self.review_control(session,row,named[0],'',tab,ticket,automatic=True)
        if index is not None:
            items,literal=ctx.choices
            if not current(ctx.row):raise ValueError('The window changed. Name the control again.')
            if not 0<=index<len(items):
                return self.choose_live(session,ctx,ctx.row,items,literal,ticket,'Choose a number from this list.')
            return self.review_control(session,ctx.row,items[index],literal,tab,ticket,automatic=True)
        field=parsed and parsed[0]=='fill' and not parsed[1]
        fresh=None
        if field:
            _,_,name,literal=parsed
        else:
            # "Hit me with a joke" is conversation unless a control really has that name.
            # Chrome also has a "New tab" button for its side panel and a tab with that name.
            fresh=ctx.row['name'].casefold() in ('chrome','msedge') and re.fullmatch(
                r'(?:(?:open|start|create|make|add|click|press)(?: on)? )?(?:(?:a|the|another|me) )*new tab(?: button)?'
                r'(?: (?:in|on) (?:google |microsoft )?(?:chrome|edge))?(?:,? please)?',file_requests.clean(text),re.I)
            loose=re.match(r'(?:hit|select|activate)\b(?: \S+){3,}',file_requests.clean(text),re.I)
            try:query=(set(),{'Button'},'new tab') if fresh else snapshot_click.request(text,True)
            except ValueError as error:
                if loose:return None
                whole=snapshot_click.joined(text)
                row=ctx.resolve()
                named=[i for i in scan(row,stop)[0] if snapshot_click.plain(i['name']).replace(' and ',' ')==whole[2]] if whole[2] else []
                if not named:raise error
                if len(named)>1:return self.choose_live(session,ctx,row,named,'',ticket,'Which one? Say its number or position.')
                return self.review_control(session,row,named[0],'',tab,ticket,automatic=True)
            if query is None and ctx.choices and re.fullmatch(r'(?:the )?(?:one (?:on|in) (?:the )?)?(?:top|bottom|middle|center|left|right)(?: (?:left|right|center))?(?: one)?',file_requests.clean(text),re.I):
                query=snapshot_click.request('click '+text,True)
            if query is None:return None
            literal=''
        row=ctx.resolve()
        if stop():raise ValueError('Stopped.')
        def matches(items):
            if field:
                fields=[i for i in items if i['op']=='fill' and (i['role']!='Document' or row['name'].casefold() in ('notepad','wordpad'))]
                return snapshot_click.field_matches(fields,name,row)
            found=snapshot_click.candidates(items,query,row['name'].casefold()=='chrome',snapshot_click.whole(text))
            exact=[i for i in found if i['name']=='New Tab' and i['role']=='Button'] if fresh else []
            return exact if len(exact)==1 else found
        # A positional follow-up only refers to the options NYX actually showed.
        if not field and ctx.choices and query[0] and not query[2]:
            if row['title']!=ctx.row['title']:raise ValueError('The window changed. Name the control again.')
            options,literal=ctx.choices
            found=[i for i in options if query[0].issubset(i.get('area','').split()) and (not query[1] or i['role'] in query[1])]
            partial=False
        else:
            found=[]
            if ctx.cache and row['title']==ctx.row['title'] and time.monotonic()-ctx.cache[0]<4:
                found=matches(ctx.cache[1])
                partial=ctx.cache[2]
            if not found:
                items,_,partial=scan(row,stop)
                found=matches(items)
                # Gmail needs some seconds for its first compose box. Look again while a page still reacts to the last click.
                for _ in range(10):
                    if found or self.clicked[0]!=row['id'] or time.monotonic()-self.clicked[1]>10 or stop():break
                    time.sleep(.5)
                    row=ctx.resolve()
                    items,_,partial=scan(row,stop)
                    found=matches(items)
                if not found and not field:
                    options=snapshot_click.nearby(items,query,row['name'].casefold()=='chrome')
                    if options:
                        return self.choose_live(session,ctx,row,options,'',ticket,
                            'Did you mean one of these? Say a number to review it.')
        if not found:
            if not field and loose:return None
            self.bind(session,ticket,tab,row)
            return private('No matching '+('empty field' if field else 'control')+' in '+row['name']+
                           '. '+('It may already have text, and I only fill empty fields.' if field else 'Check the label or say "Inspect '+row['name']+'" to see available controls.'))
        # Only now, when the field exists, is the text worth writing.
        if writing:literal=writing()
        if len(found)>1 or (partial and not field and not query[2]):
            return self.choose_live(session,ctx,row,found,literal,ticket,
                'Which one? Say its number or position.' if len(found)>1 else 'The list is incomplete. Confirm the listed number.')
        return self.review_control(session,row,found[0],literal,tab,ticket,automatic=True)

    def capture(self,session,value,tab,ticket):
        if not tab or not isinstance(value,dict):raise ValueError('Select a window.')
        row=next((r for r in tasks.apps() if r['id']==value.get('id') and
                  r['title']==value.get('title') and eligible(r)),None)
        if not row:raise ValueError('That window changed. Select it again.')
        stop=lambda:session.version!=ticket
        data=probe(row,stop,capture=True)
        items=[i for i in data['items'] if usable(i,row) and snapshot_click.visible(i) and not i.get('full')
               and (i['role']!='Document' or row['name'].casefold() in ('notepad','wordpad'))]
        if not data.get('image') or not current(row):raise ValueError('Window changed. Try again.')
        with session.lock:
            if stop():raise ValueError('Stopped.')
            self.frame=dict(id=secrets.token_hex(16),tab=tab,expires=time.monotonic()+120,
                            row=row,items=[i for i in items if i['op']!='fill'],
                            fields=[i for i in items if i['op']=='fill'],
                            partial=data.get('partial',False))
            return private('Window captured.',image=data['image'],frameId=self.frame['id'],count=len(items))

    def linked(self,key,tab):
        f=self.frame
        if not f or not key or f['id']!=key or f['tab']!=tab or time.monotonic()>=f['expires']:
            raise ValueError('Choose a window in Share snapshot first. Window controls expire after two minutes.')
        if not current(f['row']):raise ValueError('The snapshot window changed. Share a fresh window.')
        return f

    def list_frame(self,session,frame,items,ticket,message,fill=''):
        with session.lock:
            if ticket!=session.version or frame is not self.frame:raise ValueError('Stopped.')
            self.view=(frame['tab'],min(frame['expires'],time.monotonic()+60),
                       frame['row'],items,True,fill,frame['id'])
        lines=[]
        if not fill and frame['fields']:
            lines=['Empty fields / '+', '.join(i['name'] for i in frame['fields'])]
        if not items and not lines:
            lines=['Windows exposed no usable controls for this snapshot.']
        return private(message,inspection=True,localText=render(items,lines,frame['partial'],False,every=items is not frame['items']))

    def picture(self,session,text,tab,ticket,previous,key):
        listed=previous and len(previous)==7 and previous[0]==tab
        idx=choice_number(text)
        if listed and idx is not None:
            if time.monotonic()>=previous[1] or previous[6]!=key:raise ValueError('Share a fresh window.')
            frame=self.linked(key,tab)
            if not 0<=idx<len(previous[3]):raise ValueError('Choose a listed button number.')
            item=previous[3][idx]
            if item['op']=='fill':
                if not previous[5]:raise ValueError('Specify text to insert.')
                return self.review_control(session,frame['row'],item,previous[5],tab,ticket,key)
        else:
            query=snapshot_click.request(text,key and (not previous or listed))
            if query is None:return None
            frame=self.linked(key,tab)
            matches=snapshot_click.candidates(frame['items'],query,frame['row']['name'].casefold()=='chrome',snapshot_click.whole(text))
            if not matches:
                if not frame['items']:
                    return private('This window exposed no clickable controls. Nothing clicked. Try Inspect with the window title, or select the profile manually.')
                return self.list_frame(session,frame,frame['items'],ticket,
                    'No matching control in that snapshot. Nothing clicked.')
            if len(matches)>1 or frame['partial']:
                return self.list_frame(session,frame,matches,ticket,'Which one? Say "click" and its number.')
            item=matches[0]
        return self.review_control(session,frame['row'],item,'',tab,ticket,key)

    def fill_several(self,session,ctx,parts,tab,ticket):
        """One card for all fields. Every field has to be there before the card appears."""
        stop=lambda:session.version!=ticket
        for part in parts:filling.address(part.field,part.text)
        row,chosen=ctx.resolve(),[]
        for turn in range(12):
            items=[i for i in scan(row,stop)[0] if i['op']=='fill' and (i['role']!='Document' or row['name'].casefold() in ('notepad','wordpad'))]
            found=[snapshot_click.field_matches(items,p.field,row) for p in parts]
            if all(found) or self.clicked[0]!=row['id'] or time.monotonic()-self.clicked[1]>12 or stop():break
            time.sleep(.5)
            row=ctx.resolve()
        for part,fields in zip(parts,found):
            if not fields:
                raise ValueError('I see no empty "'+part.field+'" field in '+row['name']+'. Nothing was typed. It may already have text of yours in it.')
            if len(fields)>1 or fields[0] in [c['item'] for c in chosen]:raise ValueError('Several fields could be "'+part.field+'". Nothing was typed. Fill that one by itself first.')
            if re.search(r'[\r\n\t]',part.text) and snapshot_click.search_label(part.field):raise ValueError('Use one line of search text. Nothing entered.')
            if not part.written and private_text(part.text) or nyx.has_secret(part.text):raise ValueError(SECRET_TEXT)
            chosen.append(dict(item=fields[0],text=nyx.safe_text(part.text)))
        if len(chosen)==1:return self.review_control(session,row,chosen[0]['item'],chosen[0]['text'],tab,ticket,automatic=True)
        if any(snapshot_click.address(c['item']) for c in chosen):raise ValueError('Fill the address bar by itself.')
        with session.lock:
            if session.version!=ticket:raise ValueError('Stopped.')
            p=session.approvals.offer('interaction',(tab,row,dict(parts=chosen)),f'Fill {len(chosen)} fields in '+row['name']+'?')
            p.update(tab=tab,preview='\n\n'.join(c['item']['name']+'\n'+c['text'] for c in chosen),details=dict(scope='Local window',button='Insert text',warning=True,
                explanation='NYX types this into the fields and presses nothing. Browser suggestions may send it as you type.',
                rows=[dict(label='App',value=row['name']),dict(label='Window',value=row['title']),dict(label='Fields',value=', '.join(c['item']['name']+(' (replaces my text)' if c['item'].get('full') else '') for c in chosen))]))
            self.shown=(tab,time.monotonic(),row['id'],[(c['item']['name'],c['text']) for c in chosen])
            session.pending=p
        return dict(pending=p)

    def type_several(self,session,ticket,tab,row,parts):
        """The page moves its fields while they are filled, so each one is found again by its identity."""
        stop=lambda:session.version!=ticket
        same=lambda i,item:all(i.get(k)==item.get(k) for k in ('key','name','role','op'))
        done,doubt,reason=[],[],''
        for part in parts:
            try:
                now=next((r for r in tasks.apps() if r['id']==row['id'] and r['hw']==row['hw'] and eligible(r)),None)
                if not now or stop():raise ValueError('Stopped.' if stop() else 'The window changed.')
                fits=[i for i in scan(now,stop)[0] if same(i,part['item'])]
                if len(fits)!=1:raise ValueError('That field is not empty or not there any more.')
                row=now
                (done if probe(now,stop,dict(item=fits[0],text=part['text'])).get('result')=='verified' else doubt).append(part['item']['name'])
                remember_typed(row['id'],part['item']['name'],part['text'])
            except ValueError as error:
                reason=part['item']['name']+': '+str(error)
                break
        if not stop():self.bind(session,ticket,tab,row)
        quoted=lambda names:', '.join('"'+n+'"' for n in names)
        return private(' '.join(x for x in ('Filled '+quoted(done)+'.' if done else '','I typed into '+quoted(doubt)+', but the app did not show it to me yet. Look at it.' if doubt else '','I stopped at '+reason if reason else '') if x))

    def filling(self,session,live,text,tab,ticket,write):
        """Several fields, a description with typing mistakes, or a change to the last text. None when the sentence is none of these."""
        shown=self.shown if self.shown and self.shown[0]==tab and self.shown[2]==live.row['id'] and time.monotonic()-self.shown[1]<600 else None
        parts=filling.several(text)
        try:said=parse(text) if parts is None and shown else None
        except ValueError:said=None
        change=parts is None and shown and not said and filling.revises(text)
        if parts is None and not change:return None
        if parts and not any(described(p.text,p.field) or filling.unsure(p.text,p.field) for p in parts):return self.fill_several(session,live,parts,tab,ticket)
        if not write:raise ValueError('Understanding that needs Flash. Choose Flash next to the box, or fill one field at a time.')
        if SENSITIVE.search(text) and private_text(text):raise ValueError('Use ordinary text or code without credentials.')
        if not any(i['op']=='fill' for i in self.settled(session,live,ticket)):raise ValueError('I see no field in '+live.row['name']+' that I may fill. Open the form or the message first.')
        return self.fill_several(session,live,write(text,shown[3] if shown else []),tab,ticket)

    def settled(self,session,ctx,ticket):
        """The controls now, or after a page finished reacting to the last click."""
        stop=lambda:session.version!=ticket
        for _ in range(12):
            items=[i for i in scan(ctx.resolve(),stop)[0] if not snapshot_click.address(i) and not snapshot_click.search_label(i['name'].split(' ')[0])]
            if any(i['op']=='fill' for i in items) or self.clicked[0]!=ctx.row['id'] or time.monotonic()-self.clicked[1]>12 or stop():break
            time.sleep(.5)
        return items

    def moved(self,session,key,tab,ticket,live):
        """The shared picture is out of date, for example because Gmail changed its title. The window itself is still the one in use."""
        f=self.frame
        if f and f['id']==key and f['tab']==tab and not current(f['row']):
            row=next((r for r in tasks.apps() if r['id']==f['row']['id'] and r['hw']==f['row']['hw'] and eligible(r)),None)
            if not row:return None
            with session.lock:
                if session.version!=ticket:raise ValueError('Stopped.')
                self.frame=None
                self.live=live=LiveWindow(tab,row,time.monotonic()+120)
            return live
        return live if not f and live and live.tab==tab and time.monotonic()<live.expires else None

    def handle(self,session,text,tab,ticket,previous,history,frame_id=None,live=None,write=None):
        if frame_id:
            now=self.moved(session,frame_id,tab,ticket,live)
            if now:live,frame_id,previous=now,None,None
        if live and live.tab==tab and time.monotonic()<live.expires and not frame_id:
            result=self.filling(session,live,text,tab,ticket,write)
            if result:return result
        if not live or live.tab!=tab or time.monotonic()>=live.expires or frame_id:live=None
        if live and not re.search(r'\b(?:s?nap ?shot|screen ?shot|image|picture|photo)\b',text,re.I):
            result=self.automatic(session,live,text,tab,ticket,None)
            if result:return result
        else:
            result=self.picture(session,text,tab,ticket,previous,frame_id)
            if result:return result
        if previous and len(previous)==7:previous=None
        parsed=parse(text)
        if not parsed:return None
        verb,label,name,arg=parsed
        # Everyday sentences only mean a field while a window is in use.
        if verb in ('fill','reply') and not label and not (live or frame_id or previous) and re.match(r'(?:in|on|inside|into|write|put|enter) ',file_requests.clean(text),re.I):
            return None
        if verb=='reply':verb,arg='fill',last_reply(history)
        writing=None
        if verb=='fill':filling.address(name,arg)
        # Text in quotes or after a colon is meant literally.
        if verb=='fill' and parsed[0]=='fill' and '"' not in text and not filling.LITERAL.match(file_requests.clean(text)) and (described(arg,name) or write and live and filling.unsure(arg,name)):
            if not write:return private('Writing new text needs Flash. Choose Flash next to the box and ask again, or give me the exact words in quotes.')
            shown=self.shown[3] if live and self.shown and self.shown[0]==tab and self.shown[2]==live.row['id'] and time.monotonic()-self.shown[1]<600 else []
            def writing():
                parts=write(text,shown)
                if len(parts)!=1:raise ValueError('I did not understand which field gets which text. Nothing was typed. Try one field at a time.')
                return parts[0].text
        stop=lambda:session.version!=ticket
        if verb=='stop_watch':
            with session.lock:
                if stop():raise ValueError('Stopped.')
                if self.watch and self.watch.tab==tab:self.watch=None
            return private('Monitoring stopped in this tab.',watchStopped=True)
        if verb=='code':
            arg=last_code(history)
            if label=='new':return session.review('draft',arg,ticket,tab=tab)
            verb='fill'
        if verb in ('download','installer'):
            watch=Watch(verb,label,tab)
            with session.lock:
                if stop():raise ValueError('Stopped.')
                self.watch=watch
            return private(watch.start,watch=watch.id)
        if live and label and (re.fullmatch(r'(?:this|the) (?:page|website|site|window|app)',label,re.I)
                or verb=='fill' and norm(label) in norm(live.row['title']).split(' - ')):label=''
        if verb in ('fill','draft'):
            # Notepad keeps text on this PC. Other fields may belong to a website.
            notepad=(verb=='draft' or name=='Notepad' or re.search(r'(?:^|- )notepad$',label.strip(),re.I)
                     or live and not label and live.row['name'].casefold()=='notepad')
            if not arg.strip() or len(arg)>3000 or any(ord(x)<32 and x not in '\n\r\t' for x in arg) or not notepad and private_text(arg):
                raise ValueError('Use ordinary text or code without credentials.')
            if nyx.has_secret(arg):raise ValueError(SECRET_TEXT)
            if not notepad:nyx.safe_text(arg)
            if verb=='draft':return session.review('draft',arg,ticket,tab=tab)
            if name=='Notepad':
                if frame_id and self.linked(frame_id,tab)['row']['name'].casefold()=='notepad':
                    name='Editor'
                    previous=None
                elif live and live.row['name'].casefold()=='notepad':name='Editor'
                else:
                    name,label='Editor','Notepad'
            if snapshot_click.search_label(name) and re.search(r'[\r\n\t]',arg):
                raise ValueError('Use one line of search text. Nothing entered.')
            if live and not label and verb=='fill':
                return self.automatic(session,live,text,tab,ticket,(verb,label,name,arg),writing)
            if frame_id and (not label and not previous or norm(label) in ('the snapshot','the snap shot','this snapshot','the screenshot')):
                frame=self.linked(frame_id,tab)
                fields=snapshot_click.field_matches(frame['fields'],name,frame['row'])
                if not fields:
                    if name=='Editor':
                        return private('No writable blank editor was exposed. Try opening a new Notepad and typing into it.')
                    return private('No matching blank field in this snapshot. Nothing typed. Make the field visible and empty, then share a fresh window.')
                if writing:arg=writing()
                if len(fields)>1 or frame['partial']:
                    return self.list_frame(session,frame,fields,ticket,'Which field? Choose a number to review the text.',arg)
                return self.review_control(session,frame['row'],fields[0],arg,tab,ticket,frame_id)
        if live and verb=='click' and not label and not name.startswith('#'):
            result=self.automatic(session,live,'click '+name+' '+arg,tab,ticket,None)
            if result:return result
        if label:
            if re.search(r'\b(?:then|and (?:click|open|press|run|delete|send))\b',label,re.I):
                raise ValueError('Review one control at a time.')
            row=target(label)
            items,lines,partial=scan(row,stop)
        else:
            if not previous or previous[0]!=tab or time.monotonic()>previous[1]:
                raise ValueError('Which app? Open or focus it, or name it in your request.')
            row,items,partial,located=previous[2:]
            if norm(name) in ('it','that','that one','that button'):
                if not located:raise ValueError('Name the control or choose a listed number.')
                name='#'+str(located)
            if not current(row):raise ValueError('Window changed. Inspect it again.')
        if verb in ('inspect','errors'):
            with session.lock:
                if stop():raise ValueError('Stopped.')
                self.view=(tab,time.monotonic()+60,row,items,partial,None)
            return private('Local view of '+row['title'],localText=render(items,lines,partial,verb=='errors'),inspection=True)
        if verb=='locate':
            matches=[(i,x) for i,x in enumerate(items,1) if norm(x['name'])==norm(name) and x['role']==ROLES[arg]]
            if not matches:return private('No matching visible control. Inspect the window or use Share snapshot.')
            with session.lock:
                if stop():raise ValueError('Stopped.')
                located=matches[0][0] if len(matches)==1 and not partial else None
                self.view=(tab,time.monotonic()+60,row,items,partial,located)
            return private('In '+row['title']+'\n'+'\n'.join(
                f"#{i} {x['name']} / {x.get('area') or 'location unavailable'}" for i,x in matches))
        if re.fullmatch(r'#?\d{1,3}',name):
            idx=int(name.lstrip('#'))-1
            if label or not 0<=idx<len(items):raise ValueError('Choose a listed number after inspecting a window.')
            item=items[idx]
        else:
            matches=[i for i in items if norm(i['name'])==norm(name) and
                     (verb!='click' or not arg or i['role']==ROLES[arg])]
            if len(matches)!=1 or partial:raise ValueError('No unique match. Inspect the window and use a listed number.')
            item=matches[0]
        if (verb=='fill')!=(item['op']=='fill'):raise ValueError('Choose a matching button or blank text field.')
        if verb=='fill' and item['role']=='Document' and row['name'].lower() not in ('notepad','wordpad'):
            raise ValueError('Choose a blank Notepad document or a named input field.')
        if writing:arg=writing()
        return self.review_control(session,row,item,arg if verb=='fill' else '',tab,ticket)

    def review_control(self,session,row,item,text,tab,ticket,frame_id=None,automatic=False):
        if snapshot_click.address(item) and (not (frame_id or automatic) or not snapshot_click.new_tab(row)
                or re.search(r'[\r\n\t]|^\s*(?:javascript|data|file|chrome|vbscript):',text,re.I)):
            raise ValueError('Use plain, single-line search text in a fresh New Tab snapshot.')
        action=dict(item=item,text=text)
        if frame_id:action['frameId']=frame_id
        label='Insert text' if text else 'Activate control'
        details=dict(scope='Local window',button=label,warning=True,
            explanation='This can change the app or website. Check the exact target before approving.',
            rows=[dict(label='App',value=row['name']),dict(label='Window',value=row['title']),
                  dict(label=item['role'],value=item['name'])])
        with session.lock:
            if session.version!=ticket:raise ValueError('Stopped.')
            if automatic:
                details['scope']='Local window / '+(item.get('area') or row['name'])
                if text:details['explanation']='Insert this text without pressing Enter. Browser suggestions may send it as you type.'
            title=label+' in '+row['name']+'?'
            if automatic:
                title=('Fill ' if text else 'Click ')+'"'+item['name']+'" in '+row['name']+'?'
            p=session.approvals.offer('interaction',(tab,row,action),title)
            if item.get('full'):
                p['title']='Replace the text in "'+item['name']+'" in '+row['name']+'?'
                details['explanation']='NYX typed the text that is there now, and you did not change it. The text below takes its place. NYX does not press Enter.'
            if text:self.shown=(tab,time.monotonic(),row['id'],[*[x for x in (self.shown[3] if self.shown and self.shown[0]==tab and self.shown[2]==row['id'] else []) if x[0]!=item['name']],(item['name'],text)][-6:])
            p.update(details=details,preview=action['text'],tab=tab)
            if frame_id:
                self.linked(frame_id,tab)
                if text:
                    details['explanation']='Insert the text shown below into this empty field. NYX will not press Enter. The browser or site may send suggestions as you type.'
                details['scope']='Snapshot / '+item['area']
                p.update(frameId=frame_id,frameBox=item['box'])
            session.pending=p
            return dict(pending=p)

    def execute(self,request,tab,session,ticket):
        stop=lambda:session.version!=ticket
        owner,row,action=request
        if owner!=tab or stop() or not current(row):raise ValueError('Window changed or cancelled. Inspect again.')
        if action.get('parts'):return self.type_several(session,ticket,tab,row,action['parts'])
        if action.get('frameId'):self.linked(action['frameId'],tab)
        items,_,_=scan(row,stop)
        if items.count(action['item'])!=1 or stop():raise ValueError('Control changed. Inspect again.')
        if action.get('frameId'):
            self.linked(action['frameId'],tab)
            self.frame=None
            action=dict(item=action['item'],text=action['text'])
        item=action['item']
        before=None
        if row['name'].casefold()=='chrome' and item['op']!='fill' and (
                re.fullmatch(r'(?:open|select|switch to) (?:profile .+|.+ profile)',item['name'],re.I)
                or re.search(r"who.s using chrome|profile picker",row['title'],re.I)):
            before={r['id'] for r in tasks.apps() if r['name'].casefold()=='chrome'}
        if stop():raise ValueError('Stopped.')
        try:
            result=probe(row,stop,action)
        finally:
            # Invocation can close the picker before its provider responds.
            # Preserve the window reference, never replay a dispatched action.
            if not stop():self.bind(session,ticket,tab,row,before_profiles=before)
        if stop():raise ValueError('Stopped. Check the app before retrying.')
        if action['text']:remember_typed(row['id'],item['name'],action['text'])
        else:self.clicked=(row['id'],time.monotonic())
        if before is not None:
            rows=tasks.apps()
            opened=[w for w in rows if w['name'].casefold()=='chrome' and w['id'] not in before]
            if len(opened)==1 and not any(w['id']==row['id'] for w in rows) and eligible(opened[0]):
                self.bind(session,ticket,tab,opened[0])
                return private('Chrome opened a new window.')
        if result.get('result')=='verified':
            return private('Filled "'+item['name']+'".' if action['text'] else 'Verified the selected control changed state.')
        if action['text']:return private('I typed it into "'+item['name']+'", but the app did not show it to me yet. Look at it before you go on.')
        return private('Clicked "'+item['name']+'". '+self.effect(session,ticket,tab,row,items,before))

    def effect(self,session,ticket,tab,row,items,before):
        """Say what visibly happened after one click. Never repeat the click."""
        stop=lambda:session.version!=ticket
        for _ in range(3):
            if stop():raise ValueError('Stopped. Check the app before retrying.')
            rows=tasks.apps()
            same=next((r for r in rows if r['id']==row['id']),None)
            if not same:
                # Choosing an open profile closes the picker and brings that window forward.
                front=[r for r in rows if before is not None and r['name'].casefold()=='chrome' and r.get('active') and eligible(r)]
                if len(front)==1:
                    self.bind(session,ticket,tab,front[0])
                    return 'Chrome now shows "'+front[0]['title'].removesuffix(' - Google Chrome')+'".'
                return 'That window closed.'
            if same['title']!=row['title']:return 'The page is now "'+same['title']+'".'
            time.sleep(.25)
            try:
                if scan(same,stop)[0]!=items:return 'The page changed.'
            except ValueError:
                if stop():raise
        return 'I saw no change yet. Check the app before trying again.'

    def poll(self,b):
        watch=self.watch
        if not watch or watch.tab!=b.get('tab') or watch.id!=b.get('id'):raise ValueError('Watch expired.')
        with watch.lock:
            if watch.done or self.watch is not watch:raise ValueError('Watch expired.')
            result=watch.tick(lambda:self.watch is not watch)
            if self.watch is not watch:raise ValueError('Stopped.')
            watch.done=result['done']
            return result


def file_state(path):
    try:return organizer.identity(path)
    except FileNotFoundError:return None

class Watch:
    """One user-requested watch per session. Polls only while its tab is open."""
    def __init__(self,kind,label,tab):
        self.tab=tab
        self.id=secrets.token_hex(12)
        self.lock=threading.Lock()
        self.done=False
        self.until=time.monotonic()+3600
        self.kind=kind
        if kind=='installer':
            if not label:raise ValueError('Name the visible setup window.')
            self.window=target(label)
            if not re.search(r'setup|install|updat',self.window['name']+' '+self.window['title'],re.I):
                raise ValueError('Choose a visible installer or setup window.')
            self.start='Watching '+self.window['title']+'. Keep this tab open.'
            return
        self.root=operations.HOME/'Downloads'
        self.root_id=organizer.identity(self.root,True)
        self.files={}
        for path in self.root.iterdir():
            if path.suffix.lower() not in ('.part','.crdownload') or not file_requests.plain_name(path.name):continue
            final=path.with_suffix('')
            if not file_requests.plain_name(final.name):continue
            if label and label.strip('"').casefold() not in (path.name.casefold(),final.name.casefold()):continue
            try:
                partial=file_state(path)
                if not partial:continue
                self.files[path]=dict(key=partial[:2],seen=None,since=None)
            except (OSError,ValueError):continue
            if len(self.files)>16:raise ValueError('Name one download to monitor.')
        if not self.files:raise ValueError('No matching .crdownload or .part file in Downloads. Start a download first.')
        self.start=f'Watching {len(self.files)} active downloads. Keep this tab open.'
        self.results=[]

    def tick(self,stop):
        now=time.monotonic()
        def done(msg):return private(msg,done=True)
        if now>=self.until:return done('Watch expired after one hour. Completion unverified.')
        if self.kind=='installer':
            if not current(self.window):return done('Setup window changed or closed. Installation unverified.')
            try:_,lines,_=scan(self.window,stop)
            except ValueError:return done('Cannot read setup. Installation unverified.')
            if any(re.search(r'\b(failed|cancelled|canceled|fatal error|not successful)\b',s,re.I) for s in lines):
                return done('Setup reports a failure or cancellation. Check the installer.')
            if any(re.fullmatch(r'(?:installation|setup) (?:completed successfully|was successful|is complete)[.!]?',s.strip(),re.I) for s in lines):
                return done('Setup reports successful completion. App launch was not tested.')
            for line in lines:
                progress=re.fullmatch(r'(?:progress |installing )?(\d{1,3})%',line.strip(),re.I)
                if progress and int(progress[1])<=100:
                    return private('Watching setup. Progress '+progress[1]+'%.',done=False)
            return private('Watching setup.',done=False)
        try:
            if organizer.identity(self.root,True)!=self.root_id:return done('Downloads changed. Completion unverified.')
            for path,record in list(self.files.items()):
                if stop():raise ValueError('Stopped.')
                part=file_state(path)
                final=path.with_suffix('')
                key=file_state(final)
                if part and part[:2]==record['key']:
                    record.update(since=None,seen=None)
                    continue
                if record['since'] is None or record['seen']!=key:
                    record.update(since=now,seen=key)
                age=now-record['since']
                if not part and key and key[2] and key[:2]==record['key'] and age>=3:
                    self.results.append(final.name+' appeared and stabilized.')
                elif age>=20 or part:
                    self.results.append(final.name+' completion unverified.')
                else:continue
                del self.files[path]
        except (OSError,ValueError):return done('Download access changed. Completion unverified.')
        return private(' '.join(self.results) or 'Watching downloads.',done=not self.files)

