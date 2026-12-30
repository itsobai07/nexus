import socket,ssl,sys,tempfile,threading,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import cert
class Certificate(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.at=Path(t.name)/'wifi';cert.make(self.at,['laptop.local','other.example'])
    def meet(self,name,trusted=True):
        here=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);here.load_cert_chain(self.at/'nexus.pem')
        phone=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        if trusted:phone.load_verify_locations(cadata=(self.at/'nexus.crt').read_bytes())
        a,b=socket.socketpair();a.settimeout(5);b.settimeout(5)
        def serve():
            try:here.wrap_socket(a,server_side=True).close()
            except OSError:a.close()
        t=threading.Thread(target=serve);t.start()
        try:
            with phone.wrap_socket(b,server_hostname=name) as c:return c.version()
        finally:b.close();t.join()
    def test_a_phone_that_trusts_the_root_comes_in(self):
        for name in ('laptop.local','other.example'):self.assertTrue(self.meet(name).startswith('TLS'))
    def test_other_names_and_other_phones_do_not(self):
        with self.assertRaises(ssl.SSLCertVerificationError):self.meet('bank.example')
        with self.assertRaises(ssl.SSLCertVerificationError):self.meet('laptop.local',trusted=False)
    def test_the_key_of_the_root_is_nowhere(self):
        from cryptography import x509
        from cryptography.hazmat.primitives.serialization import load_pem_private_key
        self.assertEqual(sorted(p.name for p in self.at.iterdir()),['nexus.crt','nexus.pem'])
        raw=(self.at/'nexus.pem').read_bytes();self.assertEqual(raw.count(b'PRIVATE KEY-----'),2)
        root=x509.load_der_x509_certificate((self.at/'nexus.crt').read_bytes());self.assertNotEqual(load_pem_private_key(raw,None).public_key(),root.public_key())
    def test_it_lasts_no_longer_than_an_iphone_allows(self):
        from cryptography import x509
        c=x509.load_pem_x509_certificate((self.at/'nexus.pem').read_bytes());self.assertLessEqual((c.not_valid_after_utc-c.not_valid_before_utc).days,825)
        self.assertEqual(len(cert.mark(self.at).split()),32)
class Without(unittest.TestCase):
    def test_a_pc_without_the_package_gets_a_sentence_and_no_crash(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as t,patch.dict(sys.modules,{'cryptography':None}):
            for call in (lambda:cert.make(Path(t),['laptop.local']),lambda:cert.fits(Path(t),'laptop.local')):
                with self.assertRaisesRegex(ValueError,'pip install cryptography'):call()
            self.assertEqual(list(Path(t).iterdir()),[])
if __name__=='__main__':unittest.main()
