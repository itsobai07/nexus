import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
import launching,actions,voice,server

class Conversation(unittest.TestCase):
    def setUp(self):
        self.session=server.Session()
        model=patch.object(self.session,'begin',return_value={'job':'chat'})
        self.model=model.start()
        self.addCleanup(model.stop)
        launcher=patch('actions.launch',return_value='Launch request sent.')
        self.launch=launcher.start()
        self.addCleanup(launcher.stop)
        # Never wait for, or look at, real browser windows.
        seen=patch('launching.observe',return_value=launching.Outcome('Chrome is open.',True))
        seen.start()
        self.addCleanup(seen.stop)

    def ask(self,text,**options):
        return self.session.dispatch('command',dict(value=text,route='flash',**options))

    def test_repeated_command(self):
        phrase='Hi, Nex. Can you open Chrome for me? Can you open Chrome for me? Can you open Chrome for me?'
        self.assertEqual(voice.clean_transcript(phrase),'Hi, Nex. Can you open Chrome for me?')
        self.ask(phrase)
        self.ask('No, I want you to open it.')
        self.launch.assert_called_once_with('Chrome')
        self.model.assert_not_called()

    def test_supported_apps(self):
        for app in actions.LAUNCH:
            self.ask(f'Hey Nix, could you please open {app} for me?')
            self.launch.assert_called_once_with(app)
            self.launch.reset_mock()
        self.model.assert_not_called()

    def test_problem_descriptions(self):
        with patch('actions.browser_search') as search:
            for text in ('I cannot open Kali. Can you help me figure out why?',
                         'Google Chrome is broken.', 'Please do not open Chrome.',
                         'I need to express some of my problems.', 'I am having trouble at university.',
                         'Open Kali. Do not open Kali.', 'Open Chrome. Open Edge.'):
                self.assertEqual(self.ask(text),{'job':'chat'},text)
                self.assertEqual(self.model.call_args.args[0]['text'],text)
            self.ask('Open Kali',talkOnly=True)
            self.ask('Open Chrome and search for YouTube',talkOnly=True)
            self.launch.assert_not_called()
            search.assert_not_called()

    def test_follow_up(self):
        self.ask('Can we talk about Kali Linux?',tab='a')
        self.session.dispatch('cancel',dict(startingMic=True))
        self.ask('No, I want you to open it.',tab='a')
        self.launch.assert_called_once_with('Kali')

    def test_clarify_without_guessing(self):
        self.assertIn('Which app',self.ask('Can you start NodePet?')['message'])
        self.launch.assert_not_called()
        self.ask('Notepad.')
        self.launch.assert_called_once_with('Notepad')

    def test_no_implicit_app_from_stale_or_ambiguous_reference(self):
        for operation in ('expire','stop','tab','multiple','intervening'):
            self.ask('What is Kali Linux?',tab='a')
            if operation=='stop':self.session.cancel()
            if operation=='multiple':self.ask('Compare Chrome with Edge',tab='a')
            if operation=='intervening':self.ask('Hello',tab='a')
            with patch('server.time.monotonic',return_value=1e20 if operation=='expire' else 1):
                result=self.ask('Open it.',tab='b' if operation=='tab' else 'a',history=['open Chrome','Chrome'])
                self.assertIn('Which app',result['message'])
        self.launch.assert_not_called()

    def test_search_in_browser(self):
        with patch.dict(actions.LAUNCH,Chrome=[Path(__file__),'--new-window']),patch('actions.subprocess.Popen') as start:
            for phrase,host,field,value in [
                ('Can you open Chrome and search for YouTube?', 'www.google.com','q','YouTube'),
                ('Hi, Nex. Open Chrome, and then search YouTube for R&B #1!', 'www.youtube.com','search_query','R&B #1')]:
                self.ask(phrase)
                start.assert_called_once()
                args=start.call_args.args[0]
                self.assertEqual(args[:-1],actions.LAUNCH['Chrome'])
                url=urlsplit(args[-1])
                self.assertEqual((url.scheme,url.hostname,parse_qs(url.query)),('https',host,{field:[value]}))
                start.reset_mock()
            self.ask('Open Chrome and search for YouTube and close Notepad.')
            self.assertRaises(ValueError,self.ask,'Search YouTube for password: fake')
            start.assert_not_called()
        self.launch.assert_not_called()
        self.model.assert_not_called()
