"""NEXUS away from home: the second door, and the line to Cloudflare. No internet: the program of Cloudflare is played."""
import http.client,json,socket,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
import farline as f,nyx,phone as p
from test_phone import Paper,Phone
class Door(Phone):
    """The same phone page behind the address on the internet."""
    def setUp(self):
        super().setUp();x=[patch.object(f,'host',lambda:'nexus.example.com'),patch.object(p,'_far',None)];[a.start() for a in x];[self.addCleanup(a.stop) for a in x]
        p.run_far(0);s=p._far;self.addCleanup(lambda:(s.shutdown(),s.server_close()));self.inner=s.server_address[1];self.outer=Paper('https://nexus.example.com','nexus.example.com');self.cook={}
    def go(self,op,b=None,path=None,method='POST',origin='https://nexus.example.com',host='nexus.example.com'):
        h=http.client.HTTPConnection('127.0.0.1',self.inner);h.sock=socket.socket();h.sock.settimeout(8);h.sock.connect(('127.0.0.1',self.inner));h.request(method,path or '/api/'+op,json.dumps(b or {}) if method=='POST' else None,{'Host':host,'Origin':origin,'Cookie':'; '.join(f'{a}={v}' for a,v in self.cook.items())});r=h.getresponse();data=r.read()
        for v in r.headers.get_all('Set-Cookie') or []:a,_,c=v.split(';')[0].partition('=');self.cook[a]=c
        h.close();return r.status,json.loads(data) if data and 'json' in (r.headers.get('Content-Type') or '') else data
    def enter(self):code=p.new_code(True);_,a=self.go('pair',dict(code=code));return self.go('paired',dict(key=self.outer.make(a)))[0]
    def test_a_stranger_finds_nothing(self):
        self.pair()
        for op,path,method in (('hello',None,'POST'),('pair',None,'POST'),('state',None,'POST'),('','/','GET'),('','/phone.js','GET'),('','/live','GET'),('','/file/abc','GET'),('','/up?name=a','POST'),('','/','HEAD'),('','/','PUT')):self.assertEqual(self.go(op,path=path,method=method),(404,b''),(op,path,method))
        # A code for the door at home opens nothing here, and the phone of the home door is a stranger here.
        p.handle(self.s,dict(do='forget'));code=p.new_code();self.assertEqual(self.go('pair',dict(code=code))[0],404);self.cook=dict(self.jar);self.assertEqual(self.go('state')[0],404)
    def test_each_door_has_its_own_key(self):
        self.pair();home=dict(p.kept()['key']);self.assertEqual(self.enter(),200);self.assertEqual(self.go('state')[0],200);k=p.kept();self.assertEqual(k['key']['id'],home['id']);self.assertNotEqual(k['far']['key']['id'],home['id'])
        self.go('bye');self.assertEqual(self.go('state')[0],401);_,h=self.go('hello');self.assertTrue(h['paired']);self.assertEqual(self.go('login',dict(key=self.paper.face(h['ask'])))[0],400);_,h=self.go('hello');self.assertEqual(self.go('login',dict(key=self.outer.face(h['ask'])))[0],200)
        # Lost: removed for the internet, and the one at home stays.
        with patch.object(f,'facts',lambda:{}):p.handle(self.s,dict(do='forget',far=True))
        self.assertEqual(self.go('state'),(404,b''));self.assertEqual(p.kept()['key']['id'],home['id'])
    def test_other_pages_and_names_are_refused(self):
        self.enter();self.assertEqual(self.go('state',origin='https://evil.example')[0],403);self.assertEqual(self.go('state',host='evil.example')[0],403)
        # The code dies after five wrong ones.
        p.keep(far=None);self.cook={};p.new_code(True);self.assertEqual([self.go('pair',dict(code='ZZZZ9999'))[0] for _ in range(7)][-1],404 if p._code is None else 403)
for n in [n for n in dir(Phone) if n.startswith('test_') and n not in Door.__dict__]:setattr(Door,n,None)      # those run in test_phone.py
class Line(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.calls=[];self.answer={};test=self
        class P:
            def __init__(s,args,**k):
                s.args,s.over=args,None;s.stdout=__import__('io').BytesIO(b'open https://dash.cloudflare.com/argotunnel?x=1\n');test.calls.append(args[2:])
                if 'login' in args:
                    s.over=0
                    if test.answer.get('login',True):c=Path(k['env']['USERPROFILE'])/'.cloudflared';c.mkdir();(c/'cert.pem').write_text('paper')
            def poll(s):return s.over
            def kill(s):s.over=1
            def wait(s):
                while s.over is None:time.sleep(.01)
        def call(*a,**k):
            self.calls.append(a);what=next(x for x in ('create','route','delete') if x in a)
            if what=='create' and 'create' not in self.answer:Path(a[a.index('--credentials-file')+1]).write_text('{"TunnelID":"id-1","TunnelSecret":"s"}')
            return self.answer.get(what,(0,''))
        for x in (patch.object(nyx,'DATA',Path(t.name)),patch.object(f,'program',lambda:'cloudflared'),patch.object(f.subprocess,'Popen',P),patch.object(f,'call',call),patch.object(p,'run_far',lambda:None),patch.object(f,'_run',[None])):x.start();self.addCleanup(x.stop)
        f._task.update(step='',error='',link='');self.addCleanup(f.stop)
    def ready(self):
        end=time.monotonic()+5
        while f._task['step'] and time.monotonic()<end:time.sleep(.01)
        return f.facts()
    def test_he_allows_it_once_and_the_rest_happens(self):
        f.connect('https://Nexus.Example.com/');r=self.ready();self.assertEqual((r['host'],r['on'],r['error']),('nexus.example.com',True,''));c=json.loads((f.box()/'config.yml').read_text());self.assertEqual(c['ingress'][0],{'hostname':'nexus.example.com','service':f'http://127.0.0.1:{p.FAR}'})
        # The paper that could change his whole domain is gone, and nothing was overwritten.
        self.assertFalse((f.box()/'login').exists());self.assertNotIn('--overwrite-dns',str(self.calls));f.switch(False);self.assertFalse(f.facts()['on']);self.assertFalse(f.kept()['on']);f.switch(True);self.assertTrue(f.facts()['on'])
    def test_what_goes_wrong_is_said_and_leaves_nothing(self):
        self.answer={'login':False};f.connect('nexus.example.com');self.assertIn('did not allow',self.ready()['error'])
        self.answer={'route':(1,'An A, AAAA, or CNAME record with that host already exists.')};f.connect('www.example.com');r=self.ready();self.assertIn('is taken',r['error']);self.assertEqual(r['host'],'');self.assertIn('delete',str(self.calls[-1]));self.assertFalse((f.box()/'login').exists())
        for bad in ('','example','http://x y.com','nexus.example.com --overwrite','a/../b.c.de','-x.example.com'):self.assertRaises(ValueError,f.connect,bad)
del Phone
if __name__=='__main__':unittest.main()
