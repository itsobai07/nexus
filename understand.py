"""Turn a sentence into requests. Nothing in this file can act, open, read a window or write a file."""
from dataclasses import dataclass,field,replace
import re,time
import actions,catalog,control,filling,followup,making,phrasing,sums,timers,diagnostics,file_requests,intent,interaction,monitor,nyx,operations,workspaces

@dataclass(frozen=True)
class Request:
    command:str          # an id from commands.py, or answer, page, choose, removal, chat
    args:dict=field(default_factory=dict)

@dataclass(frozen=True)
class Context:
    """Facts about this NYX tab. Read only."""
    tab:str=None
    talk:bool=False
    history:object=()
    reference:tuple=None     # the window "it" means
    question:tuple=None      # files offered by number
    search:object=None       # the last finished search
    app:tuple=None           # the app mentioned last
    page:str=''              # the program whose window is in use, so "click" makes sense
    last:object=None         # followup.Last, what NYX just did in this tab
    made:tuple=None          # the file NYX wrote last, and what it was asked to write
    goal:object=None         # the goal NYX worked on last

@dataclass(frozen=True)
class Sentence:
    raw:str
    text:str
    talking:bool             # talk only, a refusal, a question about doing something, or a story

def tidy(raw,talk):
    """Separate typed text from the instruction and even out spelling. Typed text is never changed."""
    # Long gaps in pasted text make pattern matching crawl. Match on single spaces, keep the original.
    text=re.sub(r'\s{2,}',' ',raw) if re.search(r'\s{12}',raw) else raw
    goal=file_requests.clean(text)
    head,sep,_=text.partition(':')
    literal=sep and (re.match(r'^(?:type|paste|insert)(?: code| text)? (?:into|in) ',file_requests.clean(head),re.I) or filling.LITERAL.match(file_requests.clean(head)+':'))
    if not literal and re.match(r'^fill ',goal,re.I):
        head=re.split(r' with ',text,maxsplit=1,flags=re.I)[0]
        literal=head!=text
    if not literal and re.match(r'^(?:type|paste|write|put|enter|insert) "',goal,re.I):
        head=text.partition('"')[0]
        literal=True
    if literal:return Sentence(raw,raw,talk or intent.discussion(head)),False
    text=re.sub(r'\b(?:pls|plz)\b','please',text,flags=re.I)
    text=re.sub(r'\b(can|could|would|will) u\b',r'\1 you',text,flags=re.I)
    text=re.sub(r'\b(mini|maxi)mise\b',r'\1mize',text,flags=re.I)
    text=phrasing.early(text)
    return Sentence(raw,text,talk or intent.discussion(text)),not talk and intent.retracted(text)

def say(message,**extra):return Request('answer',dict(message=message,private=True,**extra))
def plan(*steps,**extra):return Request('task',dict(steps=[dict(action=a,target=t) for a,t in steps],**extra))

NUMBERS=dict(one=1,two=2,three=3,four=4,five=5,six=6,seven=7,eight=8,nine=9,ten=10,fifteen=15,twenty=20,thirty=30,forty=40,fifty=50,sixty=60,seventy=70,eighty=80,ninety=90,hundred=100,a=1,an=1)
NUMBER=r'(\d{1,4}|'+'|'.join(sorted(NUMBERS,key=len,reverse=True))+')'
def number(text):return int(text) if text.isdigit() else NUMBERS[text.casefold()]
UNITS=dict(s=1,m=60,h=3600)
TIME=NUMBER+r'[ -]?(h(?:(?:ou)?rs?)?|m(?:in(?:ute)?s?)?|s(?:ec(?:ond)?s?)?)'
def seconds(text):
    """Read "1 hour and 30 minutes" or "half an hour". None when anything else is in there."""
    text=re.sub(r'\bhalf an? (hour|minute)\b',lambda m:'30 minutes' if m[1]=='hour' else '30 seconds',text.casefold())
    if not re.fullmatch(TIME+r'(?:(?:,| and|, and)? '+TIME+r'){0,2}',text):return None
    return sum(number(n)*UNITS[u[0]] for n,u in re.findall(TIME,text))

# Each reader recognizes one kind of request and returns it, or None.
def notes(s,c):
    text=s.text
    if nyx.recall_request(text):return Request('note.show',dict(text=text))
    recent=nyx.recent_request(text,c.history)
    if recent:return say(recent,keep=True)
    note=nyx.note_request(text)
    if note is None:return None
    if c.talk:return say('Talk only is on. No note saved.')
    if interaction.SENSITIVE.search(note):return say('Remove sensitive information before saving a note.')
    return plan(('save_note',note))

def undo(s,c):
    if re.fullmatch(r'undo(?: (?:it|that|this|the last (?:one|thing|action|change)))?|(?:put|change|set) (?:it|that) back',file_requests.clean(s.text),re.I):return Request('chat.undo')

def sorting(s,c):
    found=file_requests.sorting_request(s.text)
    if not found:return None
    action,target,options=found
    if action=='organize_folder':target=file_requests.folder_from_context(target,c.search,c.tab)
    return plan((action,target),options=options)

def reports(s,c):
    report=diagnostics.request(s.text)
    if not report:return None
    if report['key']=='panel':return say('Choose a local report.',section='diagnostics')
    return Request('pc.reports',dict(report=report))

def layouts(s,c):
    layout=workspaces.request(s.text)
    if not layout:return None
    if layout['mode']=='panel':return say('Choose your project windows.',section='workspaces')
    return Request('layout',dict(layout=layout))

def panels(s,c):
    panel=monitor.request(file_requests.clean(s.text))
    return Request('panel',dict(panel=panel)) if panel else None

def programs(s,c):
    """Ending a program at once, and Windows services. "Kill chrome" alone stays the polite close."""
    text=re.sub(r'^(?:(?:please|can you|could you|now)[, ]+)+|[.! ]+$','',s.text,flags=re.I)
    m=re.fullmatch(r'(?:(?:end|kill|stop|terminate) (?:the )?(?:task|process|program) (?:of |called |named )?|(?:force[- ]?(?:quit|close|stop|kill|end)|terminate) (?:the )?)(.{2,50}?)(?: (?:process|task|program|app))?',text,re.I)
    if m:return Request('process.end',dict(label=m[1]))
    m=re.fullmatch(r'(start|stop|restart|run) (?:the )?(?:(?:windows )?service (?:called |named )?(.{2,60})|(.{2,60}?) service)',text,re.I)
    if m:return Request('service.change',dict(what=m[1].casefold().replace('run','start'),label=m[2] or m[3]))

def known(part):
    """Is this clause something NYX can do by itself?"""
    try:return bool(actions.parse(part) or operations.parse(part) or operations.window_command(part) or catalog.requested(part)
                    or intent.volume(part) is not None or file_requests.removal_command(part) or file_requests.find_command(part))
    except ValueError:return True

def several(s,c):
    parts=intent.clauses(s.text)
    if len(parts)<2 or len(parts)==2 and intent.browser_pair(parts):return None
    steps=operations.parse(s.text)
    if steps:return Request('task',dict(steps=steps))
    # Two verbs without one known command are ordinary conversation.
    # A long job inside an app is for goal mode. The AI may only propose it, on a card.
    if len(s.text.split())>8 and actions.single_app(s.text) and not c.talk:return None
    if any(known(part) for part in parts):
        return say('I could not safely separate those steps. Nothing was run. Please split the request.')

