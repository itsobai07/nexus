"""Everyday wording. Rewrites a sentence NYX did not understand into one it knows. Never acts and never guesses silently."""
from difflib import SequenceMatcher
import re
import actions,catalog

VERBS=('open','close','click','minimize','maximize','restore','search','find','volume','switch','focus','launch','start','mute')
GERUNDS={'opening':'open','closing':'close','clicking':'click','minimizing':'minimize','maximizing':'maximize','launching':'launch','starting':'start','searching':'search','muting':'mute'}
RULES=[(re.compile(a,re.I),b) for a,b in (
    # Words around the request
    (r'^(?:(?:ok|okay|now|just|then|yo|so|alright|and|first|quickly)[, ]+)+(?=\w)',''),
    (r"^(?:i want to|i wanna|i would like to|i'd like to|i need to|can we|let's|lets|go ahead and) ",''),
    (r'^would you mind (\w+)\b',lambda m:GERUNDS.get(m[1].lower(),m[0])),
    (r'\b(open|start|launch|show) (?:to|for) me ',r'\1 '),
    (r',? (?:right now|now|again|fast|quickly|thanks|thank you|thx|please|for me)$',''),
    (r'[\s\u2600-\u27bf\U0001f300-\U0001faff\ufe0f]+$',''),
    # Apps
    (r'^(open|launch|start|close) (?:the )?(.+?) (?:app|application|program)$',r'\1 \2'),
    (r'^open (?:a |another )?new (?:window )?(?:of )?(\w+?)(?: window)?$',r'open \1'),
    (r'^open another (\w+)$',r'open \1'),
    (r'^(?:exit|quit|kill|end) (.+)$',r'close \1'),
    (r'^(close .+) (?:completely|entirely|fully)$',r'\1'),
    (r'^(?:turn off|disable|switch off) (?:the |my )?wi-?fi$|^wi-?fi off$','disconnect wifi'),
    (r'^(?:turn on|enable|switch on) (?:the |my )?wi-?fi$|^wi-?fi on$','reconnect wifi'),
    (r"^(?:what(?:'s| is)|whats) (?:using|eating|taking) (?:all )?(?:my |the )?(?:ram|memory)$",'check ram'),
    (r'^(?:which|what) (?:apps|programs) (?:do i have|are installed|have i got)(?: installed)?$','show installed apps'),
    # Windows
    (r'^close (?:this|the|that|my) window$','close it'),
    (r'^(minimize|maximize|restore) (?:this|the|that|my) window$',r'\1 it'),
    (r'^(?:what|which) (?:windows|apps) are (?:open|running)$','show open windows'),
    # Pages
    (r'^((?:click|press|tap) .+?) (?:on|in) (?:this|the) (?:page|website|site)$',r'\1'),
    (r'^(click|press|tap) (?:on )?(?:(?:the )?(?:button|link) that says|where it says) (.+)$',r'\1 \2'),
    (r'^(click|press|tap) (?:on )?(?:the )?(.+?) (?:icon|sign)$',r'\1 \2'),
    # Web
    (r'^google (?!(?:chrome|it|is|was|has|and|or|docs|drive|maps|meet|translate|account|play|says|search)\b)(.+)$',r'search for \1'),
    (r'^(?:search|look) (?:on )?(?:the )?(?:web|internet|google|online) for (.+)$',r'search for \1'),
    (r'^search (?:for )?(.+) on youtube$',r'search youtube for \1'),
    (r'^search (?:for )?(.+) on google$',r'search for \1'),
    (r'^search (?!for\b|my\b|your\b|in\b|on\b|the\b|this\b|through\b|inside\b|within\b|and\b|again\b|it\b|youtube\b|engine)(.+)$',r'search for \1'),
    # Files
    (r'^(?:where is|where are|look for) (?:my |the )?([^\s\\/:*?"<>|][^\\/:*?"<>|]*\.\w{1,5})$',r'find \1'),
    (r'^(?:tidy|clean|clear)(?: up)? (?:my |the )?downloads(?: folder)?(?: up)?$','organize my downloads'),
    (r'^find my ([\w-]+)$',r'find file \1'),
    (r'^search my (?:files|documents|pc|computer) for ([\w.-]+)$',r'find file \1'),
    (r'^(?:create|make) (?:a |an )?(?:new )?(?:empty )?file (?:named |called )?([\w -]+\.\w{1,5})$',r'create file \1'),
    # Notes
    (r'^(?:save|make|take|write|add) (?:a |me a )?note:? (?:that |to |of )?(.+)$',r'save note \1'),
    (r'^(?:note|note down) that (.+)$',r'save note \1'),
    (r'^remember (?=(?:my|our|i|to|the|we) )(?!the (?:time|day|movie|song|name)\b)(.+)$',r'save note \1'),
    (r'^show (?:me )?my notes$','show my memory'),
)]

