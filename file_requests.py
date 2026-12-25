"""Local file requests. Never use generated paths or chat history as authority."""
from dataclasses import dataclass
from difflib import SequenceMatcher
import os,re,time,stat
from pathlib import Path
import actions,organizer,nyx

LOCATIONS={'desktop':'Desktop','downloads':'Downloads','documents':'Documents'}
TRASH='NYX Trash'
PRONOUN={'it','that','that file','this','this file','that one','this one'}
PREFIX=r'(?:(?:can|could|would|will) you |i (?:want|need) you to )?(?:please,? )?'
SORT=r'(?:organi[sz]e|orgni[sz]e|group|sort|tidy up)'
REMOVE=r'(?:delete|remove|trash|recycle|move to (?:the )?(?:trash|recycle bin))'

# "Delete the text in the subject" is about a field in an app, not about a file.
FIELD_TEXT=re.compile(r'(?:clear|empty|delete|remove|erase) (?:(?:all )?(?:the |my )?(?:text|words?|content) (?:in|from|of|inside) (?:the |my )?(?:subject|(?:message |e-?mail )?(?:body|field|box)|message|e-?mail|(?:to|cc|bcc)(?: field| box)?)|(?:the |my )?(?:subject|message body|body|(?:subject|to|cc|bcc|message) (?:field|box)))(?: field| box| line)?',re.I)

def clean(text):
    return re.sub('^'+PREFIX,'',actions.ADDRESS.sub('',text.strip(),count=1),count=1,flags=re.I).strip().rstrip('.!?').rstrip()

def plain_name(name):
    return bool(name and name.isprintable() and not name.startswith(('.','~')) and
                not name.endswith(('.',' ')) and not re.search(r'[<>:"/\\|?*]',name) and
                not re.match(r'^(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)',name,re.I))

FILTERS={
    'Images':'images photos pictures','Videos':'videos movies','Audio':'audio music recordings',
    'Archives':'archives','Programming':'programming code source','University':'university school study',
    'Finance':'finance','invoice':'invoice invoices','receipt':'receipt receipts','.py':'python','Screenshots':'screenshots','Documents':'documents docs'
}
FILTERS={alias:group for group,words in FILTERS.items() for alias in words.split()}
MODES={'type':'type','file type':'type','category':'type','extension':'extension','file extension':'extension','month':'month','date':'month',
       'modified month':'month','subject':'subject','course':'subject'}
def filter_names(words):
    names=[]
    for part in re.split(r'\s*(?:,|\band\b|\bor\b)\s*',words.casefold()):
        word=re.sub(r'^(?:the |my )| files?$','',part.strip())
        ext='.'+word.lstrip('.')
        if ext not in organizer.TYPES:ext=ext.removesuffix('s')
        group=FILTERS.get(word,ext if ext in organizer.TYPES else None)
        if not group:raise ValueError('Which files? Try only photos, only PDFs or except videos. No files moved.')
        names.append(group)
    return tuple(names)

def sorting_request(text):
    """Parse optional constraints locally. Never discard a qualifier to widen a plan."""
    goal=clean(text)
    preview=re.match(r'^preview (?:organizing|organising|sorting|how to organize)\s+',goal,re.I)
    if preview:goal='organize '+goal[preview.end():]
    if not re.match(SORT+r'\s+',goal,re.I):return None
    if not re.search(r'\b(?:folder|directory|downloads|desktop|documents|files|it)\b|[a-z]:[\\/]',goal,re.I):
        return None
    if selected_action(goal):return None
    goal=re.sub(r'(?:,? (?:please|for me))+$','',goal,flags=re.I)
    goal=re.sub(r'^(?:'+SORT+r') (?:the )?files (?:in|from|inside) ','organize ',goal,flags=re.I)
    goal=re.sub(r' (?:into |in )?(?:separate )?folders by ', ' by ',goal,flags=re.I) if '"' not in goal else goal
    leave=re.search(r'[, ]+(?:(?:but|and) )?leave (?:the )?([^"]+?) (?:alone|untouched|where they are)$',goal,re.I)
    if leave:goal=goal[:leave.start()]+' except '+leave[1]
    only=exclude=()
    mode='smart'
    lead=re.fullmatch(SORT+r' (?:only|just) (.+?) (?:in|inside|from|under) (.+)',goal,re.I)
    if lead:
        only=filter_names(lead[1])
        goal='organize '+lead[2]
    else:
        lead=re.fullmatch(SORT+r' (?:the |my )?(.+?) (?:in|inside|from) (.+)',goal,re.I)
        if lead and not re.search(r'\b(?:folder|directory|downloads|documents|desktop)\b|[":\\/]',lead[1],re.I):
            only=filter_names(lead[1])
            goal='organize '+lead[2]
    # Peel off trailing qualifiers in either order. Quoted paths are literal.
    while True:
        suffixes=list(re.finditer(r'[, ]+(only|just|except|excluding|without|by) ',goal,re.I))
        if not suffixes:break
        tail=suffixes[-1]
        if '"' in goal[tail.end():]:break
        op,value=tail[1].lower(),goal[tail.end():].lower()
        if op=='by':
            if value not in MODES:
                if re.search(r'\b(?:folder|directory) (?:in|on|under) ',value):break
                raise ValueError('Choose file type, extension, month or subject. No files moved.')
            if mode!='smart':raise ValueError('Choose one sorting method. No files moved.')
            mode=MODES[value]
        elif op in ('only','just'):
            if only:raise ValueError('Choose one list of files to include. No files moved.')
            only=filter_names(value)
        else:
            exclude+=filter_names(value)
        goal=goal[:tail.start()].rstrip(' ,')
    if re.search(r'\b(?:only|except|excluding|without|just|then|delete|remove|launch)\b',re.sub(r'"[^"]*"','',goal),re.I):
        raise ValueError('Please give one folder and a clear filter. No files moved.')
    if re.search(r'separate university documents from programming projects',goal,re.I):
        if only or exclude or mode!='smart':raise ValueError('Choose one sorting method. No files moved.')
        only=('University','Programming')
    item=folder_command(goal)
    if not item:raise ValueError('Which folder should I organize? No files moved.')
    return (*item,organizer.SortOptions(mode,only,exclude,bool(preview)))