FORM=re.compile(r'(?:please )?fill (?:in|out) (?:this|the|that|my) (?:[\w-]+ ){0,3}(?:form|application|survey|questionnaire)\b.{6,}',re.I|re.S)
def goals(s,c):
    """Start a goal, or go on with one that waits for the user."""
    m=re.fullmatch(r'\s*(?:(?:hey )?nyx[, ]+)?(?:goal|your goal|mission)(?: is)?(?: to)?[:, ]+(.{8,})',s.raw,re.I|re.S)
    if m:return Request('goal.start',dict(text=m[1].strip()))
    # A form is always several steps in one window.
    if FORM.match(file_requests.clean(s.raw)):return Request('goal.start',dict(text=s.raw.strip()))
    if c.goal and c.goal.state in ('asking','paused') and c.goal.read()['done']:
        m=re.fullmatch(r'(?:(?:ok|okay|yes|please|now)[, ]+)*(?:go on|continue|carry on|keep going|resume|go ahead|proceed)(?:[,.:]? (?:with |and |please )*(?P<note>.+))?',goal(s),re.I)
        if m:return Request('goal.resume',dict(note=m['note'] or ''))
        # NYX asked something, so a short sentence that is no command is the answer.
        if c.goal.state=='asking' and len(s.text.split())<=25 and not s.text.strip().endswith('?') and not known(s.text) and not followup.BAD.fullmatch(s.text.strip(' .!')):return Request('goal.resume',dict(note=s.text.strip()))

def command_line(s,c):
    """The user's own PowerShell command, exactly as typed."""
    m=re.fullmatch(r'\s*(?:(?:hey )?nyx[, ]+)?(?:run|use|in|execute) (?:the |this |a )?(?:powershell|power shell)(?: command)?[:, ]+(.+)',s.raw,re.I|re.S)
    if m:return Request('pc.shell',dict(command=m[1].strip()))

def making_files(s,c):
    """Write a file and open it, keep the last answer as a file, or change the file written last."""
    w=making.wish(s.text)
    if w:return Request('file.make',dict(wish=w))
    text=goal(s)
    m=re.fullmatch(r'(?:save|put|open|write|show)(?: me)? (?P<what>it|that|this|(?:that|the|this|your)(?: last)? (?:code|answer|text|program|poem|story|reply))(?: (?:to|in|into|as|with) (?:a )?(?:(?:new )?(?P<file>file)(?: (?:called |named )?(?P<named>[\w-]{1,40}\.\w{1,5}))?|(?P<name>[\w-]{1,40}\.\w{1,5})|(?P<app>'+making.EDITOR+r')))',text,re.I)
    if m and c.history:return Request('file.keep',dict(name=m['name'] or m['named'] or '',app=m['app'] or '',code='code' in m['what'].casefold() or 'program' in m['what'].casefold()))
    if c.made and c.last and c.last.command in ('file.make','file.keep') and time.monotonic()<c.last.ends+600:
        if re.fullmatch(r"(?:(?:please|now|also|and|can you) )*(?:add|remove|change|use|fix|rewrite|translate|include|shorten|improve|rename the|make (?:it|the|this|that)|turn (?:it|this)|convert)\b.{3,}",s.text.strip(),re.I) and not intent.volume(s.text) and len(s.text)<400:
            ref,w=c.made[1:]
            return Request('file.make',dict(wish=replace(w,what=s.text.strip(),base=ref)))

def newest(s,c):
    m=re.fullmatch(r"(?P<verb>open|find|show|where is|what is|what's|get|look for)(?: me)? (?:the |my )?(?:newest|latest|last|most recent)(?: (?P<kind>\w+))?(?: (?:file|document))?(?: (?:that )?(?:i )?(?:downloaded|saved|took|made|have))?(?: (?:in|on|from) (?:my |the )?(?P<place>desktop|documents|downloads|pictures)(?: folder)?)?(?P<then>,? and (?:open|show)(?: me)? (?:it|that))?",goal(s),re.I)
    if not m:return None
    kind=(m['kind'] or '').casefold()
    kind=kind if kind in file_requests.KINDS else kind[:-1] if kind[:-1] in file_requests.KINDS else kind
    place=(m['place'] or ('downloads' if kind=='download' else '')).title()
    if kind in ('file','download','thing',''):kind=''
    if kind and kind not in file_requests.KINDS or not kind and not place and 'file' not in s.text.casefold():return None
    return Request('file.newest',dict(kind=kind,place=place,show=bool(m['then']) or m['verb'].casefold() in ('open','show')))

PLACE=re.compile(r"\b(?:in|on|from|inside|under|of|at) (?:my |the |this )?(desktop|documents|downloads?|pictures|photos|videos|music)(?: folder)?\b(?! files?\b)")
ORDERS=dict(biggest='big',largest='big',heaviest='big',bigger='big',size='big',big='big',large='big',smallest='small',oldest='old',old='old',newest='new',latest='new',recent='new',newer='new',date='new')
PLAIN=set('''what which whats what's how many list show see me us give find all the my a an any some do does did i i've have had got there there's are is was in on from inside of by with to for folder folders file files
    sort sorted order ordered top first most taking take takes up using uses and their its names name sizes this these those that saved stored currently currently right now can you please tell ones one them it space disk right'''.split())
def about_files(text):
    """(endings, label, place, order) when every word is about listing files, otherwise None."""
    where=PLACE.search(text)
    place=(where[1].title() if where else '').replace('Photos','Pictures')
    place='Downloads' if place=='Download' else place
    rest=(text[:where.start()]+text[where.end():]) if where else text
    rest,pc=re.subn(r'\b(?:in|on|from) (?:my |the |this )?(?:pc|laptop|computer)\b','',rest)
    kinds,order={},''
    for word in re.findall(r"[\w.+'-]+",rest.replace('\u2019',"'")):
        found=file_requests.endings(word)
        if word in ORDERS:order=order if word=='size' and order else ORDERS[word]
        elif found:kinds[word]=found
        elif word not in PLAIN and not re.fullmatch(r'\d{1,2}',word):return None
    # "Word documents" are Word files, not every document.
    if len(kinds)>1:kinds={k:v for k,v in kinds.items() if k not in ('document','documents')}
    return tuple(dict.fromkeys(e for v in kinds.values() for e in v)),' and '.join(kinds),place,order,bool(pc or where)

