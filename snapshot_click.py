"""Resolve explicit user references within a single captured control list."""
import re
from difflib import SequenceMatcher
import file_requests

FRAME=r'\b(?:s?nap ?shot|screen ?shot|image|picture|photo|screen)\b'
DIRECTIONS={'left':'left','right':'right','top':'top','upper':'top','bottom':'bottom',
            'lower':'bottom','center':'center','centre':'center','middle':'middle'}
ROLES={'button':'Button','link':'Hyperlink','tab':'TabItem','menu':'MenuItem'}
VERB=r'(?:press|click|tap|hit|select|activate)'
def plain(name):
    # Gmail and others append a shortcut with invisible direction marks, as in "Send (Ctrl-Enter)".
    name=re.sub(r'[\u200e\u200f\u202a-\u202e\u2066-\u2069]','',name)
    name=re.sub(r'\s*\((?:ctrl|alt|shift|cmd|\u2318)[^)]*\)\s*$','',name,flags=re.I)
    return ' '.join(re.findall(r'[\w+#]+',name.casefold()))

def whole(text):
    """The complete label the user said, with nothing taken out."""
    m=re.fullmatch(VERB+r' (?:on )?(?:the )?(.+?)(?:,? (?:please|for me))?',file_requests.clean(text),re.I)
    return plain(m[1]) if m else ''

def joined(text):
    """One control can have "and" in its name. The caller accepts only an exact match."""
    m=re.fullmatch(VERB+r' (?:on )?(?:the )?(.+?)(?: button)?',file_requests.clean(text),re.I)
    return set(),set(),' '.join(w for w in plain(m[1]).split() if w!='and') if m else ''

def request(text,linked):
    goal=file_requests.clean(text).casefold()
    goal=re.sub(r',? (?:please|for me)$','',goal)
    # Keep directions outside the target clause, e.g. "in the snapshot, click ...".
    goal=re.sub(r'^(?:on|in|from) (?:the |that |this )?'+FRAME+r',? ('+VERB+r' .+)$',r'\1 in the snapshot',goal)
    m=re.fullmatch(VERB+r' (.+)',goal)
    if not m:return None
    words=re.sub(r'^(?:on|at) ','',m[1].replace('-',' '))
    explicit=bool(re.search(r'(?:in|on|from|inside|of) (?:the |that |this |my |your )?'+FRAME,words))
    directional=bool(set(words.split()) & DIRECTIONS.keys())
    if not explicit and not directional and not linked:return None
    if not explicit and re.search(r' (?:on|in|inside) (?:my |the )?(?!left\b|right\b|top\b|bottom\b|upper\b|lower\b|middle\b|center\b|centre\b)[a-z]',words) and not directional:
        return None
    if not explicit and not directional and (re.fullmatch(r'(?:the )?(?:#?\d+|it|that|that one)',words)
            or re.match(r'(?:first|second|third|fourth|fifth) ',words)):return None
    if re.search(r'\b(?:and|or|then|except|not|instead|don.t|never|without)\b|[;]',words):
        raise ValueError('Choose one button at a time. Nothing clicked.')
    # Only a phrase such as "in the snapshot" or "on the left" describes a place. "Share screen" is a name.
    words=re.sub(r'(?:(?:in|on|from|inside|of) (?:the |that |this |my |your )?)'+FRAME,' ',words)
    words=re.sub(r'\b(?:that |which )?(?:you (?:can )?(?:see|saw)|i (?:just )?(?:shared|sent|gave you))\b',' ',words)
    words=re.sub(r'\b(?:top|bottom|upper|lower)(?=left\b|right\b)',lambda m:m[0]+' ',words)
    place='|'.join(DIRECTIONS)
    words=re.sub(r'\b(?:(?:in|on|at|from) (?:the |my )?|(?:in |to )the )(?=(?:'+place+r')\b)',' ',words)
    tokens=re.findall(r'[\w+#]+',words)
    directions={DIRECTIONS[x] for x in tokens if x in DIRECTIONS}
    roles={ROLES[x] for x in tokens if x in ROLES}
    omit={'the','a','that','one','there','this','is','shown','located','please','visible','named','called','s','it'}
    if directions:omit|={'side','hand','corner','of'}
    label=' '.join(t for t in tokens if t not in omit and t not in DIRECTIONS and t not in ROLES)
    if not explicit and not directional and not roles and not label:return None
    return directions,roles,label

def new_tab(row):
    return row['name'].casefold()=='chrome' and bool(re.fullmatch(
        r'new tab(?: - (?:.+ - )?google chrome)?',row['title'].strip(),re.I))

def address(item):
    return item.get('role') in ('Edit','ComboBox') and item.get('op')=='fill' and item['name'].casefold() in (
        'address and search bar','address bar','omnibox')

def search_label(name):
    return re.fullmatch(r'(?:google |chrome )?search(?: box| bar| field| input)?',name.strip(),re.I)

