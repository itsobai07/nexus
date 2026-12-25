"""Boundaries between discussion, local tasks, and external search."""
import re
import actions
import file_requests

# A conjunction alone is not a boundary ("rock and roll"). Preserve the rest
# of the utterance when it is a note, a quoted search, or an unsaved draft.
VERBS=r'(?:open|launch|start|switch|focus|minimize|maximize|restore|close|set|turn|volume|check|show|find|locate|search|look|save|draft|create|type|send|share|delete|remove|trash|buy|pay|lock|stop|cancel|shutdown|restart|click|run|organize|organise|download|install|mute|disconnect|reconnect)'
BOUNDARY=re.compile(r'(?:\s*,?\s+(?:and then|and|then)\s+|\s*[,;]\s*)(?=(?:please\s+)?'+VERBS+r'\b)',re.I)
READ_ONLY=re.compile(
    r"\b(?:do not|don’t|don't|dont|never|cannot|can't|can’t|can you not|please not|not going to)\s+(?:please\s+)?"+VERBS+r"\b"
    r"|(?<!why )\b(?:do not|don’t|don't|dont|never)\s+(?:\w+\s+){1,3}"+VERBS+r"\b"
    r"|^(?:how (?:do|can|would|should|did) (?:i|you|we)|why (?:is|did|does|won't|can't)|what (?:if|happens if)|if i (?:say|ask)|(?:can|could|would) you (?:please )?explain|explain how|tell me how|help me understand)\b"
    r"|^(?:example|hypothetical|suppose|imagine)\b",re.I)
WEB=re.compile(r'^(?:search (?:on )?(?:youtube|google) for|(?:search|look) (?:the )?(?:web|internet) for)|\bon (?:the )?(?:web|internet|google|youtube)\b',re.I)

BACK_OUT=re.compile(r"(?:never ?mind|just kidding|jk|forget it|scratch that|cancel (?:that|it)|(?:actually|no|wait)[, ]+no|(?:[,.;!]|\bno)[ ,]*(?:please )?(?:don['’]?t|do not))[.! ]*$",re.I)
def retracted(text):
    """The user took the request back before finishing the sentence."""
    m=BACK_OUT.search(text)
    return bool(m and text[:m.start()].strip(' ,.;!') and not re.search(r'\b(?:for|called|named|about|by|song)\s*$|["\u201c]$',text[:m.start()],re.I))

# "Write the email but do not send it" is a request with a limit, not a refusal.
LIMIT=re.compile(r"[,;.]? (?:but |and |just |please )*(?:(?:do not|don['’]?t|never) (?:actually |really )?(?:send|post|submit|publish|share|buy|pay|order|delete|save)\b[^.?!]{0,40}|without (?:sending|posting|submitting|publishing|buying|paying|deleting|saving)\b[^.?!]{0,30})[.! ]*$",re.I)
def discussion(text):
    limited=LIMIT.sub('',text)
    if len(limited.split())>=4:text=limited
    if actions.correction(text):return True
    goal=actions.ADDRESS.sub('',text.strip(),count=1)
    if re.match(r'^(?:please )?(?:save note|draft)\b',goal,re.I):return False
    # "Don't save" is the name of a common button.
    if re.fullmatch(r"(?:click|press|tap) (?:on )?(?:the )?don['’]?t (?:save|allow|show again|send|ask again|install|sign in)(?: button)?",goal,re.I):return False
    return bool(READ_ONLY.search(goal))

def volume(text):
    m=re.fullmatch(r'(?:(?:set|turn|change) )?(?:(?:my|the|system|windows) )?volume(?: (?:to|at))? (-?\d+)\s*(?:%|percent)?(?:,? (?:please|for me))?',
                   file_requests.clean(text),re.I)
    if not m:return None
    if len(m[1])>3 or not 0<=int(m[1])<=100:raise ValueError('Volume must be between 0 and 100.')
    return int(m[1])

def installed(name):
    import catalog
    return name.casefold() in actions.APP_NAMES or isinstance(catalog.find(name),catalog.App)

def clauses(text):
    goal=' '.join(file_requests.clean(text).split())
    if re.match(r'^(?:save note|draft|organize|organise|sort)\b',goal,re.I):
        return [text]
    if not re.match(VERBS+r'\b',goal,re.I):return [text]
    # Do not extract actions from quoted literal text.
    spans=[m.span() for m in re.finditer(r'"[^"]*"',goal)]
    parts=[]
    prev=0
    for m in BOUNDARY.finditer(goal):
        if any(a<=m.start()<b for a,b in spans):continue
        parts.append(goal[prev:m.start()].strip())
        prev=m.end()
    parts.append(goal[prev:].strip())
    # Shared verb with named applications, including "Open Chrome and Notepad".
    expanded=[]
    for part in parts:
        group=re.fullmatch(r'(?:open|launch|start) (.+)',part,re.I)
        if group:
            names=re.split(r'\s*(?:,\s*(?:and\s+)?|\s+and\s+)',group[1],flags=re.I)
            if len(names)>1 and all(installed(name) for name in names):
                expanded.extend('open '+name for name in names)
                continue
        expanded.append(part)
    return expanded if len(expanded)>1 else [text]

def device_query(text):
    """Identify terms that should never be silently passed to a search engine."""
    goal=file_requests.clean(text)
    if WEB.search(goal):return False
    if re.match(r'^(?:search for |look up )?(?:how (?:to|do|can)|what is|why does)\b',goal,re.I):return False
    return bool(re.search(r'\b(?:my|the|a|this)\s+(?:\w+\s+){0,6}(?:file|folder|directory|document)s?\b'
                          r'|\b(?:on|under|in|inside|from) (?:my |the )?(?:desktop|downloads|documents|laptop|pc|computer)\b'
                          r'|[a-z]:[\\/]|\\{2}|\b\w[\w-]*\.(?:md|pdf|docx?|xlsx?|pptx?|txt|csv|py|cpp|ini|json|zip)\b',goal,re.I))

def browser_pair(parts):
    return (len(parts)>=2 and actions.parse_launch(parts[0].casefold()) in (('launch','Chrome'),('launch','Edge'))
            and re.match(r'^(?:please )?(?:search|look up)\b',parts[1],re.I))

# What the user's own words ask to happen to a window, and the one action that does it.
WANTED=(('close',r'close|exit|quit|shut(?! up)'),('minimize',r'minimi[sz]e|hide'),('maximize',r'maximi[sz]e|full ?screen'))
def tool_conflict(text,name,args):
    if not text:return False
    if discussion(text):return True
    if name in ('close_app','focus_app') or name=='run_plan':
        ops={'close'} if name=='close_app' else {'focus'} if name=='focus_app' else {s['action'] for s in args['steps']}
        asked={op for op,words in WANTED if re.search(r'\b(?:'+words+r')\b',text,re.I)}
        # Never do something else to a window than what was asked. Nothing is better than the wrong thing.
        if asked and ops&{'close','minimize','maximize','restore','focus'} and not asked&ops:return True
    if not device_query(text):return False
    # PowerShell has its own guard. A question about files on this PC may be answered by reading them.
    if name=='powershell':return False
    if name!='run_plan':return True
    ops={s['action'] for s in args['steps']}
    if ops & {'search','youtube','edge_search','edge_youtube','open_url'}:return True
    if re.match(r'^(?:find|search|locate|look for)\b',file_requests.clean(text),re.I):
        wanted='find_folder' if file_requests.folder_lookup(text) is not None else 'find_file'
        if wanted not in ops:return True
    return False