def listing(s,c):
    """Questions about the user's own files: which ones, how many, the biggest, the oldest."""
    text=goal(s).casefold().strip(' ?')
    last=c.last.args if c.last and c.last.command=='file.list' else None
    more=re.fullmatch(r'(?:(?:and|ok|now|so) )*(?:(?:what|how) about |which (?:one |file |of them )?(?:is|are) |show(?: me)? |only |just |and )?(?:(?:in|on) )?(?:the |my )?(.{3,40}?)(?: ones?)?',text) if last else None
    if more and len(text.split())<=7:
        place=re.fullmatch(r'(desktop|documents|downloads|pictures|videos|music)(?: folder)?',more[1])
        found=((),'',place[1].title(),'',True) if place else about_files(more[1])
        if found and any(found[:4]):
            return Request('file.list',dict(endings=found[0] or last['endings'],label=found[1] or last['label'],place=found[2] or last['place'],order=found[3] or last['order']))
    if not re.match(r"(?:(?:the |my )?(?:\d{1,2} )?(?:biggest|largest|smallest|oldest|newest|latest)|any|what|whats|what's|which|how many|list|show|give me|find|do i have|have i got|are there|is there|tell me|see|sort)\b",text) or re.fullmatch(r'(?:show|see|find)(?: me)? (?:my |the )?(?:pictures|photos|videos|music|documents|downloads?|desktop)(?: folder)?',text):return None
    found=about_files(text)
    if not found or not found[4] and not re.search(r"\b(?:my|i have|i've|have i|do i)\b",text):return None
    kinds,label,place,order,_=found
    if not (label or order or re.search(r'\bfiles?\b',text) or place and re.match(r"what(?:'?s| is| are| do i have)\b",text)):return None
    return Request('file.list',dict(endings=kinds,label=label,place=place,order=order or 'new'))

INSIDE=r'(?:click|press|tap|select|choose|fill|type|write|enter|put|scroll|paste|zoom)'
def one_by_one(s,c):
    """In the window in use: "click compose and fill the subject with hi", "fill the subject with hi and send it". Each step keeps its own card."""
    if not c.page or filling.LITERAL.match(goal(s)):return None
    text=goal(s)
    quoted='"' in text
    m=re.fullmatch(r'(?P<first>(?:click|press|tap)(?: on)? .{2,40}?)(?:,? (?:and then|and|then)|,) (?:then )?(?P<then>(?:fill|write|type|put|enter|set|click|press|tap)\b.+)',text,re.I|re.S)
    if m and not quoted and (filling.fields_named(m['then']) or interaction.parse(m['then'])):return Request('chain',m.groupdict())
    m=re.fullmatch(r'(?P<first>(?:fill|write|type|put|enter|set)\b.+?)(?:,? (?:and then|and|then)|,) (?:then )?(?P<then>send it|send the (?:e-?mail|message|mail)|(?:click|press|tap)(?: on)? [\w ]{2,30})',text,re.I|re.S)
    # An odd number of quotes means the cut is inside the user's own words.
    if m and filling.fields_named(m['first']) and not m['first'].count('"')%2:return Request('chain',m.groupdict())

def then_inside(s,c):
    """Open or focus one app and do one thing in it: "open chrome and click on Gmail"."""
    m=re.fullmatch(r'(?P<first>(?:open|launch|start|go to|focus(?: on)?|switch to) (?:the |my )?(?P<app>[^,]{2,40}?))(?:,? (?:and then|and|then)|,) (?:then )?(?P<then>'+INSIDE+r'\b.+)',goal(s),re.I|re.S)
    if not m or re.search(r'(?:,| and| then) (?:then )?(?:'+INSIDE+r'|send|open|close)\b',m['then'],re.I) and not filling.several(m['then']):return None
    name=m['app'].casefold()
    if not (intent.installed(name) or name in actions.SITES or re.match('focus|switch',m['first'],re.I)):return None
    first,then=m['first'],m['then']
    writing=re.match(r'write (?!down\b)',then,re.I)
    if writing and actions.APP_NAMES.get(name)=='Notepad':then='type '+then[writing.end():]
    elif re.match(r'write\b',then,re.I) and not interaction.parse(then):return None
    return Request('chain',dict(first=re.sub(r'^go to (?=.)','open ',first,flags=re.I) if intent.installed(name) else first,then=then))

def beside(s,c):
    """Open two apps next to each other."""
    m=re.fullmatch(r'(?:open|start|put|show)(?: me)? (.{2,30}?) and (.{2,30}?) (?:side by side|next to each other|beside each other)',goal(s),re.I)
    if m and all(intent.installed(x) for x in m.groups()):return plan(('open',m[1]),('open',m[2]),('side_by_side',''))

def new_folder(s,c):
    m=re.fullmatch(r'(?:make|create|add)(?: me)? (?:a |an )?(?:new |empty )*folder(?: (?:on|in) (?:my |the )?(?P<place1>desktop|documents|downloads))?(?: (?:called|named|with the name))? (?P<name>.+?)(?:,? (?:on|in) (?:my |the )?(?P<place>desktop|documents|downloads)(?: folder)?)?',goal(s),re.I)
    # "robotics on my desktop with a plan for a robot arm" is a wish, not a name. The mind understands it.
    if m and not re.match(r'(?:for|from|of|with|and|on|in|to|where|that)\b',m['name'],re.I) and ('"' in m['name'] or len(m['name'].split())<=5 and not re.search(r'\b(?:with|and|then|that|which|containing|inside|where|for me|on my|in my|on the|in the)\b',m['name'],re.I)):return Request('folder.create',dict(name=m['name'].strip(' "\''),place=(m['place'] or m['place1'] or 'desktop').title()))

def write_inside(s,c):
    """Opening an app and writing in it is one wish. NYX opens it, and is honest about the writing."""
    m=re.fullmatch(r'(?:open|start|launch) (?P<app>.{2,30}?),? (?:and|then|and then) (?:then )?(?:start(?: to)? |begin(?: to)? )?(?P<verb>writ(?:e|ing)|mak(?:e|ing)|creat(?:e|ing)|cod(?:e|ing)|build(?:ing)?|program(?:ming)?) (?P<what>.{8,})',goal(s),re.I|re.S)
    if not m or not intent.installed(m['app']) or actions.APP_NAMES.get(m['app'].casefold())=='Notepad' or len(m['what'].split())<3:return None
    if not m['verb'].casefold().startswith('writ') and not re.search(r'\b(?:code|program|script|function|class|website|game|essay|story|letter|text)\b',m['verb']+' '+m['what'],re.I):return None
    return Request('app.compose',dict(app=m['app'],what=re.sub(r' (?:in|inside|into) (?:it|there)\b','',m['what'],flags=re.I)))

def windows(s,c):
    if len(intent.clauses(s.text))>1:return None
    if c.reference and c.reference[0]==c.tab and time.monotonic()<c.reference[1] and re.fullmatch(r'(?:open|show)(?: me)? (?:it|that) again',operations.window_goal(s.text),re.I):
        return Request('window.known',dict(op='focus',window=c.reference[2]))
    ref=re.fullmatch(r'(minimize|maximize|restore|focus|close|switch to) (it|this|(?:that|this) window|(?:that|this) app)',operations.window_goal(s.text),re.I)
    if ref and c.reference and c.reference[0]==c.tab and time.monotonic()<c.reference[1]:
        op=ref[1].casefold()
        return Request('window.known',dict(op='focus' if op=='switch to' else op,window=c.reference[2]))
    # Keep "restore it" for a recent file removal. Never read a stale "that" as part of a title.
    if ref and (ref[1].casefold(),ref[2].casefold())!=('restore','it'):
        return say('Which window do you mean? Choose one in Apps or give its title.',section='windows')
    if not c.page and re.fullmatch(r'(?:close|minimize|maximize|focus|switch to) (?:the )?(?:number |window )?(?:\d{1,2}|'+'|'.join(file_requests.ORDINALS)+r'|last)(?: (?:one|window))?',operations.window_goal(s.text),re.I) or (
            re.fullmatch(r'(?:close|minimize|maximize) (?:the )?(?:number \d{1,2}|(?:'+'|'.join(file_requests.ORDINALS)+r'|last) (?:one|window))',operations.window_goal(s.text),re.I)):
        return say('Say its name, for example "close spotify", or use the buttons in the list.',section='windows')
    found=operations.window_command(s.text)
    return Request('window.named',dict(op=found[0],label=found[1])) if found else None

