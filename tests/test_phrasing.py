"""Spelling questions, "later", and names of apps that are not open."""
import time,unittest
import phrasing
from world import World

class Phrasing(unittest.TestCase):
    def setUp(self):
        self.pc=World()
        self.addCleanup(self.pc.close)
        self.pc.reset()

    def test_yes_runs_the_suggestion_once(self):
        for yes in ('yes','Yes please','ok','yep.'):
            with self.subTest(yes=yes):
                self.pc.reset()
                self.assertEqual(self.pc.ask('opne chrome')['suggest'],'open chrome')
                self.assertEqual(self.pc.events,[])
                self.pc.ask(yes)
                self.assertEqual(self.pc.events,[('launch','Chrome')])
                # A second yes answers nothing, so nothing happens again.
                self.pc.ask(yes)
                self.assertEqual(len([e for e in self.pc.events if e[0]=='launch']),1)

    def test_a_suggestion_that_needs_approval_still_asks(self):
        self.pc.ask('close spotfy')
        reply=self.pc.ask('yes')
        self.assertIn('Spotify',reply['pending']['title'])
        self.assertEqual(self.pc.events,[])

    def test_anything_but_yes_drops_it(self):
        for between in ('no','what time is it','nope i meant something else'):
            with self.subTest(between=between):
                self.pc.reset()
                self.pc.ask('opne chrome')
                self.pc.ask(between)
                self.pc.ask('yes')
                self.assertNotIn(('launch','Chrome'),self.pc.events)
        self.pc.reset()
        self.pc.ask('opne chrome')
        self.pc.ask('yes',tab='b')
        self.assertNotIn(('launch','Chrome'),self.pc.events)
        self.pc.ask('opne chrome')
        tab,_,text=self.pc.session.suggestion
        self.pc.session.suggestion=(tab,time.monotonic()-1,text)
        self.pc.ask('yes')
        self.assertNotIn(('launch','Chrome'),self.pc.events)

    def test_risky_words_and_quotes_are_never_guessed(self):
        for text in ('delte report.pdf','sned email','instal discord','uninstal chrome','kil chrome','shutdwon laptop','open instaler','"opne chrome"',"'opne chrome'",
                     'delete spotfy','open delete account','pya bill'):
            with self.subTest(text=text):self.assertIsNone(phrasing.correction(text))

    def test_two_similar_names_are_no_answer(self):
        self.assertIsNone(phrasing.close('stean',{'steam','stean!','steak'}-{'stean!'}))
        self.assertEqual(phrasing.close('spotfy',{'spotify','discord'}),'spotify')
        self.assertIsNone(phrasing.close('abc',{'abcd'}))

    def test_an_installed_app_without_a_window_is_explained(self):
        self.assertEqual(self.pc.ask('close calculator')['message'],'Calculator has no open window.')
        self.assertEqual(self.pc.events,[])

    def test_later_never_acts_even_with_a_card_request(self):
        for text in ('close notepad later','delete report.pdf when i tell you','open chrome if it rains','click send tomorrow'):
            reply=self.pc.ask(text)
            self.assertNotIn('pending',reply)
            self.assertIn('nothing was done',reply['message'])
        self.assertEqual(self.pc.events,[])
        self.pc.ask('save note buy milk tomorrow')
        self.pc.finish()
        self.assertIn('buy milk tomorrow',str(self.pc.ask('what do you remember')))

    def test_minimize_all_comes_back_with_undo(self):
        self.pc.windows[2]['state']='maximized'
        self.pc.ask('minimize all windows')
        self.assertTrue(all(w['state']=='minimized' for w in self.pc.windows))
        self.pc.ask('undo')
        self.assertEqual([w['state'] for w in self.pc.windows][:3],['normal','normal','maximized'])
