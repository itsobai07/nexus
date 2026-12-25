"""What one sentence says about fields: which ones, which words are exact, and which text still has to be written.
Clear sentences are read here. Unclear or mistyped ones are read by Flash, whose answer is checked against the user's own words."""
from dataclasses import dataclass
import re
import file_requests,nyx,snapshot_click

@dataclass(frozen=True)
class Part:
    field:str
    text:str
    written:bool=False      # the AI wrote it, so the user did not say these words

NAME=r'(?:to|cc|bcc|recipients?|subject|(?:e-?mail |message )?(?:body|draft)|message|e-?mail)'
WRITE=r'(?:fill|write|type|put|enter|set|insert|add|change|make)'
START=re.compile(r'(?:^|,? and (?:then )?|,? then |[,;] ?)(?:'+WRITE+r'(?: in)? )?(?:the |my )?(?P<field>'+NAME+r')(?: (?:field|box|line))? (?:with|as|to) ',re.I)
NEXT=re.compile(r'(?=(?:,|\band|\bthen) (?:then )?'+WRITE+r'\b)',re.I)
MENTION=re.compile(r'\b(?:(?P<to>(?:to|recipients?) (?:field|box|line)|to (?=\S+@)|(?<=the )to(?= with\b))|(?P<cc>b?cc)|(?P<subject>subject|title)|(?P<body>body|message|draft|e-?mail))\b',re.I)
# Everything after the colon is the user's own text.
LITERAL=re.compile(r'(?:type|paste|insert)\b[^:]{0,80}:|(?:write|put|enter) (?:in|into|inside) (?:the |my )?'+NAME+r'(?: field| box| line)?:',re.I)

def fields_named(text):return {m.lastgroup for m in MENTION.finditer(text)}
def bare(text):
    text=text.strip().strip(',').strip()
    return text[1:-1] if len(text)>1 and text[0] in '"\'\u201c' and text[-1] in '"\'\u201d' else text

def several(text):
    """Two or more fields in one sentence, or None."""
    said=file_requests.clean(text)
    if LITERAL.match(said) or not re.match(WRITE+r'\b|in the |for the |with ',said,re.I):return None
    marks=list(START.finditer(said))
    parts=[]
    if len(marks)>1 and marks[0].start()==0:
        parts=[Part(m['field'],bare(said[m.end():n])) for m,n in zip(marks,[m.start() for m in marks[1:]]+[len(said)])]
        if len({p.field.casefold() for p in parts})<len(parts) or not all(p.text for p in parts):parts=[]
    # "Exam week and write a story in the body": the next instruction is not part of the subject.
    if any(fields_named(rest) for m in marks for rest in NEXT.split(re.sub(r'"[^"]*"','',said[m.end():]))[1:] if not START.match(rest)):parts=[]
    if parts:return parts
    # More than one field is named, but not in a form that is safe to cut apart here. [] means "ask the AI".
    return [] if len(fields_named(re.sub(r'"[^"]*"','',said)))>1 else None

def address(field,text):
    """A name such as "Omar" may be a contact. "My teacher" is not something to type into To."""
    if re.fullmatch(r'to|b?cc|(?:to )?recipients?',field.strip(),re.I) and '@' not in text and re.match(r'(?:my|the|an?|his|her|our) ',text.strip(),re.I):
        raise ValueError('Which address? Say it like "fill the To field with name@example.com". Nothing was typed.')

TASKS=re.compile(r'\b(?:generate|about|explaining|telling|saying|asking|inviting|thanking|apologi[sz]ing|describing|something|creative|title|headline)\b',re.I)
def unsure(text,field):
    """Could these words describe a text instead of being it? Typing mistakes count: "a long creepy stpry"."""
    import interaction,making
    words=re.findall(r"[\w'-]+",text)
    # An address with more words behind it is an instruction that was read too far.
    if re.fullmatch('to|b?cc|recipients?',field,re.I):return '@' in text and bool(re.sub(r'\S+@\S+|,|;|\band\b','',text).strip())
    if not words or len(words)>60 or interaction.described(text,field):return False
    if not snapshot_click.body(field) and field.casefold() not in ('it','selected','this','that','editor','notepad'):
        return bool(re.match(r'(?:an?|some|the|something|whatever)\b.*\b(?:title|subject|headline|fits?|match(?:es|ing)?|suitable|appropriate)\b',text,re.I))
    if re.match(r'(?:me )?(?:an?|some|another|your)\b',text,re.I) or TASKS.search(text) and len(words)<=25:return True
    import phrasing
    kinds=set(re.findall(r'[a-z]{4,}',making.PROSE))
    return len(words)<=12 and any(w.casefold() in kinds or phrasing.close(w,kinds) for w in words)

