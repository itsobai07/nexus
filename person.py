"""Who this NEXUS belongs to. The name is chosen at the first start and lies in the settings of this PC, never in the program."""
import json,re
import nyx

GOOD=re.compile(r"[^\W_][\w .'\-]{0,39}")
def valid(name):return isinstance(name,str) and bool(GOOD.fullmatch(name)) and name==name.strip()
def _prefs():
    try:p=json.loads((nyx.DATA/'preferences.json').read_text(encoding='utf8'));return p if isinstance(p,dict) else {}
    except (OSError,ValueError):return {}
def name():
    """What NYX calls him or her, or ''."""
    n=_prefs().get('name');return n if valid(n) else ''
def hello(text):
    """"Hello, Sam." With no name: "Hello."."""
    n=name();return text.replace(', @NAME@',', '+n if n else '').replace('@NAME@',n or 'there')
def words(text):
    """A text for the AI with the name in it."""
    n=name();text=text if n else text.replace('Address the user only as @NAME@. ','');return text.replace("@NAME@'s",(n+"'s") if n else "the user's").replace('@NAME@',n or 'the user')
def fresh():
    """Nobody ever used this NEXUS: no settings, no PIN, no conversation. Only then the first start is open without a login."""
    import pin
    return not pin.chosen() and not any((nyx.DATA/n).exists() for n in ('preferences.json','desk.json','phone.json','learned.json','memory.json','library.json','trusted.json')) and not any((nyx.DATA/'journal').glob('*.jsonl'))