def folder_command(text):
    goal=clean(text)
    match=re.fullmatch(SORT+r' (?:my |the )?(.+)',goal,re.I)
    if not match:return None
    name=match[1].strip()
    if re.fullmatch(r'(?:sample |test )?downloads(?: folder)?(?:[, ]+separate university documents from programming projects)?(?: and show me what you found)?',name,re.I):
        return ('sample_downloads' if name.lower().startswith(('sample ','test ')) else 'organize_downloads','')
    raw=re.sub(r',? please$','',name,flags=re.I)
    explicit=re.sub(r'^(?:(?:this|that) )?(?:folder|directory)\s+(?:(?:named|called|at|located at) )?', '',raw,flags=re.I).strip().strip('"')
    if re.match(r'^(?:[a-z]:|[\\/])',explicit,re.I):
        return 'organize_folder',explicit
    if re.fullmatch(r'(?:it|(?:this|that|the)(?: folder| directory| one)?|folder|directory)',raw,re.I):
        return 'organize_folder',''
    if not re.search(r'\b(?:folder|directory|downloads|desktop|documents|files)\b',raw,re.I):return None
    place=re.fullmatch(r'(desktop|documents|downloads)(?:[\\/]| +)(.+?)(?: (?:folder|directory))?',raw,re.I)
    if place:
        return 'organize_folder',LOCATIONS[place[1].lower()]+'/'+place[2].strip('"')
    prefix='find ' if re.match(r'^(?:this|that) (?:folder|directory)\b',raw,re.I) else 'find the '
    target=folder_lookup(prefix+re.sub(r'\s+(?:located|found)(?= (?:in|on|under|from) )','',raw,flags=re.I))
    if target:return 'organize_folder',target
    raise ValueError('Which folder? Give its name or paste the full path. No files moved.')

def resolve_folder(home,value):
    """Resolve only local, visible directories below the three user folders."""
    if not re.search(r'[\\/:]',value):
        refs,partial=search_folders(home,value,lambda:False)
        if len(refs)!=1 or partial:
            if refs:
                raise ValueError('Choose a folder by full path. No files moved.\n'+'\n'.join(str(r.path) for r in refs))
            raise ValueError('No verified folder named '+value+'. Try its full path. No files moved.')
        value=str(refs[0].path)
    if re.match(r'^[a-z]:[\\/]',value,re.I):
        path=Path(value)
    else:
        place,sep,rest=value.replace('\\','/').partition('/')
        if not sep or place.casefold() not in LOCATIONS or rest.startswith('/'):
            raise ValueError('Choose a local folder under Desktop, Documents or Downloads.')
        path=home/LOCATIONS[place.casefold()]/rest
    root=next((home/f for f in LOCATIONS.values() if path.is_relative_to(home/f)),None)
    if root is None:raise ValueError('Choose a folder inside Desktop, Documents or Downloads.')
    parts=path.relative_to(root).parts
    if not parts or any(not plain_name(p) or p.casefold()==TRASH.casefold() for p in parts):
        raise ValueError('Choose a visible folder outside NYX Trash.')
    try:
        ensure_chain(root)
        current=root
        for name in parts:
            matches=[p for p in current.iterdir() if p.name.casefold()==name.casefold()]
            if len(matches)!=1:raise ValueError('No unique folder named '+name+' in '+current.name+'. No files moved.')
            current=matches[0]
            organizer.identity(current,True)
        return current
    except OSError:raise ValueError('Cannot access that folder. Check its name and location.') from None

