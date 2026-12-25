import io,json,unittest,server,spoken
from types import SimpleNamespace
from unittest.mock import patch

class Offline(unittest.TestCase):
 def setUp(self):
    spoken._clips.clear()
    self.session=server.Session()
    self.host='127.0.0.1:8081'
    self.server=SimpleNamespace(addr=self.host,token='test-token',dispatch=self.session.dispatch,opened=False)
 def request(self,path,body=None,token='test-token'):
    sent=io.BytesIO()
    raw=json.dumps(body).encode() if body is not None else b''
    line='POST' if raw else 'GET'
    msg=(f'{line} /{path} HTTP/1.1\r\nHost: {self.host}\r\nOrigin: http://{self.host}\r\n'
         f'X-NX: {token}\r\nContent-Length: {len(raw)}\r\n\r\n').encode()+raw
    sock=SimpleNamespace(makefile=lambda *a:io.BytesIO(msg),settimeout=lambda *a:None,sendall=sent.write)
    server.Handler(sock,('127.0.0.1',99),self.server)
    meta,_,data=sent.getvalue().partition(b'\r\n\r\n')
    return int(meta.split()[1]),json.loads(data) if raw and b'application/json' in meta else data
 def test_voice_preview_stream_is_windows_only(self):
    with patch('nyx.fish',return_value=iter([b'12',b'34'])) as synth:
        self.assertEqual(self.request('speech',{'text':'Hello.'})[0],403)
        synth.assert_not_called()
        self.server.dispatch=server.session.dispatch
        self.assertEqual(self.request('speech',{'text':'Hello.'}),(200,b'2\r\n12\r\n2\r\n34\r\n0\r\n\r\n'))
        synth.assert_called_once_with('Hello.')
 def test_a_broken_clip_is_marked_and_never_remembered(self):
    self.server.dispatch=server.session.dispatch
    def broken(text):
        yield b'abcd'
        raise TimeoutError()
    with patch('nyx.fish',side_effect=broken):
        code,body=self.request('speech',{'text':'Window minimized.'})
        # Without the end mark the page knows that the clip is incomplete.
        self.assertEqual((code,body),(200,b'4\r\nabcd\r\n'))
    self.assertIsNone(spoken.saved('Window minimized.'))
    with patch('nyx.fish',side_effect=TimeoutError()):
        code,body=self.request('speech',{'text':'Window minimized.'})
        self.assertEqual((code,body['voiceIssue']),(503,'timeout'))
 def test_a_filler_never_waits_for_the_internet(self):
    self.server.dispatch=server.session.dispatch
    with patch('nyx.fish') as live:
        code,body=self.request('speech',{'text':'On it.','ready':True})
        self.assertEqual((code,body['voiceIssue']),(503,'later'))
        live.assert_not_called()
 def test_typing_may_only_open_the_voice_line(self):
    with patch('nyx.warm_voice') as warm:
        self.assertEqual(self.request('warm',{})[0],200)
        warm.assert_not_called()
        self.assertEqual(self.request('warm',{},'bad')[0],403)
        self.server.opened=True
        self.request('warm',{})
        warm.assert_called_once_with()
 def test_page(self):
    for asset in server.ASSETS:
        code,data=self.request(asset[1:])
        self.assertEqual(code,200)
        if asset=='/':self.assertIn(b'test-token',data)
    self.assertEqual(self.request('../server.py')[0],404)
    self.assertEqual(self.request('command',{'value':'open chrome'},'bad')[0],403)
 def test_offline(self):
    with patch('models.Job') as job,patch('actions.launch',return_value='Test Chrome') as launch,patch('tasks.memory',return_value=[(50,'app')]):
        for value in ('open chrome',"What's using the most memory?",'Stop'):
            self.assertEqual(self.request('command',{'value':value})[0],200)
        launch.assert_called_once_with('Chrome')
        job.assert_not_called()
 def test_chrome_requests_bypass_flash(self):
    for value in ('Hi, can you open Chrome for me?', 'open chrome', 'Optin Chrome.'):
        with self.subTest(value=value),patch('models.Job') as job,patch('actions.launch',return_value='Chrome window detected.') as launch:
            result=self.request('command',{'kind':'text','route':'flash','value':value})
            job.assert_not_called()
            launch.assert_called_once_with('Chrome')
            self.assertEqual(result,(200,{'message':'Chrome window detected.'}))
 def test_lock_cancel(self):
    with patch('actions.perform') as perform:
        p=self.request('command',{'value':'lock windows'})[1]['pending']
        self.request('cancel',{})
        self.assertEqual(self.request('confirm',{'id':p['id']})[0],400)
        perform.assert_not_called()
 def test_disconnect(self):
    old={'name':'test','profile':'test','state':'connected'}
    with patch('actions.last_network',None),patch('actions.wifi',side_effect=[old,old,dict(old,state='disconnected')]),patch('actions.wlan') as net,patch('actions.time.sleep'):
        p=self.request('command',{'value':'disconnect wifi'})[1]['pending']
        net.assert_not_called()
        self.assertEqual(self.request('confirm',{'id':p['id']})[0],200)
        net.assert_called_once_with('disconnect','interface=test')

 def test_speech_errors_distinguish_unavailable_from_missing_key(self):
    self.server.dispatch=server.session.dispatch
    for status,problem in [(401,'key'),(403,'access'),(402,'quota'),(429,'limit'),(503,'provider'),(504,'timeout')]:
        with self.subTest(status=status),patch('nyx.key',return_value='test-only'),patch('http.client.HTTPSConnection') as api:
            conn=api.return_value
            conn.getresponse.return_value.status=status
            code,body=self.request('speech',{'text':'Hello, NitroCrack. I am listening.'})
            self.assertEqual((code,body['voiceIssue']),(503,problem))
            self.assertNotIn('test-only',str(body))
            # Only a busy moment gets one more try.
            tries=2 if status in (429,503) else 1
            self.assertEqual(conn.request.call_count,tries)
            self.assertEqual(conn.close.call_count,tries)
 def test_long_voice_stream_signals_early_disconnect(self):
    self.server.dispatch=server.session.dispatch
    def sound(drop):
        yield b'abc'
        yield b'def'
        if drop:raise TimeoutError()
    for drop in [False,True]:
        with patch('nyx.fish',return_value=sound(drop)):
            status,body=self.request('speech',{'text':'Spoken words '*10})
            self.assertEqual(status,200)
            self.assertEqual(body,b'3\r\nabc\r\n3\r\ndef\r\n'+(b'' if drop else b'0\r\n\r\n'))