# A change to a text that NYX just showed or typed.
REVISE=re.compile(r"(?:(?:no|ok|okay|please|now|and|but|can you|could you)[, ]+)*(?:make (?:it|the (?:story|text|message|body|e-?mail|subject|title))\b(?! (?:full|bigger|smaller|louder|quieter|brighter|darker|\d)).*|(?:add|include) .{3,}|(?:re-?write|shorten|lengthen|extend|translate|improve|continue|fix|correct)\b.*|(?:change|replace|turn) (?:it|that|this|the (?:story|text|message|body|e-?mail|subject|title|to|names?|ending))\b.*|write (?:it|a real|an? actual|the actual|the (?:real )?(?:story|text)|another|a (?:better|longer|shorter|new|different))\b.*|(?:i|you) (?:meant|mean|wanted|should have|were supposed|did ?n'?t (?:write|mean|want))\b.{4,}|i want (?:it|you to (?:write|make|add|change)|an?|the)\b.*|you should (?:write|make|add)\b.*|(?:it|that|the (?:story|text|message|body|e-?mail|subject|title)) (?:should|must|needs?|has to)\b.*|(?:longer|shorter|funnier|scarier|creepier|nicer|more \w+|less \w+)(?: please)?)",re.I|re.S)
NOT_TEXT=re.compile(r'\b(?:timer|alarm|reminder|volume|window|brightness|folder|note|tab|screen|chrome|spotify|label|attachment)\b',re.I)
def revises(text):
    said=file_requests.clean(text)
    return len(said)<400 and bool(REVISE.fullmatch(said)) and not NOT_TEXT.search(said)

def prompt(sentence,shown):
    now=''.join(f'\n[{name}]\n{text}\n' for name,text in shown)
    return ('The user fills in fields of the app in front of them, often an email. Work out what they mean, even with typing mistakes, and answer with the fields to fill.'
        '\n\nFor every field write one line like "### Subject | exact" or "### Message body | written", and its text below that line. Nothing else before, between or after.'
        '\nUse the field names the user uses. For an email they are To, Cc, Bcc, Subject and Message body.'
        '\nexact: the user gave the words themselves. Copy only those words, without the parts of the sentence that are instructions.'
        '\nwritten: the user describes a text that does not exist yet, such as "a long creepy stpry" or "something nice about my teacher". Write the finished text itself: natural, complete, at most 400 words (short means about 60, a long one about 380), with an empty line between paragraphs. A subject is one line of at most 12 words.'
        '\nLet the texts fit together. Include only fields the user asks to fill or change. Never invent an address, a name for the user or a placeholder such as [Name]. No comment about yourself.'
        +('\n\nThe fields hold this at the moment. The sentence may ask to change it. Then return the complete new text of each changed field:'+now if shown else '')
        +'\n\nThe user says:\n'+sentence)

def read(answer,sentence):
    """The parts of the AI's answer. An address or an "exact" text has to be in the user's own sentence."""
    pieces=re.split(r'^#{2,4} *(.+?) *\| *(exact|written) *$',answer.replace('\r\n','\n').strip(),flags=re.M|re.I)
    if len(pieces)<4 or pieces[0].strip():raise ValueError('I did not understand which field gets which text. Nothing was typed. Try one field at a time.')
    flat=lambda text:' '.join(re.findall(r'[^\s"\u201c\u201d]+',text.casefold()))
    parts=[]
    for name,kind,text in zip(pieces[1::3],pieces[2::3],pieces[3::3]):
        name,text=' '.join(name.split()),bare(text)
        big=snapshot_click.body(name)
        if not big:text=' '.join(text.split())
        said=flat(text).rstrip('.,!?') in flat(sentence)
        # Who gets it is never decided by the AI.
        if not text or len(name)>60 or not said and (kind.casefold()=='exact' or re.fullmatch(NAME.split('|subject')[0]+')',name,re.I)):raise ValueError('I could not match "'+name[:30]+'" with your words. Nothing was typed. Say it once more, one field at a time.')
        if len(text)>3000:raise ValueError('The text came out too long for one field. Nothing was typed. Ask for a shorter one.')
        parts.append(Part(name,nyx.safe_text(text),kind.casefold()=='written' and not said))
    if len(parts)>8 or len({p.field.casefold() for p in parts})<len(parts):raise ValueError('I got the same field twice. Nothing was typed. Try one field at a time.')
    return parts

def ask(sentence,shown,cancelled):
    import making
    return read(making.answered(prompt(' '.join(sentence.split()),shown),cancelled,28,'Nothing was typed.'),sentence)
