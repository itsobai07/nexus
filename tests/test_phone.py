"""The phone server, attacked from every side. The iPhone is made of paper here: a key of its own that signs like Face ID does."""
import ctypes,hashlib,http.client,json,os,socket,ssl,threading,time,unittest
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
        for head in (dict(Origin='https://evil.example'),dict(Origin=None),dict(Origin='null'),dict(Host='evil.example'),dict(Host='evil.example',X_Forwarded_Host=p.LOCAL)):self.ask('state',status=403,**head)
        self.ask('',path='/',method='GET',status=403,Sec_Fetch_Site='cross-site');page=self.ask('',path='/',method='GET');self.assertIn(b'NEXUS',page);csp=self.head.headers['Content-Security-Policy'];self.assertIn("script-src 'self'",csp);self.assertNotIn('unsafe',csp);self.assertNotIn(b'style="',page);self.assertNotIn(b' onclick',page)
        for path in ('/server.py','/../phone.py','/desk.html','/desk','/phone.json','//etc/passwd'):self.ask('',path=path,method='GET',status=404)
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
        self.pair();asks=[self.ask('hello')['ask'] for _ in range(8)];self.jar.clear();self.ask('login',dict(key=self.paper.face(asks.pop())),400);self.jar['nxd']='x'*43
        # Anybody in the Wi-Fi can knock: no question for him, and he can not lock the real phone out.
        while asks:self.ask('login',dict(key=self.paper.face(asks.pop())),400)
        h=self.ask('hello');self.assertEqual((h['paired'],h['closed'],'ask' in h),(True,False,False));self.assertFalse(p.kept().get('wrong'))
    def test_guessing_closes_the_door(self):
        p.new_code()
        for i in range(4):self.ask('pair',dict(code='AAAA AAA'+str(i+2)),400)
        self.ask('pair',dict(code='BBBBBBBB'),400);self.assertTrue(self.ask('hello')['closed']);self.ask('pair',dict(code=p.new_code()),403);self.assertTrue(p.handle(self.s,dict(do='state'))['closed']);p.handle(self.s,dict(do='forget'));self.assertFalse(self.ask('hello')['closed']);self.pair()
    def test_a_code_is_short_lived_and_works_once(self):
        c=p.new_code();a=self.ask('pair',dict(code=c));p._code['end']=0;self.ask('paired',dict(key=self.paper.make(a)),400);c=p.new_code();a=self.ask('pair',dict(code=c));b=self.ask('pair',dict(code=c));self.ask('paired',dict(key=self.paper.make(a)),400);self.ask('paired',dict(key=self.paper.make(b)));self.ask('paired',dict(key=self.paper.make(b)),400)
    def test_his_voice_comes_small_and_silence_has_a_reason(self):
        import errors,spoken
        self.pair();asked=[]
        def fish(text,own=False,kind='pcm'):asked.append(kind);yield b'ID3';yield b'sound'
        with patch.object(nyx,'fish',fish),patch.object(spoken,'saved',lambda t:None):self.assertEqual(self.ask('voice',dict(text='A new line.')),b'ID3sound')
        self.assertEqual((asked,self.head.headers['Content-Type']),(['mp3'],'audio/mpeg'))
        with patch.object(spoken,'saved',lambda t:b'\1\2'*50):self.assertEqual(self.ask('voice',dict(text='Known.'))[:4],b'RIFF')
        def quiet(text,own=False,kind='pcm'):raise nyx.SpeechError('limit');yield b''
        with patch.object(nyx,'fish',quiet),patch.object(errors,'record') as log,patch.object(spoken,'saved',lambda t:None):self.assertIn('busy',self.ask('voice',dict(text='Another.'),503)['error']);self.assertIn('limit',str(log.call_args))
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
    def test_a_screenshot_stands_in_the_chat_and_opens_inside_the_page(self):
        self.pair();self.talk('show me what is on my screen right now bro',('do',dict(sentence='take a screenshot')),'[happy] Here it is.');self.wait(lambda:p._chat[-1]['who']=='nyx');m=self.ask('state')['chat'][-1];self.assertEqual([(f['name'][-4:],set(f)) for f in m['files']],[('.png',{'id','name','where','size','at'})]);self.assertNotIn(str(self.pc.home),str(m));self.assertIn('do not copy',str(self.script.seen[-1]))
        self.assertEqual(self.ask('',path='/see/'+m['files'][0]['id'],method='GET'),b'x');self.assertEqual((self.head.headers['Content-Type'],self.head.headers['Content-Disposition']),('image/png','inline'))
        # Only pictures are shown like that. A page or a script never runs here.
        base=explorer.storage()/'Desktop';base.mkdir(parents=True,exist_ok=True);(base/'a.html').write_text('<script>1</script>');(base/'b.svg').write_text('<svg/>')
        others=[f for f in self.ask('files')['files'] if f['name'][-4:]!='.png'];self.assertEqual(len(others),2)
        for f in others:self.ask('',path='/see/'+f['id'],method='GET',status=404)
        self.ask('bye');self.ask('',path='/see/'+m['files'][0]['id'],method='GET',status=403)
    def test_watching_the_laptop(self):
        import screen
        self.ask('',path='/live',method='GET',status=403);self.pair();shots=[]
        with patch.object(screen,'jpeg',lambda wide,part,q:shots.append(part) or (b'\xff\xd8picture',2560,1600)):
            self.assertEqual(self.ask('',path='/live',method='GET'),b'\xff\xd8picture');mark=self.head.headers['X-Mark'];self.ask('',path='/live?was='+mark+'&l=.2&t=.2&r=.6&b=.6',method='GET',status=204);self.assertEqual(shots,[(0,0,1,1),(.2,.2,.6,.6)])
            for odd in ('l=x','l=.9&r=.1','l=-5&r=99'):self.ask('',path='/live?'+odd,method='GET');self.assertEqual(shots[-1],(0,0,1,1),odd)
            self.locked=True;self.assertIn('Windows is locked',self.ask('',path='/live',method='GET',status=409)['error']);self.ask('',path='/live?of=web',method='GET',status=409)
    def test_his_finger_needs_his_face_and_ends_by_itself(self):
        import control
        self.pair();p._hand[0]=0;sent=[];x=patch.object(control,'_send',lambda *a:sent.append(len(a)));x.start();self.addCleanup(x.stop);self.addCleanup(p._hand.__setitem__,0,0)
        for op,b in (('touch',dict(x=.5,y=.5,kind='tap')),('press',dict(text='hi')),('press',dict(key='enter'))):self.ask(op,b,400)
        self.ask('hand',dict(on=True),400);self.ask('hand',dict(on=True,key=self.key('open')),400);self.assertEqual(sent,[]);self.ask('hand',dict(on=True,key=self.key('hand')));self.assertTrue(self.ask('state')['hand'])
        with patch.object(p.ctypes,'windll',type('W',(),dict(user32=type('U',(),dict(SetThreadDpiAwarenessContext=lambda *a:1,SetCursorPos=lambda *a:1,GetSystemMetrics=lambda *a:100))()))()) if os.name!='nt' else patch('ctypes.windll.user32.SetCursorPos',lambda *a:1):self.ask('touch',dict(x=.5,y=.5,kind='tap'))
        self.ask('press',dict(text='Hi \u2713'));self.ask('press',dict(key='enter'));self.assertGreaterEqual(len(sent),6)
        for bad in (dict(x=2,y=0,kind='tap'),dict(x='1',y=0,kind='tap'),dict(x=.1,y=.1,kind='format')):self.ask('touch',bad,400)
        for bad in (dict(key='win'),dict(text=''),dict(text='a\x1bb'),dict(text='x'*2001),{}):self.ask('press',bad,400)
        # The mousepad: only sane numbers, and what the finger did.
        seen=[]
        with patch.object(p.ctypes.windll.user32,'GetCursorPos',lambda a:a.__setitem__(slice(0,2),[100,100]) or 1),patch.object(control,'_send',lambda *a:seen.extend((i.u.mouse.flags,ctypes.c_int32(i.u.mouse.data).value) for i in a) or True):
            r=self.ask('mouse',dict(x=10,y=-5));self.assertTrue(0<r['x']<1 and 0<r['y']<1);self.ask('mouse',dict(w=-240));self.ask('mouse',dict(do='right'));self.ask('mouse',dict(do='down'));self.ask('mouse',dict(do='up'));self.ask('mouse',dict(do='up'))
            self.assertEqual(seen,[(0xC001,0),(0x800,-240),(8,0),(16,0),(2,0),(4,0)]);seen.clear()
            # The phone is gone while it held the button: it lets go by itself.
            self.ask('mouse',dict(do='down'));p._held[0]=time.monotonic()-1;self.wait(lambda:len(seen)==2);self.assertEqual(seen[1],(4,0))
        for bad in (dict(x='1'),dict(x=9e9),dict(do='format'),dict(w=True)):self.ask('mouse',bad,400)
        self.locked=True;self.ask('press',dict(text='1234'),400);self.ask('mouse',dict(x=1),400);self.locked=False
        # Going out and coming in again: the finger is asked for its face again.
        self.ask('bye');self.ask('login',dict(key=self.paper.face(self.ask('hello')['ask'])));self.assertFalse(self.ask('state')['hand']);self.ask('mouse',dict(x=1),400)
        self.ask('hand',dict(on=True,key=self.key('hand')));p._hand[0]=time.monotonic()-1;self.ask('press',dict(text='hi'),400)
    def test_files_go_both_ways_without_an_app(self):
        import share
        self.pair();f=explorer.storage()/'Desktop'/'Plan.pdf';f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b'x'*50)
        self.assertEqual(share.state()['devices'][0]['name'],'iPhone');m=share.send('nexus-phone',[str(f)]);self.assertEqual(m['state'],'done');c=self.ask('state')['chat'][-1];self.assertEqual((c['who'],c['files'][0]['name']),('drop','Plan.pdf'));self.assertEqual(self.ask('',path='/file/'+c['files'][0]['id'],method='GET'),b'x'*50)
        for said in ('my iphone','phone','iPhone'):self.assertEqual(share.chosen(said)['id'],'nexus-phone',said)
        # A photo beside a sentence: NYX hears where it lies, and the chat shows it once.
        v=self.ask('',path='/up?name=IMG.jpg&to=nyx',raw=b'jpg');self.assertEqual(len(self.ask('state')['chat']),1)
        self.script=__import__('test_brain').Script('[calm] A servo.');x=patch.object(__import__('models'),'Job',self.script);x.start();self.addCleanup(x.stop);self.ask('say',dict(text='bro what is that thing there',files=[v['id'],'nonsense'*2]),400);self.ask('say',dict(text='bro what is that thing there',files=[v['id']]));self.wait(lambda:p._chat[-1]['text']=='A servo.');self.assertIn('NEXUS/Downloads/IMG.jpg',str(self.script.seen[-1]));self.assertEqual(self.ask('state')['chat'][-2]['files'][0]['name'],'IMG.jpg')
        p.handle(self.s,dict(do='forget'));self.assertIsNone(share.own());self.assertRaises(ValueError,p.drop,[f])
    def test_an_old_file_behind_sixty_new_ones_still_arrives(self):
        self.pair();base=explorer.storage()/'Desktop';base.mkdir(parents=True,exist_ok=True);old=base/'Old.pdf';old.write_bytes(b'old');os.utime(old,(1,1))
        for n in range(70):(base/f'n{n}.txt').write_text('x')
        self.assertEqual(len(p.drop([old])),1);f=self.ask('state')['chat'][-1]['files'][0];self.assertEqual((f['name'],self.ask('',path='/file/'+f['id'],method='GET')),('Old.pdf',b'old'))
        away_=self.pc.home/'other.bin';away_.write_bytes(b'z');self.assertEqual(len(p.drop([away_])),1)
    def test_the_guard_of_the_wifi_is_a_button_on_the_phone(self):
        import wifiguard
        self.ask('wifi',dict(on=True),401);self.pair();did=[]
        with patch.object(wifiguard,'switch',lambda on:did.append(on) or dict(on=on)):self.ask('wifi',dict(on=True));self.ask('wifi',dict(on=False));self.ask('wifi',dict(on=1),400)
        self.assertEqual(did,[True,False]);self.assertFalse(self.ask('state')['guard']['on'])
    def test_the_page_holds_no_download_link(self):
        # On a Home Screen page an iPhone opens such a link without a way back.
        import re
        text=(Path(p.__file__).parent/'web'/'phone'/'phone.js').read_text(encoding='utf8');self.assertFalse(re.findall(r"href\s*=\s*'/(?:file|see)/",text));self.assertIn('navigator.share',text)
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
class Cage(unittest.TestCase):
    """The lock of NEXUS nobody gets past. No real hook, no real lock: a pretend guard notes what it would do."""
    def setUp(self):
        self.row=dict(hw=1,active=True);self.locked=False;self.alarms=[];self.covered=[];self.busy=False;test=self
        class G:
            def __init__(s,**k):s.how=k;s.ready=threading.Event();s.ready.set();s.ok=True;s.over=False
            def start(s):pass
            def alarm(s):test.alarms.append(1);away.let_out('touched')
            def end(s):s.over=True
        for x in (patch.object(away,'live',True),patch.object(away.tasks,'win',True),patch.object(away,'Guard',G),patch.object(away,'helper',lambda:type('H',(),dict(poll=lambda s:None,kill=lambda s:None))()),patch.object(away,'windows_locked',lambda:self.locked),patch.object(away.panels,'panel',lambda rows:self.row),patch.object(away.tasks,'apps',lambda:[]),patch.object(away,'cover',self.covered.append),patch.object(away,'logging_in',lambda:False),patch.object(away,'wanted',lambda:True),patch.object(journal,'add',lambda **k:None)):x.start();self.addCleanup(x.stop)
        self.was=door.who;self.addCleanup(lambda:(setattr(door,'who',self.was),away.let_out()));door.who='locked';wait=threading.Event.wait;x=patch.object(threading.Event,'wait',lambda e,s=None:wait(e,.01 if s==1 else s));x.start();self.addCleanup(x.stop)
    def until(self,f):
        end=time.monotonic()+3
        while not f() and time.monotonic()<end:time.sleep(.01)
        self.assertTrue(f())
    def test_it_stays_shut_until_he_opens_nexus(self):
        self.assertTrue(away.close_in(lambda:self.busy));self.assertTrue(away.caged());self.assertTrue(away._cage['guard'].how['soft']);guard=away._cage['guard']
        with self.assertRaisesRegex(ValueError,'locked'):door.leave_nexus()
        with self.assertRaisesRegex(ValueError,'locked'):door.toggle()
        time.sleep(.1);self.assertEqual((self.alarms,away.caged()),([],True));door.who='owner';self.until(lambda:not away.caged());self.assertTrue(guard.over);self.assertEqual(self.alarms,[])
    def test_whoever_gets_past_it_meets_the_lock_of_windows(self):
        away.close_in(lambda:self.busy);self.row=dict(hw=1,active=False);self.until(lambda:self.alarms);self.assertGreaterEqual(len(self.covered),3)
        # Its window is gone: nothing covers Windows any more.
        self.alarms.clear();self.row=dict(hw=1,active=True);away.close_in(lambda:self.busy);self.row=None;self.until(lambda:self.alarms)
    def test_a_frozen_page_never_shuts_him_out(self):
        with patch.object(away,'FROZEN',8):
            away.close_in(lambda:self.busy)
            for _ in range(20):away.sign();time.sleep(.01)
            self.assertEqual((self.alarms,away.caged()),([],True));self.until(lambda:self.alarms);self.assertFalse(away.caged())
            # Behind the lock of Windows nothing has to answer.
            self.alarms.clear();self.locked=False;away.close_in(lambda:self.busy);self.locked=True;time.sleep(.25);self.assertEqual(self.alarms,[])
    def test_the_first_lock_after_the_start_closes_by_itself_but_only_once(self):
        with patch.object(away,'begun',False):
            row,self.row=self.row,None;away.sign();self.assertFalse(away.caged());self.row=row;away.sign();self.assertTrue(away.caged())
            # He opened Windows with his PIN after an alarm: NEXUS does not shut him in again.
            away.let_out();away.sign();self.assertFalse(away.caged())
        with patch.object(away,'begun',False):door.who='owner';away.sign();door.who='locked';away.sign();self.assertFalse(away.caged())
    def test_nyx_may_work_for_the_phone_and_a_locked_windows_is_fine(self):
        self.busy=True;self.row=dict(hw=1,active=False);away.close_in(lambda:self.busy);time.sleep(.15);self.assertEqual(self.alarms,[]);self.busy=False;self.locked=True;time.sleep(.15);self.assertEqual(self.alarms,[]);self.assertTrue(away.caged())
    def test_it_never_starts_in_a_test_or_when_he_does_not_want_it(self):
        for name,value in (('live',False),('wanted',lambda:False)):
            with patch.object(away,name,value):self.assertFalse(away.close_in())
        door.who='owner';self.assertFalse(away.close_in());self.assertFalse(away.caged())
