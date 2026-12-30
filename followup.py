"""What a short reply means right after NYX did something: "it", "no, 40", "i meant spotify", "again", "the second one".
Reads only. Every answer is a request the rest of NYX already checks and, where needed, shows on a card."""
from dataclasses import dataclass
import re,time
import actions,catalog,file_requests,phrasing,sums

@dataclass(frozen=True)
class Last:
    """The last thing NYX did in one tab."""
    tab:str
    ends:float
    said:str
    command:str
    args:dict
    message:str=''
    target:object=None    # the folder, file or timer it was about
    windows:tuple=()      # (id, title) of the windows offered by number, and what to do with one
    op:str=''
    wants:str=''          # the sentence a bare name completes, like "open the {} folder"

MEMORY=120
NO=re.compile(r"^(?:(?:no+|nope|nah|wait|sorry|oops|actually|bro|not (?:that|this)(?: one)?|wrong(?: one| app| window| folder| file)?|(?:none|non|neither|not any) of (?:them|these|those))\b[ ,.!-]*)+",re.I)
NONE_OF=re.compile(r'^(?:no[ ,]+)?(?:none|non|neither|not any) of (?:them|these|those)\b',re.I)
MEANT=re.compile(r"^(?:i (?:meant|mean|said|wanted|asked for|was talking about)|meant|mean|(?:it'?s|it is|i want(?: you)?) (?=\w))(?: to (?=\w+ ))? ?(?:the one (?:called|named) )?",re.I)
SWAP=re.compile(r'^not (?:the )?(.+?)(?:,? but |, ?)(?:the )?(.+)$',re.I)
BAD=re.compile(r"(?:(?:no+|nope|nah)(?:[ ,]+(?:no+|nope|nah|bro))*|wrong|(?:none|neither) of (?:them|these|those)|wrong (?:one|app|window|folder|file)|that'?s (?:wrong|not (?:it|right|what i (?:meant|said|asked(?: for)?|want(?:ed)?)))|not (?:that|this)(?: one)?|you (?:did|got) (?:it )?wrong|i did ?n'?o?t (?:ask|say) (?:for )?that)",re.I)
FINE=re.compile(r'(?:ok(?:ay)?|alright|cool|nice|great|perfect|good(?: job| work)?|well done|nice one|got it)(?: (?:bro|thanks|nyx))?',re.I)
AGAIN=re.compile(r'(?:again|(?:do|try) (?:it|that) again|once more|one more(?: time)?|repeat(?: (?:it|that))?|same again)',re.I)
WHAT=re.compile(r"what (?:did you (?:just )?do|was that|happened)|why did you do (?:that|this|it)|what (?:have|did) you (?:done|just done)",re.I)
MORE=re.compile(r'(?:(?:a )?(?:little |bit |lot )?(?:more|higher|louder)|even (?:more|louder|higher)|keep going|up)',re.I)
LESS=re.compile(r'(?:(?:a )?(?:little |bit |lot )?(?:less|lower|quieter)|even (?:less|lower|quieter)|not so (?:loud|much)|down)',re.I)
LEVEL=re.compile(r'(?:(?:make|set|put|change|turn) it (?:to |at )?|to |at )?(\d{1,3}) ?(?:%|percent)?',re.I)
IT=r'(?:it|that|this|the (?P<noun>folder|file|document|screenshot|picture|photo|image)|(?:that|this) (?:folder|file|document|screenshot|picture|window))'
WINDOW=re.compile(r'(?P<op>close|exit|quit|minimize|hide|maximize|restore|focus|switch to|go to|bring (?=it|that|this|the)) ?'+IT+r'(?: (?:back|up|window|down))*(?: again)?',re.I)
OPEN=re.compile(r'(?:open|show)(?: me)? '+IT+r'(?: again)?',re.I)
REMOVE=re.compile(r'(?:delete|remove|trash) '+IT,re.I)
WHERE=re.compile(r"where(?:'s| is| did you (?:put|save)) (?:"+IT+r")(?: saved)?",re.I)
OPS={'exit':'close','quit':'close','hide':'minimize','switch to':'focus','go to':'focus','bring':'restore'}
WINDOW_COMMANDS={'window.minimize':'minimize','window.maximize':'maximize','window.restore':'restore','window.focus':'focus','app.close':'close'}
RANKS={word:i for i,word in enumerate(file_requests.ORDINALS)}|{'last':-1}
RANK=re.compile(r'(?:(?P<op>close|minimize|maximize|restore|focus|switch to|open) )?(?:the )?(?:number |window |#)?(?P<rank>\d{1,2}|'+'|'.join(RANKS)+r')(?: (?:one|window))?',re.I)
# Actions that are safe to do a second time exactly as they were said.
REPEAT={'pc.media','page.keys','volume.change','web.search','web.open','app.open','app.find','pc.screenshot','folder.open','file.open','timer.set','window.minimize','window.maximize','window.restore','window.focus'}