def folder_from_context(target,search,tab):
    if search and search.tab==tab and time.monotonic()-search.started<300 and search.read()['done']:
        step=search.steps[-1]
        if step['action']=='find_folder' and not re.search(r'[\\/:]',target):
            options=[r for r in step.get('folders',[]) if not target or folder_key(r.path.name)==folder_key(target)]
            if len(options)>1 or step.get('partial'):
                raise ValueError('Several locations are possible. Paste one folder path from Tasks. No files moved.')
            if options:
                ref=options[0]
                return str(ref.verify())
    if not target:raise ValueError('Which folder? Give its name or paste the full path. No files moved.')
    return target

def removal_command(text):
    goal=clean(text)
    if re.fullmatch(r'undo (?:delete|deletion|last deletion)|restore (?:it|that file|the deleted file|last deleted file)',goal,re.I):
        return 'restore',None
    m=re.fullmatch(REMOVE+r'(?: (.+))?',goal,re.I)
    if not m:return None
    name=m[1] or ''
    if FIELD_TEXT.fullmatch(goal):return None
    if name.casefold() in PRONOUN:return 'trash',name.casefold()
    name=re.sub(r'^(?:(?:the|my|this|that) )?(?:file (?:named |called )?)?', '',name,flags=re.I)
    name=re.sub(r' (?:that )?(?:you (?:just )?(?:organi[sz]ed|orgni[sz]ed|sorted|moved|found)|please)$','',name,flags=re.I)
    name=re.sub(r'(\.\w+) file(?= (?:in|under|from|on) |$)',r'\1',name,flags=re.I)
    return 'trash',name.strip()

def file_text(text):
    """Recognize a path or a short filename as data before any app/model routing."""
    text=text.strip().strip('"')
    if re.match(r'^(?:[a-z]:[\\/]|[\\/]{1,2}|(?:desktop|downloads|documents|test-sandbox)[\\/])',text,re.I):
        return True
    return bool(re.fullmatch(r'[\w()+@.-]+\.[a-z0-9]{1,12}',text,re.I))

# A spoken folder name may omit the separators used in the actual directory.
def folder_key(name):
    return re.sub(r'[\s_.-]+','',name.casefold())

def folder_lookup(text):
    """Identify local intent before the generic browser search rule."""
    goal=clean(text)
    m=re.fullmatch(r'(?:find|search|look|locate|show)(?: me)?(?: for)?\s+(.+)',goal,re.I)
    if not m:return None
    words=m[1].strip()
    if re.match(r'^(?:how (?:to|can|do)|what is|why does)\b',words,re.I):return None
    words=re.sub(r'\s+on (?:my |the )?(?:pc|computer|laptop)$','',words,flags=re.I)
    leading=re.fullmatch(r'((?:my |a |the )?(?:folder|directory)) (?:on|in|under) (?:my |the )?(desktop|downloads|documents) (?:named|called|titled) (.+)',words,re.I)
    if leading:words=leading[1]+' named '+leading[3]+' in '+leading[2]
    if re.search(r'\b(?:online|on (?:the )?(?:web|internet|google|youtube)|using (?:google|chrome))\b',words,re.I):
        return None
    if not re.search(r'\b(?:folders?|director(?:y|ies))\b',words,re.I):return None
    if re.match(r'(?:(?:my|a|the) )?(?:file|document)s?\b',words,re.I):return None
    if re.search(r'\.\w+\s+(?:in|under|on|from|inside)\b',words,re.I):return None
    if re.search(r'\b(?:and|then)\s+(?:then\s+)?(?:delete|remove|open|move|rename|close|start|run)\b',words,re.I):
        return ''
    words=re.sub(r'(?:,?\s+(?:please|for me))+$','',words,flags=re.I)
    location=re.search(r"(?:[,.; ]+)(?:(?:i think |i guess )?(?:it['’]?s |it is |it should be |it might be )?(?:probably |maybe )?)(?:on|in|under|inside|from) (?:the |my )?(desktop|documents|downloads)(?: folder)?$",words,re.I)
    place=''
    if location:
        place=LOCATIONS[location[1].casefold()]+'/'
        words=words[:location.start()].strip()
    words=re.sub(r'^(?:my|the|a|that|this|an)\s+','',words,flags=re.I)
    noun=r'(?:folders?|director(?:y|ies))'
    prefix=re.fullmatch(noun+r'(?:\s+(?:called|named|titled|matching))?\s+(.+)',words,re.I)
    suffix=re.fullmatch(r'(.+?)\s+'+noun,words,re.I)
    if not (prefix or suffix):return ''
    name=(prefix or suffix)[1].strip().strip('"')
    if not plain_name(name) or not folder_key(name):return ''
    return place+name

