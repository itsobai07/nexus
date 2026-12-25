"""Finding by plain words, tidying and double files, in a temporary home."""
import os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import explorer,finder,operations

class FinderTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.home=Path(folder.name).resolve()
        for n in ('Desktop','Downloads','Documents'):(self.home/n).mkdir()
        for p in (patch.object(operations,'HOME',self.home),patch.object(explorer,'drives',lambda:[]),patch.object(explorer,'guarded',lambda p:False),patch.object(finder,'inside',lambda words:[])):p.start();self.addCleanup(p.stop)
        self.undo=None
    def remember_undo(self,title,back=None,seconds=300):self.undo=back
    def put(self,path,data=b'x',days=0):
        p=self.home/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);t=time.time()-days*86400;os.utime(p,(t,t));return p
    def go(self,do,**b):return explorer.handle(self,dict(b,do=do))
    def names(self,text):return [i['n'] for i in self.go('ask',text=text)['items']]
    def test_plain_words_become_kind_time_size_and_place(self):
        now=time.mktime((2026,12,24,12,0,0,0,0,-1));day=86400;q=lambda t:finder.understand(t,now)
        a=q('where is the pdf from yesterday');self.assertEqual((a['ext'],a['words'],a['until']-a['since']),({'.pdf'},[],day))
        a=q('my physics notes');self.assertEqual((a['words'],'.docx' in a['ext']),(['physics'],True))
        a=q('downloads older than 30 days');self.assertEqual((a['place'],a['words'],round((now-a['until'])/day)),('Downloads',[],30))
        a=q('pictures from last month in downloads');self.assertEqual((a['kind'],a['place'],time.localtime(a['since'])[:3],time.localtime(a['until'])[:3]),({'picture'},'Downloads',(2026,11,1),(2026,12,1)))
        a=q('files over 500 mb');self.assertEqual((a['least'],a['order'],a['words']),(500*2**20,'big',[]))
        a=q('videos in december 2025');self.assertEqual((time.localtime(a['since'])[:2],a['words']),((2025,12),[]))
        self.assertIn('budget',q('budget 2026')['words'])
    def test_it_finds_in_his_folders_and_in_nexus(self):
        self.put('Documents/School/Math homework.pdf');self.put('Downloads/old.pdf',days=200);self.put('NEXUS/Downloads/song.mp3');self.put('Downloads/node_modules/math.pdf');self.put('AppData/x.pdf')
        self.assertEqual(self.names('math pdf'),['Math homework.pdf']);self.assertEqual(self.names('old pdf'),['old.pdf']);self.assertEqual(self.names('music in nexus'),['song.mp3'])
        self.assertEqual(self.names('pdf'),['Math homework.pdf','old.pdf'])
        with self.assertRaises(ValueError):self.go('ask',text=' ')
    def test_words_inside_files_come_after_names_and_only_from_his_folders(self):
        a=self.put('Documents/scan.pdf');out=self.put('Other/secret.pdf')
        with patch.object(finder,'inside',lambda words:[a,out,self.home/'Documents'/'gone.pdf']):r=self.go('ask',text='pdf about physics')
        self.assertEqual([(i['n'],i['inside']) for i in r['items']],[('scan.pdf',True)])
    def test_the_storage_is_made_once_and_stays(self):
        r=self.go('home');self.assertEqual([s['name'] for s in r['shelves']],list(explorer.SHELVES));self.assertTrue((self.home/'NEXUS'/'Desktop').is_dir())
        self.put('NEXUS/Desktop/a.txt');self.assertEqual([i['n'] for i in self.go('desk')['items']],['a.txt'])
        with self.assertRaisesRegex(ValueError,'stays'):self.go('rename',path=str(self.home/'NEXUS'/'Desktop'),name='x')
        self.assertEqual([p['name'] for p in self.go('places')['nexus']],list(explorer.SHELVES))
    def test_tidy_shows_first_moves_after_and_undo_brings_all_back(self):
        for n in ('a.png','b.jpg','c.pdf','song.mp3','set.exe','x.crdownload','strange.qqq'):self.put('Downloads/'+n)
        self.put('Downloads/Pictures/a.png',b'other');where=str(self.home/'Downloads')
        r=self.go('tidy',path=where);self.assertEqual({g['name']:g['count'] for g in r['groups']},{'Pictures':2,'Documents':1,'Music':1,'Programs':1});self.assertTrue((self.home/'Downloads'/'a.png').exists())
        r=self.go('tidy',path=where,go=True,only=['Pictures','Music']);self.assertEqual(r['done'],3)
        self.assertEqual(sorted(p.name for p in (self.home/'Downloads'/'Pictures').iterdir()),['a (2).png','a.png','b.jpg']);self.assertTrue((self.home/'Downloads'/'c.pdf').exists())
        self.assertIn('everything back',self.undo(None));self.assertTrue((self.home/'Downloads'/'song.mp3').exists());self.assertFalse((self.home/'Downloads'/'Music').exists());self.assertEqual((self.home/'Downloads'/'Pictures'/'a.png').read_bytes(),b'other')
        with self.assertRaises(ValueError):self.go('tidy',path=str(self.home))
    def test_only_files_with_the_same_content_are_double(self):
        big=b'a'*30000;self.put('Documents/one.bin',big,9);self.put('Downloads/two.bin',big);self.put('Downloads/three.bin',b'b'*30000);self.put('Downloads/s1.txt',b'q');self.put('Downloads/s2.txt',b'q')
        r=self.go('copies');self.assertEqual([(Path(g['keep']).name,[Path(p).name for p in g['extra']]) for g in r['groups']],[('one.bin',['two.bin'])]);self.assertEqual(r['free'],30000)
class EarthWordsTest(unittest.TestCase):
    def test_nyx_can_fly_to_a_place_on_the_earth(self):
        import brain
        class Mind:
            page={};reach=lambda self,do,at,seconds=9:(do,at)
        self.assertEqual(brain.Mind.nexus(Mind(),'open','Earth: Dublin'),('open','earth: Dublin'));self.assertEqual(brain.Mind.nexus(Mind(),'open','Earth'),('open','earth'))
        self.assertEqual(brain.Mind.nexus(Mind(),'camera','busy London'),('camera','busy London'))
    def test_nyx_finds_the_thing_on_either_desktop(self):
        import hands,tempfile,operations,explorer
        from pathlib import Path
        with tempfile.TemporaryDirectory() as t:
            home=Path(t).resolve();win=home/'Desktop';own=home/'NEXUS'/'Desktop';(win/'Robot Arm v2').mkdir(parents=True);(win/'notes.txt').write_text('x');own.mkdir(parents=True);(own/'plan.txt').write_text('x')
            class Mind:said='copy my robot arm project to nexus'
            with patch.object(operations,'HOME',home):
                self.assertEqual(hands.near(Mind(),'Desktop/robot arm'),win/'Robot Arm v2');self.assertEqual(hands.near(Mind(),'NEXUS/Desktop/robot_arm_v2'),win/'Robot Arm v2');self.assertEqual(hands.near(Mind(),'Desktop/plan'),own/'plan.txt')
                for bad in ('Desktop/tax papers','Desktop/../x','Windows/system32','Desktop/a/b/c'):
                    with self.assertRaises(ValueError,msg=bad):hands.near(Mind(),bad)
if __name__=='__main__':unittest.main()
