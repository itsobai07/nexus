"""How NYX learns: folders, long files, notes, corrections and earlier days. Everything lies in a temporary home."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import brain,journal,kali,nyx,study as s
from test_brain import Base

class Library(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.home=Path(t.name);p=patch.object(nyx,'DATA',self.home/'data');p.start();self.addCleanup(p.stop)
    def test_notes_come_back_for_their_subject_only(self):
        s.keep('Robot arm project','Six servos on a PCA9685, the gripper is channel 5. The base servo gets hot.','Desktop/robot');s.keep('Kali: skyscan','It looks for planes with a radio stick. Start: skyscan --band 1090.');s.keep('Physics book','Chapter 3 is about torque: force times distance.')
        for said,want in (('why does my robot arm shake','Robot arm project'),('how do i start skyscan','Kali: skyscan'),('explain torque from my physics book','Physics book')):self.assertEqual(s.fitting(said)[0]['title'],want,said)
        for said in ('play some music','what time is it','open chrome',''):self.assertEqual(s.fitting(said),[],said)
        s.keep('robot arm project','Now it has seven servos and a new board, the old one burned.');self.assertEqual(len(s.notes()),3);self.assertIn('seven',s.for_mind('my robot arm'));s.forget('Physics book');self.assertEqual(len(s.notes()),2)
        for bad in (('x','y'*30),('A title','short'),('A title','password = "hunter2222"  and more words'),('A title','z'*15000)):
            with self.assertRaises(ValueError,msg=bad):s.keep(*bad)
    def test_a_long_note_is_kept_in_parts_and_renewed_as_one(self):
        long='\n'.join(f'Contest {n} closes on day {n} and wants a video.' for n in range(150));said=s.keep('Competitions',long);self.assertIn('parts because it is long',said)
        parts=s.notes();self.assertGreater(len(parts),1);self.assertEqual('\n'.join(r['text'] for r in parts),long);self.assertTrue(all(len(r['text'])<=s.LONGEST for r in parts));self.assertEqual(len({r['id'] for r in parts}),len(parts))
        self.assertIn('renewed',s.keep('competitions','Only one contest is left, MACHINE AGE.'));self.assertEqual(len(s.notes()),1)
        self.assertEqual(brain.validate('study',dict(action='keep',what='Competitions',text='z'*9000))[1]['text'],'z'*9000)
    def test_a_folder_becomes_one_picture(self):
        p=self.home/'robot';(p/'lib').mkdir(parents=True);(p/'node_modules').mkdir();(p/'node_modules'/'junk.js').write_text('x')
        (p/'README.md').write_text('# Robot arm\nMoves six servos.');(p/'main.py').write_text('"""Starts the arm."""\nimport servo\nPIN=13\ndef move(angle):\n    "Turns it."\n    return angle\n');(p/'.env').write_text('KEY=abc');(p/'passwords.txt').write_text('secret stuff');(p/'lib'/'big.py').write_text('def one(a):\n    return a\n'+'x=1\n'*4000)
        d=s.look(p);self.assertIn('5 files',d);self.assertIn('Moves six servos',d);self.assertIn('def move(angle): Turns it.',d);self.assertIn('def one(a)',d);self.assertNotIn('junk',d);self.assertNotIn('secret stuff',d);self.assertNotIn('KEY=abc',d);self.assertLess(len(d),13000)
    def test_a_long_file_is_read_in_parts_and_searched(self):
        f=self.home/'manual.txt';f.write_text('\n'.join('Line %d about nothing.'%i for i in range(2500))+'\nThe driver takes at most 6.8 volts.\nEnd.')
        r=s.read(f);self.assertRegex(r['message'],r'part 1 of \d');self.assertNotIn('6.8',r['localText']);self.assertIn('6.8 volts',s.read(f,'maximum volts of the driver')['localText']);n=int(r['message'].split(' of ')[1].split('.')[0]);self.assertIn('6.8',s.read(f,str(n))['localText']);self.assertIn('None of these',s.read(f,'elephants')['message'])
    def test_nothing_is_cut_in_secret(self):
        self.assertIn('CUT HERE. 500 letters',brain.cut('a'*1500,1000));self.assertEqual(brain.cut('short',1000),'short')
        text=brain.cut('one\napi_key = "sk-1234567890abcdef1234"\ntwo\n-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----\nthree',1000);self.assertIn('two',text);self.assertIn('three',text);self.assertNotIn('sk-12',text);self.assertNotIn('MIIabc',text)
    def test_earlier_days(self):
        (self.home/'data'/'journal').mkdir(parents=True);(self.home/'data'/'journal'/'2026-12-24.jsonl').write_text('\n'.join(json.dumps(r) for r in (dict(at='2026-12-24T20:00:00',said='open the page about batteries',answer='Here.',steps=[dict(title='Open news.example/battery',state='done')]),dict(at='2026-12-24T21:00:00',said='thanks',answer='Always.'))))
        self.assertIn('news.example/battery',s.past('batteries')['localText']);self.assertIn('thanks',s.past('','2026-12-24')['localText']);self.assertIn('Nothing',s.past('elephants')['message']);self.assertIn('Nothing',s.past('','2020-01-01')['message'])
    def test_corrections_are_remembered(self):
        s.experience(dict(said='play the lofi anime',did='Play lofi',fix='no the girl who studies',way='Play lofi girl'));self.assertIn('Play lofi girl',s.for_mind('play lofi anime'));self.assertEqual(s.before('play some jazz'),[])
class New(unittest.TestCase):
    def test_tools_he_added_are_read_not_started(self):
        sent=[];rows=[dict(name='skyscan',where='/home/kali/skyscan',kind='folder',at=5),dict(name='MegaPhisher',where='/home/kali/MegaPhisher',kind='folder',at=4),dict(name='fluxer',where='/home/kali/fluxer',kind='folder',at=3)]
        tools=dict(skyscan=dict(files=[['README.md',40],['sky.py',60]],texts={'README.md':'# skyscan\nFinds planes with a radio stick.','sky.py':'def scan(band):\n    pass\n'}),fluxer=dict(files=[['README.md',40]],texts={'README.md':'# Fluxer\nThe best DDoS script with 50 methods'}))
        def remote(command,seconds=20,data=None,ip=None):
            sent.append(command);return 0,json.dumps(rows if data==kali.MINE.encode() else tools.get(command.split()[3],dict(files=[],texts={}))),''
        with patch.object(kali,'remote',remote),patch.dict(kali._known,clear=True):
            self.assertEqual([r['harm'] for r in kali.mine()],[False,True,False]);r=kali.study('sky scan');self.assertIn('Finds planes',r['localText']);self.assertIn('def scan(band)',r['localText'])
            self.assertIn('def scan',kali.study('skyscan/sky.py')['localText']);self.assertIn('def scan',kali.study('/home/kali/skyscan/sky.py')['localText'])
            with self.assertRaisesRegex(ValueError,'It has: README'):kali.study('skyscan/none.py')
            for name in ('MegaPhisher','fluxer'):r=kali.study(name);self.assertTrue(r['harm']);self.assertNotIn('localText',r);self.assertNotIn('50 methods',str(r))
            for bad in ('x; reboot','$(id)',''):
                with self.assertRaises(ValueError):kali.study(bad)
            self.assertFalse(any('reboot' in c or '$(id)' in c for c in sent))
class Mind(Base):
    def test_he_studies_keeps_and_uses_it(self):
        with tempfile.TemporaryDirectory() as t,patch.object(nyx,'DATA',Path(t)):
            d=self.pc.home/'Desktop'/'robot';d.mkdir();(d/'main.py').write_text('PIN=13\n')
            self.say('study my robot project',('study',dict(action='read',what='Desktop/robot',text='')),('study',dict(action='keep',what='Robot project',text='main.py puts the servo on pin 13. That is all it does.')),'[proud] Got it.')
            self.assertEqual(study_title(),'Robot project');self.assertEqual(s.notes()[0]['source'],'Desktop/robot');self.say('which pin has my robot project','[calm] 13.');self.assertIn('servo on pin 13',str(self.script.seen[-1][-1]))
    def test_a_correction_is_learned(self):
        with tempfile.TemporaryDirectory() as t,patch.object(nyx,'DATA',Path(t)):
            self.say('show me the thing with the girl',('do',dict(sentence='open notepad')),'[calm] Here.');self.say('no i meant the calculator',('do',dict(sentence='open calculator')),'[calm] Here.')
            row=s._load('experience.json')[-1];self.assertEqual((row['said'],row['fix']),('show me the thing with the girl','no i meant the calculator'));self.assertIn('Calculator',row['way'])
def study_title():return s.notes()[0]['title']
if __name__=='__main__':unittest.main()
