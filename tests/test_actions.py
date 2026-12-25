import unittest,time,commands
from unittest.mock import patch
import actions
class Commands(unittest.TestCase):
 def test_parse(self):
    self.assertEqual(actions.parse("Open Chrome."),('launch','Chrome'))
    for t in ["don't open chrome","'open chrome'","open chrome?","if ready, lock","open chrome and lock"]:
        self.assertIsNone(actions.parse(t))
    self.assertEqual(actions.parse('stop'),('stop',''))
 def test_polite_launch(self):
    for text,app in [('Hey NYX, could you please open Google Chrome for me?', 'Chrome'),
                     ('Hi! Can you launch Notepad, please?', 'Notepad'),
                     ('Would you open File Explorer for me please?', 'Files'),
                     ('NYX, please start Task Manager.', 'Task Manager'),
                     ('Can you open   Chrome?', 'Chrome')]:
        self.assertEqual(actions.parse(text),('launch',app),text)
 def test_launch_only_direct_requests(self):
    for text in ("Hi, can you not open Chrome for me?", "Can you explain how to open Chrome?",
                 "Hi, can you open Chrome for me and lock Windows?", 'Can you "open Chrome" for me?',
                 "Can you open Chrome if I ask?", "Can you open Chrome.exe --debug?",
                 "Can you open an unknown app?", "Open Chrome?", "Optin Chrome settings.",
                 "Optin Kali.", "Can you open Chrome without opening a window?"):
        self.assertIsNone(actions.parse(text),text)
 def test_arabic_voice_commands(self):
    self.assertEqual(actions.parse('افتح كروم.'),('launch','Chrome'))
    self.assertEqual(actions.parse('ما هو استهلاك الذاكرة؟'),('memory',''))
    self.assertEqual(actions.parse('توقف!'),('stop',''))
    for quoted in ('لا تفتح كروم','افتح كروم؟','"افتح كروم"'):
        self.assertIsNone(actions.parse(quoted))
 def test_stale(self):
    with patch('actions.tasks.apps',return_value=[]):
        self.assertRaises(ValueError,actions.target,'22-1')
 def test_safety(self):
    a=actions.Approvals()
    p=a.offer('lock','', 'Lock')
    self.assertRaises(ValueError,a.take,p['id'],False)
    self.assertEqual(a.take(p['id'],True),('lock',''))
    self.assertRaises(ValueError,a.take,p['id'],True)
    p=a.offer('lock','','Lock')
    with patch('actions.time.monotonic',return_value=time.monotonic()+181):
        self.assertRaises(ValueError,a.take,p['id'],True)
 def test_simulated(self):
    for text,kind in [('lock screen','lock'),('disconnect wi-fi','disconnect'),('lock vault','vault')]:
        self.assertEqual(actions.parse(text)[0],kind)
        self.assertEqual(commands.level(kind,None),'now' if kind=='volume' else 'ask',kind)
