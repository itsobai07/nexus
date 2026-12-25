"""RSA in NEXUS: keys, secret messages, signatures, a check of keys, and a school that shows how it works.
It grew out of NitroCrack's own rsa_tool.py and still reads what that one wrote (PKCS#1 keys, messages as hex).
Real messages use the library "cryptography" (OAEP with SHA-256, and AES-GCM for the long part). The small numbers of the school are only for learning.
Private keys stay on this PC. NYX hears that something was decrypted, never what it says."""
import base64,hashlib,json,math,os,re,secrets,threading,time
from pathlib import Path
import nyx

SIZES=(2048,3072,4096)
_lock=threading.Lock()
def folder():return nyx.DATA/'keys'
def lib():
    try:
        from cryptography.hazmat.primitives import hashes,serialization
        from cryptography.hazmat.primitives.asymmetric import padding,rsa
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return hashes,serialization,padding,rsa,AESGCM
    except ImportError:raise ValueError('This needs the Python package "cryptography". Install it with: pip install cryptography') from None
def named(name):
    name=' '.join(str(name or '').split())
    if not re.fullmatch(r'[\w][\w .-]{0,39}',name) or name.endswith('.'):raise ValueError('Give the key a simple name with up to 40 letters.')
    return name
def file_of(name,private):return folder()/(named(name)+('.private.pem' if private else '.public.pem'))
def print_of(public):
    """The fingerprint: two people compare it to be sure they have the same key."""
    _,serialization,*_=lib()
    raw=public.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
    return hashlib.sha256(raw).hexdigest()
def load(name,private=False,phrase=None):
    _,serialization,*_=lib();f=file_of(name,private)
    if not f.is_file():
        if not private and file_of(name,True).is_file():return load(name,True,phrase).public_key()
        raise ValueError(('There is no private key called "' if private else 'There is no key called "')+name+'".')
    return read(f.read_bytes(),phrase)
def read(data,phrase=None):
    """A key from a PEM file: new ones, the old PKCS#1 kind of rsa_tool.py, public or private."""
    _,serialization,_,rsa,_=lib()
    if len(data)>20000 or b'-----BEGIN' not in data:raise ValueError('That is no PEM key. It begins with -----BEGIN.')
    try:key=serialization.load_pem_private_key(data,(phrase or '').encode() or None) if b'PRIVATE' in data else serialization.load_pem_public_key(data)
    except TypeError:raise ValueError('This key has a passphrase. Type it first.' if not phrase else 'This key has no passphrase.') from None
    except Exception:raise ValueError('Wrong passphrase, or that key is broken.' if phrase else 'That key can not be read.') from None
    if not isinstance(key,(rsa.RSAPrivateKey,rsa.RSAPublicKey)):raise ValueError('That is a key, but not an RSA key.')
    return key
def rows():
    out={}
    if folder().is_dir():
        for f in sorted(folder().glob('*.pem'),key=lambda p:p.stat().st_mtime,reverse=True):
            name=f.name.rsplit('.',2)[0];r=out.setdefault(name,dict(name=name,private=False,locked=False,day=time.strftime('%d %b %Y',time.localtime(f.stat().st_mtime))))
            if f.name.endswith('.private.pem'):r['private']=True;r['locked']=b'ENCRYPTED' in f.read_bytes()
    for r in list(out.values()):
        try:
            public=load(r['name']) if file_of(r['name'],False).is_file() else load(r['name'],True).public_key();n=public.public_numbers();r.update(bits=n.n.bit_length(),e=n.e,mark=print_of(public))
        except ValueError as error:r.update(bits=0,e=0,mark='',trouble=str(error))
    return list(out.values())
def pem(key,phrase=None):
    _,serialization,_,rsa,_=lib();E=serialization.Encoding.PEM
    if isinstance(key,rsa.RSAPublicKey):return key.public_bytes(E,serialization.PublicFormat.SubjectPublicKeyInfo)
    return key.private_bytes(E,serialization.PrivateFormat.PKCS8,serialization.BestAvailableEncryption(phrase.encode()) if phrase else serialization.NoEncryption())
def keep(name,key,phrase=None):
    _,_,_,rsa,_=lib();private=isinstance(key,rsa.RSAPrivateKey);name=named(name)
    with _lock:
        folder().mkdir(parents=True,exist_ok=True)
        if file_of(name,True).exists() or file_of(name,False).exists():
            # A public key may get its private half, nothing else is ever written over.
            if not private or file_of(name,True).exists() or print_of(load(name))!=print_of(key.public_key()):raise ValueError('There is already a key called "'+name+'". Use another name.')
        if private:
            f=file_of(name,True)
            with f.open('xb') as out:out.write(pem(key,phrase))
        public=key.public_key() if private else key;f=file_of(name,False)
        if not f.exists():f.write_bytes(pem(public))
    return dict(name=name,private=private,bits=public.key_size,mark=print_of(public))