def folder_target(value):
    place,sep,name=value.replace('\\','/').partition('/')
    if not sep:name,place=place,''
    elif place.casefold() not in LOCATIONS:raise ValueError('Choose Desktop, Documents or Downloads.')
    if not plain_name(name) or not folder_key(name):raise ValueError('Use a single folder name.')
    return LOCATIONS.get(place.casefold(),''),name

@dataclass(frozen=True)
class FolderRef:
    path:Path
    key:tuple

    def verify(self):
        try:
            ensure_chain(self.path)
            if organizer.identity(self.path,True)==self.key:return self.path
        except OSError:pass
        raise ValueError('The folder changed. Search again.')

    def open(self):
        self.verify()
        os.startfile(str(self.path))
        return 'Asked File Explorer to open '+str(self.path)

def search_folders(home,term,cancelled,limit=12,near=None):
    """Folders with this name. A list given as `near` also collects folders with a similar or longer name."""
    place,name=folder_target(term)
    bases=[home/place] if place else places(home)
    wanted=folder_key(name)
    found=[]
    for root,children,_ in walk_visible(bases,cancelled):
        if root is None:return found,'time'
        for path in children:
            key=folder_key(path.name)
            similar=near is not None and len(near)<8 and len(wanted)>=3 and (wanted in key or len(wanted)>=4 and SequenceMatcher(None,wanted,key).ratio()>=.8)
            if key!=wanted and not similar:continue
            try:
                ensure_chain(path)
                ref=FolderRef(path,organizer.identity(path,True))
            except (OSError,ValueError):continue
            if key!=wanted:
                near.append(ref)
                continue
            if len(found)>=limit:return found,'limit'
            found.append(ref)
    return found,''

ORDINALS=('first','second','third','fourth','fifth','sixth','seventh','eighth','ninth','tenth','eleventh','twelfth')
def selected_action(text,choosing=False):
    """Only complete, affirmative instructions can request a removal preview."""
    goal=clean(text).casefold().replace('’',"'")
    goal=re.sub(r'[,;.!]+\s*',' ',goal)
    goal=re.sub(r'\s+please$','',goal).strip()
    target=r'(?:the )?(?:number )?(?P<rank>'+ '|'.join(ORDINALS)+r'|last|#?\d{1,2}(?:st|nd|rd|th)?)(?: one| result| file| folder)?'
    verb=r'(?P<act>delete|remove|trash|recycle|open|organize|organise)'
    direct=re.fullmatch(verb+' '+target,goal)
    after=re.fullmatch(r"(?:(?:it's|its|it is|i mean|i meant) )?"+target+r' (?:please )?'+verb+r'(?: it| that| this)?',goal)
    match=direct or after
    if not match and choosing:match=re.fullmatch(r"(?:(?:it's|its|it is) )?"+target,goal)
    if not match:return None
    rank=match['rank']
    if rank in ORDINALS:index=ORDINALS.index(rank)
    elif rank=='last':index=-1
    else:
        number=int(re.search(r'\d+',rank).group())
        index=number-1 if number else -2
    return match.groupdict().get('act','delete'),index