def short(text):return re.sub(r'(?:,? (?:please|bro|now|for me|instead))+$','',file_requests.clean(text),flags=re.I).strip()

def instead(text,undo=False):return 'instead',dict(text=text,undo=undo)
def say(message,**extra):return 'answer',dict(message=message,private=True,keep=True,**extra)

def is_app(name):
    name=re.sub('^(?:the|my) ','',catalog.norm(name))
    return name in actions.APP_NAMES or name in actions.SITES or isinstance(catalog.find(name),catalog.App)

def read(text,last,known,made=None):
    """A (command, arguments) pair, or None when the sentence has nothing to do with the last action."""
    if not last or time.monotonic()>last.ends or len(text)>160 or re.search(r'["\u201c\u201d]',text):return None
    said=short(text)
    if not said:return None
    for reader in (asked,offered,about_it,adjusted,later,also,judged,corrected):
        found=reader(said,last,known) if reader is not about_it else reader(said,last,known,made)
        if found:return found

def asked(said,last,known):
    """NYX asked "which folder?" and this is only the name."""
    if not last.wants:return None
    if last.command=='timer.ask':
        import understand
        return instead(last.wants.format(said)) if understand.seconds(said) else None
    if last.command=='alarm.ask':
        import timers,understand
        label,day=last.args['label'],last.args['day']
        length=re.sub('^(?:in|after) ','',said,flags=re.I)
        if understand.seconds(length):return instead(f'remind me in {length} to {label}')
        # "Remind me tomorrow" and then "6" is tomorrow at 6, also after midnight.
        for time_said in ([said+' '+day] if day else [])+[said]:
            if timers.moment(time_said,daytime=True):return instead(f'remind me to {label} '+('' if re.match('at|today|tonight|tomorrow',time_said,re.I) else 'at ')+time_said)
        return None
    name=MEANT.sub('',NO.sub('',said)) or said
    if len(name.split())<=5 and not known(name) and not re.match(r"(?:never ?mind|nothing|forget|how|what|why|who|when|where|which|no|yes|ok|are|is|am|can|could|tell|i|you|hi|hey|hello|thanks|thank|whats)\b",name,re.I) and (file_requests.plain_name(name)):
        return instead(last.wants.format(re.sub(r'^(?:the|my) | (?:folder|file|one)$','',name,flags=re.I)))

def offered(said,last,known):
    """Windows NYX listed by number or title."""
    if not last.windows:return None
    m=RANK.fullmatch(said)
    if m:
        index=RANKS.get(m['rank'].casefold())
        if index is None:index=int(m['rank'])-1
        if not -1<=index<len(last.windows):return say(f'Choose a number from 1 to {len(last.windows)}.')
        op=(m['op'] or last.op).casefold()
        return 'window.known',dict(op=OPS.get(op,'focus' if op=='open' else op),window=last.windows[index][0])
    # A sentence with its own verb is a new request, not a choice.
    if NO.match(said) or len(said.split())>6 or re.match(r'(?:'+'|'.join(phrasing.VERBS)+r')\b',said,re.I):return None
    words=set(re.findall(r'\w+',said.casefold()))-{'the','one','window','with','called','named','that','says','in','it','a','my','page','tab'}
    fits=[w for w in last.windows if words and words<=set(re.findall(r'\w+',w[1].casefold()))]
    return ('window.known',dict(op=last.op,window=fits[0][0])) if len(fits)==1 else None