# Wording that has to be put right before a sentence is split into steps.
EARLY=[(re.compile(a,re.I),b) for a,b in (
    (r'^(?:ok(?:ay)?|now|so|alright)[, ]+(?=(?:open|search|close|play)\b)',''),
    (r'^(open (?:google )?(?:chrome|edge)) and (?:then )?(?:search|google|look up)(?: for)? (?!(?:for|on|youtube|google|my|the (?:folder|file))\b)(.+)$',r'\1 and search for \2'),
    (r'^(?:open|go to) youtube and (?:then )?(?:search(?: for)?|find|look for|look up) (?!(?:the )?(?:first|second|third|fourth|fifth|last|next|top|\d+(?:st|nd|rd|th)) (?:video|one|result|song|clip)\b)(.+)$',r'search youtube for \1'),
    (r'^open (?:google )?(chrome|edge) and (?:then )?(?:go to|visit|open) ((?:youtube|gmail|github|google)(?:\.com)?|(?:[\w-]+\.)+[a-z]{2,24})$',r'open \2 in \1'),
    (r"^(open .+?)[, ]+(?:i think |i guess |maybe )*(?:it'?s|it is|which is|that is|that'?s|it should be|it might be|you(?:'ll| will| can| should)? find it|located|saved)(?: probably| maybe| located| saved| somewhere)* (?:on|in|inside|under) (?:my |the )?(desktop|documents|downloads)(?: folder)?$",r'\1 in \2'),
    (r"^(?:(?:can|could|would) you )?(?:please )?(?:(?:look|see|check|find out|tell me|show me|do you know) )?where(?:'s| is| did)? (?:my |the )?([\w .-]{2,40}?) folder(?: went| go| is| has gone| gone)?$",r'find the \1 folder'),
    (r"^(?:(?:can|could|would) you )?(?:please )?(?:(?:give|show|tell|get|send|find)(?: me)?|what(?:'s| is)|copy) (?:the |its )?(?:full |exact |whole )?(?:file |folder )?(?:path|location)(?: of| to| for)(?: the| my)?(?: file)? (.+\.\w{1,12})$",r'find \1'),
    (r"^(?:(?:can|could|would) you )?(?:please )?(?:(?:give|show|tell|get|find)(?: me)?|what(?:'s| is)) (?:the )?(?:full |exact )?(?:folder )?(?:path|location)(?: of| to| for)(?: the| my)? (.+ folder)$",r'find the \1'),
    (r'^(?:open|make|give me) (?:another|one more) tab$','open a new tab'),
    (r'^(?:bring|get) (it|that) back(?: up)?$','restore it'),
    # "Volume 50 no 30" means 30.
    (r'^((?:set |change |turn |make |wake |volume|brightness|alarm).*?) \d{1,3}(?:[:.]\d\d)?(?: ?%| percent| ?[ap]m)?,? (?:no wait|wait no|no|wait|sorry|actually|i mean)[, ]+(?:make it |to )?(\d{1,3}(?:[:.]\d\d)?(?: ?%| percent| ?[ap]m)?)$',r'\1 \2'),
)]
def early(text):
    if '"' in text:return text
    end=re.search(r'[\s.!?]*$',text).start()
    body=text[:end]
    for pattern,new in EARLY:body=pattern.sub(new,body,count=1)
    return body if body!=text[:end] else text

def simpler(text):
    """Apply the rules until nothing changes. The caller only uses the result if NYX then understands it."""
    now=' '.join(text.split()).rstrip('.!?').strip()
    for _ in range(4):
        before=now
        for pattern,new in RULES:now=pattern.sub(new,now,count=1).strip()
        if now==before:break
    return now if now.casefold()!=' '.join(text.split()).rstrip('.!?').strip().casefold() else None