class Lane(unittest.TestCase):
    """The fast lane hands out addresses itself. On 28 December the iPhone waited forever, because Windows did not."""
    MAC=b'\x86\x03\x6f\x2b\x67\x18'
    def ask(self,kind,wants='',server='',mac=MAC,extra=b''):
        d=bytearray(240);d[0:3]=b'\1\1\6';d[4:8]=b'abcd';d[28:34]=mac;d[236:240]=b'\x63\x82\x53\x63';o=bytes([53,1,kind])
        for n,ip in ((50,wants),(54,server)):o+=bytes([n,4])+socket.inet_aton(ip) if ip else b''
        return bytes(d)+o+extra+b'\xff'
    def read(self,r):return r[242],socket.inet_ntoa(r[16:20])
    def test_the_iphone_gets_an_address_and_keeps_it(self):
        import fastlane as f
        for mine,base,mask in (('169.254.251.209','169.254.251.','255.255.0.0'),('192.168.137.1','192.168.137.','255.255.255.0')):
            g={};r=f.answer(self.ask(1),mine,g);self.assertEqual((self.read(r),r[4:8],r[28:34]),((2,base+'2'),b'abcd',self.MAC))
            r=f.answer(self.ask(3,base+'2',mine),mine,g);self.assertEqual(self.read(r),(5,base+'2'));self.assertIn(bytes([1,4])+socket.inet_aton(mask),r)
            # No router and no DNS: the iPhone keeps its own internet.
            i,seen=240,[]
            while r[i]!=255:seen.append(r[i]);i+=2+r[i+1]
            self.assertEqual(sorted(seen),[1,51,53,54]);self.assertEqual(self.read(f.answer(self.ask(1,mac=b'second'),mine,g))[1],base+'3')
            # It still wants its address from home: no, ask again. And what another server offered is not ours to answer.
            self.assertEqual(self.read(f.answer(self.ask(3,'192.168.1.20'),mine,g)),(6,'0.0.0.0'));self.assertIsNone(f.answer(self.ask(3,base+'2','10.0.0.1'),mine,g))
    def test_broken_questions_are_ignored(self):
        import fastlane as f
        for d in (b'',b'x'*239,bytes(300),self.ask(1)[:-1],self.ask(9),self.ask(1,extra=b'\x0c'),self.ask(1,extra=b'\x0c\xffab')):
            r=f.answer(d,'192.168.137.1',{});self.assertTrue(r is None or r[242]==2)
        # Who is gone for an hour frees the number, who took it keeps it.
        g={};f.answer(self.ask(1,mac=b'gone__'),'192.168.137.1',g);f.answer(self.ask(3,'192.168.137.2',mac=b'gone__'),'192.168.137.1',g)
        self.assertGreater(g[b'gone__'][1],time.monotonic()+3000);g[b'gone__']=(2,time.monotonic()-1);self.assertEqual(self.read(f.answer(self.ask(1),'192.168.137.1',g)),(2,'192.168.137.2'))
        g={};[f.answer(self.ask(1,mac=n.to_bytes(6,'big')),'192.168.137.1',g) for n in range(300)];self.assertLess(len(g),60);self.assertEqual(len(set(g.values())),len(g))
    def test_only_devices_in_the_lane_come_in(self):
        import fastlane as f
        with patch.object(f,'_seen',[0,dict(on=True,clients=0,ip='169.254.251.209')]),patch.object(p,'network',lambda:()):
            self.assertTrue(p.at_home('169.254.251.209','169.254.251.2'))
            for mine,theirs in (('169.254.83.107','169.254.251.2'),('169.254.251.209','169.254.251.209'),('169.254.251.209','192.168.1.5'),('169.254.251.209','8.8.8.8'),('169.254.251.209','x')):self.assertFalse(p.at_home(mine,theirs),(mine,theirs))
            f._seen[1]['on']=False;self.assertFalse(p.at_home('169.254.251.209','169.254.251.2'))
    def test_the_door_opens_and_closes_with_the_switch(self):
        import fastlane as f
        made=[]
        class S:
            def __init__(s,*a):s.open=True;s.sent=[];s.q=[self.ask(1)];made.append(s)
            def setsockopt(s,*a):pass
            def bind(s,at):s.at=at
            def recvfrom(s,n):
                if s.q:return s.q.pop(),('0.0.0.0',68)
                time.sleep(.01);raise OSError
            def sendto(s,d,to):s.sent.append((d,to))
            def close(s):s.open=False
        with patch.object(f.socket,'socket',S),patch.object(f,'_desk',[None,'']):
            f.hand_out('169.254.251.209');f.hand_out('169.254.251.209');end=time.monotonic()+3
            while not made[0].sent and time.monotonic()<end:time.sleep(.01)
            self.assertEqual((len(made),made[0].at,made[0].sent[0][1],len(f._given)),(1,('169.254.251.209',67),('255.255.255.255',68),1));f.hand_out('');self.assertEqual((made[0].open,f._given),(False,{}))
