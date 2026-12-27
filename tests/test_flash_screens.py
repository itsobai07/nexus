import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import models,nyx,server

class FlashScreens(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for obj,key,value in [(nyx,'DATA',Path(tmp.name)),(models,'gate',models.Gate())]:
            m=patch.object(obj,key,value);m.start();self.addCleanup(m.stop)
        self.s=server.Session()
        self.frame=dict(text='What is on screen?',image='data:image/png;base64,iVBORw0KGgo=',provider='flash')
        for name,val in [('nyx.key','fake'),('nyx.balance',1370000)]:
            m=patch(name,return_value=val);m.start();self.addCleanup(m.stop)
        m=patch('http.client.HTTPSConnection')
        self.http=m.start();self.addCleanup(m.stop)
        response=self.http.return_value.getresponse.return_value
        response.status=200
        response.readline.side_effect=[b'data: {"choices":[{"delta":{"content":"94%"}}]}\n',
            b'data: {"choices":[],"usage":{"prompt_tokens":1200,"completion_tokens":12}}\n',b'data: [DONE]\n']
    def review(self,**change):
        return self.s.dispatch('command',dict(kind='cloud',value=dict(self.frame,**change)))['pending']
    def test_screen_followups_use_description_without_pixels_or_tools(self):
        history=['Explain this','[Earlier snapshot] GitHub reports Fish Audio OAuth email access.']
        for question in ('github sent me this and i do not understant what do they want',
                         'the email is in the napshot i gave u',
                         'yeah so is it smth important or like security thing ?'):
            with self.subTest(question=question):
                models.gate.until=0
                response=self.http.return_value.getresponse.return_value
                response.readline.side_effect=[b'data: {"choices":[{"delta":{"content":"A security notice."}}]}\n',
                    b'data: {"choices":[],"usage":{"prompt_tokens":1100,"completion_tokens":8}}\n',b'data: [DONE]\n']
                result=self.s.dispatch('command',dict(value=question,route='flash',previousProvider='flash',history=history))
                self.assertIn('job',result)
                self.s.job.thread.join(2)
                self.assertEqual(self.s.job.text,'A security notice.',self.s.job.error)
                body=json.loads(self.http.return_value.request.call_args.args[2])
                self.assertNotIn('tools',body)
                self.assertNotIn('image_url',json.dumps(body))
                self.assertEqual(body['messages'][1:-1],nyx.history_messages(dict(history=history)))
                self.assertEqual(body['messages'][-1],dict(role='user',content=question))
                history.extend([question,self.s.job.text])

    def test_super_vl_description_transfer_requires_approval(self):
        history=['Read this','[Earlier snapshot] Document asks to launch a program.']
        payload=dict(value="Don't open anything. Is that a warning?",route='flash',previousProvider='nvidia',history=history)
        pending=self.s.dispatch('command',payload)['pending']
        self.assertEqual(pending['preview']['history'],history)
        self.assertTrue(pending['preview']['talkOnly'])
        self.s.cancel()
        with self.assertRaises(ValueError):self.s.dispatch('confirm',dict(id=pending['id']))
        self.http.assert_not_called()
        pending=self.s.dispatch('command',payload)['pending']
        self.s.dispatch('confirm',dict(id=pending['id']))
        self.s.job.thread.join(2)
        body=json.loads(self.http.return_value.request.call_args.args[2])
        self.assertNotIn('tools',body)
        self.assertEqual(body['messages'][-2]['content'],history[1])
        with self.assertRaises(ValueError):self.s.dispatch('confirm',dict(id=pending['id']))
        self.http.return_value.request.assert_called_once()

    @patch('nyx.peak',lambda:True)
    def test_approval_and_budget_with_no_screen_tools(self):
        p=self.review()
        self.http.assert_not_called()
        self.assertIn('DeepSeek Flash',p['title'])
        self.assertIn('paid',p['details']['explanation'].lower())
        self.s.dispatch('confirm',dict(id=p['id'],provider='nvidia'))
        j=self.s.job
        j.thread.join(1)
        self.assertEqual(j.text,'94%',j.error)
        self.assertEqual(j.model,nyx.FLASH)
        self.assertNotIn('image',j.value)
        self.assertFalse(j.action)
        body=json.loads(self.http.return_value.request.call_args.args[2])
        self.assertNotIn('tools',body)
        self.assertEqual(len(body['messages']),2)
        self.assertEqual(body['messages'][-1]['content'][1]['image_url']['url'],self.frame['image'])
        self.assertEqual(nyx.spending()['spent'],375)
        with self.assertRaises(ValueError):self.s.dispatch('confirm',p)
        self.http.return_value.request.assert_called_once()
    def test_cancelled_and_superseded_preview(self):
        old=self.review(provider='nvidia')
        new=self.review()
        with self.assertRaises(ValueError):self.s.dispatch('confirm',old)
        self.s.emergency_stop()
        with self.assertRaises(ValueError):self.s.dispatch('confirm',new)
        self.http.assert_not_called()
    def test_only_snapshot_and_question(self):
        for extra in [dict(history=['secret','answer']),dict(lastApp='Chrome'),dict(provider='pro'),dict(talkOnly=False)]:
            with self.assertRaises(ValueError):self.review(**extra)
        with self.assertRaises(ValueError):self.s.dispatch('command',dict(kind='cloud',value={'provider':'flash','text':'Hi'}))
        self.http.assert_not_called()
    def test_image_ceiling_is_independent_of_encoded_bytes(self):
        import base64
        frame='data:image/png;base64,'+base64.b64encode(b'\x89PNG\r\n\x1a\n'+b'x'*400000).decode()
        with patch('nyx.reserve',wraps=nyx.reserve) as reserve:
            self.s.dispatch('confirm',self.review(image=frame))
            self.s.job.thread.join(1)
            self.assertLess(reserve.call_args.args[0],5000)
    def test_screenshot_tools_blocked_and_budget_respected(self):
        response=self.http.return_value.getresponse.return_value
        response.readline.side_effect=[b'data: {"choices":[{"delta":{"tool_calls":[{}]}}]}\n']
        self.s.dispatch('confirm',self.review())
        self.s.job.thread.join(1)
        self.assertIn('blocked',self.s.job.error)
        self.assertIsNone(self.s.job.action)
        models.gate.until=0
        with patch('nyx.balance',return_value=10):
            self.s.dispatch('confirm',self.review())
            self.s.job.thread.join(1)
        self.assertIn('credit is used up',self.s.job.error)
        self.http.return_value.request.assert_called_once()
