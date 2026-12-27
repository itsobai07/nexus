"""The phone server, attacked from every side. The iPhone is made of paper here: a key of its own that signs like Face ID does."""
import hashlib,http.client,json,os,socket,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
import away,brain,door,explorer,journal,nyx,passkey as k,phone as p,server,trust
from test_brain import Base

def cb(v):
    """CBOR, only for the pretend phone."""
    head=lambda t,n:bytes([t<<5|n]) if n<24 else bytes([t<<5|24,n]) if n<256 else bytes([t<<5|25])+n.to_bytes(2,'big')
    if isinstance(v,int):return head(0,v) if v>=0 else head(1,-1-v)
    if isinstance(v,bytes):return head(2,len(v))+v
    if isinstance(v,str):return head(3,len(v.encode()))+v.encode()
    return head(5,len(v))+b''.join(cb(a)+cb(b) for a,b in v.items())
class Paper:
    """A phone with one key."""
    def __init__(self,origin,rp):self.key=ec.generate_private_key(ec.SECP256R1());self.id=os.urandom(20);self.origin,self.rp,self.count,self.flags=origin,rp,0,5
    def said(self,kind,asked,/,**more):return json.dumps(dict(dict(type=kind,challenge=asked,origin=self.origin,crossOrigin=False),**more)).encode()
    def data(self,flags,more=b''):return hashlib.sha256(self.rp.encode()).digest()+bytes([flags])+self.count.to_bytes(4,'big')+more
    def make(self,ask,**more):
        n=self.key.public_key().public_numbers();cose=cb({1:2,3:-7,-1:1,-2:n.x.to_bytes(32,'big'),-3:n.y.to_bytes(32,'big')})
        return dict(client=k.pack(self.said('webauthn.create',ask['challenge'],**more)),object=k.pack(cb({'fmt':'none','attStmt':{},'authData':self.data(self.flags|64,bytes(16)+len(self.id).to_bytes(2,'big')+self.id+cose)})))
    def face(self,ask,**more):
        said,data=self.said('webauthn.get',ask['challenge'],**more),self.data(self.flags);return dict(id=k.pack(self.id),client=k.pack(said),data=k.pack(data),signature=k.pack(self.key.sign(data+hashlib.sha256(said).digest(),ec.ECDSA(hashes.SHA256()))))