def all_windows(s,c):
    if re.fullmatch(r'(?:minimize|hide) (?:all(?: (?:the|my|of my))?(?: open)? windows|everything|all)|show (?:me )?(?:the |my )?desktop',goal(s),re.I):return Request('window.minimize_all')
    m=re.fullmatch('(?:minimize|hide) '+EVERY+EXCEPT,goal(s),re.I)
    if m and not ANOTHER.search(m['keep']):return Request('window.minimize_all',dict(keep=listed(m['keep'])))
    if re.fullmatch(r'(?:(?:make|put|set|bring|show|open) )?(?:the )?(?:nexus|yourself)(?: window| app)?(?: go)?(?: in| on| to| into)? full ?screen|(?:full ?screen|maximi[sz]e) (?:the )?nexus(?: window| app)?',goal(s),re.I):return Request('nexus.full')

def maybe_window(s,c):
    """"Go to Spotify" means its window only while one is open."""
    m=re.fullmatch(r'(?:go (?:back )?to|focus on|show me|show|bring(?: up)?|put) (?:the |my )?(.{2,40}?)(?: (?:to|in) (?:the )?front| window)?',goal(s),re.I)
    if m:return Request('window.maybe',dict(label=m[1]))

def unclear_place(s,c):
    parts=intent.clauses(s.text)
    if intent.browser_pair(parts) and intent.device_query(parts[1]):return say('Is that a local file or a web search? Nothing was sent.')

def goal(s):return re.sub(r'(?:,? (?:please|for me|now))+$','',file_requests.clean(s.text),flags=re.I)

def sound(s,c):
    level=intent.volume(s.text)
    if level is not None:return Request('volume.set',dict(level=level))
    text=goal(s).casefold()
    what=r'(?: the| my)? (?:volume|sound)'
    m=re.fullmatch(r'(?:(?:increase|raise|decrease|reduce|lower|put|turn(?: up| down)?|set|change|make)'+what+'|(?:volume|sound))(?: up| down| set| level)?(?: to| at| on)? '+NUMBER+r'(?:%| percent)?',text)
    if m and number(m[1])<=100:return Request('volume.set',dict(level=number(m[1])))
    m=re.fullmatch(r'(?:(?:increase|raise|decrease|reduce|lower|turn (?:up|down))'+what+'|(?:volume|sound) (?:up|down)) by '+NUMBER+r'(?:%| percent)?',text)
    if m:return Request('volume.change',dict(step=number(m[1])*(-1 if re.match(r'decrease|reduce|lower|(?:turn|volume|sound) down',text) else 1)))
    if re.fullmatch(r'(?:(?:make (?:it|the sound|the music) )?(?:a (?:bit|little) )?louder|(?:turn up|raise|increase)'+what+'|turn'+what+' up|(?:volume|sound) up|turn it up)',text):return Request('volume.change',dict(step=10))
    if re.fullmatch(r'(?:(?:make (?:it|the sound|the music) )?(?:a (?:bit|little) )?(?:quieter|softer)|(?:turn down|lower|decrease|reduce)'+what+'|turn'+what+' down|(?:volume|sound) down|turn it down)',text):return Request('volume.change',dict(step=-10))
    if re.fullmatch(r"(?:(?:it'?s |it is |that'?s |that is )?(?:way |a bit |much )?too (?:loud|quiet|low|noisy))",text):return Request('volume.change',dict(step=10 if re.search('quiet|low',text) else -10))
    m=re.fullmatch(r'(?:louder|quieter|higher|lower|up|down|raise it|lower it|turn it (?:up|down)) (?:to|at) '+NUMBER+r'(?:%| percent)?',text)
    if m and number(m[1])<=100:return Request('volume.set',dict(level=number(m[1])))
    if re.fullmatch(r'(?:(?:volume|sound) max(?:imum)?|(?:max|full) (?:volume|sound))',text):return Request('volume.set',dict(level=100))
    m=re.fullmatch(r'(un)?mute(?: (?:it|the sound|the volume|the pc|my (?:pc|laptop)|sound))?|turn (?:the sound|sound) (on|off)',text)
    if m:return Request('volume.mute',dict(on=m[2]=='off' if m[2] else not m[1]))

def everyday(s,c):
    text=goal(s).casefold()
    pc=r'(?: (?:on|of|in|for))?(?: (?:my|the|this))?(?: (?:laptop|pc|computer|gcc))?'
    if len(text)<70 and not re.search(r'\b(?:football|music|sports?|page|why|clean)\b',text) and (
            re.fullmatch(r"(?:.*\b)?(?:rpms?|speeds?|how fast)\b.*\bfans?(?:'s|s)?\b.*|(?:.*\b)?fans?(?:'s|s)?\b(?: \w+){0,3} (?:rpms?|speeds?|spinning|running)\b.*",text.rstrip('? '))):return Request('pc.heat',dict(fans=True))
    if re.fullmatch(r"(?:(?:what(?:'s| is)|whats|show(?: me)?|check|read) )?(?:the |my )?(?:cpu|gpu|laptop|pc|computer|graphics card)(?:'s)? (?:temps?|temperatures?|heat)|(?:temps?|temperatures?)"+pc+r"|how (?:hot|warm) is (?:my |the |this )?(?:cpu|gpu|laptop|pc|computer|graphics card)|is my (?:laptop|pc|cpu|gpu) (?:too )?(?:hot|overheating)|what(?:'s| is) the temperature of my (?:laptop|pc|cpu|gpu)",text.rstrip('? ')):return Request('pc.heat',dict(fans=False))
    if re.fullmatch(r'(?:how full is|how much is (?:on|used on)) (?:my |the )?(?:disk|drive|hard drive|ssd|storage|laptop|pc)\??',text):return Request('pc.storage')
    if re.fullmatch(r'(?:how much )?(?:free |disk |storage )?(?:space|storage)(?: (?:do i have|is left|is free|left|have i got))*(?: on (?:my|the|this) (?:pc|laptop|disk|drive|computer))?\??',text) and text not in ('space','storage'):return Request('pc.storage')
    if re.fullmatch(r'(?:is (?:it|the (?:battery|laptop|pc)) (?:charging|plugged in))\??',text):return Request('pc.battery')
    if re.fullmatch(r"(?:what(?:'s| is) (?:my |the )?)?battery(?: (?:level|status|percentage|left))?\??|how much battery (?:do i have|is left|have i got)(?: left)?\??|is my (?:laptop|pc) charging\??",text):return Request('pc.battery')
    if re.fullmatch(r'(?:(?:take|make|get|do) (?:a |an )?)?(?:screen ?shot|screen capture)(?: of (?:my|the) screen)?|capture (?:my |the )?screen',text):return Request('pc.screenshot')