def body(name):
    """Is this what people call the big box of an email or a chat?"""
    return bool(re.fullmatch(r'(?:(?:the|my) )?(?:(?:e-?mail|gmail|mail|message|text|letter|main) )?(?:message|body|draft|e-?mail|mail|content|text|letter)',unowned(name)))
def unowned(name):
    """"Draft of gmail" and "subject of the email" are the draft and the subject."""
    return re.sub(r' (?:of|for|in|from) (?:the |this |my |a )?(?:new )?(?:e-?mail|gmail|mail|message|draft)$','',' '.join(name.casefold().split()))

def field_matches(fields,name,row):
    """Empty fields first. One that still holds NYX's own text only counts when no empty one fits."""
    return named_fields([f for f in fields if not f.get('full')],name,row) or named_fields([f for f in fields if f.get('full')],name,row)

def named_fields(fields,name,row):
    name=' '.join(name.casefold().split())
    direct=[f for f in fields if not address(f) and ' '.join(f['name'].casefold().split())==name]
    if direct:return direct
    if unowned(name)!=name:return named_fields(fields,unowned(name),row)
    if name in ('to','to recipients','recipient','recipients'):
        return [f for f in fields if f['name'].strip().casefold().rstrip(':') in (
            'to','to recipients','to recipients field','recipient','recipients','to recipient')]
    if name in ('editor','text editor','notepad') and row['name'].casefold() in ('notepad','wordpad'):
        return [f for f in fields if f['role'] in ('Document','Edit') and re.search(r'editor|document|text',f['name'] or 'text',re.I)]
    if name in ('cc','bcc'):return [f for f in fields if re.match(name+r'\b',f['name'].strip(),re.I)]
    # Chat apps name their box "Type a message", "Write a message..." or "Message @alex".
    chat=[f for f in fields if re.match(r'(?:type|write|enter|send)(?: a| your)? message\b|message [@#]|type to \w',f['name'].strip(),re.I)]
    if name=='message' and chat:return chat
    if body(name):
        return [f for f in fields if re.match(r'(?:message|e-?mail) body\b|(?:message|body)$',f['name'].strip(),re.I)]
    if name in ('selected','this','that','empty','open','field','it'):return [f for f in fields if not address(f)]
    if not search_label(name):return []
    matches=[f for f in fields if not address(f) and (re.search(r'\bsearch\b',f['name'],re.I)
             or new_tab(row) and f['name'].casefold()=='ask google')]
    if not matches and new_tab(row):matches=[f for f in fields if address(f)]
    return matches

def profile_name(text):
    # Strip only whole, known profile labels. Never match arbitrary substrings
    # like "Delete profile Alex" or "More actions for Alex".
    tile=re.fullmatch(r'(?:open|select|switch to) (.+?) (?:chrome )?profile',text)
    if tile:return tile[1]
    text=re.sub(r'^(?:(?:open|select|switch to) )?(?:chrome )?profile(?: named)? ','',text)
    return re.sub(r' (?:chrome )?profile$','',text)

def candidates(items,query,chrome=False,named=''):
    exact=[i for i in items if named and i['op']!='fill' and plain(i['name'])==named]
    if exact:
        # Two Chrome profile tiles can name the same person. Keep both so the user chooses.
        same=[i for i in items if chrome and i['op']!='fill' and i not in exact and profile_name(plain(i['name']))==profile_name(named)]
        return [i for i in items if i in exact or i in same]
    directions,roles,label=query
    if len(roles)>1:return []
    matches=[]
    for item in items:
        if item['op']=='fill' or roles and item['role'] not in roles:continue
        if not directions.issubset(item.get('area','').split()):continue
        actual=plain(item['name'])
        if label and label!=actual and not (chrome and item['role'] in ('Button','ListItem','Group','Custom','DataItem')
                and profile_name(actual)==profile_name(label)):continue
        matches.append(item)
    return matches

def nearby(items,query,chrome=False):
    # Approximate matches are suggestions only. A number and approval are
    # required before using one. Never discard action words to match a name.
    directions,roles,label=query
    if not 4<=len(label)<=64:return []
    blocked=r'\b(?:delete|remove|rename|send|pay|purchase|buy|submit|allow|install|sign|logout|password|more actions)\b'
    if re.search(blocked,label):return []
    ranked=[]
    for item in candidates(items,(directions,roles,''),chrome):
        actual=plain(item['name'])
        if re.search(blocked,actual):continue
        if chrome:actual=profile_name(actual)
        if not 3<=len(actual)<=80:continue
        score=SequenceMatcher(None,label,actual).ratio()
        if score>=.75:ranked.append((score,item))
    return [item for _,item in sorted(ranked,key=lambda pair:-pair[0])[:4]]

def visible(item):
    box=item.get('box')
    if not box or len(box)!=4 or not item.get('area'):return False
    x,y,w,h=box
    return x>=0 and y>=0 and w>0 and h>0 and x+w<=100.001 and y+h<=100.001

