"""Apps that run as administrator are out of reach. NYX must say so instead of failing without a reason."""
import subprocess,unittest
from types import SimpleNamespace
from unittest.mock import patch
import catalog,device,interaction,launching,tasks
from world import World

PROBE=interaction.probe      # the real one, before the pretend PC replaces it

class Admin(unittest.TestCase):
    def setUp(self):
        self.pc=World()
        self.addCleanup(self.pc.close)
        self.pc.reset()

    def test_the_reason_is_given_before_anything_is_tried(self):
        row=dict(self.pc.open('GCC','GIGABYTE CONTROL CENTER'),admin=True)
        with patch('interaction.helper',side_effect=AssertionError('tried')),patch.object(tasks,'win',True):
            for extra in ({},dict(capture=True),dict(action=dict(item={},text=''))):
                with self.assertRaisesRegex(ValueError,'runs as administrator'):PROBE(row,lambda:False,**extra)

    def test_capture_passes_the_reason_on(self):
        self.pc.open('GCC','GIGABYTE CONTROL CENTER')
        self.pc.windows[-1]['admin']=True
        row=self.pc.windows[-1]
        with patch('interaction.probe',side_effect=ValueError(tasks.ADMIN)):
            with self.assertRaisesRegex(ValueError,'runs as administrator'):
                self.pc.session.dispatch('command',dict(kind='window_frame',value=dict(id=row['id'],title=row['title']),tab='a'))

    @unittest.skipUnless(tasks.win,'Windows')
    def test_this_program_is_not_seen_as_higher_than_itself(self):
        self.assertEqual(tasks.above,not tasks.elevated(tasks.k.GetCurrentProcess()))

class Heat(unittest.TestCase):
    def test_strange_driver_answers_are_no_temperature(self):
        for text,value in (('46\n',46),('45.70\n',46),('N/A\n',None),('',None),('[Not Supported]',None),('900',None),('-3',None)):
            with self.subTest(text=text),patch('subprocess.run',return_value=SimpleNamespace(stdout=text)),patch('pathlib.Path.is_file',return_value=True):
                self.assertEqual(device.gpu_temperature(),value)
        with patch('subprocess.run',side_effect=subprocess.TimeoutExpired('x',5)),patch('pathlib.Path.is_file',return_value=True):self.assertIsNone(device.gpu_temperature())
        with patch('pathlib.Path.is_file',return_value=False),patch('subprocess.run',side_effect=AssertionError):self.assertIsNone(device.gpu_temperature())

    def test_gcc_is_offered_and_opens_only_after_yes(self):
        pc=World()
        self.addCleanup(pc.close)
        pc.inventory['gcc']=catalog.Entry('GCC','Start','GCC!App')
        pc.reset()
        reply=pc.ask('how much are rpm of my laptop fans ?')
        self.assertEqual(reply['suggest'],'open gcc')
        self.assertIn('fan speed',reply['say'])
        self.assertEqual(pc.events,[])
        pc.ask('yes')
        self.assertEqual(pc.events,[('launch','GCC')])

class Opening(unittest.TestCase):
    """What NYX believes about a window that did or did not come."""
    def see(self,label,before,*frames,**extra):
        frames=list(frames)
        def rows():return frames.pop(0) if len(frames)>1 else frames[0]
        with patch('tasks.apps',rows),patch('launching.time.sleep') as wait:
            return launching.observe(label,before,**extra),wait.call_count
    def row(self,name,title,number,active=True,cls='Fake'):
        return dict(tasks.window_row(number,7,number,name,title,cls,5),active=active,hung=False,admin=False)

    def test_an_app_under_another_name_is_recognized(self):
        old,new=self.row('chrome','Mail',1,False),self.row('mintty','MINGW64:/c/Users',2)
        out,_=self.see('Git Bash',[old],[old,new])
        self.assertTrue(out.verified)
        self.assertEqual(out.window['id'],new['id'])

    def test_windows_questions_and_crowds_are_not_the_app(self):
        old=self.row('chrome','Mail',1,False)
        for rows in ([self.row('PickerHost','Let apps access your location',2)],[self.row('explorer','Error',2,cls='#32770')],[self.row('a','A',2),self.row('b','B',3,False)],[self.row('a','A',2,False)],[self.row('msedge','NEXUS // Command',2)]):
            with self.subTest(rows=rows[0]['title']):self.assertFalse(self.see('Git Bash',[old],[old,*rows])[0].verified)

    def test_an_app_that_is_already_open_is_answered_quickly(self):
        gcc=self.row('GCC','GIGABYTE CONTROL CENTER',1,False)
        out,waits=self.see('GCC',[gcc],[gcc],exe='gcc',attempts=70)
        self.assertEqual((str(out),out.verified,out.window['id']),('GCC is already open.',False,gcc['id']))
        self.assertLessEqual(waits,17)

    def test_a_slow_app_is_still_waited_for(self):
        old,gcc=self.row('chrome','Mail',1),self.row('GCC','GIGABYTE CONTROL CENTER',2)
        out,_=self.see('GCC',[old],*[[old]]*50,[old,gcc],exe='gcc',attempts=70)
        self.assertTrue(out.verified)

    def test_protected_windows_say_why_and_stay_it(self):
        pc=World()
        self.addCleanup(pc.close)
        for name,title,admin,reason in (('WindowsTerminal','Work shell',False,'terminal'),('Taskmgr','Task Manager',True,'administrator'),('dwm','Frame',False,'Windows itself')):
            with self.subTest(name=name):
                pc.reset()
                pc.open(name,title)
                pc.windows[-1]['admin']=admin
                for _ in range(2):
                    with self.assertRaisesRegex(ValueError,reason):pc.ask('close '+title if _==0 else 'close it')
                self.assertFalse([e for e in pc.events if e[:2]==('window','close')])
        self.assertTrue(tasks.window_row(1,2,3,'WindowsTerminal','x','y',1)['canArrange'])
        self.assertFalse(interaction.eligible(dict(self.row('WindowsTerminal','x',5),state='normal')))
