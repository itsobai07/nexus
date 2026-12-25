"""The newest file, apps side by side, and clear times."""
import os,time,unittest
from datetime import datetime
from pathlib import Path
import file_requests,timers
from world import World

class Newest(unittest.TestCase):
    def setUp(self):
        self.pc=World();self.addCleanup(self.pc.close);self.pc.reset()
        self.down=self.pc.home/'Downloads'
        for i,name in enumerate(('old.pdf','new.pdf','newer.txt','half.pdf.crdownload','setup.exe')):
            (self.down/name).write_text('x');os.utime(self.down/name,(1e9+i,1e9+i))
        for old in ('Documents/report.pdf','Desktop/Receipts/invoice1.pdf'):os.utime(self.pc.home/old,(5e8,5e8))

    def opened(self):return [Path(e[1]).name for e in self.pc.events if e[0]=='open']

    def test_the_newest_of_a_kind_opens(self):
        self.pc.ask('find the newest pdf in my downloads and open it');self.assertEqual(self.opened(),['new.pdf'])
        self.pc.events.clear();self.pc.ask('open the latest document');self.assertEqual(self.opened(),['newer.txt'])

    def test_finding_does_not_open_but_it_is_remembered(self):
        self.assertIn('new.pdf',self.pc.ask('find the newest pdf')['message']);self.assertEqual(self.opened(),[])
        self.pc.ask('open it');self.assertEqual(self.opened(),['new.pdf'])

    def test_a_program_is_never_started(self):
        self.pc.ask('open my last download');self.assertEqual(self.opened(),['Downloads'])

    def test_screenshots_come_from_their_folder(self):
        self.assertIn('no screenshot',self.pc.ask('open my last screenshot')['message'])
        shots=self.pc.home/'Pictures'/'Screenshots';shots.mkdir(parents=True);(shots/'a.png').write_text('x')
        self.pc.ask('open my last screenshot');self.assertEqual(self.opened(),['a.png'])

    def test_other_latest_things_are_talk(self):
        for text in ('show me the latest news','what is the latest version of python','open my last message','find the newest member'):self.assertFalse([e for e in self.pc.events if e[0]=='open'],self.pc.ask(text))

    def test_two_apps_side_by_side(self):
        self.pc.ask('open notepad and spotify side by side');self.pc.finish()
        self.assertEqual([e[1] for e in self.pc.events if e[0]=='place'],['Untitled - Notepad','Spotify'])

    def test_a_morning_is_a_morning(self):
        now=datetime(2026,12,22,20,30)
        for text,wanted in (('tomorrow morning at 9','23 09:00'),('tomorrow evening at 7','23 19:00'),('tomorrow afternoon at 3','23 15:00'),('sunday morning at 10','27 10:00')):self.assertEqual(timers.moment(text,now).strftime('%d %H:%M'),wanted,text)
        self.assertIsNone(timers.moment('tomorrow morning at 9 in the evening',now))
