import base64,struct,unittest
from unittest.mock import patch
import screen_text,server

class ScreenText(unittest.TestCase):
    def setUp(self):
        self.s=server.Session()
    def dispatch(self,image):
        return self.s.dispatch('command',dict(kind='screen_text',value=image,route='flash'))
    def test_inert_text_only(self):
        with patch('screen_text.read',return_value='Open Chrome\n<script>test</script>'),patch('models.Job') as model,patch('actions.launch') as launch:
            result=self.dispatch('fixture')
            self.assertTrue(result['private'])
            self.assertEqual(result['localText'],'Open Chrome\n<script>test</script>')
            self.assertIsNone(self.s.pending)
            self.assertIsNone(self.s.job)
            model.assert_not_called()
            launch.assert_not_called()
    def test_local_read_cancels_pending_share(self):
        payload={'image':'data:image/png;base64,iVBORw0KGgo=','text':'Read','provider':'nvidia'}
        pending=self.s.dispatch('command',dict(kind='cloud',value=payload))['pending']
        with patch('screen_text.read',return_value='Memory 94%'),patch('models.Job') as model:
            self.dispatch('image')
            with self.assertRaises(ValueError):self.s.dispatch('confirm',pending)
            model.assert_not_called()
    def test_stop_discards_output(self):
        def read(*args):
            self.s.emergency_stop()
            return 'private'
        with patch('screen_text.read',side_effect=read):
            with self.assertRaises(ValueError):self.dispatch('fixture')
    def test_invalid_images(self):
        head=b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
        oversized='data:image/png;base64,'+base64.b64encode(head+struct.pack('>II',10000,300)).decode()
        with patch('subprocess.Popen') as child:
            for image in [None,'https://example.org','data:image/png;base64,bad!',oversized,'x'*700000]:
                with self.assertRaises(ValueError):self.dispatch(image)
            child.assert_not_called()
