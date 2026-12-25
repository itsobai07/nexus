"""What NYX has learned from NitroCrack: facts about him and his things, and how he wants something done. It stays over the days.
Unlike his private notes, this goes along with every sentence to the AI, so it is only written down when he said it himself, never from a page or a file,
and never with a password or key. He sees all of it in Settings, NYX, and can delete every line."""
import json,re,threading,time
import nyx

MOST,LONGEST=60,220
_lock=threading.Lock()
def place():return nyx.DATA/'learned.json'
def rows():
    try:found=json.loads(place().read_text(encoding='utf8'))
    except (OSError,ValueError):return []
    return [r for r in found if isinstance(r,dict) and isinstance(r.get('text'),str)][-MOST:] if isinstance(found,list) else []
def save(found):
    nyx.DATA.mkdir(parents=True,exist_ok=True);tmp=place().with_suffix('.tmp')
    tmp.write_text(json.dumps(found[-MOST:],ensure_ascii=False,indent=1),encoding='utf8');tmp.replace(place())
plain=lambda t:re.sub(r'\W+',' ',t.casefold()).split()
def add(text,replaces=''):
    """Keeps one line. A newer version of the same thing takes the place of the old one."""
    text=' '.join(str(text).split())
    if not 4<=len(text)<=LONGEST:raise ValueError('One short sentence, please.')
    if nyx.has_secret(text) or re.search(r'pass ?(?:word|phrase|code)|\bpin\b|\bcvv\b|card number|\biban\b',text,re.I):raise ValueError('I do not keep passwords, codes or card numbers.')
    with _lock:
        found=rows();words=set(plain(text))
        if any(plain(r['text'])==plain(text) for r in found):return 'I know that already.'
        # The same subject said again, such as another number of servos.
        alike=lambda r:len(words&set(plain(r['text'])))/max(1,len(words|set(plain(r['text']))))>.62 or bool(replaces) and set(plain(replaces))<=set(plain(r['text']))
        kept=[r for r in found if not alike(r)]
        kept.append(dict(id=str(int(time.time()*1000)),text=text,day=time.strftime('%Y-%m-%d')));save(kept)
        return 'Remembered'+(', and the older version is gone' if len(kept)<=len(found) else '')+'.'
def forget(what):
    """By its id, or by words that stand in it."""
    with _lock:
        found=rows();words=set(plain(str(what)));gone=[r for r in found if r.get('id')==what or words and words<=set(plain(r['text']))]
        if not gone:raise ValueError('Nothing like that is in my memory.')
        save([r for r in found if r not in gone]);return 'Forgotten: '+'; '.join(r['text'] for r in gone[:4])
def clear():
    with _lock:save([])
def for_mind():
    found=rows()
    return '\n\nWHAT HE TAUGHT YOU (from him, true until he says otherwise. Use it without mentioning it):\n'+'\n'.join('- '+r['text'] for r in found) if found else ''
def handle(b):
    import study
    if b.get('of')=='library':return study.handle(b)
    """The page: read, delete one, delete all."""
    if b.get('clear') is True:clear()
    elif isinstance(b.get('forget'),str):forget(b['forget'])
    return dict(rows=[dict(id=r.get('id',''),text=r['text'],day=r.get('day','')) for r in rows()][::-1])