def new(name,bits=2048,phrase=None):
    _,_,_,rsa,_=lib()
    if bits not in SIZES:raise ValueError('Use 2048, 3072 or 4096 bits. Smaller keys are only for the school.')
    if phrase and len(phrase)<8:raise ValueError('A passphrase needs at least 8 letters.')
    if file_of(name,True).exists() or file_of(name,False).exists():raise ValueError('There is already a key called "'+named(name)+'". Use another name.')
    begun=time.monotonic();out=keep(name,rsa.generate_private_key(public_exponent=65537,key_size=bits),phrase);out['seconds']=round(time.monotonic()-begun,1);return out

# ---- Messages
def oaep():
    hashes,_,padding,*_=lib();return padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None)
def encrypt(name,text,old=False):
    """For the owner of that key. old writes the way of rsa_tool.py: short, PKCS#1 v1.5, as hex."""
    _,_,padding,_,AESGCM=lib();public=load(name);data=text.encode('utf8')
    if not data:raise ValueError('Write the message first.')
    if len(data)>200_000:raise ValueError('That message is too long.')
    if old:
        most=public.key_size//8-11
        if len(data)>most:raise ValueError(f'The old way can only take {most} bytes. Use the new way for longer texts.')
        return public.encrypt(data,padding.PKCS1v15()).hex()
    key,nonce=AESGCM.generate_key(256),secrets.token_bytes(12);head=public.encrypt(key,oaep())
    raw=b'NX1'+len(head).to_bytes(2,'big')+head+nonce+AESGCM(key).encrypt(nonce,data,b'NEXUS RSA 1')
    body=base64.b64encode(raw).decode();return '-----BEGIN NEXUS MESSAGE-----\n'+'\n'.join(body[i:i+64] for i in range(0,len(body),64))+'\n-----END NEXUS MESSAGE-----'
def decrypt(name,text,phrase=None):
    _,_,padding,_,AESGCM=lib();private=load(name,True,phrase);wrong='That does not fit this key, or the message was changed on the way.'
    m=re.search(r'-----BEGIN NEXUS MESSAGE-----(.*?)-----END NEXUS MESSAGE-----',text,re.S);solid=re.sub(r'\s+','',m[1] if m else text)
    try:
        if not m and re.fullmatch(r'(?:[0-9a-fA-F]{2})+',solid):
            if len(solid)//2!=private.key_size//8:raise ValueError(f'A message for this key has {private.key_size//4} hex signs, this one has {len(solid)}.')
            data=private.decrypt(bytes.fromhex(solid),padding.PKCS1v15())
            # The library answers a wrong key with random bytes, so nobody can learn from the error.
            return data.decode('utf8')
        raw=base64.b64decode(solid,validate=True)
        if raw[:3]!=b'NX1':raise ValueError('That is no message of NEXUS and no hex of rsa_tool.py.')
        size=int.from_bytes(raw[3:5],'big');key=private.decrypt(raw[5:5+size],oaep());return AESGCM(key).decrypt(raw[5+size:17+size],raw[17+size:],b'NEXUS RSA 1').decode('utf8')
    except ValueError as error:raise ValueError(str(error) if str(error).startswith(('A message','That is no')) else wrong) from None
    except Exception:raise ValueError(wrong) from None
def pss():
    hashes,_,padding,*_=lib();return padding.PSS(mgf=padding.MGF1(hashes.SHA256()),salt_length=padding.PSS.MAX_LENGTH),hashes.SHA256()
def sign(name,text,phrase=None):
    if not text.strip():raise ValueError('Write the text to sign first.')
    return base64.b64encode(load(name,True,phrase).sign(text.encode('utf8'),*pss())).decode()
def verify(name,text,signature):
    """True when exactly this text was signed with that key."""
    try:load(name).verify(base64.b64decode(re.sub(r'\s+','',signature),validate=True),text.encode('utf8'),*pss());return True
    except ValueError as error:
        if 'no key called' in str(error):raise
        return False
    except Exception:return False

