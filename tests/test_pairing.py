import unittest,secrets,tempfile,ssl
from pathlib import Path
from unittest.mock import patch
import pairing,server
class Pair(unittest.TestCase):
 def test_peer(self):
    s=server.Session()
    self.assertIsNone(s.peer)
    g=pairing.Guest(s)
    n=secrets.token_hex(16)
    with self.assertRaises(ValueError):g.call('confirm',{},n)
    with self.assertRaises(ValueError):g.call('command',{'kind':'launch','value':'Terminal'},secrets.token_hex(16))
    with self.assertRaises(ValueError):g.call('status',{},n)
    with patch('actions.perform',return_value='OK'):
        n=secrets.token_hex(16)
        self.assertIn('message',g.call('command',{'kind':'memory'},n))
        self.assertRaises(ValueError,g.call,'command',{'kind':'memory'},n)
    g.revoked=True
    self.assertRaises(ValueError,g.call,'status',{},secrets.token_hex(16))
 def test_tls(self):
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'secure'
        pairing.generate(path,'192.168.56.1')
        for side in ('host','guest'):
            ctx=pairing.context(path/side,side=='host')
            self.assertEqual(ctx.verify_mode,ssl.CERT_REQUIRED)
