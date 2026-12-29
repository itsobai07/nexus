"""The own PIN of NEXUS, and the guard of the Wi-Fi. No real Wi-Fi, no Windows Hello."""
import tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
import door,journal,nyx,panels,pin,run,understand,wifiguard as g
class Pin(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.now=[1000.0]
        for x in (patch.object(nyx,'DATA',Path(t.name)),patch.object(journal,'add',lambda **k:None),patch.object(pin.time,'time',lambda:self.now[0]),patch.object(door,'who','locked'),patch.object(door,'_phone',[0])):x.start();self.addCleanup(x.stop)
    def test_windows_opens_nexus_only_until_he_has_his_own_pin(self):
        with patch.object(door,'hello',lambda *a,**k:'yes'):
            self.assertEqual(door.enter('owner'),dict(who='owner'));pin.choose('739164');door.lock()
        with patch.object(door,'hello',side_effect=AssertionError('Windows was asked')):
            self.assertEqual(door.enter('owner'),dict(who='locked',pin=True));r=door.enter('owner','111222');self.assertEqual((door.who,r['who']),('locked','locked'));self.assertIn('not the PIN',r['message'])
            for bad in (None,'',739164,['739164'],'7'*5000):self.assertEqual(door.enter('owner',bad)['who'],'locked')
        self.now[0]+=9999;self.assertEqual(door.enter('owner','739164'),dict(who='owner'))
    def test_it_is_never_written_down(self):
        pin.choose('739164');self.assertNotIn('739164',pin._place().read_text());a=pin._kept()['hash'];pin.choose('739164',free=True);self.assertNotEqual(a,pin._kept()['hash'])
    def test_guessing_gets_slower_and_a_restart_does_not_help(self):
        pin.choose('739164')
        for _ in range(5):self.assertRaises(ValueError,pin.check,'000111')
        with self.assertRaisesRegex(ValueError,'Too many'):pin.check('739164')
        self.now[0]+=31;self.assertRaises(ValueError,pin.check,'000111');self.now[0]+=31
        with self.assertRaisesRegex(ValueError,'Too many'):pin.check('739164')
        self.now[0]+=30;self.assertTrue(pin.check('739164'));self.assertNotIn('wrong',pin._kept())
    def test_a_new_one_needs_the_old_one_or_his_face_on_the_phone(self):
        for weak in ('12345','123456','654321','111111','112112'[:5],'abcdef','1212',None):self.assertRaises(ValueError,pin.choose,weak)
        pin.choose('739164');self.assertRaises(ValueError,pin.choose,'846205');self.assertRaises(ValueError,pin.choose,'846205','000111');pin.choose('846205','739164');self.assertTrue(pin.check('846205'))
        self.assertFalse(door.by_phone());door.open_by_phone();self.assertTrue(door.by_phone());pin.choose('950317',free=door.by_phone());door.lock();self.assertFalse(door.by_phone());self.assertTrue(pin.check('950317'))
class Card:
    def __init__(self):self.on,self.at,self.did,self.closed,self.stubborn=True,'Home',[],False,0
    def state(self):return self.on,self.at if self.on else ''
    def paper(self,name):return 'paper of '+name
    def switch_on(self):self.did.append('on');self.on,self.at=True,''
    def join(self,name):
        self.did.append('join '+name)
        if self.stubborn:self.stubborn-=1;return False
        self.at=name;return True
    def remember(self,paper):self.did.append(paper);return True
    def close(self):self.closed=True
class Wifi(unittest.TestCase):
    def setUp(self):
        self.c=Card();wait=threading.Event.wait
        for x in (patch.object(threading.Event,'wait',lambda e,s=None:wait(e,.005 if s in (1,2,5) else s)),patch.object(journal,'add',lambda **k:None)):x.start();self.addCleanup(x.stop)
        self.addCleanup(g.stop)
    def until(self,f):
        end=time.monotonic()+3
        while not f() and time.monotonic()<end:time.sleep(.005)
        self.assertTrue(f(),self.c.did)
    def test_whatever_somebody_does_it_comes_back(self):
        self.assertEqual(g.start(self.c)['network'],'Home')
        for change in (dict(on=False),dict(at=''),dict(at='Neighbour')):
            self.c.did.clear();self.c.__dict__.update(change);self.until(lambda:self.c.on and self.c.at=='Home' and g.facts()['home'])
        self.assertEqual(g.facts()['saved'],3)
    def test_a_forgotten_network_is_taught_again(self):
        g.start(self.c);self.c.stubborn=1;self.c.at='';self.until(lambda:self.c.at=='Home');self.assertEqual(self.c.did,['join Home','paper of Home','join Home'])
    def test_after_his_button_nothing_holds_it(self):
        g.start(self.c);g.stop();self.until(lambda:self.c.closed);self.c.on=False;time.sleep(.05);self.assertEqual(self.c.did,[]);self.assertFalse(g.facts()['on'])
    def test_without_a_network_it_does_not_start(self):
        self.c.at='';self.assertRaises(ValueError,g.start,self.c);self.assertTrue(self.c.closed);self.assertFalse(g.on())
class Orders(unittest.TestCase):
    """Word for word from his iPhone, 29 December."""
    def first(self,text):return next(r for r in understand.understand(text,understand.Context('t',page='')) if r.command!='page')
    def test_two_orders_are_not_one_name(self):
        self.assertEqual(self.first('Minimize everything except nexus and make nexus in full screen').command,'chat');self.assertEqual(self.first('close everything except spotify and play lofi').command,'chat')
        self.assertEqual(self.first('minimize everything except chrome and word').args,dict(keep=['chrome','word']))
        for t in ('make nexus full screen','put nexus in full screen','nexus full screen','fullscreen nexus'):self.assertEqual(self.first(t).command,'nexus.full',t)
        self.assertEqual(run.kept(['nexus'],[]),set());self.assertRaises(ValueError,run.kept,['nexus','ghost'],[])
if __name__=='__main__':unittest.main()
