import unittest
from unittest.mock import patch
import actions,server,nyx,voice

class Followups(unittest.TestCase):
    def test_recent_chat_budgets_and_topic_recall(self):
        history=[line for n in range(26) for line in ('question '+str(n),'answer '+str(n))]
        self.assertEqual(nyx.conversation_history(history),history[-40:])
        self.assertEqual(nyx.conversation_history(history,8,4800),history[-16:])
        self.assertEqual(nyx.conversation_history(history[:-1]),[])
        self.assertEqual(nyx.conversation_history(['old','large','a','b'],budget=4),['a','b'])
        with patch('models.Job',side_effect=AssertionError('cloud')),patch('actions.launch',side_effect=AssertionError('launch')):
            def ask(q):
                return server.Session().dispatch('command',dict(value=q,route='flash',history=history))
            history[-28]='open Chrome'
            result=ask('What did I ask about Chrome?')
            self.assertTrue(result['private'])
            self.assertIn('open Chrome',result['message'])
            self.assertIn('question 25',ask('what was my last message?')['message'])
            self.assertIn('answer 25',ask('what were we talking about?')['message'])
            self.assertNotIn('question 0',ask('what did I ask about question 0?')['message'])

    def test_code_words_are_not_secrets(self):
        for ok in ('password = input("Password: ")','LED_PIN = 13','token = 5','password: str','token = user.token',
                   'const int pin[]={25,26,27};','api_key = os.environ["KEY"]'):
            self.assertFalse(nyx.has_secret(ok),ok)
        for bad in ('password = "hunter22"','password: hunter2','if password == "admin123":','API_KEY=abcd1234','pin = 4821',
                    'nvapi-x','sk-abcdefghijkl','Authorization: Bearer abcdefghij','-----BEGIN RSA PRIVATE KEY-----'):
            self.assertTrue(nyx.has_secret(bad),bad)
        with patch('nyx.key',return_value='stored-value-123'):
            self.assertTrue(nyx.has_secret('print("stored-value-123")'))

    def test_login_code_does_not_block_the_next_message(self):
        code='```python\npassword = input("Password: ")\n```'
        self.assertEqual(nyx.conversation_history(['login please',code]),['login please',code])
        self.assertEqual(nyx.conversation_history(['a','password = "hunter22"','b','c']),['b','c'])
        self.assertEqual(nyx.conversation_history(['a','','b','c']),['b','c'])
        with patch('models.Job') as job:
            job.return_value.id='j'
            server.Session().dispatch('command',dict(value='now make it shorter',route='flash',history=['login please',code]))
            self.assertEqual(job.call_args.args[0]['history'],['login please',code])

    def test_typed_credentials_are_still_refused(self):
        with patch('models.Job') as job:
            for text in ('my password: hunter2','remember that my token = abcd1234'):
                for route in ('pro','nvidia'):
                    try:reply=server.Session().dispatch('command',dict(value=text,route=route))
                    except ValueError:continue
                    self.assertNotIn('pending',reply)
            job.assert_not_called()

    def test_code_history_reaches_preview_and_model(self):
        code='Here is Python.\n'+'# example\n'*160+'def greet():\n    print("Hello")'
        history=['Write some Python',code]
        for route in ('pro','nvidia','flash'):
            s=server.Session()
            with patch('models.Job') as job:
                result=s.dispatch('command',dict(value='make it more complex',route=route,history=history))
                if route!='flash':
                    job.assert_not_called()
                    p=result['pending']
                    self.assertEqual(p['preview']['history'],history)
                    s.dispatch('confirm',dict(id=p['id']))
                sent=nyx.history_messages(job.call_args.args[0])
                self.assertEqual(sent,[dict(role='user',content=history[0]),dict(role='assistant',content=code)])

    def test_provider_switch_needs_approval(self):
        s=server.Session()
        with patch('models.Job') as job:
            response=s.dispatch('command',dict(value='change to C++',route='flash',previousProvider='nvidia',
                                             history=['Python please','print(42)']))
            self.assertIn('DeepSeek Flash',response['pending']['title'])
            job.assert_not_called()
            s.cancel()
            self.assertRaises(ValueError,s.dispatch,'confirm',dict(id=response['pending']['id']))

    def test_app_routing_and_correction(self):
        s=server.Session()
        with patch('actions.launch',return_value='GCC is open.') as start,patch('models.Job') as job:
            for text in ('open GCC','Open G C C.', 'Open Gigabyte Control Center.'):
                s.dispatch('command',dict(value=text,route='flash'))
                start.assert_called_once_with('GCC')
                start.reset_mock()
            job.assert_not_called()
            s.dispatch('command',dict(value='you opened cotrol panel not settings',route='flash'))
            self.assertTrue(job.call_args.args[0]['talkOnly'])
            start.assert_not_called()

    def test_windows_targets_and_observed_status(self):
        self.assertEqual(actions.LAUNCH['GCC'][0].name,'LaunchGCC.exe')
        self.assertEqual(actions.LAUNCH['Settings'][1],'ms-settings:')
        with patch('pathlib.Path.is_file',return_value=True),patch('actions.subprocess.Popen') as launch,patch('tasks.apps') as apps,patch('time.sleep'):
            for name,exe in [('GCC','GCC'),('Settings','SystemSettings')]:
                apps.return_value=[dict(name=exe)]
                self.assertIn('is open',actions.launch(name))
                self.assertEqual(launch.call_args.args[0],actions.LAUNCH[name])
                apps.return_value=[dict(name='explorer')]
                self.assertIn("couldn't confirm",actions.launch(name))

    def test_screen_questions_are_local(self):
        for q in ('can you see my screen now','how can I make you see my screen ?'):
            self.assertIn('Share snapshot',server.Session().dispatch('command',dict(value=q,route='flash'))['message'])

    def test_confidence_flags_poor_words_not_punctuation(self):
        def score(value):
            return voice.uncertain_tokens(dict(transcription=[dict(tokens=[
                dict(text='[_BEG_]',p=.01),dict(text='open',p=.99),
                dict(text='GCC',p=value),dict(text='.',p=.04)])]))
        self.assertFalse(score(.92))
        self.assertTrue(score(.09))