def find_command(text):
    """Return None for other intents, an empty string for missing details, or a file target."""
    goal=clean(text)
    where=re.fullmatch(r'(?:find|search|look in) (?:my |the )?(desktop|downloads|documents) for (.+)',goal,re.I)
    if where:goal='find '+where[2]+' in '+LOCATIONS[where[1].casefold()]
    goal=re.sub(r'\s+and (?:tell|show) me where it is$','',goal,flags=re.I)
    verb=re.match(r'^(find|locate|look for|search for|search my (?:pc|laptop|computer) for)\s+(?:me\s+)?',goal,re.I)
    if not verb:return None
    rest=goal[verb.end():].strip()
    if re.search(r'\b(?:online|on (?:the )?(?:web|internet|google|youtube)|using (?:google|chrome))\b',rest,re.I):
        return None
    if re.search(r';|\b(?:and|then)\s+(?:then\s+)?(?:open|launch|close|delete|find|show|check|set|save|move|search)\b',rest,re.I):
        return None
    rest=re.sub(r'(?:,?\s+(?:for me|please|on my (?:pc|laptop|computer)))+$','',rest,flags=re.I)
    noun=re.match(r'^(?:(?:a|the|my|that|this|any)\s+)?(?:files?|documents?|filenames?)\b(?!\.)',rest,re.I)
    if noun:
        rest=rest[noun.end():].strip()
        rest=re.sub(r'^(?:(?:that\s+is|which\s+is|that\s+are|which\s+are)\s+)?(?:named|called|titled|with (?:the )?name|by (?:the )?name(?: of)?|matching)\b[:\s]*','',rest,flags=re.I)
        if rest.casefold() in ('','first','it','that','this','i mentioned','i meant','you found','from before'):return ''
    elif verb[1].casefold()=='search for':
        if re.match(r'^(?:[a-z]:[\\/]|[\\/]{1,2})',rest,re.I):return rest
        explicit=re.fullmatch(r'(?:my |the )?(.+?) (?:in|on|under|inside) (?:the |my )?(desktop|documents|downloads|test[- ]sandbox|sample downloads)(?: folder)?',rest,re.I)
        if explicit:
            leaf=re.sub(r' file$','',explicit[1],flags=re.I)
            return leaf+' in '+explicit[2]
        if re.fullmatch(r'(?:my |the )?[^\\/:*?"<>|]+\.(?:md|pdf|docx?|xlsx?|pptx?|txt|csv|py|cpp|ini|json|zip)',rest,re.I):
            return re.sub(r'^(?:my|the) ','',rest,flags=re.I)
        return None
    else:
        rest=re.sub(r'^(?:the|my)\s+(?=.+\.\w+\b)','',rest,flags=re.I)
    rest=re.sub(r'(\.\w{1,12})\s+file$',r'\1',rest,flags=re.I)
    quoted=len(rest)>1 and rest[0] in ('"',"'") and rest[-1]==rest[0]
    if quoted:return rest[1:-1].strip()
    if file_text(rest):return rest
    if re.search(r'\b(?:how to|where to|can you|i (?:was|am|have|had|just|want|downloaded|saved|created|lost)|you (?:just|found|moved)|that (?:has|contains|was|i)|about)\b',rest,re.I):
        return '' if noun else None
    if re.fullmatch(r'[^\\/:*?"<>|]+\.\w{1,12}',rest):return rest
    if re.fullmatch(r'.+\.\w{1,12}\s+(?:in|inside|under|on|from)\s+.+',rest,re.I):return rest
    if noun:
        if re.fullmatch(r'[\w.+-]+',rest) or (plain_name(rest) and re.search(r'\b(?:called|named|titled|matching)\s+',goal,re.I)):
            return rest
        return ''
    return None

def search_label(home,term):
    if scoped_path(home,term) is not None:return 'File path'
    return 'Exact filename' if Path(term).suffix else 'Name contains'

def follow_up(text,plan,tab,home):
    """Interpret only an immediate follow-up to the last completed search in this tab."""
    if not plan or plan.tab!=tab or time.monotonic()-plan.started>300 or not plan.read()['done']:return None,None
    step=plan.steps[-1]
    if step['action']!='find_file':return None,None
    target=step['target']
    goal=clean(text)
    refs=step.get('matches',[])
    if refs and re.fullmatch(r'where(?: is it| is that| are they| did you find (?:it|them))?|which folders?|show (?:me )?(?:the )?(?:locations?|paths?|results)',goal,re.I):
        plan.displayed=refs
        return '\n'.join(f'{i}. {r.path}' for i,r in enumerate(refs,1)),None
    narrow=re.fullmatch(r'(?:(?:just |only )?(?:the )?(?:ones?|file|results?) )?(?:in|under|from|on) (?:the |my )?(test[- ]sandbox|sample|sample downloads|desktop|documents|downloads)(?: folder)?',goal,re.I)
    if refs and narrow:
        location=narrow[1].casefold()
        if location not in LOCATIONS:
            selected=[ref for ref in refs if ref.path.is_relative_to(organizer.SAMPLE)]
        else:
            selected=[ref for ref in refs if not ref.path.is_relative_to(organizer.SAMPLE)
                      and ref.path.is_relative_to(home/LOCATIONS[location])]
        plan.displayed=selected
        if not selected:return 'None of the displayed matches are in that location.',None
        return '\n'.join(str(ref.path) for ref in selected),None
    if step.get('suggestion') and re.fullmatch(r'yes|yes please|yeah|yep|that one|yes that one',goal,re.I):
        return None,step['suggestion']
    if re.fullmatch(r'how|why|how come|what happened|how (?:did you|is that possible)|what did you search for|why (?:not|no matches|couldn.t you find it)',goal,re.I):
        row=plan.rows[-1]
        if row['state']!='done':return f'I tried to find "{target}". {row["detail"]}',None
        if step.get('scoped'):return f'I checked the specified path and found {refs[0].path}.',None
        mode='the exact filename' if Path(target).suffix else 'names containing'
        explanation=f'I looked for {mode} "{target}" in Desktop, Documents and Downloads. '
        if refs:
            return explanation+plan.outcome(),None
        return explanation+step.get('hint','No matching files were visible. Check the spelling or give me the full path.'),None
    if re.fullmatch(r'(?:find|locate|search for|look for|try) (?:it|that|that file|the same file|the file)(?: again)?|try again|search again',goal,re.I):
        return None,target
    m=re.fullmatch(r'(?:no[ ,]+)?(?:i meant|i mean|try|make that|sorry(?:[ ,]+i meant)?|what about|how about)[ ,]+(.+)',goal,re.I)
    if m:
        new=m[1].strip().strip('"')
        if re.fullmatch(r'\.[a-z0-9]{1,12}',new,re.I) and Path(target).suffix:
            return None,str(Path(target).with_suffix(new))
        if file_text(new) or re.fullmatch(r'[^\\/:*?"<>|]+\.\w{1,12}',new):return None,new
    return None,None

