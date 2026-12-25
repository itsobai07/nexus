import unittest,voice
import base64,io,wave,os,tempfile,threading
from pathlib import Path
from unittest.mock import patch
import server

def sample(level=600):
    b=io.BytesIO()
    with wave.open(b,'wb') as f:
        f.setparams((1,2,16000,0,'NONE',''))
        f.writeframes(level.to_bytes(2,'little')*16000)
    return base64.b64encode(b.getvalue()).decode()

class Voice(unittest.TestCase):
 def test_invalid(self):
    self.assertRaises(ValueError,voice.transcribe,'!!!!')
    self.assertRaises(ValueError,voice.transcribe,'YWJj')
 def test_ollama_cache_and_override(self):
    with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'OLLAMA_MODELS':d,'NYX_WHISPER_MODEL':''}):
        root=Path(d)
        weights=root/'blobs'/('sha256-'+voice.TURBO_SHA)
        weights.parent.mkdir()
        weights.write_bytes(b'partial')
        self.assertIsNone(voice.cached_model())
        with patch.object(voice,'TURBO_SIZE',7):
            self.assertEqual(voice.cached_model(),weights)
            other=root/'custom.bin'
            other.touch()
            os.environ['NYX_WHISPER_MODEL']=str(other)
            self.assertEqual(voice.selected_model(),other)
 def test_silence_and_language(self):
    with patch('voice.subprocess.Popen') as process:
        self.assertEqual(voice.transcribe(sample(0)),'')
        self.assertRaises(ValueError,voice.transcribe,sample(),'invalid')
        process.assert_not_called()
    self.assertRaises(ValueError,server.checked,{'language':'ar'})
    self.assertRaises(ValueError,server.checked,{'language':'bad'})
 def test_stop_transcription(self):
    s=server.Session()
    started=threading.Event()
    def fake(audio,language,cancel):
        self.assertEqual(language,'ar')
        started.set()
        cancel.wait(2)
        return 'late'
    with patch('voice.transcribe',fake):
        result=[]
        def request():
            try:result.append(s.dispatch('voice',{'audio':sample(),'language':'ar'}))
            except ValueError:result.append('stopped')
        t=threading.Thread(target=request);t.start()
        self.assertTrue(started.wait(1))
        s.cancel();t.join(1)
        self.assertEqual(result,['stopped'])
 def test_preview_cannot_replace_final(self):
    s=server.Session()
    with patch('voice.transcribe',return_value='open chrome') as stt,patch('actions.perform') as act:
        result=s.dispatch('voice',{'audio':sample(),'language':'en','version':0})
        self.assertEqual(result['text'],'open chrome')
        s.cancel()
        self.assertRaises(ValueError,s.dispatch,'voice',{'audio':sample(),'partial':True,'version':0})
        self.assertEqual(stt.call_count,1)
        act.assert_not_called()
