import unittest,tempfile,server,actions,voice
from pathlib import Path
from unittest.mock import patch
class Lifecycle(unittest.TestCase):
 def test_save(self):
    with tempfile.TemporaryDirectory() as d,patch("server.PREFS",Path(d)/'settings.json'):
        s=server.Session()
        p={'model':'qwen3.5:4b','limit':90,'speak':False,'routine':['Chrome','Files']}
        s.dispatch('preferences',p)
        self.assertEqual(server.Session().dispatch('settings',{}),p)
        for bad in [{'history':['x']},{'model':'gpt-oss:120b-cloud'},{'routine':['lock']},{'limit':12}]:
            self.assertRaises(ValueError,s.dispatch,'preferences',bad)
        s.dispatch('preferences',{})
        self.assertFalse(server.PREFS.exists())
 def test_close_first(self):
    row={'id':'1-2','name':'Test','pid':1,'hw':9,'end':True}
    with patch('actions.tasks.apps',return_value=[row]),patch('actions.tasks.act',return_value={'ok':True,'message':'requested'}):
        s=server.Session()
        def request(kind):return s.dispatch('command',{'kind':kind,'value':'1-2'})['pending']
        self.assertRaises(ValueError,request,'force')
        self.assertEqual(s.dispatch('command',{'kind':'close','value':'1-2'}),{'message':'requested'})
        p=request('force')
        row['hw']=10
        self.assertRaises(ValueError,s.dispatch,'confirm',{'id':p['id']})
 def test_whisper_select(self):
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)
        (folder/'ggml-base.en.bin').touch()
        self.assertEqual(voice.find_model(folder),folder/'ggml-base.en.bin')