def about_it(said,last,known,made=None):
    """"It" is the folder, file, note, timer or windows of the last action."""
    if last.command=='note.save' and re.fullmatch(r'(?:forget|delete|remove) (?:it|that|this|(?:that|the|this) note)|dont save (?:it|that)',said.replace("'",''),re.I):return 'chat.undo',{}
    if last.command=='timer.set':
        if re.fullmatch(r'(?:cancel|stop|end|delete|remove) (?:it|that|this)',said,re.I):return 'timer.drop',dict(timer=last.target)
        if re.fullmatch(r"how (?:long|much)(?: time)?(?: is)?(?: left)?|(?:how much )?time left|is it done(?: yet)?",said,re.I):return 'timer.show',{}
    if last.command=='window.minimize_all' and re.fullmatch(r'(?:bring|put|get|show) (?:them|everything|all(?: (?:my|the|of them))?(?: windows)?|(?:my|the) windows)(?: back| again)*|(?:restore|unminimize|open|maximize) (?:them|everything|all(?: (?:my|the|of them))?(?: windows)?|(?:my|the) windows)',said,re.I):return 'chat.undo',{}
    if last.command in ('file.find','folder.find') and (m:=RANK.fullmatch(said)) and not m['op']:return say('What should I do with it? Say "open the first one" or "delete the first one".')
    if last.command=='alarm.set' and re.fullmatch(r'(?:cancel|stop|delete|remove|forget) (?:it|that|this)',said,re.I):return 'alarm.cancel',dict(key=last.target)
    if last.command=='task' and re.fullmatch(r'close (?:them(?: all)?|both(?: of them)?|all(?: of them)?|all)',said,re.I):
        names=[s['target'] for s in last.args['steps'] if s['action']=='open']
        if names:return 'window.close_many',dict(labels=names,task=True)
    # "Open notepad and calculator", then "close the second one": that is the calculator, whatever other windows there are.
    if last.command=='task' and (m:=RANK.fullmatch(said)) and m['op'] and m['op'].casefold()!='open':
        names=[s['target'] for s in last.args['steps'] if s['action']=='open'];index=RANKS.get(m['rank'].casefold(),int(m['rank'])-1 if m['rank'].isdigit() else 99)
        if len(names)>1 and -1<=index<len(names):return instead(m['op']+' '+names[index])
    target=last.target
    if last.command=='file.make' and made:target=made[1]
    if not isinstance(target,(file_requests.FolderRef,file_requests.FileRef)):return None
    folder=isinstance(target,file_requests.FolderRef)
    m=OPEN.fullmatch(said)
    if m:return 'choose',dict(action='open',ref=target)
    if WHERE.fullmatch(said):return say(str(target.path))
    if REMOVE.fullmatch(said):return 'choose',dict(action='delete',ref=target)
    m=WINDOW.fullmatch(NO.sub('',said))
    if m:
        op=m['op'].strip().casefold()
        return 'window.target',dict(op=OPS.get(op,op),ref=target)

def adjusted(said,last,known):
    """More, less, or another number for the volume or timer."""
    if last.command in ('volume.set','volume.change'):
        value=NO.sub('',said)
        value=MEANT.sub('',value) or value
        step=last.args.get('step',10)
        if MORE.fullmatch(value) or AGAIN.fullmatch(value) and last.command=='volume.change':
            return 'volume.change',dict(step=10 if re.search('loud|high|up',value,re.I) else step)
        if LESS.fullmatch(value):return 'volume.change',dict(step=-10 if re.search('low|quiet|down|loud',value,re.I) or last.command=='volume.set' else -step)
        m=LEVEL.fullmatch(value)
        if m and int(m[1])<=100:return 'volume.set',dict(level=int(m[1]))
    if last.command=='pc.brightness':
        value=NO.sub('',said)
        value=MEANT.sub('',value) or value
        m=LEVEL.fullmatch(value)
        if m and int(m[1])<=100:return 'pc.brightness',dict(level=int(m[1]))
        if MORE.fullmatch(value) or LESS.fullmatch(value) or AGAIN.fullmatch(value):
            step=last.args.get('step') or 20
            return 'pc.brightness',dict(step=step if AGAIN.fullmatch(value) else 20 if MORE.fullmatch(value) and step>0 else -20 if MORE.fullmatch(value) else -step)
    if last.command=='calc.sum':
        value=NO.sub('',said)
        if re.fullmatch(r'(?:do (?:it|that) )?(?:on|in|using|use|with) '+sums.APP,value,re.I):return 'calc.sum',dict(last.args,press=True)
        # "Then divide them by 4" goes on from the last result, without rounding in between.
        more=sums.step(value)
        old,chain=last.args['sum'],last.args.get('chain',False)
        if more:
            if len(old)>30 or not chain and not sums.straight(old):old=sums.answer(old,chain)
            return 'calc.sum',dict(sum=old+more,press=last.args['press'],chain=True)
        found=sums.read('do '+value) if value!=said else None
        if found:return 'calc.sum',dict(sum=found[0],press=last.args['press'])
    if last.command=='timer.set':
        import understand
        value=NO.sub('',said)
        changed=value!=said
        value,count=re.subn(r'^(?:(?:make|set|change) (?:it|that|the timer) (?:to |for )?|for )','',MEANT.sub('',value),flags=re.I)
        length=understand.seconds(value)
        if length is None and (changed or count) and re.fullmatch(r'\d{1,3}',value):
            # "No, 10" keeps the unit of the first timer.
            old=last.args['seconds']
            length=int(value)*(3600 if old%3600==0 else 60 if old%60==0 else 1)
        if length:return 'timer.change',dict(seconds=length,label=last.args.get('label',''),timer=last.target)