def clocks(s,c):
    text=goal(s)
    m=(re.fullmatch(r'(?:set|start|create|make|add)?(?: ?(?:a|an|the|my))? ?(?P<label>[\w ]{1,40}? )?timer(?: for| of| to)? (?P<time>.+)',text,re.I)
       or re.fullmatch(r'(?:(?:set|start) )?(?:a |an )?(?P<time>\d.+?|\w+[ -]\w+?)(?P<label>) timer',text,re.I)
       or re.fullmatch(r'timer (?P<time>.+)(?P<label>)',text,re.I)
       or re.fullmatch(r'remind me in (?P<time>.+?)(?: (?:to|that|about) (?P<label>.+))?',text,re.I)
       or re.fullmatch(r'remind me (?:to|that|about) (?P<label>.+?) in (?P<time>.+)',text,re.I))
    if m:
        length=seconds(m['time'])
        if length is not None:return Request('timer.set',dict(seconds=length,label=(m['label'] or '').strip()))
    if re.match(r'(?:remind me\b|wake me up\b|(?:set|start) (?:a |an |the )?(?:\w+ )?(?:timer|alarm)\b)',text,re.I):
        return Request('timer.ask',dict(bare=bool(re.fullmatch(r'(?:set|start) (?:a |an |the )?timer',text,re.I))))
    if re.fullmatch(r'(?:show|list)(?: me)?(?: my| the)? timers?|my timers|how (?:much time is|long is) left(?: on (?:the|my) .*timer)?\??',text,re.I):return Request('timer.show')
    m=re.fullmatch(r'(?:cancel|stop|end|delete|remove) (?:(?P<all>all)(?: (?:the|my))? timers|(?:(?:the|my|this) )?(?:(?P<label>[\w ]{1,40}?) )?timer)',text,re.I)
    if m:return Request('timer.cancel',dict(label='*' if m['all'] else m['label'] or ''))

def opening(s,c):
    """Open something of the user's own by name. Apps and websites were read before this."""
    kind=re.fullmatch(r'open (?:the |my |a |that |this )?(folder|file|document)',goal(s),re.I)
    if kind:return Request('open.which',dict(folder=kind[1].casefold()=='folder'))
    place=re.fullmatch(r'(?:open|go to|show me|show)(?: up)? (?:the |my )?(desktop|documents|pictures|photos|music|videos)(?: folder)?',goal(s),re.I)
    if place:return Request('folder.known',dict(name={'photos':'Pictures'}.get(place[1].casefold(),place[1].title())))
    away=re.fullmatch(r'(?:go to|show me|take me to) (?:the |my )?(.{2,40}) folder',goal(s),re.I)
    if away:return Request('folder.open',dict(name=away[1]))
    m=re.fullmatch(r'(?:open|show me|show) (?P<whose>my |the |a )?(?:(?P<kind>file|document|folder|picture|photo|video|song) (?:called |named )?)?(?P<name>.+?)(?P<end> folder| file| document)?(?: (?:on|in|from) (?:my |the )?(?P<place>desktop|documents|downloads)(?: folder)?)?',goal(s),re.I)
    if not m or not re.match('open',goal(s),re.I) and not m['kind']:return None
    name=m['name'].strip('"')
    folder=(m['kind'] or '').casefold()=='folder' or (m['end'] or '').casefold()==' folder'
    if folder:return Request('folder.open',dict(name=(m['place'].title()+'/' if m['place'] else '')+name))
    if m['kind'] or m['end'] or file_requests.file_text(name) or (m['whose'] or '').casefold()=='my ':
        if file_requests.plain_name(name) or file_requests.file_text(name):return Request('file.open',dict(name=name+(' in '+m['place'].title() if m['place'] and '.' in name else '')))

def helping(text):
    """Questions about NYX itself. They are safe to answer even though they talk about doing something."""
    ask=re.sub(r'[?!.]+$','',actions.ADDRESS.sub('',text.strip(),count=1)).strip()
    if re.fullmatch(r'(?:help(?: me)?|commands|what (?:can|do) (?:you|nyx) do(?: for me)?|what are your (?:commands|abilities)|show (?:me )?(?:your |all )?commands)',ask,re.I):return Request('nyx.help')
    m=re.fullmatch(r'(?:how (?:do|can) (?:i|we)|where (?:is|are|do i find|can i find)) (.{2,60})',ask,re.I)
    return Request('nyx.help',dict(topic=m[1])) if m else None

def folders(s,c):
    folder=file_requests.folder_lookup(s.text)
    if folder is None:return None
    return plan(('find_folder',folder)) if folder else say('Which folder should I look for on this computer?')

def fresh_search(c):
    return bool(c.search and c.search.tab==c.tab and c.search.read()['done'] and time.monotonic()-c.search.started<300)

def results(s,c):
    """Numbers and short questions about the files or folders just found."""
    chosen=file_requests.selected_action(s.text,bool(c.question and c.question[2]))
    if chosen:
        options=list(c.question[2].values()) if c.question and c.question[2] else []
        if not options and fresh_search(c):
            last=c.search.steps[-1]
            options=getattr(c.search,'displayed',None)
            if options is None:options=last.get('folders',last.get('matches',[]))
        action,index=chosen
        # A list made for opening is never used to remove something unless the user says so.
        if c.question and len(c.question)>3 and not re.search(r'\b(?:delete|remove|trash|recycle)\b',s.text,re.I):action='open'
        if not options or index < -1 or index>=len(options):
            return say('That result is unavailable. Search again and choose a listed number.')
        return Request('choose',dict(action=action,ref=options[index]))
    if not fresh_search(c) or c.search.steps[-1]['action']!='find_folder':return None
    last=c.search.steps[-1]
    refs=last.get('folders',[])
    goal=file_requests.clean(s.text).casefold()
    if goal in ('open it','open that folder','open the folder'):
        if len(refs)==1 and not last.get('partial'):return Request('choose',dict(action='open',ref=refs[0]))
        return say('Choose a numbered folder in Tasks.' if refs else 'No folder was found to open.',search=c.search)
    if goal in ('where','where is it','show the paths','which folders','how','why'):
        return say('\n'.join(f'{i}. {ref.path}' for i,ref in enumerate(refs,1)) or c.search.outcome(),search=c.search)