class Key(unittest.TestCase):
    def test_broken_cbor_never_hangs(self):
        for raw in (b'',b'\xff',b'\x5f',b'\x9b'+b'\xff'*8,b'\xa1',b'\xbf',b'\x81'*50,b'\x58\xff\x00',b'\x1b'):
            with self.assertRaises((ValueError,IndexError)):k.cbor(raw)
class Wifi(Base):
    """The real door: with NEXUS's certificate, in the home network only."""
    def setUp(self):
        super().setUp();self.routes=[('127.0.0.1','127.0.0.1')];self.mac='aa'
        for x in (patch.object(p,'LOCAL',None),patch.object(p,'_server',None),patch.object(p,'_code',None),patch.object(p,'network',lambda:tuple((ip,self.mac) for ip,_ in self.routes)),patch.object(p.socket,'gethostname',lambda:'Laptop-1'),patch.object(journal,'add',lambda **e:None)):x.start();self.addCleanup(x.stop)
        p.s_[0]=self.s;p.connect();p.run_server(0);self.port=p._server.server_address[1];p.keep(host=f'laptop-1.local:{self.port}');server_=p._server;self.addCleanup(lambda:(server_.shutdown(),server_.server_close()))
    def line(self):s=socket.socket();s.settimeout(5);s.connect(('127.0.0.1',self.port));return s
    def hello(self,host=None,trusted=True):
        c=ssl.create_default_context(cadata=(p.papers()/'nexus.crt').read_bytes()) if trusted else ssl.create_default_context();h=http.client.HTTPSConnection('laptop-1.local',self.port,timeout=5)
        h.sock=c.wrap_socket(self.line(),server_hostname='laptop-1.local');h.request('POST','/api/hello',b'{}',{'Host':host or p.host(),'Origin':p.origin()});r=h.getresponse();b=r.read();h.close();return r.status,b
    def plain(self):
        with self.line() as h:
            h.sendall(b'GET / HTTP/1.1\r\nHost: x\r\n\r\n');out=b''
            try:
                while piece:=h.recv(65536):out+=piece
            except OSError:pass
            return out
    def test_a_phone_that_trusts_nexus_comes_in(self):
        self.assertEqual(self.hello()[0],200);self.assertEqual(self.hello(host='evil.example')[0],403)
        with self.assertRaises(ssl.SSLCertVerificationError):self.hello(trusted=False)
    def test_nobody_gets_in_from_another_network(self):
        self.mac='bb'
        with self.assertRaises(OSError):self.hello()
        self.assertTrue(p.facts()['elsewhere']);self.mac='aa';self.routes=[('192.168.1.5','192.168.1.1')]
        with self.assertRaises(OSError):self.hello()
        self.routes=[]
        with self.assertRaises(OSError):self.hello()
        self.assertFalse(p.at_home('127.0.0.1','8.8.8.8'))
    def test_the_plain_door_gives_only_the_root_and_only_while_pairing(self):
        self.assertEqual(self.plain(),b'');r=p.handle(self.s,dict(do='code'));self.assertEqual(r['root'],'http://'+p.host());out=self.plain();self.assertTrue(out.endswith((p.papers()/'nexus.crt').read_bytes()));self.assertNotIn(b'PRIVATE',out);p._code['end']=0;self.assertEqual(self.plain(),b'')
    def test_the_certificate_stays_and_a_new_one_means_pairing_again(self):
        was=(p.papers()/'nexus.crt').read_bytes();p.connect();self.assertEqual((p.papers()/'nexus.crt').read_bytes(),was)
        p.keep(key=dict(id='x'),device='y',host='old-name.local:47811');p.connect();self.assertIsNone(p.kept().get('key'))      # a new name needs a new key
        p.keep(key=dict(id='x'),device='y');p.connect();self.assertTrue(p.kept().get('key'))
        (p.papers()/'nexus.pem').unlink();p.connect();self.assertNotEqual((p.papers()/'nexus.crt').read_bytes(),was);self.assertIsNone(p.kept().get('key'))
    def test_no_network_no_switch(self):
        self.routes=[]
        with self.assertRaisesRegex(ValueError,'home network'):p.connect()
    def test_a_crowd_does_not_fill_the_laptop(self):
        lines=[self.line() for _ in range(60)]
        end=time.monotonic()+5
        while p._server.seats._value and time.monotonic()<end:time.sleep(.01)
        self.assertEqual(p._server.seats._value,0);[l.close() for l in lines];end=time.monotonic()+5
        while p._server.seats._value<40 and time.monotonic()<end:time.sleep(.01)
        self.assertEqual(self.hello()[0],200)
if __name__=='__main__':unittest.main()