def places(home):
    """Where a search looks. The sample folder is only used when it is named."""
    return [home/f for f in LOCATIONS.values()]

def roots(home):
    return [organizer.SAMPLE]+places(home)

def scoped_path(home,text):
    """Resolve user-provided locations only under supported local roots."""
    text=text.strip()
    if text.startswith('"') and text.endswith('"') and text.count('"')==2:text=text[1:-1]
    if re.match(r'^[A-Za-z]:|^[\\/]',text):
        candidate=Path(text)
        if not re.match(r'^[a-z]:[\\/]',text,re.I) or not candidate.is_absolute():
            raise ValueError('Use a local path on this PC.')
    else:
        parts=re.split(r'\s+(?:in|from|under|on|inside)\s+(?:(?:the|my)\s+)?',text,flags=re.I)
        if len(parts)>1 and Path(text).suffix and not Path(parts[0]).suffix and plain_name(text):
            return None
        if len(parts)>1:
            leaf=parts.pop(0).strip('"')
            folders=[re.sub(r' (?:folder|directory)$','',p,flags=re.I).strip('"') for p in reversed(parts)]
            if not plain_name(leaf) or any(not plain_name(p) for p in folders):
                raise ValueError('Paste the full path to one file.')
            parts=folders+[leaf]
        else:
            parts=re.split(r'[\\/]',text)
            if len(parts)==1:return None
        head=parts.pop(0).casefold()
        if head in ('test-sandbox','test sandbox','sandbox'):
            if len(parts)>1 and parts[0].casefold()=='downloads':parts.pop(0)
            base=organizer.SAMPLE
        elif head in ('sample downloads','test downloads'):base=organizer.SAMPLE
        elif head in LOCATIONS:base=home/LOCATIONS[head]
        else:raise ValueError('Paste the full path under Desktop, Documents, Downloads or the test sandbox.')
        if not parts or any(not plain_name(p) for p in parts):raise ValueError('Invalid folder or filename.')
        candidate=base.joinpath(*parts)
    for root in roots(home):
        if not candidate.is_relative_to(root):continue
        relative=candidate.relative_to(root)
        if not relative.parts or any(not plain_name(p) or p.casefold()==TRASH.casefold() for p in relative.parts):
            raise ValueError('Choose a regular file outside hidden folders and NYX Trash.')
        return candidate
    raise ValueError('Choose a file under Desktop, Documents, Downloads or the test sandbox.')

def exact_ref(path):
    nyx.safe_text(path.name)
    try:
        ensure_chain(path.parent)
        matches=[p for p in path.parent.iterdir() if p.name.casefold()==path.name.casefold()]
        if len(matches)==1:return FileRef.capture(matches[0])
    except OSError:pass
    raise ValueError('I could not verify that exact file at '+str(path)+'. Nothing changed.')

def walk_visible(bases,cancelled):
    deadline=time.monotonic()+5
    for base in bases:
        try:ensure_chain(base)
        except (OSError,ValueError):continue
        stack=[base]
        while stack:
            root=stack.pop()
            if cancelled():raise ValueError('Stopped.')
            if time.monotonic()>deadline:
                yield None,[],[]
                return
            files,keep=[],[]
            try:
                # Windows supplies attributes in the directory listing. Avoid opening
                # every directory a second time just to test for junctions.
                with os.scandir(root) as entries:
                    for entry in entries:
                        try:
                            if not entry.is_dir(follow_symlinks=False):
                                files.append(entry.name)
                                continue
                            d=entry.name
                            if not plain_name(d) or d.casefold() in (TRASH.casefold(),'node_modules','__pycache__'):continue
                            flags=getattr(entry.stat(follow_symlinks=False),'st_file_attributes',0)
                            if flags & (stat.FILE_ATTRIBUTE_REPARSE_POINT|stat.FILE_ATTRIBUTE_HIDDEN|stat.FILE_ATTRIBUTE_SYSTEM):continue
                            child=Path(entry.path)
                            if child!=organizer.SAMPLE:keep.append(child)
                        except OSError:continue
            except OSError:continue
            stack.extend(sorted(keep,reverse=True))
            yield root,sorted(keep),files