def files(s,c):
    lookup=file_requests.find_command(s.text)
    parsed=None if lookup is not None else actions.parse(s.text)
    if parsed and parsed[0]!='focusName' or actions.correction(s.text):return None
    raw=s.text.strip()
    explanation,correction=file_requests.follow_up(s.text,c.search,c.tab,operations.HOME)
    if explanation:return say(explanation,search=c.search)
    lookup=correction or lookup
    removal=file_requests.removal_command(s.text)
    is_file=file_requests.file_text(raw)
    if c.question and len(c.question)>3 and re.fullmatch(r'#?\d{1,2}',raw):
        options=list(c.question[2].values())
        n=int(raw.lstrip('#'))-1
        return Request('choose',dict(action='open',ref=options[n])) if 0<=n<len(options) else say('Choose a number from the list.')
    if c.question and re.fullmatch(r'#?\d{1,2}',raw):return Request('removal',dict(number=int(raw.lstrip('#'))-1))
    if not removal and c.question and (is_file or any(r.path.name.casefold()==raw.casefold() for r in c.question[2].values())):
        removal=('trash',raw)
    if removal:return Request('removal',dict(change=removal))
    if lookup=='':return say('Which file should I find? Give me the name or full path.')
    if lookup or is_file:return plan(('find_file',lookup or raw.strip('"')))
    steps=operations.parse(s.text)
    # One window request was already read above. Here it can only be ordinary words.
    if not steps or len(steps)==1 and steps[0]['action'] in operations.WINDOWS:return None
    if steps[0]['action']=='organize_folder':
        steps[0]['target']=file_requests.folder_from_context(steps[0]['target'],c.search,c.tab)
    return Request('task',dict(steps=steps))

def device(s,c):
    if file_requests.find_command(s.text) is not None:return None
    parsed=actions.parse(s.text)
    if parsed and parsed[0]=='browserSearch' and intent.device_query(s.text):
        return say('Did you mean a local file or a web search? Nothing was sent.')
    if not parsed or parsed[0] in ('launch','launchRef','browserSearch','clarifySearch','closeName','focusName'):return None
    return Request('device',dict(kind=parsed[0],value=parsed[1]))

def apps(s,c):
    if file_requests.find_command(s.text) is not None:return None
    parsed=actions.parse(s.text)
    if parsed:
        kind,value=parsed
        if kind=='browserSearch':
            browser,site,query=value
            return Request('web.search',dict(browser=browser,site=site,query=query))
        if kind=='clarifySearch':return Request('answer',dict(message='What single search should I send to the browser?'))
        if kind=='launch':return Request('app.open',dict(app=value))
        if kind!='launchRef':return None
        if not c.app or not c.app[2]:return Request('answer',dict(message='Which app would you like me to open?',expect_app=True))
        if c.app[3]:return Request('answer',dict(message=f'I already sent a launch request for {c.app[2]}. Did a window appear?'))
        return Request('app.open',dict(app=c.app[2]))
    waiting=c.app and not c.app[2]
    if waiting:
        name=actions.APP_NAMES.get(s.text.strip().lower().rstrip('!.'))
        if name:return Request('app.open',dict(app=name))
    name=catalog.requested(s.text) or (s.text.strip().rstrip('!.') if waiting else None)
    return Request('app.find',dict(name=name)) if name else None

# Things people expect from a PC helper that NYX has no command for. Saying so is better than a guess by the AI.
PC=r'(?: (?:my|the|this) (?:pc|laptop|computer|screen|system))?'
UNABLE=[(re.compile(p,re.I),what,hint) for p,what,hint in (
    (r'(?:hibernate)'+PC,'hibernate the PC','Say "sleep" instead.'),
    (r'(?:cut|select all)(?: (?:it|that|this))?','cut or select text for you','You can say "copy that" for what you selected.'),
    (file_requests.FIELD_TEXT.pattern,'clear a field',"I only replace a text I wrote myself, for example \"change the subject to Hello\"."))]
BROWSE={'down':'down','up':'up','to the bottom':'bottom','to the end':'bottom','to the top':'top'}
def controls(s,c):
    """Media keys, brightness, power, shortcuts and Windows settings."""
    text=goal(s).casefold()
    m=re.fullmatch(r'(?:open |go to )?(?:youtube(?:,| and)(?: then)? )?(?:play|put on)(?: me)? (.{2,120}?)(?: (?:on|in|from) youtube)?(?: for me)?(?:,? please)?',text)
    if m and 'youtube' in text and not re.fullmatch(r'(?:the )?(?:first|second|third|last|next|top|\d+\w*) (?:video|one|result|song|clip)|it|that|this',m[1]):return Request('web.play',dict(query=m[1]))
    m=re.fullmatch(r"(play|pause|resume|unpause|stop|turn off)(?: (?:the|this|my|some))? (?:music|song|video|track|playback)|(play|pause|resume)(?: ?/ ?pause| it| that)?",text)
    if m:return Request('pc.media',dict(key='pause' if (m[1] or m[2]) in ('pause','stop','turn off') else 'play'))
    m=re.fullmatch(r'(?:(?:play|go to|skip to) (?:the )?)?(next|previous|last) (?:song|track|video|one)|(skip)(?: (?:this|the|that))?(?: (?:song|track|one|it))?',text)
    if m:return Request('pc.media',dict(key='next' if m[2] or m[1]=='next' else 'previous'))
    m=re.fullmatch(r'(?:(?:set|change|turn|put|make) )?(?:the |my )?(?:screen )?brightness(?: up| down)?(?: to| at)? '+NUMBER+r'(?:%| percent)?',text)
    if m and number(m[1])<=100:return Request('pc.brightness',dict(level=number(m[1])))
    if re.fullmatch(r"(?:what(?:'s| is) (?:the |my )?)?(?:screen )?brightness(?: level)?\??",text):return Request('pc.brightness')
    m=re.fullmatch(r"(?:(?:make (?:it|the screen|my screen) )?(?:a (?:bit|little) )?(brighter|dimmer|darker)|(?:turn (up|down)|(increase|raise)|(decrease|lower|reduce))(?: the| my)? (?:screen )?brightness|(dim)(?: the| my)? screen|brightness (up|down)|(?:the |my )?screen is too (dark|bright))",text)
    if m:return Request('pc.brightness',dict(step=20 if (m[1]=='brighter' or 'up' in (m[2],m[6]) or m[3] or m[7]=='dark') else -20))
    m=re.fullmatch(r'(?:turn|switch) (?:on|off) (?:the |my )?(.+)|(.+?) (?:on|off)|(?:enable|disable|open|change)(?: the| my)? (.+?)(?: settings?)?|(.+?) settings',text)
    name=next((g for g in m.groups() if g),'') if m else text if text in ('dark mode','light mode','night light') else ''
    if name in control.PAGES and name not in ('wifi','sound','battery') or name in control.PAGES and ('setting' in text):return Request('pc.page',dict(name=name))
    m=re.fullmatch(r'(shut ?down|power off|turn off|restart|reboot|sleep|sign out|log ?out|log off|go to sleep)(?: (?:of )?(?:my|the|this) (?:pc|laptop|computer|system|account)| windows| pc)?|put (?:my|the|this) (?:pc|laptop|computer) to (sleep)',text)
    later=re.fullmatch(r'(shut ?down|turn off|power off|restart|reboot)(?: (?:my|the|this) (?:pc|laptop|computer|system))? (?:in|after) (.+)',text)
    if later and seconds(later[2]):return Request('pc.power',dict(kind=('restart' if later[1] in ('restart','reboot') else 'shutdown')+' '+str(max(30,seconds(later[2])))))
    if m and not (text in ('turn off','sleep','go to sleep')):
        word=(m[1] or m[2]).replace(' ','')
        return Request('pc.power',dict(kind={'restart':'restart','reboot':'restart','sleep':'sleep','gotosleep':'sleep','signout':'sign_out','logout':'sign_out','logoff':'sign_out'}.get(word,'shutdown')))
    if re.fullmatch(r"(?:cancel|stop|abort|undo) (?:the |that )?(?:shut ?down|restart|reboot)|(?:don'?t|do not) (?:shut ?down|restart)",text):return Request('pc.stay')
    if re.fullmatch(r'(?:empty|clear|clean) (?:the |my |out the )?(?:recycle bin|trash|trash bin|bin)',text):return Request('pc.bin')
    if re.fullmatch(r'close (?:the |this |that )?(?:current )?tab',text):return Request('page.keys',dict(keys='close_tab'))
    m=re.fullmatch(r'(?:scroll|go|page) (down|up|to the (?:bottom|end|top))(?: (?:a (?:bit|little)|more|the page|please))?',text)
    if m and (text.startswith('scroll') or c.page):return Request('page.keys',dict(keys=BROWSE[m[1]]))
    m=re.fullmatch(r'(copy|paste|save)(?: (?:it|that|this|the (?:selection|text|file|document)|my (?:work|file)))?(?: (?:here|there))?',text)
    if m and text not in ('copy','paste','save') or m and c.page:return Request('page.keys',dict(keys=m[1]))
    if re.fullmatch(r'(?:go |make it |switch to )?full ?screen',text):return Request('page.keys',dict(keys='full_screen'))
    m=re.fullmatch(r'zoom (in|out)',text)
    if m:return Request('page.keys',dict(keys='bigger' if m[1]=='in' else 'smaller'))

