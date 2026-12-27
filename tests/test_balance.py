"""One balance reading may serve a few quick messages, but can never let spending pass a limit."""
import tempfile,time,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import Mock,patch
import file_requests,nyx,operations,organizer
from world import World
REAL=nyx.balance

class Balance(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.read=Mock(return_value=1400000)
        for name,value in [('nyx.DATA',Path(temp.name)),('nyx.balance',self.read)]:
            guard=patch(name,value);guard.start();self.addCleanup(guard.stop)
        nyx.forget_balance();nyx._anchor=None
        self.addCleanup(nyx.forget_balance)

    def test_three_quick_messages_ask_once_and_each_cost_is_taken_off(self):
        self.assertEqual(nyx.available({}),1400000)
        for spent in (1000,2000):
            nyx.settle(nyx.reserve(1000,1400000),1000)
            self.assertEqual(nyx.available({}),1400000-spent)
        self.assertEqual(self.read.call_count,1)

    def test_it_asks_again_after_five_minutes_near_the_reserve_and_after_trouble(self):
        nyx.available({})
        with patch('time.monotonic',return_value=time.monotonic()+301):nyx.available({})
        self.assertEqual(self.read.call_count,2)
        nyx.forget_balance()
        nyx.available({})
        self.assertEqual(self.read.call_count,3)
        nyx.settle(nyx.reserve(1390000,1400000),1390000)
        nyx.available({})
        self.assertEqual(self.read.call_count,4)

    def test_a_held_cost_counts_until_it_is_settled(self):
        nyx.available({})
        nyx.reserve(5000,1400000)
        self.assertEqual(nyx.available({}),1395000)

    def test_a_dollar_stays_a_dollar_whatever_the_reserve_is(self):
        answer=Mock(status=200);answer.read.return_value=b'{"is_available":true,"balance_infos":[{"currency":"USD","total_balance":"1.19"}]}'
        with patch('http.client.HTTPSConnection') as http:
            http.return_value.getresponse.return_value=answer
            self.assertEqual(REAL({}),1190000)
    def test_the_real_money_is_the_only_limit(self):
        for start in (600000,1100000):
            with self.subTest(start=start):
                (nyx.DATA/'usage.sqlite3').unlink(missing_ok=True)
                nyx.forget_balance()
                real=[start]
                self.read.side_effect=lambda headers:real[0]
                for _ in range(260):
                    try:slot=nyx.reserve(5000,nyx.available({}))
                    except ValueError:break
                    nyx.settle(slot,5000)
                    real[0]-=5000
                else:self.fail('no limit stopped the spending')
                self.assertGreaterEqual(real[0],nyx.FLOOR);self.assertLess(real[0],10000)
        with self.assertRaisesRegex(ValueError,'credit is used up .*0.00 left.*platform.deepseek.com'):nyx.reserve(5000,2000)
    def test_the_counter_shows_the_account_and_the_book_follows_it(self):
        self.read.return_value=600000
        with patch('nyx.key',return_value='k'):
            c=nyx.credit();self.assertEqual((c['left'],c['live'],c['ago']),(600000,True,0));nyx.settle(nyx.reserve(3000,600000),4000);self.assertEqual(nyx.credit()['left'],596000);self.assertEqual(self.read.call_count,1)
            # Another program used the same key: 50000 are gone, the book only knows 4000.
            self.read.return_value=550000;later=time.monotonic()+1000
            with patch('time.monotonic',return_value=later):c=nyx.credit();self.assertEqual((c['left'],c['today']),(550000,50000))
            # He topped it up: that is no negative cost.
            self.read.return_value=5550000
            with patch('time.monotonic',return_value=later+1000):c=nyx.credit();self.assertEqual((c['left'],c['today']),(5550000,50000))
            self.read.side_effect=OSError()
            with patch('time.monotonic',return_value=later+2000):c=nyx.credit();self.assertEqual((c['left'],c['live'],c['ago']),(5550000,False,1000))

class Prices(unittest.TestCase):
    def test_repeated_text_and_quiet_hours_cost_less(self):
        usage=dict(prompt_tokens=10000,completion_tokens=100,prompt_cache_hit_tokens=9000)
        self.assertEqual(nyx.price(nyx.FLASH,usage),474)          # 9000 x .006 + 1000 x .3 + 100 x 1.2
        self.assertEqual(nyx.price(nyx.FLASH,usage,False),237)
        self.assertEqual(nyx.price(nyx.PRO,usage),2112)

    def test_a_doubtful_report_counts_in_full(self):
        full=nyx.price(nyx.FLASH,dict(prompt_tokens=100,completion_tokens=10))
        self.assertEqual(full,42)
        for odd in (-1,101,None,'90',True):self.assertEqual(nyx.price(nyx.FLASH,dict(prompt_tokens=100,completion_tokens=10,prompt_cache_hit_tokens=odd)),full,odd)
        for bad in ({},dict(prompt_tokens=0,completion_tokens=1),dict(prompt_tokens=5,completion_tokens=-1),dict(prompt_tokens='5',completion_tokens=1)):self.assertIsNone(nyx.price(nyx.FLASH,bad))

    def test_peak_hours(self):
        at=lambda day,hour,minute=0:nyx.peak(datetime(2026,12,day,hour,minute,tzinfo=timezone.utc))
        self.assertEqual([at(23,h) for h in (0,1,3,4,5,6,9,10,22)],[False,True,True,False,False,True,True,False,False])
        self.assertFalse(at(26,2));self.assertFalse(at(27,7));self.assertTrue(at(23,3,59))

class Searches(unittest.TestCase):
    def test_sample_files_never_appear_unless_named(self):
        pc=World()
        self.addCleanup(pc.close)
        pc.reset()
        (organizer.SAMPLE/'recipe.md').write_text('x')
        reply=pc.ask('find recipe.md')
        pc.finish()
        self.assertIn('No matches',pc.session.plan.read()['outcome'])
        refs,_=file_requests.search(operations.HOME,'recipe.md in the test-sandbox',lambda:False)
        self.assertEqual(len(refs),1)
        (organizer.SAMPLE/'app.py').write_text('x')
        self.assertIn('SAMPLE',pc.ask('organize sample downloads')['pending']['title'])
