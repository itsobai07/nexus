import json,unittest
from unittest.mock import patch,MagicMock
import models

class Vision(unittest.TestCase):
    def run_job(self,status,retry='12',error=b'',gate=None,image=True):
        self.payload=dict(provider='nvidia',text='Read this test image',image='data:image/png;base64,iVBORw0KGgo=')
        if not image:self.payload.pop('image')
        self.conn=MagicMock()
        response=self.conn.getresponse.return_value.__enter__.return_value
        response.status=status
        response.getheader.return_value=retry
        response.read.return_value=error
        response.readline.side_effect=[b'data: {"choices":[{"delta":{"content":"hello"},"finish_reason":"stop"}]}\n']
        with patch('models.gate',gate or models.Gate()),patch('models.load_key',return_value='dummy'),patch('models.http.client.HTTPSConnection',return_value=self.conn):
            job=models.Job(self.payload.copy(),True)
            job.thread.join(1)
            return job.read()
    def test_503_hint_and_no_resend(self):
        r=self.run_job(503)
        self.assertIn('503',r['error'])
        self.assertEqual(r['retryAfter'],12)
        self.conn.request.assert_called_once()
        self.assertNotIn('image',r)
    def test_image_read_deadline_after_connection(self):
        self.assertEqual(self.run_job(200)['text'],'hello')
        self.conn.sock.settimeout.assert_called()
        self.assertGreater(self.conn.sock.settimeout.call_args.args[0],15)
        request=json.loads(self.conn.request.call_args.args[2])
        self.assertEqual(request['messages'][-1]['content'][1]['image_url']['url'],self.payload['image'])
    def test_nvidia_cooldown_does_not_block_flash(self):
        gate=models.Gate()
        gate.defer_nvidia(20)
        with self.assertRaises(ValueError):gate.enter(models.time.monotonic(),nvidia=True)
        gate.enter(models.time.monotonic())
        self.assertTrue(gate.busy)
        gate.exit()
    def test_image_service_down_is_distinct_from_generic_503(self):
        gate=models.Gate()
        r=self.run_job(503,'',b'{"error":{"message":"content safety screening is temporarily unavailable","detail":"private"}}',gate)
        self.assertIn('image screening',r['error'])
        self.assertNotIn('private',str(r))
        self.assertGreaterEqual(r['retryAfter'],120)
        self.conn.request.assert_called_once()
        gate.until=0
        again=self.run_job(200,gate=gate)
        self.conn.request.assert_not_called()
        self.assertIn('image',again['error'])
        self.assertEqual(self.run_job(200,gate=gate,image=False)['text'],'hello')

    def test_repeated_outages_increase_wait_and_success_resets(self):
        gate=models.Gate()
        def query(status):
            gate.until=gate.image_until=0
            return self.run_job(status,'',b'not-json',gate)
        first=query(503)
        self.assertGreater(query(503)['retryAfter'],first['retryAfter'])
        self.assertNotIn('screening',first['error'])
        self.assertNotIn('not-json',first['error'])
        self.assertEqual(query(200)['text'],'hello')
        self.assertEqual(query(503)['retryAfter'],first['retryAfter'])

    def test_auth_failure_has_no_retry(self):
        self.assertFalse(self.run_job(401).get('retryAfter'))
        self.conn.request.assert_called_once()
