"""Controls of the PC: the right window, a card for everything that cannot be taken back, and alarms that survive."""
import json,os,tempfile,time,unittest
from datetime import datetime,timedelta
from pathlib import Path
from unittest.mock import Mock,patch
import control,interaction,tasks,timers
REAL={name:getattr(control,name) for name in ('press','power','stay','brightness','empty_bin','bin_size')}
STORE=timers.store
from world import World

class Pretend(unittest.TestCase):
    def setUp(self):
        self.pc=World()
        self.addCleanup(self.pc.close)
        self.pc.reset()

class Cards(Pretend):
    def test_nothing_final_happens_without_its_card(self):
        for text,event in (('shut down my pc','power'),('restart my laptop','power'),('sign out','power'),('put my laptop to sleep','power'),('empty the recycle bin','empty'),('close this tab','press'),('paste it','press'),('close all windows','window')):
            with self.subTest(text=text):
                self.pc.reset()
                reply=self.pc.ask(text)
                self.assertIn('pending',reply)
                self.assertEqual(self.pc.events,[])
                self.pc.ask('yes');self.assertEqual(self.pc.events,[])
                self.pc.confirm(self.pc.session.pending)
                self.assertEqual(self.pc.events[0][0],event)
                with self.assertRaises(ValueError):self.pc.confirm(reply['pending'])

    def test_talking_about_it_is_not_asking_for_it(self):
        for text in ('do not shut down my pc','why did my pc shut down','what if i restart my laptop','he said empty the recycle bin','how do i empty the recycle bin','my laptop went to sleep','shut down later','"shut down my pc"','should i restart my pc','dont close all windows'):
            with self.subTest(text=text):
                self.pc.reset()
                self.assertNotIn('pending',self.pc.ask(text))
                self.assertFalse([e for e in self.pc.events if e[0]!='chat'])

    def test_the_bin_must_be_the_one_on_the_card(self):
        pending=self.pc.ask('empty the recycle bin')['pending']
        self.assertEqual([r['value'] for r in pending['details']['rows']],['3','5 MB'])
        self.pc.trash=(4,6*2**20)
        with self.assertRaisesRegex(ValueError,'changed'):self.pc.confirm(pending)
        self.assertEqual(self.pc.events,[])
        self.pc.trash=(0,0)
        with self.assertRaisesRegex(ValueError,'already empty'):self.pc.ask('empty the recycle bin')

    def test_closing_many_lists_each_one_and_spares_the_rest(self):
        self.pc.open('msedge','NEXUS // Command [1]');self.pc.open('WindowsTerminal','shell');self.pc.open('PickerHost','Let an app see your screen?','','Shell_SystemDialog')
        self.pc.open('GCC','GIGABYTE');self.pc.windows[-1]['admin']=True
        self.pc.events.clear()
        pending=self.pc.ask('close everything')['pending']
        names=[r['label'] for r in pending['details']['rows']]
        self.assertEqual(len(names),6)
        self.assertFalse({'msedge','WindowsTerminal','GCC','PickerHost'}&set(names))
        # One gets a new title before the approval, so it is no longer the window on the card.
        self.pc.windows[1]['title']='exam.txt - Notepad'
        said=self.pc.confirm(pending)['message']
        self.assertIn('Closed 5 of 6',said);self.assertIn('notes.txt',said)
        self.assertIn('exam.txt - Notepad',[w['title'] for w in self.pc.windows])

    def test_them_means_only_what_the_task_opened(self):
        self.pc.ask('open notepad and spotify');self.pc.finish()
        pending=self.pc.ask('close them')['pending']
        self.assertEqual(sorted(r['value'] for r in pending['details']['rows']),['Spotify','Untitled - Notepad'])

    def test_stop_ends_closing_many(self):
        pending=self.pc.ask('close everything')['pending']
        s=self.pc.session
        real=self.pc.act
        def act(key,op,expected=None):
            s.emergency_stop()
            return real(key,op,expected)
        with patch('tasks.act',act):self.pc.confirm(pending)
        self.assertEqual(len([e for e in self.pc.events if e[1]=='close']),1)

    def test_keys_need_a_window_in_use(self):
        self.pc.session.emergency_stop()
        self.assertIn('Which window',self.pc.ask('scroll down')['message'])
        self.pc.ask('focus notepad');self.pc.events.clear()
        self.assertIn('no browser tabs',self.pc.ask('close this tab')['message'])
        self.assertEqual(self.pc.events,[])