EVERY=r'(?:everything|all(?: (?:the|my|of my))?(?: open)?(?: (?:windows|apps|programs))?)'
EXCEPT=r',? (?:except|but|apart from|other than|besides)(?: for)?(?: not)? (?P<keep>.{2,80})'
ANOTHER=re.compile(r'(?:,| and| then|,? and then) (?:make|open|play|start|show|put|set|turn|close|minimi[sz]e|maximi[sz]e|bring|go|tell|write|search|lock|restart|then)\b',re.I)      # after the names a second order begins
def listed(names):return [re.sub(r'^(?:the|my) ','',n.strip(),flags=re.I) for n in re.split(r',? and |, ?',names) if n.strip()]

def closing(s,c):
    """Several windows at once."""
    text=goal(s)
    if re.fullmatch(r'close (?:everything|all(?: (?:the|my|of my))?(?: open)?(?: (?:windows|apps|programs))?)',text,re.I):return Request('window.close_many')
    m=re.fullmatch(r'close '+EVERY+EXCEPT,text,re.I)
    if m and not ANOTHER.search(m['keep']):return Request('window.close_many',dict(keep=listed(m['keep'])))
    m=re.fullmatch(r'close (?:the |my )?(.{2,30}?),? and (?:then )?(?:close )?(?:the |my )?(.{2,30})',text,re.I)
    if m and all(intent.installed(x) for x in m.groups()):return Request('window.close_many',dict(labels=list(m.groups())))
    m=re.fullmatch(r'close (?:all(?: of)?|both)(?: the| my)? (.{2,40}?)(?: windows| apps)?',text,re.I)
    if m and m[1].casefold() not in ('them','it','that','of them'):return Request('window.close_many',dict(labels=re.split(r' and |, ?',m[1])))

REPEATS="I can't repeat an alarm yet. I can set the next one, for example \"wake me up at 7\"."
def alarms(s,c):
    text=goal(s)
    m=(re.fullmatch(r"(?P<wake>wake me(?: up)?) (?P<time>.+)",text,re.I)
       or re.fullmatch(r"(?:set|make|create|add) (?:me )?(?:an? |the )?(?P<label>)alarm (?P<time>.+)",text,re.I)
       or re.fullmatch(r"alarm (?P<label>)(?P<time>.+)",text,re.I)
       or re.fullmatch(r"remind me (?P<time>(?:at|tomorrow|tonight|today|on|next|this)\b.+?)(?: (?:to|that|about) (?P<label>.+))",text,re.I)
       or re.fullmatch(r"remind me (?:to|that|about) (?P<label>.+?) (?P<time>(?:at|tomorrow|tonight|today|on (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b.*)",text,re.I))
    if m:
        length=seconds(re.sub(r'^(?:in|after) ','',m['time'],flags=re.I)) if re.match(r'(?:in|after) ',m['time'],re.I) else None
        if length:return Request('alarm.set',dict(when=timers.datetime.now()+timers.timedelta(seconds=length),label=(m.groupdict().get('label') or '').strip()))
        when=timers.moment(m['time'],waking='wake' in m.groupdict() and bool(m['wake']),daytime=text.casefold().startswith('remind'))
        if when:return Request('alarm.set',dict(when=when,label=(m.groupdict().get('label') or '').strip()))
        if re.search(r'\bevery\b|\bdaily\b',text,re.I):return say(REPEATS)
        if re.fullmatch(r'(?:at )?(?:today|tomorrow|tonight|(?:on |next )?(?:'+'|'.join(timers.DAYS)+r')).*',m['time'],re.I) and not re.search(r'\d',m['time']):return say('At what time? For example "remind me tomorrow at 5 to study".',say='At what time?')
        if m['time'].casefold()!='me' and re.match(r'(?:wake|set|make|create|add)\b',text,re.I):return say('I could not read that time. Try "wake me up at 7:30", "set an alarm for 7 pm" or "wake me up in 20 minutes".',say='I could not read that time.')
    if re.match(r'remind me .*\bevery\b',text,re.I):return say(REPEATS)
    if re.match(r'remind me ',text,re.I) and len(re.findall(r'\b(?:at|in) (?:\d|half|a |an )',text,re.I))>1:return say('I set reminders one at a time. Say the first one, then the next.')
    # "Remind me to study" is complete except for the time.
    m=re.fullmatch(r'remind me (?:(?P<day>today|tomorrow|tonight) )?(?:to|that|about) (?P<label>.{2,60}?)(?: (?P<day2>today|tomorrow|tonight))?',text,re.I)
    if m and not re.search(r'\bin \d',text):return Request('alarm.ask',dict(label=m['label'],day=m['day'] or m['day2'] or ''))
    if re.fullmatch(r'(?:show|list)(?: me)?(?: my| the| all)?(?: my)? (?:alarms?|reminders?)|(?:my )?(?:alarms|reminders)|what alarms (?:do i have|are set)',text,re.I):return Request('alarm.show')
    if re.fullmatch(r'(?:cancel|delete|remove|stop|turn off|clear)(?: all)?(?: my| the)? (?:alarms?|reminders?)',text,re.I):return Request('alarm.cancel')
    m=re.fullmatch(r'(?:cancel|delete|remove|stop|turn off) (?:the |my )?(?:(?P<a>.{1,20}?) (?:alarm|reminder)|(?:alarm|reminder) (?:at|for) (?P<b>.{1,20}?))(?:,? (?:but|and) (?:keep|leave) the (?:others?|rest)(?: ones?)?)?',text,re.I)
    when=m and timers.moment(m['a'] or m['b'])
    if when:return Request('alarm.cancel',dict(at=(when.hour,when.minute),half=bool(re.search(r'[ap]\.?m|morning|evening|night|noon|\b(?:1[3-9]|2[0-3]|0)\b',text,re.I))))

