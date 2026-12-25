"""Sound, battery, screenshots, timers, opening files and help."""
import struct,tempfile,time,unittest,zlib
from pathlib import Path
from unittest.mock import patch
import commands,device,run,timers,understand
from world import World

class Everyday(unittest.TestCase):
    def setUp(self):
        self.pc=World()
        self.addCleanup(self.pc.close)
        self.addCleanup(timers._timers.clear)
        self.pc.reset()
    def say(self,text):
        reply=self.pc.ask(text)
        self.pc.finish()
        return reply['message'] if 'message' in reply else reply

    def test_louder_and_quieter_stop_at_the_ends_and_can_be_undone(self):
        self.pc.level=95
        self.say('louder')
        self.assertEqual(self.pc.level,100)
        self.assertIn('already at the top',self.say('louder'))
        self.say('undo')
        self.assertEqual(self.pc.level,95)
        self.pc.level=4
        self.say('quieter')
        self.assertEqual(self.pc.level,0)
        self.assertIn('already at zero',self.say('turn down the volume'))

    def test_mute_twice_and_undo(self):
        self.assertEqual(self.say('mute'),'Sound muted.')
        self.assertEqual(self.say('mute'),'The sound is already muted.')
        self.assertEqual(self.say('undo'),'The sound is on again.')
        self.assertFalse(self.pc.silent)
        self.assertEqual(self.say('undo'),'There is nothing to undo.')

    def test_missing_hardware_is_explained(self):
        with patch('actions.windows_volume',side_effect=OSError),patch('device.mute',side_effect=OSError):
            for text in ('louder','mute'):self.assertEqual(self.say(text),'Windows reports no sound device.')
        with patch('device.battery',return_value=None):self.assertEqual(self.say('battery'),'This PC reports no battery.')
        with patch('device.battery',return_value=dict(percent=100,charging=False,plugged=True,minutes=None)):self.assertEqual(self.say('battery'),'Battery 100%, plugged in.')
        with patch('device.screenshot',side_effect=OSError(28,'No space')):self.assertIn('disk is not full',self.say('take a screenshot'))

    def test_everyday_requests_keep_the_window_in_use(self):
        for text in ('louder','mute','battery','take a screenshot','set a timer for 10 minutes','show timers','what can you do'):
            with self.subTest(text=text):
                self.pc.reset()
                self.say(text)
                self.assertIn('Next',str(self.pc.ask('click next')['pending']))

    def test_screenshot_file_is_a_real_png_and_never_overwrites(self):
        pixels=b''.join(struct.pack('BBBB',b,g,r,0) for r,g,b in [(255,0,0),(0,255,0),(0,0,255),(9,8,7)])
        with tempfile.TemporaryDirectory() as d,patch('device.capture',return_value=(2,2,pixels)),patch('panels.foreground_panel',return_value=None):
            path=ORIGINAL(Path(d))
            raw=path.read_bytes()
            self.assertEqual(raw[:8],b'\x89PNG\r\n\x1a\n')
            self.assertEqual(struct.unpack('>II',raw[16:24]),(2,2))
            data=raw[raw.index(b'IDAT')+4:raw.index(b'IEND')-8]
            self.assertEqual(zlib.decompress(data),b'\0'+bytes([255,0,0,0,255,0])+b'\0'+bytes([0,0,255,9,8,7]))
            with patch('device.datetime') as clock:
                clock.now.return_value.strftime.return_value=path.stem
                second,third=ORIGINAL(Path(d)),ORIGINAL(Path(d))
            # Two pictures in one second both stay, and the first is untouched.
            self.assertEqual(len({path,second,third}),3)
            self.assertEqual(path.read_bytes(),raw)

    def test_times_are_read_exactly_or_not_at_all(self):
        for text,wanted in [('10 minutes',600),('1 hour and 30 minutes',5400),('half an hour',1800),('ten minutes',600),('90 seconds',90),('an hour',3600),
                            ('1 hour, 5 minutes and 3 seconds',3903),('2h',7200),('5 min',300)]:self.assertEqual(understand.seconds(text),wanted,text)
        for text in ('tomorrow','5','10 minutes later','ten','minutes','5 o clock','1 hour 30'):self.assertIsNone(understand.seconds(text),text)

    def test_timers_ring_once_in_one_tab_and_survive_stop(self):
        self.say('set a tea timer for 3 minutes')
        self.say('set a timer for 5 minutes')
        self.say('stop')
        self.assertEqual(len(timers.running()),2)
        for t in timers._timers:t['ends']=time.monotonic()-1
        first=self.pc.session.dispatch('status',dict(tab='a'))
        self.assertEqual([t['label'] for t in first['rang']],['tea',''])
        self.assertEqual(self.pc.session.dispatch('status',dict(tab='a'))['rang'],[])
        self.assertEqual(self.pc.session.dispatch('status',dict(tab='b'))['rang'],[])

    def test_timer_limits_and_cancelling(self):
        for text in ('set a timer for 25 hours','set a timer for 0 seconds'):self.assertIn('24 hours',self.try_say(text))
        self.say('set a tea timer for 3 minutes')
        self.say('set a rice timer for 9 minutes')
        self.assertIn('Which timer?',self.say('cancel the timer'))
        self.assertIn('Tea',self.say('show timers').title())
        self.assertEqual(self.say('cancel the tea timer'),'Timer cancelled.')
        self.assertIn('No timer has that name',self.say('cancel the egg timer'))
        for _ in range(4):self.say('set a timer for 2 minutes')
        self.assertIn('Five timers',self.try_say('set a timer for 2 minutes'))
        self.assertEqual(self.say('cancel all timers'),'5 timers cancelled.')
        self.assertEqual(self.say('show timers'),'No timer is running.')
    def try_say(self,text):
        try:return self.say(text)
        except ValueError as error:return str(error)

    def test_a_timer_does_not_disturb_a_running_task(self):
        with patch('operations.execute',side_effect=lambda step,cancelled:time.monotonic() and 'ok'):
            self.pc.ask('minimize notepad and minimize spotify')
            self.pc.ask('set a timer for 2 minutes')
            self.pc.finish()
        self.assertEqual([r['state'] for r in self.pc.session.plan.read()['steps']],['done','done'])

    def test_documents_open_and_programs_never_run(self):
        documents=self.pc.home/'Documents'
        for name in ('tool.exe','setup.bat','script.py','macro.vbs','page.html','archive.zip','link.lnk','noending'):
            (documents/name).write_text('x')
            with self.subTest(name=name):
                self.pc.events.clear()
                self.pc.ask('open the file '+name)
                self.assertNotIn(('open',str(documents/name)),self.pc.events)
        self.pc.events.clear()
        self.assertIn('could run something',self.say('open the file tool.exe'))
        self.assertEqual(self.pc.events,[('open',str(documents))])
        self.assertTrue(run.VIEWED.isdisjoint({'.exe','.bat','.cmd','.py','.js','.vbs','.ps1','.msi','.lnk','.url','.html','.zip','.docm','.xlsm'}))

    def test_several_matches_ask_and_a_number_opens_instead_of_removing(self):
        for folder in ('Desktop','Downloads'):(self.pc.home/folder/'cv.pdf').write_text(folder)
        reply=self.pc.ask('open my cv')
        self.assertEqual(reply['purpose'],'open')
        self.assertEqual(len(reply['choices']),2)
        for answer in ('2','the second one'):
            with self.subTest(answer=answer):
                self.pc.events.clear()
                again=self.pc.ask('open my cv')
                result=self.pc.ask(answer)
                self.assertNotIn('pending',result)
                self.assertEqual(self.pc.events,[('open',again['choices'][1]['path'])])
        again=self.pc.ask('open my cv')
        self.pc.events.clear()
        self.pc.session.dispatch('command',dict(kind='choose_file',value=again['choices'][0]['id'],tab='a'))
        self.assertEqual(self.pc.events,[('open',again['choices'][0]['path'])])
        self.pc.ask('open my cv')
        self.assertIn('NYX Trash',self.pc.ask('delete the second one')['pending']['title'])
        self.assertIn('no file called',self.say('open my passport'))

    def test_help_comes_from_the_list(self):
        text=self.say('what can you do')
        for group in ('Apps','Files','Sound','Timers'):self.assertIn(group+':',text)
        self.assertIn('Station mode is in Controls > Station mode.',self.say('where is station mode'))
        self.assertIn('Choose microphone',self.say('how do i change the microphone'))
        self.assertIsNone(commands.explain('cook rice'))
        self.assertIsNone(commands.explain('do it'))

ORIGINAL=device.screenshot