class Keys(unittest.TestCase):
    """The one function that sends keys. It must know exactly where they go."""
    def setUp(self):
        self.row=dict(tasks.window_row(1,2,3,'notepad','notes','x',1),state='normal',hung=False,admin=False)
        self.user=Mock();self.user.GetAsyncKeyState.return_value=0;self.user.GetForegroundWindow.return_value=3
        for p in (patch('control.c.windll',Mock(user32=self.user)),patch('control.time.sleep'),patch('tasks.apps',lambda:[self.row]),patch('tasks.act',lambda *a:tasks.result(True,'ok'))):
            p.start();self.addCleanup(p.stop)
    def sent(self):return [(call.args[0],call.args[2]&2) for call in self.user.keybd_event.call_args_list]

    def test_keys_go_down_and_up_again(self):
        REAL['press'](self.row,'save')
        self.assertEqual(self.sent(),[(0x11,0),(0x53,0),(0x53,2),(0x11,2)])

    def test_nothing_is_sent_to_the_wrong_place(self):
        shown=dict(self.row)
        cases={'another window in front':lambda:setattr(self.user.GetForegroundWindow,'return_value',99),'title changed':lambda:self.row.update(title='bank'),
               'held key':lambda:setattr(self.user.GetAsyncKeyState,'return_value',0x8000)}
        for name,change in cases.items():
            with self.subTest(name):
                self.row.update(title='notes');self.user.GetForegroundWindow.return_value=3;self.user.GetAsyncKeyState.return_value=0
                change()
                with self.assertRaises(ValueError):REAL['press'](shown,'save')
        self.user.GetAsyncKeyState.return_value=0
        for bad in (dict(admin=True),dict(name='WindowsTerminal'),dict(name='powershell'),dict(name='KeePass'),dict(state='minimized')):
            with self.subTest(bad),self.assertRaises(ValueError):REAL['press'](dict(shown,**bad),'save')
        with patch('tasks.act',lambda *a:tasks.result(False,'no')),self.assertRaises(ValueError):REAL['press'](shown,'save')
        with self.assertRaises(ValueError):REAL['press'](shown,'format c:')
        self.assertEqual(self.sent(),[])

class Power(unittest.TestCase):
    def test_a_shutdown_waits_and_stop_takes_it_back(self):
        self.addCleanup(setattr,control,'leaving',None)
        with patch('control.subprocess.run',return_value=Mock(returncode=0)) as run:
            self.assertFalse(REAL['stay']())
            run.assert_not_called()
            REAL['power']('shutdown')
            self.assertEqual(run.call_args.args[0][1:],['/s','/t','30'])
            self.assertTrue(REAL['stay']())
            self.assertEqual(run.call_args.args[0][1:],['/a'])
            self.assertFalse(REAL['stay']())
        with patch('control.subprocess.run',return_value=Mock(returncode=1)),self.assertRaises(ValueError):REAL['power']('restart')
        self.assertIsNone(control.leaving)
        with self.assertRaises(KeyError):REAL['power']('format')

    def test_brightness_only_ever_sends_a_number(self):
        with patch('control.powershell',return_value='40') as shell,patch('control.time.sleep'):
            self.assertEqual(REAL['brightness'](250),40)
            self.assertIn('[byte]100}',shell.call_args_list[0].args[0])
            with self.assertRaises(ValueError):REAL['brightness']('5}; Remove-Item x')
        with patch('control.powershell',side_effect=OSError),self.assertRaisesRegex(ValueError,'does not let'):REAL['brightness']()

class Alarms(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.file=Path(temp.name)/'x'/'alarms.json'
        p=patch('timers.store',lambda:self.file);p.start();self.addCleanup(p.stop)
        timers.forget_loaded();self.addCleanup(timers.forget_loaded)

    def test_an_alarm_survives_a_restart_and_rings_once(self):
        when=datetime.now()+timedelta(hours=1)
        timers.alarm(when,'study')
        timers.forget_loaded()
        self.assertEqual(timers.rung(when.timestamp()-1),[])
        self.assertEqual([(r['label'],r['missed']) for r in timers.rung(when.timestamp()+1)],[('study',False)])
        timers.forget_loaded()
        self.assertEqual(timers.rung(when.timestamp()+2),[])

    def test_a_missed_alarm_says_so(self):
        when=datetime.now()+timedelta(minutes=1)
        timers.alarm(when,'')
        self.assertTrue(timers.rung(when.timestamp()+3600)[0]['missed'])

    def test_a_damaged_file_is_not_a_crash(self):
        self.file.parent.mkdir()
        for bad in ('','{','[{"id":1}]','{"a":1}','[{"id":"a","label":"b","when":"soon"}]'):
            self.file.write_text(bad,encoding='utf8');timers.forget_loaded()
            self.assertEqual(timers.alarms(),[],bad)
        timers.alarm(datetime.now()+timedelta(hours=1));self.assertEqual(len(json.loads(self.file.read_text())),1)

    def test_times_mean_what_people_mean(self):
        now=datetime(2026,12,22,20,30)
        for text,extra,wanted in (('7',{},'23 07:00'),('9',{},'22 21:00'),('5',dict(daytime=True),'23 17:00'),('9',dict(daytime=True),'23 09:00'),('tomorrow at 5',{},'23 17:00'),('tomorrow at 5 am',{},'23 05:00'),
                                  ('7',dict(waking=True),'23 07:00'),('tonight at 9',{},'22 21:00'),('noon',{},'23 12:00'),('8 o clock',{},'23 08:00'),('12 am',{},'23 00:00'),('sunday at 8',{},'27 08:00')):
            with self.subTest(text=text,**extra):self.assertEqual(timers.moment(text,now,**extra).strftime('%d %H:%M'),wanted)
        for text in ('25','7:75','13 pm','today at 6','soon','10 minutes','at','tomorrow','0 am'):self.assertIsNone(timers.moment(text,now),text)

    def test_the_real_file_is_in_the_nyx_folder(self):
        with patch.dict(os.environ,LOCALAPPDATA='C:/x'):self.assertEqual(STORE().parts[-2:],('Nexus05','alarms.json'))