# "Later" and "he said" mean this is not a request for now. Searches and notes may really contain such words.
LATER=re.compile(r'^(.+?),? (?:later|tomorrow|tonight|next (?:week|time)|after (?:that|this|lunch|dinner|class)|when i (?:tell|say|ask|am|come|finish)\b.*|if (?:it|i|you|he|she|they|we)\b.*)$',re.I)
REPORTED=re.compile(r"^(.+?),? (?:(?:he|she|they|my \w+) (?:said|says|told me)|said (?:the|my|he|she) ?\w*|is what (?:he|she|they) said|(?:is|was|would be|sounds) (?:a )?(?:bad|good|stupid|mistake|wrong)\b.*|(?:did ?n['o]?t|does ?n['o]?t|did not|does not) work|(?:always )?fail(?:s|ed)?(?: again)?|yesterday|or not|never)$",re.I)
def postponed(text):
    """The request without its "later" or "he said" part, and which of the two it was."""
    for kind,pattern in (('later',LATER),('reported',REPORTED)):
        m=pattern.match(text.strip().rstrip('.!?'))
        if m:return m[1],kind
    return None,None

RISKY=re.compile(r'\b(?:delete|remove|send|pay|buy|install|uninstall|force|kill|erase|format|trash|shut ?down|restart|sign|log)\w*\b',re.I)
def close(word,names,least=.8):
    """The one name this could be. Two similar names are no answer."""
    word=word.casefold()
    if len(word)<4 or word in names:return None
    # "Closed" and "folders" are words of their own, not mistakes.
    if any(len(n)>=4 and re.fullmatch(re.escape(n)+r'(?:s|d|r|rs|ed|ing|er)',word) for n in names):return None
    def score(name):return 1 if sorted(name)==sorted(word) and name[0]==word[0] else SequenceMatcher(None,word,name).ratio()
    near=sorted(((score(n),n) for n in names if len(n)>=4 and abs(len(n)-len(word))<=2),reverse=True)
    if not near or near[0][0]<least or len(near)>1 and near[1][0]>=least and near[1][0]>near[0][0]-.06:return None
    return near[0][1]

WORDS=set('open close minimize maximize restore volume mute unmute louder quieter battery screenshot timer minutes minute seconds second hour search youtube downloads documents desktop pictures folder calculator notepad windows percent level cancel charging timers'.split())
SHORT={'mut':'mute','vol':'volume','unmut':'unmute','min':'min','sec':'sec'}
def respell(text):
    """Put right misspelled command words anywhere in a sentence. The caller checks that NYX then understands it, and asks."""
    words=' '.join(text.split()).rstrip('.!?').split(' ')
    if len(words)>8 or RISKY.search(text) or re.search(r'["\u201c\u201d]',text):return None
    fixed=[SHORT.get(w.casefold()) or (w if w.casefold() in WORDS else close(w,WORDS) or w) for w in words]
    return ' '.join(fixed) if fixed!=words else None

def correction(text):
    """A sentence with one or two typing mistakes put right, only to ask "Did you mean...?"."""
    words=' '.join(text.split()).rstrip('.!?').split(' ')
    if not 2<=len(words)<=5 or RISKY.search(text) or re.search(r'["\u201c\u201d]|(?:^|\s)\'',text):return None
    typed=words[0].casefold()
    verb=typed if typed in VERBS else close(typed,VERBS,.75)
    # "Clock" is a word of its own. Only a missing, extra or swapped letter counts as a mistake in a verb.
    unsure=verb and verb!=typed and len(verb)==len(typed) and sorted(verb)!=sorted(typed)
    if not verb or unsure and verb not in ('open','close','start','launch'):return None
    rest=' '.join(words[1:]).casefold()
    if verb=='click' and (len(words)>3 or words[1].casefold() in ('is','are','was','were','and')):return None
    if verb in ('open','launch','start','close','minimize','maximize','restore','focus'):
        article=re.match(r'(?:the|my) ',rest)
        name=rest[article.end():] if article else rest
        known=set(actions.APP_NAMES)|set(actions.SITES)|set(catalog.apps())
        if name not in known:
            if unsure:return None
            # "Opne rsatool": the verb is certain, and the name may be a folder.
            name=close(name,known) or (name if verb!=typed and len(words)==2 else None)
            if not name:return None
        rest=name
    fixed=verb+' '+rest
    return fixed if fixed!=' '.join(words).casefold() else None
