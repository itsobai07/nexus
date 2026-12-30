import unittest,time,models,threading
from unittest.mock import patch
class Models(unittest.TestCase):
 def test_cached_tags_are_local_only(self):
    from tempfile import TemporaryDirectory
    from pathlib import Path
    with TemporaryDirectory() as folder, patch.dict('os.environ',{'OLLAMA_MODELS':folder}):
        base=Path(folder)/'manifests/registry.ollama.ai/library'
        for tag in ('gpt-oss/120b-cloud','deepseek-r1/14b','qwen3.5/4b','unknown/latest'):
            (base/tag).parent.mkdir(parents=True,exist_ok=True)
            (base/tag).touch()
        self.assertEqual(models.cached_tags(),['qwen3.5:4b'])
 def test_payload(self):
    for v in ({'text':'','image':'http://a'}, {'text':'a','image':'data:image/png;base64,xxxx'}, {'text':'','history':[]}):
        self.assertRaises(ValueError,models.validate,v)
 def test_limits(self):
    g=models.Gate()
    g.enter(1)
    self.assertRaises(ValueError,g.enter,4)
    g.exit()
    self.assertRaises(ValueError,g.enter,2)
    g.defer(30,2)
    self.assertRaises(ValueError,g.enter,24)
 def test_offline(self):
    with patch('models.load_key') as key,patch('models.http.client.HTTPConnection.connect',side_effect=ConnectionRefusedError):
        j=models.Job({'text':'test'},False)
        j.thread.join(1)
        self.assertFalse(key.called)
        self.assertTrue(j.read()['error'])
 def test_cancel(self):
    with patch('models.stream') as s:
        j=models.Job({'text':'test'},False)
        j.stop.set()
        j.add('late')
        self.assertFalse(j.text)
 def test_explicit_routes(self):
    self.assertEqual(models.route({},False),'qwen3.5:4b')
    self.assertEqual(models.route({'provider':'pro'},True),'deepseek-v4-pro')
    self.assertRaises(ValueError,models.route,{'model':'deepseek-r1:14b'},False)
    self.assertRaises(ValueError,models.validate,{'provider':'ollama','text':'hello'})
    self.assertRaises(ValueError,models.validate,{'provider':'pro','text':'hello','image':'invalid'})
 def test_model_proposal(self):
    self.assertRaises(ValueError,models.proposal,{'kind':'force','value':'x'})
    self.assertEqual(models.proposal({'kind':'draft','value':'hello'})['kind'],'draft')
 def test_a_long_thought_is_not_thrown_away(self):
    import threading,time
    j=models.Job.__new__(models.Job);j.stop=threading.Event();j.first=None;j.text='';j.cloud=True;j.deadline=25;j.start=time.monotonic()-60;j.value=dict(brain=True);j.heard=True
    j.add('[calm] Here it is.');self.assertEqual(j.text,'[calm] Here it is.');j.first=None;j.value={}
    with self.assertRaises(TimeoutError):j.add('late')