def later(said,last,known):
    """Another time for the alarm that was just set."""
    if last.command!='alarm.set':return None
    import timers
    value=NO.sub('',said)
    changed=value!=said
    value,count=re.subn(r'^(?:(?:make|set|change|move) (?:it|that|the (?:alarm|reminder)) (?:to |for |at )?)','',MEANT.sub('',value),flags=re.I)
    when=timers.moment(value,waking=bool(re.search(r'\b(?:wake|alarm)\b',last.said,re.I)),daytime=True) if changed or count else None
    if when:return 'alarm.set',dict(when=when,label=last.args.get('label',''),old=last.target)

def also(said,last,known):
    """"And spotify too" does the last action to one more app, or sets one more alarm."""
    m=re.fullmatch(r'(?:and also|and|also),? (.{1,40}?)(?:,? (?:too|as well|also))?|(.{1,40}?),? (?:too|as well)',said,re.I)
    if not m:return None
    what=(m[1] or m[2]).strip()
    if last.command=='alarm.set':
        import timers
        when=timers.moment(what,waking=bool(re.search(r'\b(?:wake|alarm)\b',last.said,re.I)),daytime=True)
        return ('alarm.set',dict(when=when,label=last.args.get('label',''))) if when else None
    name=re.sub('^(?:the|my) ','',what,flags=re.I)
    if not is_app(name):return None
    if last.command=='app.close':
        first=str(last.args.get('label') or '')
        return instead(f'close {first} and {name}' if is_app(first) else 'close '+name)
    if last.command in WINDOW_COMMANDS:return instead(WINDOW_COMMANDS[last.command]+' '+name)
    if last.command in ('app.open','app.find'):return instead('open '+name)

def judged(said,last,known):
    if BAD.fullmatch(said) or re.fullmatch(r'not (?:the )?(\w[\w ]{1,30})',said,re.I) and said[4:].casefold().removeprefix('the ') in last.said.casefold():return 'chat.wrong',{}
    if FINE.fullmatch(said):return say('Good.' if re.search('good|great|nice|perfect|cool',said,re.I) else 'Okay.')
    if WHAT.fullmatch(said):return say(f'You said "{last.said}". '+(last.message or 'I did that.'))
    if AGAIN.fullmatch(said) and last.command in REPEAT:return instead(last.said)

def corrected(said,last,known):
    """"No, i meant spotify" repeats the last action on something else."""
    strong=bool(NONE_OF.match(said))
    one=re.fullmatch(r'(?:no[ ,]+)?(?:i (?:meant|mean|said) )?the (.{2,40}) one',said,re.I)
    if one and last.command in WINDOW_COMMANDS and not RANK.fullmatch(said) and not re.fullmatch('other|same|right|wrong',one[1],re.I):
        found=instead(WINDOW_COMMANDS[last.command]+' '+one[1])
        found[1]['window']=one[1]
        return found
    what=NO.sub('',said)
    refused=what!=said
    swap=SWAP.fullmatch(what)
    if swap and not refused and not re.search(r'\b(?:'+re.escape(swap[1])+r')\b',last.said,re.I):return None
    if swap:what,strong=swap[2],True
    meant=MEANT.match(what)
    if meant and (refused or re.match(r'i (?:meant|mean|said|asked for|was talking about)|meant',what,re.I)):what,strong=what[meant.end():],True
    if not (refused or strong) or not what or len(what.split())>7:return None
    what=what.strip(' ,.')
    if re.match(r'(?:'+'|'.join(phrasing.VERBS)+r'|delete|undo|play|type|write|fill|go to|take|set)\b',what,re.I):
        return instead(what)
    label=re.sub(r'^(?:the|my) ','',what,flags=re.I)
    command=last.command
    if command=='page' and strong and re.match('click|press|tap',last.said,re.I) and len(what.split())<=4:return instead('click '+label)
    if command in ('app.open','app.find','web.open'):
        if strong or is_app(label):return instead('open '+label)
    if command in WINDOW_COMMANDS:
        if re.fullmatch(r'(?:the )?other(?: one)?',what,re.I):return say('Which window do you mean? Choose one in Apps or give its title.',section='windows')
        found=instead(WINDOW_COMMANDS[command]+' '+label,command in ('window.minimize','window.maximize') and not last.windows)
        # Without "i meant", the name has to be an open window. Only the PC can tell.
        if not strong and not is_app(label):found[1]['window']=label
        return found
    if command=='web.search' and (strong or len(what.split())<=3) and not re.match(r'(?:life|thanks?|thank|problem|worries|way|idea|need|it|that|this|more|good|one|use|please|i|you|he|she|we|they|but|because|sorry|never|not|don|to)\b',what,re.I):return 'web.search',dict(last.args,query=what)
    if command in ('folder.open','file.open','open.any','choose'):
        if re.search(r' folder$',label,re.I):return instead('open the '+label)
        if strong or command=='open.any' or re.search(r'\.\w{1,5}$',label):return instead(('open the {} folder' if command=='folder.open' else 'open my {}').format(label))