def search(home,term,cancelled,limit=12,similar=None):
    # The AI asks for "Downloads/*.mp4" when the user wants every video there.
    every=re.fullmatch(r'(?:(desktop|documents|downloads)[\\/])?\*?(\.\w{1,6})',term.strip(),re.I) if similar is not None else None
    if every:
        found=listed(home,(every[2].casefold(),),(every[1] or '').title(),'new',cancelled,limit)
        return [r[2] for r in found[0]],'time' if found[3] else 'limit' if found[1]>limit else ''
    scoped=scoped_path(home,term)
    if scoped is not None:return [exact_ref(scoped)],''
    if not plain_name(term):raise ValueError('Enter a filename or part of one.')
    exact=bool(Path(term).suffix)
    needle=term.casefold()
    stem=Path(needle).stem+'.'
    hits,longer={},{}
    for root,_,files in walk_visible(places(home),cancelled):
        if root is None:return list(hits.values()),'time'
        for filename in files:
            lower=filename.casefold()
            matched=lower==needle if exact else needle in lower
            suggestion=(not matched and exact and similar is not None and len(similar)<3
                        and lower.startswith(stem) and Path(lower).stem==Path(needle).stem)
            # A long name is easily copied without its end.
            cut=exact and similar is not None and len(needle)>=12 and not matched and lower.startswith(needle)
            if not (matched or suggestion or cut) or not plain_name(filename):continue
            path=Path(root)/filename
            try:
                nyx.safe_text(filename)
                ref=FileRef.capture(path)
            except (OSError,ValueError):continue
            if cut:
                longer[path]=ref
                continue
            if suggestion:
                if lower not in {item.casefold() for item in similar}:similar.append(filename)
                continue
            if path in hits:continue
            if len(hits)>=limit:return list(hits.values()),'limit'
            hits[path]=ref
    return list((hits or (longer if len(longer)==1 else {})).values()),''

KINDS={'pdf':('.pdf',),'screenshot':('.png','.jpg'),'word':('.docx','.doc'),'excel':('.xlsx','.xls','.csv'),'powerpoint':('.pptx','.ppt'),'presentation':('.pptx','.ppt')}
KINDS|={word:tuple(organizer.MEDIA[group]) for group,words in (('Images','picture photo image'),('Videos','video movie'),('Audio','song audio recording'),('Documents','document')) for word in words.split()}
WORDS={'clip':'video','music':'song','mp3':'.mp3','zip':('.zip','.rar','.7z'),'archive':tuple(organizer.MEDIA['Archives']),'installer':('.exe','.msi'),'text':('.txt',),
       'python':('.py',),'code':tuple(organizer.MEDIA['Programming']),'slide':'powerpoint','spreadsheet':'excel'}
def endings(word):
    """The file endings a word such as "videos", "zips" or ".mp4" stands for, or None."""
    word=word.casefold().lstrip('.')
    for name in (word,word.removesuffix('s')):
        found=WORDS.get(name) or KINDS.get(name)
        if isinstance(found,str):found=KINDS.get(found,(found,))
        if found:return tuple(found)
        if '.'+name in organizer.TYPES or name in ('exe','msi','iso'):return ('.'+name,)

def size(count):
    for unit,big in (('GB',2**30),('MB',2**20),('KB',2**10)):
        if count>=big:return f'{count/big:.1f}'.removesuffix('.0')+' '+unit
    return '1 byte' if count==1 else f'{count} bytes'

def listed(home,wanted,place,order,cancelled,limit=10):
    """Files by size or age: (size, time, FileRef) of the first few, how many there are, their size together, and whether time ran out."""
    bases=[home/place] if place else places(home)+[home/f for f in ('Pictures','Videos','Music')]
    rows,late=[],False
    for root,_,files in walk_visible([b for b in bases if b.is_dir()],cancelled):
        if root is None:
            late=True
            break
        for name in files:
            ending=Path(name).suffix.casefold()
            if wanted and ending not in wanted or ending in ('.ini','.lnk') or not plain_name(name):continue
            try:info=os.stat(root/name)
            except OSError:continue
            # What counts in Downloads is the day a file arrived, not the day somebody made it.
            rows.append((info.st_size,getattr(info,'st_birthtime',info.st_mtime) if place=='Downloads' else info.st_mtime,root/name))
    rows.sort(key=lambda r:(r[0] if order in ('big','small') else r[1],str(r[2])),reverse=order in ('big','new'))
    shown=[]
    for row in rows:
        if len(shown)==limit:break
        try:shown.append((row[0],row[1],FileRef.capture(row[2])))
        except (OSError,ValueError):continue
    return shown,len(rows),sum(r[0] for r in rows),late