def unable(s,c):
    text=goal(s)
    if c.page in operations.BROWSERS and re.fullmatch(r'(?:go back|refresh|reload)(?: (?:the|this) (?:page|site|tab))?|refresh it',text,re.I):
        return Request('page',dict(text='click '+('back' if 'back' in text.casefold() else 'reload')))
    for pattern,what,hint in UNABLE:
        if pattern.fullmatch(text):return say("I can't "+what+' yet. '+hint,keep=True,say="I can't do that yet.")

def understood(text,c):
    """Would NYX do something with this sentence by itself?"""
    found=next(read(READERS,Sentence(text,text,False),c),None)
    return bool(found) and found.command not in ('answer','window.named','window.maybe','file.open','folder.open','app.find')

def mistyped(s,c):
    fixed=phrasing.correction(s.text)
    if not fixed:
        fixed=phrasing.respell(s.text)
        return Request('suggest',dict(text=fixed)) if fixed and understood(fixed,c) else None
    return Request('suggest',dict(text=fixed)) if fixed and (known(fixed) or c.page and fixed.startswith('click ')) else None

def calculation(s,c):
    found=sums.read(s.text)
    if found:return Request('calc.sum',dict(sum=found[0],press=found[1] and not re.search(r'\b(?:on|in|with|using|into) it\W*$',s.text,re.I) or c.page.startswith('calc')))

CHATS={'whatsapp','whatsapp.root','discord','telegram','slack','ms-teams','teams','signal','messenger'}
def typing(s,c):
    """Typing or sending without saying where, while a window is in use."""
    if not c.page:return None
    if re.fullmatch(r'send (?:it|that|this|the (?:message|email|mail))',goal(s),re.I):return Request('page',dict(text='click send'))
    m=re.fullmatch(r'(?:type|write|put|enter)(?: in)? (.+?)(?P<there> (?:in|into|on) (?:it|there|this)| there| here)?',s.text.strip(),re.I|re.S)
    if not m or not m['there'] and not re.match('type',s.text.strip(),re.I) or re.fullmatch(r'it|that|this',m[1],re.I):return None
    if c.page=='notepad':return Request('page',dict(text='fill notepad with '+m[1]))
    if c.page in CHATS:return Request('page',dict(text='fill the message with '+m[1]))
    if m['there']:return say('Which field? Say it like "type '+m[1][:40]+' in the search box".',keep=True)

def own_notes(s,c):
    """"When is my exam?" may already be in the notes on this PC."""
    m=re.fullmatch(r"(?:when|where|what|who|which day)(?:'?s| is| are| was| were) my (.{2,60})",goal(s).rstrip('?').strip(),re.I)
    if m and not re.search(r'\b(?:name|screen|computer|laptop|pc|ip)\b',m[1],re.I):return Request('note.answer',dict(topic=m[1]))

def anything(s,c):
    """No app has this name, but a file or folder of the user might."""
    m=re.fullmatch(r'open (?:up )?(?:the |my )?([\w][\w .-]{1,40})',goal(s),re.I)
    if m and len(m[1].split())<=4 and file_requests.plain_name(m[1]):return Request('open.any',dict(name=m[1],app=actions.unclear_app(s.text) or ''))

def unknown_app(s,c):
    name=actions.unclear_app(s.text)
    return Request('answer',dict(message=f'I heard "{name}". Which app should I open?',expect_app=True)) if name else None

READERS=(undo,goals,programs,command_line,newest,listing,beside,new_folder,making_files,calculation,controls,closing,alarms,sorting,reports,layouts,panels,clocks,everyday,write_inside,then_inside,several,all_windows,windows,unclear_place,sound,folders,results,files,device,apps,opening,typing,maybe_window)
LAST_READERS=(unable,own_notes,mistyped,anything,unknown_app)

def read(readers,sentence,context):
    for reader in readers:
        try:found=reader(sentence,context)
        except ValueError as error:found=say(str(error))
        if found:yield found

def music(text,last):
    """Right after opening YouTube, a search means YouTube."""
    if not last or last.command!='web.open' or 'youtube.com' not in str(last.args) or time.monotonic()>last.ends:return None
    m=re.fullmatch(r'(?:search(?: for)?|find|look up|play) (.+)',file_requests.clean(text),re.I)
    if m and not re.search(r' (?:on|in) \w+$',m[1],re.I) and not intent.device_query(text):return 'web.search',dict(browser=last.args['value'][0],site='youtube',query=m[1])

def understand(raw,context):
    """Yield requests in order. The first one whose handler has an answer wins, because only
    looking at the open page can tell "hit me with a joke" from a button with that name."""
    note=notes(Sentence(raw,re.sub(r'\s{2,}',' ',raw) if re.search(r'\s{12}',raw) else raw,context.talk),context)
    if note:
        yield note
        return
    sentence,taken_back=tidy(raw,context.talk)
    # An explicit goal may say what NYX must not do.
    if not context.talk and (re.match(r'\s*(?:(?:hey )?nyx[, ]+)?(?:your )?(?:goal|mission):',raw,re.I) or FORM.match(file_requests.clean(raw)) and not intent.discussion(raw)):
        yield goals(sentence,context) or say('What should I do? For example "goal: write an email draft in chrome".',say='What should I do?')
        return
    if not context.talk:
        last=context.last
        if last and last.command=='file.find' and fresh_search(context):
            found=context.search.steps[-1].get('matches',[])
            if len(found)==1:last=replace(last,target=found[0])
        found=followup.read(sentence.text,last,known,context.made) or music(sentence.text,last)
        if found:yield Request(*found)
    if taken_back:
        yield say('Okay. Nothing was done.',keep=True)
        return
    helped=None if context.talk else helping(sentence.text)
    if helped:yield helped
    if not sentence.talking:
        part,why=phrasing.postponed(sentence.text)
        search=re.match(r'(?:search|look up|google|find|remember|save note|note)\b',file_requests.clean(sentence.text),re.I)
        if part and (known(part) or re.match(r'(?:click|press|tap) ',file_requests.clean(part),re.I)) and (
                not search or re.search(r'(?: later| when i (?:tell|say|ask)\b.*|(?:he|she|they) said)$',sentence.text.rstrip('.!?'),re.I) and not nyx.note_request(sentence.text)
                and not re.match(r'(?:remember|save note|note)\b',file_requests.clean(sentence.text),re.I)):
            if why=='later':
                yield say('I can only do that now, so nothing was done. Tell me when you are ready.',keep=True)
                return
        else:
            steps=one_by_one(sentence,context)
            if steps:yield steps
            yield Request('page',dict(text=sentence.text))
            yield from read(READERS,sentence,context)
            easier=phrasing.simpler(sentence.text)
            if easier:
                again=Sentence(raw,easier,False)
                yield Request('page',dict(text=easier))
                yield from read((notes,*READERS),again,context)
            yield from read(LAST_READERS,sentence,context)
    yield Request('chat',dict(text=sentence.text,raw=raw,talking=sentence.talking))