class Phone(Base):
    def setUp(self):
        super().setUp();self.port=0
        for x in (patch.object(p,'LOCAL','x'),patch.object(p,'_server',None),patch.object(p,'_session',None),patch.object(p,'_code',None),patch.dict(p._asked,clear=True),patch.dict(p._files,clear=True),patch.object(away,'windows_locked',lambda:self.locked),patch.object(away,'lock_windows',lambda:self.did_.append('lock')),patch.object(away,'start',lambda busy=None:self.did_.append('away')),patch.object(away,'stop',lambda why='':self.did_.append('stop')),patch.object(journal,'add',lambda **e:self.log.append(e))):x.start();self.addCleanup(x.stop)
        self.locked=False;self.did_,self.log=[],[];p._chat.clear();p.s_[0]=self.s;p.run_server(0);self.port=p._server.server_address[1];p.LOCAL=f'localhost:{self.port}';server_=p._server;self.addCleanup(lambda:(server_.shutdown(),server_.server_close()));self.jar={};self.paper=Paper(p.origin(),'localhost');self.seen=b''
        self.was=door.who;self.addCleanup(lambda:setattr(door,'who',self.was))
    def ask(self,op,b=None,status=200,path=None,method='POST',raw=None,**head):
        h=http.client.HTTPConnection('127.0.0.1',self.port,timeout=10);h.sock=socket.socket();h.sock.settimeout(10);h.sock.connect(('127.0.0.1',self.port));body=raw if raw is not None else json.dumps(b or {}).encode();headers={'Host':p.LOCAL,'Origin':p.origin(),'Content-Type':'application/json','Cookie':'; '.join(f'{a}={v}' for a,v in self.jar.items()),**{a.replace('_','-'):v for a,v in head.items()}}
        h.request(method,path or '/api/'+op,body if method=='POST' else None,{a:v for a,v in headers.items() if v is not None});r=h.getresponse();data=r.read();self.seen+=data;self.head=r
        self.assertEqual(r.status,status,(op,data[:300]))
        for v in r.headers.get_all('Set-Cookie') or []:
            for word in ('HttpOnly','Secure','SameSite=Strict'):self.assertIn(word,v)
            a,_,c=v.split(';')[0].partition('=');self.jar[a]=c
        h.close();return json.loads(data) if data and 'json' in (r.headers.get('Content-Type') or '') else data
    def pair(self):code=p.new_code();a=self.ask('pair',dict(code=code[:4]+' '+code[4:].lower()));self.ask('paired',dict(key=self.paper.make(a)))
    def key(self,what,**more):return self.paper.face(self.ask('key',{'for':what,**more}))
    def wait(self,f,what='it never happened'):
        end=time.monotonic()+6
        while not f():
            if time.monotonic()>end:self.fail(what+str(p._chat))
            time.sleep(.01)
    def test_pairing_and_coming_in(self):
        self.assertFalse(self.ask('hello')['paired']);self.ask('state',status=401);self.pair();self.assertEqual(self.ask('state')['windows'],'open')
        self.assertNotIn('nxd',json.dumps(p.kept()));self.assertNotIn(self.jar['nxs'],json.dumps(p.kept()));self.assertNotIn(self.jar['nxd'],json.dumps(p.kept()))
        self.ask('bye');self.ask('state',status=401);h=self.ask('hello');self.ask('login',dict(key=self.paper.face(h['ask'])));self.ask('state')
        # A second phone needs the first one to go.
        self.ask('pair',dict(code=p.new_code()),400);p.handle(self.s,dict(do='forget'));self.ask('state',status=401);self.assertFalse(self.ask('hello')['paired'])
    def test_nothing_works_without_coming_in(self):
        for op in p.INSIDE:self.ask(op,status=401)
        self.ask('voice',dict(text='hi'),401);self.ask('',path='/up?name=x.txt',raw=b'x',status=401);self.ask('',path='/file/abc',method='GET',status=403);self.ask('command',status=404);self.ask('terminal',status=404)
        self.pair()
        for op in ('command','confirm','terminal','files2','share','phone','../state','kali'):self.ask(op,status=404)
    def test_other_pages_and_addresses_are_refused(self):
        self.pair()
        for head in (dict(Origin='https://evil.example'),dict(Origin=None),dict(Origin='null'),dict(Host='evil.example'),dict(Tailscale_Funnel_Request='?1')):self.ask('state',status=403,**head)
        self.ask('',path='/',method='GET',status=403,Sec_Fetch_Site='cross-site');page=self.ask('',path='/',method='GET');self.assertIn(b'NEXUS',page);csp=self.head.headers['Content-Security-Policy'];self.assertIn("script-src 'self'",csp);self.assertNotIn('unsafe',csp);self.assertNotIn(b'style="',page);self.assertNotIn(b' onclick',page)
        for path in ('/server.py','/../phone.py','/desk.html','/desk','/phone.json','//etc/passwd'):self.ask('',path=path,method='GET',status=404)
        # Outside of tests it only answers through Tailscale, and only its owner.
        with patch.object(p,'LOCAL',None):
            p.keep(host='laptop.tail1.ts.net',owner='nitro@example.com');h={'Host':'laptop.tail1.ts.net','Origin':'https://laptop.tail1.ts.net'}
            self.ask('hello',status=403,**h);self.ask('hello',status=403,Tailscale_User_Login='other@example.com',**h);self.ask('hello',Tailscale_User_Login='nitro@example.com',**h)
    def test_the_key_is_checked_strictly(self):
        self.pair();self.ask('bye');good=lambda **m:self.paper.face(self.ask('hello')['ask'],**m)
        bad=[lambda:good(origin='https://evil.example'),lambda:good(type='webauthn.create'),lambda:good(crossOrigin=True),lambda:good(challenge=k.pack(os.urandom(32))),lambda:dict(good(),signature=k.pack(os.urandom(70))),lambda:dict(good(),id=k.pack(b'another')),lambda:{},lambda:dict(good(),data='%%%')]
        def flags(n):
            def f():self.paper.flags=n;v=good();self.paper.flags=5;return v
            return f
        def rp():self.paper.rp='evil.example';v=good();self.paper.rp='localhost';return v
        other=Paper(p.origin(),'localhost');other.id=self.paper.id
        for f in [*bad,flags(1),flags(4),flags(0),rp,lambda:other.face(self.ask('hello')['ask'])]:p.keep(wrong=[],closed=None);self.ask('login',dict(key=f()),400);self.ask('state',status=401)
        # An answer works once, and only for its own question.
        p.keep(wrong=[],closed=None);v=good();self.ask('login',dict(key=v));self.ask('login',dict(key=v),400);login=good();self.ask('away',dict(on=True,key=login),400);self.assertEqual(self.did_,[])
        self.paper.count=7;self.ask('login',dict(key=good()));self.paper.count=6;p.keep(wrong=[],closed=None);self.ask('login',dict(key=good()),400)
    def test_the_key_alone_is_not_enough_without_the_paired_phone(self):
        self.pair();self.jar.clear();self.ask('login',dict(key=self.paper.face(self.ask('hello')['ask'])),400);self.jar['nxd']='x'*43;self.ask('login',dict(key=self.paper.face(self.ask('hello')['ask'])),400)
    def test_guessing_closes_the_door(self):
        p.new_code()
        for i in range(4):self.ask('pair',dict(code='AAAA AAA'+str(i+2)),400)
        self.ask('pair',dict(code='BBBBBBBB'),400);self.assertTrue(self.ask('hello')['closed']);self.ask('pair',dict(code=p.new_code()),403);self.assertTrue(p.handle(self.s,dict(do='state'))['closed']);p.handle(self.s,dict(do='forget'));self.assertFalse(self.ask('hello')['closed']);self.pair()
    def test_a_code_is_short_lived_and_works_once(self):
        c=p.new_code();a=self.ask('pair',dict(code=c));p._code['end']=0;self.ask('paired',dict(key=self.paper.make(a)),400);c=p.new_code();a=self.ask('pair',dict(code=c));b=self.ask('pair',dict(code=c));self.ask('paired',dict(key=self.paper.make(a)),400);self.ask('paired',dict(key=self.paper.make(b)));self.ask('paired',dict(key=self.paper.make(b)),400)
    def test_the_session_ends(self):
        self.pair();p._session['last']-=p.IDLE+1;self.ask('state',status=401);self.ask('login',dict(key=self.paper.face(self.ask('hello')['ask'])));p._session['start']-=p.LONGEST+1;self.ask('state',status=401)
    def test_too_much_and_nonsense(self):
        self.pair();self.ask('say',dict(text='x'*3001),400);self.ask('say',dict(text=5),400);self.ask('say',raw=b'[1]',status=400);self.ask('say',raw=b'{',status=400);self.ask('say',raw=b'x'*70000,status=413);self.ask('peek',dict(id=[1]),400);self.ask('sound',dict(level='9'),400);self.ask('lock',{},400);self.ask('key',{'for':'login'},400);self.ask('key',{'for':'card','id':None},400)
    def talk(self,text,*answers):
        self.script=__import__('test_brain').Script(*answers);x=patch.object(__import__('models'),'Job',self.script);x.start();self.addCleanup(x.stop);self.ask('say',dict(text=text))
    def test_nyx_answers_and_knows_that_he_is_away(self):
        self.pair();self.talk('how does a servo work','[happy] Like a tiny arm.');self.wait(lambda:len(p._chat)==2);s=self.ask('state');self.assertEqual([(m['who'],m['text']) for m in s['chat']],[('you','how does a servo work'),('nyx','Like a tiny arm.')]);self.assertIn('iPhone',str(self.script.seen[-1][-1]));self.assertEqual(self.ask('state',dict(since=s['last']))['chat'],[]);self.assertTrue(any('order: how does' in str(e) for e in self.log))
        # The desk locks. His conversation on the phone goes on.
        server.leave(self.s,{});self.assertIn('phone',self.s.talks);self.assertNotIn('a',self.s.talks)
    def test_a_card_needs_his_face_for_exactly_this_card(self):
        self.pair();(self.pc.home/'Desktop'/'old.txt').write_text('x');self.talk('that old text thing on my desk annoys me, i never want to see it again',('files',dict(action='delete',path='Desktop/old.txt',text='')),'[calm] Gone.');self.wait(lambda:p.card());c=self.ask('state')['card'];self.assertIn('old.txt',str(c));self.assertTrue(c['here'])
        self.ask('answer',dict(id=c['id'],yes=True),400);self.ask('answer',dict(id='x',yes=True),400);self.ask('answer',dict(id=c['id'],yes=True,key=self.key('open')),400);self.assertTrue(p.card());self.assertTrue((self.pc.home/'Desktop'/'old.txt').exists())
        self.ask('answer',dict(id=c['id'],yes=True,key=self.key('card',id=c['id'])));self.wait(lambda:p._chat[-1]['text']=='Gone.');self.assertIsNone(p.card())
    def test_a_simple_order_goes_the_same_way(self):
        self.pair();(self.pc.home/'Desktop'/'old.txt').write_text('x');self.ask('say',dict(text='delete old.txt'));self.wait(lambda:p.card());c=p.card();self.assertTrue((self.pc.home/'Desktop'/'old.txt').exists());self.ask('answer',dict(id=c['id'],yes=True,key=self.key('card',id=c['id'])));self.wait(lambda:'Trash' in p._chat[-1]['text']);self.assertFalse((self.pc.home/'Desktop'/'old.txt').exists())
    def test_no_is_no(self):
        self.pair();(self.pc.home/'Desktop'/'old.txt').write_text('x');self.talk('that old text thing on my desk annoys me, i never want to see it again',('files',dict(action='delete',path='Desktop/old.txt',text='')),'[calm] Okay, I did not touch it.');self.wait(lambda:p.card());self.ask('answer',dict(id=p.card()['id'],yes=False));self.wait(lambda:p._chat[-1]['text']=='Okay, I did not touch it.');self.assertTrue((self.pc.home/'Desktop'/'old.txt').exists())
    def test_some_cards_are_only_for_the_desk_and_nothing_is_allowed_for_good(self):
        self.pair()
        with patch.object(self.s,'pending',dict(id='z',tab='phone',kind='service',title='Stop a service?')):
            self.assertFalse(self.ask('state')['card']['here']);self.ask('answer',dict(id='z',yes=True,key=self.key('card',id='z')),400)
        with patch.object(self.s,'pending',dict(id='y',tab='a',kind='files',title='A card of the desk')):self.assertIsNone(self.ask('state')['card']);self.ask('answer',dict(id='y',yes=False),400)
        with patch.object(trust,'allowed',lambda:['files']),patch.object(trust,'job',lambda *a:'files'),patch.object(server.run,'carry_out',lambda *a:dict(message='done')):
            f=self.pc.home/'Desktop'/'a.txt';f.write_text('x');v=('delete',str(f),'')
            self.assertIn('pending',self.s.review('files',v,self.s.version,tab='phone'))
    def test_files_have_numbers_and_private_ones_stay(self):
        self.pair();base=explorer.storage()/'Desktop';base.mkdir(parents=True,exist_ok=True);(base/'gripper.ino').write_text('void setup(){}');(base/'my passwords.txt').write_text('x');(base/'.env').write_text('x');(self.pc.home/'Desktop'/'secret plan.txt').write_text('x')
        l=self.ask('files')['files'];self.assertEqual([f['name'] for f in l],['gripper.ino']);self.assertNotIn(str(self.pc.home),str(l));self.assertIn('setup',self.ask('peek',dict(id=l[0]['id']))['text']);self.assertEqual(self.ask('',path='/file/'+l[0]['id'],method='GET'),b'void setup(){}');self.assertIn('attachment',self.head.headers['Content-Disposition'])
        for bad in ('../../x','x'*16,'%2e%2e'):self.ask('',path='/file/'+bad,method='GET',status=404)
        self.assertEqual(self.ask('',path='/up?name=..%2F..%2Fevil%3A.txt',raw=b'hello')['name'],'evil_.txt');f=explorer.storage()/'Downloads'/'evil_.txt';self.assertEqual(f.read_bytes(),b'hello');self.assertEqual(self.ask('',path='/up?name=evil%3A.txt',raw=b'again')['name'],'evil_ (2).txt');self.ask('',path='/up?name=..',raw=b'x',status=413)
        if os.name=='nt':self.assertIn('ZoneId=3',Path(str(f)+':Zone.Identifier').read_text())
    def test_the_laptop(self):
        self.pair();door.who='owner';self.ask('lock',dict(what='nexus'));self.assertEqual(door.who,'locked');self.ask('open',{},400);self.assertEqual(door.who,'locked');self.ask('open',dict(key=self.key('open')));self.assertEqual(door.who,'owner')
        self.ask('away',dict(on=True),400);self.assertNotIn('away',self.did_);self.ask('away',dict(on=True,key=self.key('away')));self.assertEqual((door.who,self.did_[-1]),('locked','away'));self.ask('lock',dict(what='windows'));self.assertEqual(self.did_[-1],'lock')
        self.locked=True;door.who='locked';self.ask('open',dict(key=self.key('open')),400);self.assertEqual(door.who,'locked')
        # Ending Away mode from outside never leaves an open laptop behind.
        self.did_.clear()
        with patch.object(away,'on',lambda:True):self.ask('away',dict(on=False))
        self.assertEqual(self.did_,['stop','lock'])
    def test_no_secret_ever_reaches_the_page(self):
        self.pair();self.talk('hello','[calm] Hi.');self.wait(lambda:len(p._chat)==2);self.ask('state');self.ask('files');self.assertNotIn(p.kept()['device'].encode(),self.seen);self.assertNotIn(p.kept()['key']['x'].encode(),self.seen);self.assertNotIn(self.jar['nxs'].encode(),self.seen)
    def test_the_desk_operation_is_closed_while_locked(self):
        door.who='locked'
        with self.assertRaisesRegex(ValueError,'locked'):self.s.dispatch('phone',dict(do='code'))
