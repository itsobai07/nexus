"""Writing files with the AI: one card, new files only, all or nothing, and never run."""
import threading,time,unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
import making,models,nyx,server
SHOW=making.show
from world import World
ORDER='open VScode and start writing a C++ code in it regarding counting the number of students and there grades and the date of birth'

class Making(unittest.TestCase):
    def setUp(self):
        self.pc=World()
        self.addCleanup(self.pc.close)
        self.pc.reset()
        self.folder=self.pc.home/'Documents'/'NEXUS'
    def files(self):return sorted(p.name for p in self.folder.glob('*')) if self.folder.exists() else []
    def make(self,text=ORDER):
        reply=self.pc.ask(text)
        self.assertIn('pending',reply,reply)
        self.pc.confirm(reply['pending']);self.pc.finish()
        return self.pc.session.plan.read()

    def test_the_order_is_one_card_then_three_steps(self):
        pending=self.pc.ask(ORDER)['pending']
        self.assertEqual(self.pc.events,[]);self.assertEqual(self.files(),[])
        rows={r['label']:r['value'] for r in pending['details']['rows']}
        self.assertEqual((rows['Language'],rows['Open in'],rows['Save in']),('C++','Visual Studio Code','Documents/NEXUS/students_grades_date.cpp'))
        self.pc.confirm(pending);self.pc.finish()
        plan=self.pc.session.plan.read()
        self.assertEqual([s['state'] for s in plan['steps']],['done']*3)
        self.assertEqual((self.folder/'students_grades_date.cpp').read_text(),'int main(){\n    return 0;\n}\n')
        self.assertEqual([e[0] for e in self.pc.events],['writes','show'])

    def test_nothing_is_ever_overwritten(self):
        self.make();self.make()
        self.assertEqual(self.files(),['students_grades_date.cpp','students_grades_date_2.cpp'])

    def test_a_bad_answer_saves_nothing(self):
        for answer in ('','Sorry, I cannot.','```cpp\nint main(){','```cpp\n\n```','```cpp\n'+'a\n'*20+'```\n```h\n'+'b\n'*18+'```'):
            with self.subTest(answer=answer[:20]):
                self.pc.answer=answer
                plan=self.make()
                self.assertEqual(plan['steps'][0]['state'],'failed')
                self.assertEqual([s['state'] for s in plan['steps'][1:]],['skipped']*2)
                self.assertEqual(self.files(),[])

    def test_a_cut_off_answer_saves_nothing(self):
        real=models.Job
        with patch('models.Job',lambda v,c:SimpleNamespace(**dict(vars(real(v,c)),cut=True))):self.assertIn('cut off',self.make()['outcome'])
        self.assertEqual(self.files(),[])

    def test_stop_while_writing_ends_the_request(self):
        stop=threading.Event()
        job=SimpleNamespace(thread=SimpleNamespace(is_alive=lambda:True,join=lambda t:time.sleep(.01)),stop=stop,error='',cut=False,text='')
        with patch('models.Job',return_value=job):
            self.pc.confirm(self.pc.ask(ORDER)['pending'])
            self.pc.ask('stop');self.pc.finish()
        self.assertTrue(stop.is_set());self.assertEqual(self.files(),[])

    def test_follow_ups_know_the_file(self):
        self.make()
        self.assertIn('students_grades_date.cpp',self.pc.ask('where is it')['message'])
        reply=self.pc.ask('add a menu to it')
        self.assertIn('new version',reply['pending']['title'])
        self.pc.confirm(reply['pending']);self.pc.finish()
        self.assertEqual(self.files(),['students_grades_date.cpp','students_grades_date_2.cpp'])
        self.assertIn('job',self.pc.ask('how does it work'))

    def test_undo_removes_only_an_untouched_file(self):
        self.make()
        self.assertIn('Removed',self.pc.ask('undo')['message']);self.assertEqual(self.files(),[])
        self.make();(self.folder/'students_grades_date.cpp').write_text('mine now')
        self.assertIn('You changed',self.pc.ask('undo')['message']);self.assertEqual(len(self.files()),1)

    def test_an_answer_can_be_kept(self):
        chat=dict(history=['write a c++ program about cats','Sure.\n```cpp\nint cats=9;\n```\nDone.'])
        reply=self.pc.ask('open that code in vs code',**chat)
        self.assertEqual((self.folder/'cats.cpp').read_text(),'int cats=9;\n')
        self.assertTrue(reply['private']);self.assertEqual(reply['say'],'Saved and opened it.')
        self.pc.ask('save it as nine.txt',**chat);self.assertIn('nine.txt',self.files())
        self.pc.ask('save it as bad.exe',**chat);self.assertNotIn('bad.exe',self.files())
        self.assertIn('job',self.pc.ask('open that code in vs code'))

    def test_ordinary_sentences_make_no_file(self):
        for text in ('write a poem','open notepad and write hello','i want to write a program in c++','how do i write a python script in vs code','he said write a poem in notepad','do not write a poem in notepad','why did you write a story in notepad','open vs code and make me a sandwich'):
            with self.subTest(text=text):
                self.pc.reset()
                self.assertNotEqual((self.pc.ask(text).get('pending') or {}).get('kind'),'make')

    def test_names_are_always_safe(self):
        for text in ('a story about ../../windows','a story about con','a poem about مجلد','a list of '+'x'*300,'a poem about a/b\\c:d*?','a story about nul'):
            w=making.wish('write '+text+' in notepad')
            self.assertRegex(w.name,r'^[a-z0-9_]{1,40}\.txt$')
            self.assertTrue(making.file_requests.plain_name(making.free_name(w.name).name))

    def test_local_mode_says_what_is_missing(self):
        self.assertIn('Flash',self.pc.ask(ORDER,route='local')['message'])

class Showing(unittest.TestCase):
    def test_a_script_is_shown_by_the_editor_and_never_started(self):
        ref=SimpleNamespace(path=making.Path('C:/x/evil.ps1'))
        row=dict(id='1',name='Code',title='evil.ps1 - Visual Studio Code')
        with patch('making.subprocess.Popen') as start,patch('making.editor',lambda app:making.Path('C:/Code.exe')),patch('making.tasks.apps',side_effect=[[],[row]]),patch('os.startfile',create=True) as opened:
            self.assertEqual(SHOW(ref,'Visual Studio Code').window,row)
        self.assertEqual([making.Path(x).name for x in start.call_args.args[0]],['Code.exe','evil.ps1'])
        opened.assert_not_called()

    def test_a_long_request_is_only_for_files(self):
        ok=dict(text='x'*9000,provider='flash',talkOnly=True,long=True)
        models.validate(ok)
        for bad in (dict(ok,long=False),dict(ok,talkOnly=False),dict(ok,text='x'*12001),{k:v for k,v in ok.items() if k!='long'}):
            with self.assertRaises(ValueError):models.validate(bad)
