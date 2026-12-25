"""Simple sums. Reads "5 x 10", works it out, and names the Calculator keys for it."""
from fractions import Fraction
import re

SIGNS={'+':'Plus','-':'Minus','*':'Multiply by','/':'Divide by'}
WORDS=[(r'\bmultiplied by\b|\btimes\b|[x×*]','*'),(r'\bdivided by\b|\bover\b|[÷/]','/'),(r'\bplus\b|\+','+'),(r'\bminus\b|[-−–]','-')]
DIGITS=dict(zip('0123456789.',('Zero','One','Two','Three','Four','Five','Six','Seven','Eight','Nine','Decimal separator')))
KEYS={*SIGNS.values(),*DIGITS.values(),'Clear','Equals'}
APP=r'(?:(?:the |my )?calculator(?: app)?)'
LEAD=r'(?:make|do|calculate|compute|solve|work out|type|enter|press|put|write|what(?:\'s| is)|whats|how much is|and|now)'

def read(text):
    """The sum in a sentence and whether the user named the Calculator. None when anything else is in there."""
    said=' '.join(text.casefold().replace(',','').rstrip('?!. =').split())
    on=False
    for pattern in (r'^(?:open|start|use|on|in|with) '+APP+r'(?: app)?(?:,? (?:and|to|then))* ',r' (?:on|in|with|using|into) (?:it|'+APP+r')$'):
        shorter=re.sub(pattern,'',said)
        on,said=on or shorter!=said,shorter
    asked=re.sub('^'+LEAD+' ','',said)
    led,said=asked!=said,asked
    # A date, a score or a phone number is not a sum unless it is asked for.
    # "What is 9/11" is not a division.
    if not on and re.search(r'\d[-/]\d',said) and not re.match(r'(?:make|do|calculate|compute|solve|work)',text.casefold().strip()):return None
    if not led and not on and not re.search(r'\d (?:[-+*/x×÷−–]|times|plus|minus|divided by|multiplied by|over) \d|\d ?[*×x+÷] ?\d',said):return None
    for pattern,sign in WORDS:said=re.sub(r'\s*(?:'+pattern+r')\s*',sign,said)
    if len(said)>60 or not re.fullmatch(r'\d{1,12}(?:\.\d{1,8})?(?:[-+*/]\d{1,12}(?:\.\d{1,8})?){1,9}',said):return None
    return said,on

def step(text):
    """A sentence that goes on from the last result: "then divide them by 4", "add 5 to it", "double it". Returns "/4"."""
    said=re.sub(r'^(?:(?:and|then|now|ok|please)[ ,]+)+','',' '.join(text.casefold().replace(',','').rstrip('?!. =').split()))
    it=r'(?:it|that|this|them|the result|the answer|the total)'
    n=r'(\d{1,12}(?:\.\d{1,8})?)'
    for pattern,sign in ((r'(?:divide|split)(?: '+it+')? by '+n,'/'),(r'(?:multiply|times)(?: '+it+')? by '+n,'*'),(r'(?:add|plus) '+n+'(?: (?:to|on) '+it+')?','+'),
                         (r'(?:subtract|remove|take(?: away)?|minus) '+n+'(?: (?:from|off) '+it+')?','-'),(r'(?:'+it+r' )?(?:times|multiplied by|[x×*]) ?'+n,'*'),
                         (r'(?:'+it+r' )?(?:divided by|over|[/÷]) ?'+n,'/'),(r'(?:'+it+r' )?(?:plus|\+) ?'+n,'+'),(r'(?:'+it+r' )?(?:minus|-) ?'+n,'-')):
        m=re.fullmatch(pattern,said)
        if m:return sign+m[1]
    m=re.fullmatch(r'(double|triple|half|halve)(?: '+it+')?|cut '+it+' in half',said)
    if m:return {'double':'*2','triple':'*3'}.get(m[1],'/2')

def straight(sum_):
    """True when working from left to right gives the right answer."""
    return answer(sum_)==answer(sum_,True)

def answer(sum_,chain=False):
    """The exact result as text, multiplying and dividing first. A chain goes from left to right, like the Calculator."""
    parts=re.findall(r'[\d.]+|[-+*/]',sum_)
    if chain:
        total=Fraction(parts[0])
        for op,value in zip(parts[1::2],map(Fraction,parts[2::2])):
            if op=='/' and not value:raise ValueError('A number cannot be divided by zero.')
            total=total*value if op=='*' else total/value if op=='/' else total+value if op=='+' else total-value
        return written(total)
    total,term,sign=Fraction(0),Fraction(parts[0]),1
    for op,value in zip(parts[1::2],map(Fraction,parts[2::2])):
        if op=='*':term*=value
        elif op=='/':
            if not value:raise ValueError('A number cannot be divided by zero.')
            term/=value
        else:total,term,sign=total+sign*term,value,1 if op=='+' else -1
    return written(total+sign*term)

def written(total):
    if total.denominator==1:return str(total.numerator)
    return f'{float(total):.10g}'

def show(sum_):return re.sub(r'([-+*/])',lambda m:' '+{'*':'×','/':'÷'}.get(m[1],m[1])+' ',sum_)

def keys(sum_,chain=False):
    """The Calculator keys to press. The standard Calculator works from left to right, so mixed sums are left out."""
    if not chain and not straight(sum_):return None
    return ['Clear',*(SIGNS.get(c) or DIGITS[c] for c in sum_),'Equals']

def display(lines):
    """What the Calculator shows, or None."""
    return next((m[1].replace(',','') for m in (re.fullmatch(r'Display is (.+)',line) for line in lines) if m),None)
