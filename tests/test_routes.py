import json,unittest,models,actions,server,threading
from unittest.mock import patch,MagicMock

class Routes(unittest.TestCase):
 def test_pro_approval_omits_incomplete_turn(self):
    s=server.Session()
    with patch('models.Job') as job:
        p=s.dispatch('command',dict(value='Write Python',route='pro',history=['private']))['pending']
        job.assert_not_called()
        self.assertEqual(p['preview'],dict(text='Write Python',provider='pro'))
        s.dispatch('confirm',{'id':p['id']})
        job.assert_called_once_with(p['preview'],True)
 def test_question(self):
    for text in ["What's using the most memory?", "What\u2019s using the most memory?", "What is using the most RAM?"]:
        self.assertEqual(actions.parse(text),('memory',''))
    self.assertIsNone(actions.parse('Open Chrome?'))
 def test_first_text_expiry(self):
    block=threading.Event()
    with patch('models.stream',lambda j:block.wait(1)):
        j=models.Job({'text':'test','provider':'nvidia'},True)
        j.start-=6
        before=j.read()
        block.set()
        j.thread.join(1)
        self.assertTrue(before['done'])
        self.assertEqual(before,j.read())
