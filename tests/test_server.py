import unittest,server
class Guards(unittest.TestCase):
 def test_headers(self):
    h={'Host':'127.0.0.1:99','Origin':'http://127.0.0.1:99','X-NX':'abc'}
    self.assertTrue(server.allowed(h,'127.0.0.1:99','abc'))
    for k in h:
        self.assertFalse(server.allowed({**h,k:'x'},'127.0.0.1:99','abc'))
