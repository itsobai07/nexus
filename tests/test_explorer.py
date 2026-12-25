"""Files: everything happens in a temporary home, and the Recycle Bin is a pretend one."""
import os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import door,explorer,operations,server

@unittest.skipUnless(sys.platform=='win32','Windows paths')
class FilesTest(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.home=Path(t.name).resolve()/'me'
        for n in ('Desktop','Documents','Downloads','AppData'):(self.home/n).mkdir(parents=True)
        self.desk=self.home/'Desktop';(self.desk/'a.txt').write_text('hello');(self.desk/'Trip').mkdir();(self.desk/'Trip'/'photo.png').write_bytes(b'\x89PNG12')
        self.s=server.Session();self.bin=[]
        def recycle(paths):
            for p in paths:self.bin.append(p);p.rename(self.home/('bin'+str(len(self.bin))))
        def restore(paths):
            for i,p in enumerate(self.bin,1):(self.home/('bin'+str(i))).rename(p)
            return len(paths)
        for p in (patch.object(operations,'HOME',self.home),patch.object(explorer,'recycle',recycle),patch.object(explorer,'restore',restore),patch.object(explorer.icons,'pictures',lambda paths:{p:'' for p in paths}),patch.object(explorer.stage,'expect')):p.start();self.addCleanup(p.stop)
    def go(self,do,**b):return self.s.dispatch('files',dict(b,do=do))
    def undo(self):
        import run
        return self.s.undo(run.Turn(self.s,self.s.version,'t',{}))['message']
    def test_list_and_places(self):
        r=self.go('list',path=str(self.desk));self.assertEqual({(i['n'],i['d'],i['k']) for i in r['items']},{('a.txt',False,'document'),('Trip',True,'folder')})
        self.assertEqual((r['parent'],r['crumbs'][-1]['name'],r['locked']),(str(self.home),'Desktop',False))
        self.assertEqual([p['name'] for p in self.go('places')['places']],['Home','Desktop','Documents','Downloads'])
        (self.desk/'.secret').write_text('x');self.assertEqual(self.go('list',path=str(self.desk))['hidden'],1);self.assertEqual(len(self.go('list',path=str(self.desk),hidden=True)['items']),3)
    def test_paths_that_are_not_folders_of_this_pc(self):
        for bad in ('','Desktop','..','\\\\server\\share','\\\\.\\PhysicalDrive0',str(self.desk)+'\\..\\..',str(self.desk/'a.txt')+':hidden','C:','file:///C:/',None,5):
            with self.assertRaises(ValueError,msg=repr(bad)):explorer.full(bad)
    def test_rename_move_copy_and_undo(self):
        self.assertEqual(self.go('rename',path=str(self.desk/'a.txt'),name='b.txt')['name'],'b.txt');self.assertIn('a.txt',self.undo());self.assertTrue((self.desk/'a.txt').exists())
        r=self.go('move',paths=[str(self.desk/'a.txt'),str(self.desk/'Trip')],to=str(self.home/'Documents'));self.assertEqual(r['done'],2);self.assertFalse((self.desk/'Trip').exists());self.assertEqual(self.undo(),'Put everything back.');self.assertTrue((self.desk/'Trip'/'photo.png').exists())
        self.go('copy',paths=[str(self.desk/'a.txt')],to=str(self.desk));self.assertEqual((self.desk/'a (2).txt').read_text(),'hello');self.undo();self.assertFalse((self.desk/'a (2).txt').exists())
    def test_nothing_is_written_over(self):
        (self.home/'Documents'/'a.txt').write_text('old');self.go('move',paths=[str(self.desk/'a.txt')],to=str(self.home/'Documents'))
        self.assertEqual((self.home/'Documents'/'a.txt').read_text(),'old');self.assertEqual((self.home/'Documents'/'a (2).txt').read_text(),'hello')
        (self.desk/'x.txt').write_text('');(self.desk/'y.txt').write_text('')
        with self.assertRaisesRegex(ValueError,'already'):self.go('rename',path=str(self.desk/'x.txt'),name='y.txt')
    def test_delete_goes_to_the_bin_and_comes_back(self):
        self.go('delete',paths=[str(self.desk/'a.txt'),str(self.desk/'Trip')]);self.assertEqual(len(self.bin),2);self.assertIn('Brought back',self.undo());self.assertTrue((self.desk/'a.txt').exists())
    def test_windows_programs_and_his_main_folders_are_not_changed(self):
        for path in (self.home,self.desk,self.home/'AppData',Path(os.environ['SystemRoot'])/'System32',Path(os.environ['ProgramFiles']),Path(os.environ['SystemDrive']+'\\')):
            for do,more in (('delete',dict(paths=[str(path)])),('rename',dict(path=str(path),name='x')),('move',dict(paths=[str(path)],to=str(self.home/'Documents')))):
                if do=='move':self.assertEqual(self.go(do,**more)['done'],0,path)
                else:
                    with self.assertRaises(ValueError,msg=(do,path)):self.go(do,**more)
        with self.assertRaises(ValueError):self.go('make',path=os.environ['SystemRoot'],name='x')
        with self.assertRaises(ValueError):self.go('copy',paths=[str(self.desk/'a.txt')],to=os.environ['ProgramFiles'])
        self.assertEqual(self.bin,[])
    def test_a_folder_never_goes_into_itself(self):
        r=self.go('move',paths=[str(self.desk/'Trip')],to=str(self.desk/'Trip'));self.assertEqual(r['done'],0);self.assertIn('itself',r['failed'][0]);self.assertTrue((self.desk/'Trip'/'photo.png').exists())
    def test_new_folders_and_names(self):
        self.assertEqual([self.go('make',path=str(self.desk))['name'] for _ in range(2)],['New folder','New folder (2)'])
        for bad in ('a/b','con','x.','a:b','','  ','..','a\nb'):
            with self.assertRaises(ValueError,msg=repr(bad)):self.go('rename',path=str(self.desk/'a.txt'),name=bad)
    def test_programs_need_a_second_press(self):
        (self.desk/'setup.exe').write_bytes(b'MZ')
        with patch('os.startfile',create=True) as start:
            self.assertTrue(self.go('open',path=str(self.desk/'setup.exe'))['risky']);start.assert_not_called()
            self.go('open',path=str(self.desk/'setup.exe'),sure=True);self.go('open',path=str(self.desk/'a.txt'));self.assertEqual(start.call_count,2)
    def test_preview_and_search(self):
        self.assertEqual(self.go('preview',path=str(self.desk/'a.txt'))['text'],'hello');self.assertTrue(self.go('preview',path=str(self.desk/'Trip'/'photo.png'))['picture'].startswith('data:image/png;base64,'));self.assertEqual(self.go('preview',path=str(self.desk/'Trip'))['inside'],1)
        r=self.go('search',path=str(self.home),text='PHOTO');self.assertEqual([(i['n'],i['at']) for i in r['items']],[('photo.png',str(self.desk/'Trip'))]);self.assertTrue(r['done'])
    def test_a_long_search_goes_on_and_a_new_one_ends_it(self):
        for n in range(30):(self.desk/('d'+str(n))).mkdir();(self.desk/('d'+str(n))/'note.txt').write_text('x')
        r=self.go('search',path=str(self.home),text='note')
        while not r['done']:r=self.go('search',more=r['id'])
        self.assertEqual((len(r['items']),r['whole']),(30,True));old=r['id']
        self.go('search',path=str(self.home),text='photo')
        with self.assertRaisesRegex(ValueError,'over'):self.go('search',more=old)
    def test_names_answer_from_memory_and_see_new_files(self):
        import finder
        finder._shelf.update(at=0,home=None);self.addCleanup(finder._shelf.update,at=0,home=None,rows=[])
        (self.desk/'zebra.png').write_bytes(b'x');r=self.go('ask',text='zebra',names=True);self.assertEqual([i['n'] for i in r['items']],['zebra.png']);self.assertTrue(r['deep'])
        with patch.object(finder,'inside') as deep:self.go('ask',text='zebra',names=True);deep.assert_not_called()
        (self.desk/'zebra two.png').write_bytes(b'x');finder._shelf['at']-=5
        self.assertEqual(len(self.go('ask',text='zebra',names=True)['items']),2)
    def test_not_for_guests_or_the_lock_screen(self):
        for who in ('guest','locked'):
            with patch.object(door,'who',who):
                with self.assertRaises(ValueError):self.go('list',path=str(self.desk))
if __name__=='__main__':unittest.main()