# ---- Is a key good?
def root(n,k):
    """The whole k-th root."""
    if n<2:return n
    x=1<<((n.bit_length()+k-1)//k)
    while True:
        y=((k-1)*x+n//x**(k-1))//k
        if y>=x:return x
        x=y
SMALL=[p for p in range(2,20000) if all(p%q for q in range(2,int(p**.5)+1))]
def check(name):
    """What is good and what is weak about a key, in plain words."""
    n=load(name).public_numbers();bits=n.n.bit_length();out=[]
    out.append(('good' if bits>=3072 else 'ok' if bits>=2048 else 'bad',f'{bits} bits. '+('Strong for many years.' if bits>=3072 else 'Good today. For things that must stay secret after 2030 take 3072.' if bits>=2048 else 'Too short. Keys of this size can be broken, make a new one.')))
    out.append(('good' if n.e==65537 else 'ok' if n.e>65537 else 'bad',f'The public exponent is {n.e}. '+('That is the usual one.' if n.e==65537 else 'Unusual, but fine.' if n.e>65537 else 'Very small ones have been attacked when messages were packed badly.')))
    p=next((p for p in SMALL if n.n%p==0),0)
    out.append(('bad','It can be divided by '+str(p)+'. This is no real RSA key.') if p else ('good','No small number divides it.'))
    a=root(n.n,2)+1;near=False
    for _ in range(5000):
        b=a*a-n.n;r=root(b,2) if b>=0 else 0
        if b>=0 and r*r==b:near=True;break
        a+=1
    out.append(('bad','Its two primes lie so close together that it breaks in a moment.') if near else ('good','Its two primes are far enough apart.'))
    shared=[]
    for r in rows():
        if r['name']!=name and r['bits']:
            other=load(r['name']).public_numbers().n
            if other!=n.n and math.gcd(other,n.n)>1:shared.append(r['name'])
    out.append(('bad','It shares a prime with '+', '.join(shared)+'. Both are broken.') if shared else ('good','It shares nothing with your other keys.'))
    return [dict(state=s,text=t) for s,t in out]

# ---- The school: small numbers, every step
def school(p,q,text='',e=0):
    prime=lambda x:x>1 and all(x%i for i in range(2,int(x**.5)+1))
    if not (isinstance(p,int) and isinstance(q,int) and 2<p<1000 and 2<q<1000 and prime(p) and prime(q) and p!=q):raise ValueError('Choose two different prime numbers between 3 and 997.')
    n,phi=p*q,(p-1)*(q-1);good=[x for x in (3,5,7,11,13,17,19,23,29,31,37,257) if x<phi and math.gcd(x,phi)==1]
    if not good:raise ValueError('These two are too small. Take bigger primes.')
    e=e if e in good else good[0];d=pow(e,-1,phi);signs=[dict(sign=ch,m=ord(ch),c=pow(ord(ch),e,n),back=pow(pow(ord(ch),e,n),d,n)) for ch in text[:24]]
    return dict(p=p,q=q,n=n,phi=phi,e=e,d=d,choices=good[:8],signs=signs,fits=all(s['m']<n for s in signs))

# ---- The page and NYX
def picked(path):
    """A key file he chose in his own folders."""
    import explorer
    f=explorer.full(path)
    if not f.is_file() or f.stat().st_size>20000:raise ValueError('Choose a PEM file.')
    return f.read_bytes(),f.stem
def handle(s,b):
    do=b.get('do');t=lambda k,most=300_000:b[k] if isinstance(b.get(k),str) and len(b[k])<=most else ''
    name,phrase=t('name',60),t('phrase',200) or None
    if do=='keys':return dict(keys=rows())
    if do=='new':return new(name,b.get('bits') if type(b.get('bits')) is int else 2048,phrase)
    if do=='import':
        data=t('pem',20000).encode();stem=''
        if t('path',1000):data,stem=picked(b['path'])
        key=read(data,phrase);return keep(name or re.sub(r'[^\w .-]','',stem)[:40] or 'Imported',key,phrase)
    if do=='public':return dict(pem=pem(load(name)).decode())
    if do=='delete':
        import explorer
        files=[f for f in (file_of(name,True),file_of(name,False)) if f.exists()]
        if not files:raise ValueError('That key is gone already.')
        explorer.recycle(files);return dict(message=name+' is in the Recycle Bin.')
    if do=='encrypt':return dict(text=encrypt(name,t('text'),b.get('old') is True))
    if do=='decrypt':return dict(text=decrypt(name,t('text'),phrase))
    if do=='sign':return dict(text=sign(name,t('text'),phrase))
    if do=='verify':return dict(good=verify(name,t('text'),t('signature',4000)))
    if do=='check':return dict(rows=check(name))
    if do=='school':return school(b.get('p'),b.get('q'),t('text',40),b.get('e') if type(b.get('e')) is int else 0)
    raise ValueError('Unknown request.')
ORDERS=('keys','new','encrypt','sign','verify','check')
def for_mind(mind,do,name,text):
    """What NYX may do here. Decrypting and deleting keys is his own click, so no secret text goes to the AI."""
    if do=='keys':return dict(message='His RSA keys.',localText='\n'.join(f"{r['name']}: {r['bits']} bits, "+('with private key' if r['private'] else 'only the public key')+(', with a passphrase' if r['locked'] else '') for r in rows()) or 'None yet.')
    if do=='new':r=new(name);return dict(message=f"The key {r['name']} with {r['bits']} bits is made. The private half stays on this PC.")
    if do=='encrypt':return dict(message='Encrypted for '+name+'.',localText=encrypt(name,text))
    if do=='sign':return dict(message='Signed with '+name+'.',localText=sign(name,text))
    if do=='verify':
        text,_,mark=text.rpartition('\n');return dict(message='The signature is right: exactly this text was signed with '+name+'.' if verify(name,text,mark) else 'The signature does not fit. The text was changed, or another key signed it.')
    if do=='check':return dict(message='Checked '+name+'.',localText='\n'.join(r['state']+': '+r['text'] for r in check(name)))
    raise ValueError('Decrypting and deleting keys is his own click in the RSA window. Open it with nexus open "rsa".')
