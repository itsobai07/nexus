"""Unexpected failures leave a local trace without any user content."""
import io,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import errors,interaction,models,operations,server

class Errors(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data=Path(temp.name)
        guard=patch('nyx.DATA',self.data)
        guard.start()
        self.addCleanup(guard.stop)

    def log(self):
        return (self.data/'errors.log').read_text(encoding='utf8')

    def test_line_has_type_and_place_but_no_content(self):
        try:raise RuntimeError('my private text')
        except RuntimeError as e:errors.record('command',e)
        self.assertRegex(self.log(),r'command RuntimeError test_errors\.py:\d+')
        self.assertNotIn('private',self.log())

    def test_log_failure_is_silent(self):
        with patch('pathlib.Path.open',side_effect=OSError):errors.note('reader','Timeout')

    def test_log_rolls_over(self):
        (self.data/'errors.log').write_text('x'*200001)
        errors.note('reader','Timeout')
        self.assertLess((self.data/'errors.log').stat().st_size,200)
        self.assertTrue((self.data/'errors.old.log').exists())

    def test_unexpected_server_error_is_recorded(self):
        host='127.0.0.1:8081'
        def broken(op,body):raise RuntimeError('private question')
        raw=json.dumps({'value':'x'}).encode()
        message=(f'POST /command HTTP/1.1\r\nHost: {host}\r\nOrigin: http://{host}\r\nX-NX: t\r\n'
                 f'Content-Length: {len(raw)}\r\n\r\n').encode()+raw
        sent=io.BytesIO()
        sock=SimpleNamespace(makefile=lambda *a:io.BytesIO(message),settimeout=lambda *a:None,sendall=sent.write)
        server.Handler(sock,('127.0.0.1',99),SimpleNamespace(addr=host,token='t',dispatch=broken))
        self.assertIn(b' 500 ',sent.getvalue())
        self.assertIn('command RuntimeError',self.log())
        self.assertNotIn('question',self.log())

    def test_unknown_address_is_not_copied_into_the_log(self):
        errors.note('my private/../path with a very long name '*5,'<b>odd</b>')
        self.assertLess(len(self.log()),120)
        self.assertNotIn('<',self.log())

    def test_failed_task_step_is_recorded(self):
        with patch('operations.execute',side_effect=RuntimeError('private file')):
            run=operations.Run([dict(action='memory',target='')])
            run.work()
        self.assertEqual(run.read()['steps'][0]['state'],'failed')
        self.assertIn('task memory RuntimeError',self.log())
        self.assertNotIn('private',self.log())

    def test_window_reader_stage_is_recorded(self):
        class Reader:
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def communicate(self,*a,**k):return b'{"error":true,"stage":"read","type":"ElementNotAvailableException"}',None
            def poll(self):return 0
        window=dict(name='chrome',title='Private inbox',hw=1,pid=2,id='x')
        with patch('interaction.helper',return_value='probe'),patch('subprocess.Popen',return_value=Reader()):
            with self.assertRaises(ValueError):interaction.probe(window,lambda:False)
        self.assertIn('window read ElementNotAvailableException',self.log())
        self.assertNotIn('inbox',self.log())
