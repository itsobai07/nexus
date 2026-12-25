"""RSA in NEXUS. Everything happens in a temporary folder with fresh keys."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import nyx,rsalab as r
from test_brain import Base

class Rsa(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);p=patch.object(nyx,'DATA',Path(t.name));p.start();self.addCleanup(p.stop);r.new('Nitro')
    def test_messages_open_only_with_the_right_key_and_unchanged(self):
        text='Hello \u0645\u0631\u062d\u0628\u0627 '*300;m=r.encrypt('Nitro',text);self.assertEqual(r.decrypt('Nitro',m),text);r.new('Other')
        with self.assertRaisesRegex(ValueError,'does not fit'):r.decrypt('Other',m)
        lines=m.split('\n');lines[-2]=('A' if lines[-2][0]!='A' else 'B')+lines[-2][1:]
        with self.assertRaisesRegex(ValueError,'does not fit'):r.decrypt('Nitro','\n'.join(lines))
        with self.assertRaises(ValueError):r.decrypt('Nitro','hello')
    def test_it_still_speaks_with_rsa_tool(self):
        try:import rsa
        except ImportError:self.skipTest('the package rsa is not here')
        pub,priv=rsa.newkeys(1024);r.keep('old',r.read(priv.save_pkcs1()));self.assertEqual(r.decrypt('old',rsa.encrypt(b'from the tool',pub).hex()),'from the tool');self.assertEqual(rsa.decrypt(bytes.fromhex(r.encrypt('old','and back',True)),priv),b'and back');self.assertEqual(r.read(pub.save_pkcs1()).key_size,1024)
        self.assertEqual(r.check('old')[0]['state'],'bad');self.assertTrue(all(x['state']!='bad' for x in r.check('Nitro')))
    def test_signatures(self):
        s=r.sign('Nitro','I am here');self.assertTrue(r.verify('Nitro','I am here',s));self.assertFalse(r.verify('Nitro','I am there',s));self.assertFalse(r.verify('Nitro','I am here','nonsense'))
    def test_a_passphrase_is_needed_and_nothing_is_written_over(self):
        r.new('Safe',2048,'correct horse');m=r.encrypt('Safe','x');self.assertEqual(r.decrypt('Safe',m,'correct horse'),'x')
        for phrase in (None,'wrong horse'):
            with self.assertRaises(ValueError):r.decrypt('Safe',m,phrase)
        for bad in (('Nitro',),('../x',),('',),('a',1024),('b',2048,'short')):
            with self.assertRaises(ValueError,msg=bad):r.new(*bad)
        self.assertTrue(next(k for k in r.rows() if k['name']=='Safe')['locked'])
    def test_the_school_shows_every_step(self):
        x=r.school(61,53,'NYX');self.assertEqual((x['n'],x['phi'],[s['back'] for s in x['signs']]),(3233,3120,[78,89,88]));self.assertEqual(x['e']*x['d']%x['phi'],1)
        for p,q in ((4,7),(7,7),(1009,7),('7',5)):
            with self.assertRaises(ValueError):r.school(p,q)
class Mind(Base):
    def test_nyx_locks_and_signs_but_never_opens(self):
        self.say('make me an rsa key called Bolt',('rsa',dict(action='new',key='Bolt',text='')),('rsa',dict(action='encrypt',key='Bolt',text='hi')),'[calm] ok');self.assertIn('NEXUS MESSAGE',str(self.tool()))
        with self.assertRaisesRegex(ValueError,'his own click'):r.for_mind(None,'decrypt','Bolt','x')
if __name__=='__main__':unittest.main()