class Guard(unittest.TestCase):
    def test_which_keys_leave_nexus(self):
        for key,alt,ctrl,shift in ((0x5B,0,0,0),(0x09,1,0,0),(0x73,1,0,0),(0x1B,0,1,0),(0x1B,0,1,1),(0x4E,0,1,0),(0x54,0,1,0),(0x7B,0,0,0),(0x20,1,0,0)):self.assertTrue(away.leaves(key,bool(alt),bool(ctrl),bool(shift)),hex(key))
        for key in (0x41,0x0D,0x09,0x20,0x1B,0x25,0x10):self.assertFalse(away.leaves(key,False,False,False),hex(key))
    def test_which_windows_may_be_touched(self):
        with patch.object(away.panels,'marker','NEXUS // Command [1]'):
            self.assertTrue(away.trusted('NEXUS // Command [1]','msedge.exe'));self.assertTrue(away.trusted('Windows Security','CredentialUIBroker.exe'))
            for title,program in (('NEXUS','msedge.exe'),('Inbox','chrome.exe'),('',''),('Program Manager','explorer.exe'),('Task Manager','Taskmgr.exe')):self.assertFalse(away.trusted(title,program))
        with patch.object(away.panels,'marker',''):self.assertFalse(away.trusted('anything','x.exe'))
class Key(unittest.TestCase):
    def test_broken_cbor_never_hangs(self):
        for raw in (b'',b'\xff',b'\x5f',b'\x9b'+b'\xff'*8,b'\xa1',b'\xbf',b'\x81'*50,b'\x58\xff\x00',b'\x1b'):
            with self.assertRaises((ValueError,IndexError)):k.cbor(raw)
if __name__=='__main__':unittest.main()
