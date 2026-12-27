"""The key of the phone (WebAuthn, Face ID). NEXUS keeps only the public half, so there is nothing here that could open anything if it leaked.
Only what an iPhone sends is understood: ES256 keys, with the check of the person. Everything else is refused."""
import base64,hashlib,json,secrets
def lib():
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        return InvalidSignature,hashes,ec
    except ImportError:raise ValueError('This needs the Python package "cryptography". Install it with: pip install cryptography') from None
def pack(raw):return base64.urlsafe_b64encode(raw).rstrip(b'=').decode()
def unpack(text,most=4000):
    if not isinstance(text,str) or not 0<len(text)<=most:raise ValueError('That is no key.')
    try:return base64.b64decode(text+'='*(-len(text)%4),altchars=b'-_',validate=True)
    except ValueError:raise ValueError('That is no key.') from None
def cbor(raw,at=0,deep=0):
    """The small part of CBOR that a key needs: (value, where it ends)."""
    if deep>6 or at>=len(raw):raise ValueError('That key is broken.')
    kind,n=raw[at]>>5,raw[at]&31;at+=1
    if n in (24,25,26):size=1<<(n-24);n=int.from_bytes(raw[at:at+size],'big');at+=size
    elif n>23:raise ValueError('That key is broken.')
    if kind==0:return n,at
    if kind==1:return -1-n,at
    if kind in (2,3):
        if at+n>len(raw):raise ValueError('That key is broken.')
        piece=raw[at:at+n];return (piece if kind==2 else piece.decode('utf8')),at+n
    if kind in (4,5):
        if n>32:raise ValueError('That key is broken.')
        out=[]
        for _ in range(n*(kind-3)):v,at=cbor(raw,at,deep+1);out.append(v)
        return (out if kind==4 else dict(zip(out[::2],out[1::2]))),at
    raise ValueError('That key is broken.')
def _said(raw,kind,challenge,origin):
    """What the browser of the phone signed: which question, and for which page."""
    try:said=json.loads(raw)
    except ValueError:raise ValueError('That is no answer of a phone.') from None
    if not isinstance(said,dict) or said.get('type')!=kind or said.get('origin')!=origin or said.get('crossOrigin') is True:raise ValueError('That answer belongs to another page.')
    if not isinstance(said.get('challenge'),str) or not secrets.compare_digest(said['challenge'].encode(),pack(challenge).encode()):raise ValueError('That answer belongs to an older question.')
def _data(raw,rp):
    if len(raw)<37 or not secrets.compare_digest(raw[:32],hashlib.sha256(rp.encode()).digest()):raise ValueError('That key belongs to another address.')
    # Touched, and the person was checked by Face ID or the code of the phone.
    if raw[32]&5!=5:raise ValueError('The phone did not check your face.')
    return raw[32],int.from_bytes(raw[33:37],'big'),raw[37:]
def register(answer,challenge,origin,rp):
    """A new key: what NEXUS keeps of it."""
    _,_,ec=lib();said=unpack(answer.get('client'));_said(said,'webauthn.create',challenge,origin)
    try:whole,_=cbor(unpack(answer.get('object'),12000));flags,count,rest=_data(whole['authData'],rp)
    except (KeyError,TypeError,UnicodeError):raise ValueError('That key is broken.') from None
    if not flags&64 or len(rest)<18:raise ValueError('That key is broken.')
    n=int.from_bytes(rest[16:18],'big');key,(cose,_)=rest[18:18+n],cbor(rest,18+n)
    if not 1<=n<=1023 or len(key)!=n or not isinstance(cose,dict) or cose.get(1)!=2 or cose.get(3)!=-7 or cose.get(-1)!=1:raise ValueError('This kind of key is not supported.')
    x,y=cose.get(-2),cose.get(-3)
    if not all(isinstance(v,bytes) and len(v)==32 for v in (x,y)):raise ValueError('That key is broken.')
    try:ec.EllipticCurvePublicNumbers(int.from_bytes(x,'big'),int.from_bytes(y,'big'),ec.SECP256R1()).public_key()
    except ValueError:raise ValueError('That key is broken.') from None
    return dict(id=pack(key),x=pack(x),y=pack(y),count=count)
def verify(answer,known,challenge,origin,rp):
    """Is this the same phone, with the right face, answering exactly this question? The new counter, or a refusal."""
    InvalidSignature,hashes,ec=lib()
    if not isinstance(answer,dict) or not isinstance(answer.get('id'),str) or not secrets.compare_digest(answer['id'].encode(),known['id'].encode()):raise ValueError('This phone is not paired.')
    said,data=unpack(answer.get('client')),unpack(answer.get('data'));_said(said,'webauthn.get',challenge,origin);_,count,_=_data(data,rp)
    key=ec.EllipticCurvePublicNumbers(int.from_bytes(unpack(known['x']),'big'),int.from_bytes(unpack(known['y']),'big'),ec.SECP256R1()).public_key()
    try:key.verify(unpack(answer.get('signature')),data+hashlib.sha256(said).digest(),ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:raise ValueError('That key does not fit.') from None
    # Keys of an iPhone always say 0. A counter that goes back means that the key was copied.
    if (count or known.get('count')) and count<=known.get('count',0):raise ValueError('That key was used in two places.')
    return count