def newest(home,kind,place,cancelled):
    """The file that was changed last, or None. Unfinished downloads do not count."""
    if kind=='screenshot':bases=[home/'Pictures'/'Screenshots',home/'Desktop']
    elif place:bases=[home/place]
    else:bases=places(home)+([home/'Pictures'] if kind in ('picture','photo','image') else [])
    best=None
    for root,_,files in walk_visible([b for b in bases if b.is_dir()],cancelled):
        if root is None:break
        for name in files:
            ending=Path(name).suffix.casefold()
            if kind and ending not in KINDS[kind] or ending in ('.crdownload','.part','.tmp','.fdmdownload','.download','.ini','.lnk') or not plain_name(name):continue
            try:changed=os.stat(root/name).st_mtime
            except OSError:continue
            if not best or changed>best[0]:best=(changed,root/name)
    return best and (best[0],FileRef.capture(best[1]))

class ChooseFile(ValueError):
    def __init__(self,message,refs=()):
        super().__init__(message)
        self.refs=tuple(refs)

def ensure_chain(folder):
    for parent in [*reversed(folder.parents),folder]:
        if parent.parent!=parent:
            st=parent.lstat()
            if not parent.is_dir() or parent.is_symlink() or getattr(st,'st_file_attributes',0)&0x400:
                raise ValueError('Linked folder. No file was changed.')

@dataclass(frozen=True)
class FileRef:
    path:Path
    key:tuple
    parent:tuple

    @classmethod
    def capture(cls,path):
        ensure_chain(path.parent)
        return cls(path,organizer.identity(path),organizer.identity(path.parent,True))

@dataclass(frozen=True)
class Transfer:
    ref:FileRef
    dest:Path
    restoring:bool
    container:tuple

    def verify(self):
        if FileRef.capture(self.ref.path)!=self.ref:
            raise ValueError('The file changed. Review it again.')
        folder=self.dest.parent if self.restoring else self.ref.path.parent
        if organizer.identity(folder,True)!=self.container:raise ValueError('Folder changed. Try again.')
        if os.path.lexists(self.dest):raise ValueError('Destination already exists. Nothing was overwritten.')

    def apply(self,cancelled):
        if os.name!='nt':raise ValueError('This action requires Windows.')
        try:
            self.verify()
            if cancelled():raise ValueError('Stopped.')
            if not self.restoring:self.dest.parent.mkdir(exist_ok=True)
            ensure_chain(self.dest.parent)
            organizer.identity(self.dest.parent,True)
            self.verify()
            if cancelled():raise ValueError('Stopped.')
            os.rename(self.ref.path,self.dest)
        except OSError:raise ValueError('Move failed. Check whether the file is open or has changed.') from None
        try:
            if organizer.identity(self.dest)==self.ref.key and not os.path.lexists(self.ref.path):
                if self.restoring:return 'Restored '+str(self.dest)
                return 'Moved '+self.dest.name+' to NYX Trash. Say "undo delete" to restore it.'
        except (ValueError,OSError):pass
        raise ValueError('Could not verify the move. Check both locations.')

def to_trash(ref):
    if not plain_name(ref.path.name) or TRASH.casefold() in [p.casefold() for p in ref.path.parts]:
        raise ValueError('Choose a regular file outside NYX Trash.')
    nyx.safe_text(ref.path.name)
    return Transfer(ref,ref.path.parent/TRASH/ref.path.name,False,ref.parent)

def prepare(kind,name,plan,tab,home,cancelled):
    recent=plan and plan.tab==tab and plan.read()['done'] and time.monotonic()-plan.started<300
    if kind=='restore':
        prior=plan.steps[0].get('transfer') if recent else None
        if not prior or prior.restoring or plan.rows[0]['state']!='done':
            raise ValueError('No recent removal to undo. Check NYX Trash beside the original file.')
        return Transfer(FileRef(prior.dest,prior.ref.key,organizer.identity(prior.dest.parent,True)),
                        prior.ref.path,True,prior.ref.parent)
    refs={}
    partial=False
    if recent:
        for step,row in zip(plan.steps,plan.rows):
            if row['state']!='done':continue
            move=step.get('move')
            if move:
                path=move.destination
                refs[path]=FileRef(path,move.file_id,organizer.identity(path.parent,True))
            for ref in step.get('matches',[]):refs[ref.path]=ref
            partial=partial or bool(step.get('partial'))
    path=scoped_path(home,name)
    if path is not None:return to_trash(refs.get(path) or exact_ref(path))
    name=name.strip('"')
    if name.casefold() in PRONOUN:
        matches=list(refs.values())
    else:
        if not plain_name(name) or not Path(name).suffix:
            raise ChooseFile('Which file should I move to NYX Trash? Paste its full path or filename.')
        matches=[ref for ref in refs.values() if ref.path.name.casefold()==name.casefold()]
        if not matches:
            matches,partial=search(home,name,cancelled)
    if not matches:
        raise ChooseFile('I need one exact file. Paste its full path, including the filename. Nothing removed.')
    if len(matches)>1 or partial:
        message='Several files match. Choose one to review, or paste its full path.' if len(matches)>1 else 'The search was incomplete. Check this path before continuing.'
        raise ChooseFile(message,matches)
    return to_trash(matches[0])
