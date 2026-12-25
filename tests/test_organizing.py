"""Disposable Windows folders only. No real accounts, application launches or network."""
import os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import nyx,operations,organizer,server

class Organizing(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.root=self.home/'sandbox'/'Downloads'
        for p in (self.root,self.home/'Desktop',self.home/'Documents',self.home/'Downloads'):
            p.mkdir(parents=True)
        for obj,key,value in [(operations,'HOME',self.home),(organizer,'SAMPLE',self.root),(nyx,'DATA',self.home/'data')]:
            m=patch.object(obj,key,value)
            m.start()
            self.addCleanup(m.stop)
        for key in ('models.Job','actions.launch'):
            m=patch(key,side_effect=AssertionError(key))
            m.start()
            self.addCleanup(m.stop)
        self.s=server.Session()

    def files(self,*names):
        for name in names:(self.root/name).write_text(name,encoding='utf-8')

    def ask(self,text):
        return self.s.dispatch('command',dict(route='flash',value=text,tab='fixture'))

    def review(self,text):
        result=self.ask(text)
        self.assertIn('pending',result,(text,result))
        return result['pending']

    def run_moves(self,p):
        self.s.dispatch('confirm',dict(id=p['id']))
        deadline=time.monotonic()+5
        while time.monotonic()<deadline and not self.s.plan.read()['done']:time.sleep(.005)
        result=self.s.plan.read()
        self.assertTrue(result['done'])
        return result

    def test_mixed_downloads_and_no_project_breakage(self):
        self.files('UNI_Physics_2.PDF','invoice_783.pdf','Screenshot (5).png','app.cpp','video.mp4',
                   'recording.wav','notes.md','random.exe','half.zip.part','~temporary.jpg','.private.jpg')
        (self.root/'nested').mkdir()
        (self.root/'nested'/'photo.png').write_bytes(b'inner')
        p=self.review('orgnize sample downloads')
        self.assertEqual(len(p['details']['rows']),6)
        self.assertEqual(len(list(self.root.iterdir())),12)
        result=self.run_moves(p)
        self.assertEqual([r['state'] for r in result['steps']],['done']*6)
        for target in ('University/UNI_Physics_2.PDF','Finance/invoice_783.pdf','Screenshots/Screenshot (5).png',
                       'Programming/app.cpp','Videos/video.mp4','Audio/recording.wav','notes.md','random.exe',
                       'half.zip.part','~temporary.jpg','.private.jpg','nested/photo.png'):
            self.assertTrue((self.root/target).is_file(),target)
        self.assertNotIn('pending',self.ask('organize sample downloads'))
        self.files('package.json','library.js')
        self.assertIn('software project',self.ask('sort sample downloads by type')['message'])

    def test_subjects_and_date(self):
        self.files('CS2_ICT_UNI_1.pptx','Discrete Mathematics.pdf','Physics Lab 4.docx','arabic.txt','Math_1.pdf',
                   '\u0641\u064a\u0632\u064a\u0627\u0621.pdf','other.pdf')
        p=self.review('NYX, can you please organize sample downloads by subject?')
        rows={r['label']:r['value'] for r in p['details']['rows']}
        self.assertEqual(set(rows.values()),{'Computer Skills','Discrete Mathematics','Physics','Math'})
        self.assertEqual(len(rows),5)
        self.s.cancel()
        os.utime(self.root/'other.pdf',(1705320000,1705320000))
        p=self.review('tidy up the sample downloads folder by month, only PDFs')
        self.assertEqual(len(p['details']['rows']),4)
        self.assertIn('2024-01',p['preview'])
        self.assertNotIn('CS2',p['preview'])

    def test_filters_and_plain_language(self):
        self.files('photo.jpg','notes.md','clip.mp4','manual.pdf','demo.py','other.tmp')
        for verb in ('organize','orgnize','organise','sort','tidy up'):
            for prefix in ('','please ','could you ','NYX, can you please '):
                for wording in ('only photos in sample downloads','sample downloads, only images',
                                'just pictures from my sample downloads','sample downloads by file type, only photos'):
                    with self.subTest(verb=verb,prefix=prefix,wording=wording):
                        p=self.review(prefix+verb+' '+wording+' please')
                        self.assertEqual(p['details']['rows'],[dict(label='photo.jpg',value='Images')])
                        self.s.cancel()
        p=self.review('sort sample downloads by type except photos and videos')
        self.assertEqual({r['label'] for r in p['details']['rows']},{'notes.md','manual.pdf','demo.py'})
        self.assertTrue((self.root/'photo.jpg').exists())

    def test_named_and_quoted(self):
        folder=self.home/'Desktop'/'Trip by train'
        folder.mkdir()
        (folder/'map.png').write_bytes(b'fixture')
        for goal in [f'can you please organize this folder "{folder}" by type',
                     'sort only images in the Trip by train folder on my desktop']:
            self.assertEqual(self.review(goal)['details']['folder'],str(folder))
            self.s.cancel()

    def test_preview_invalid_filters_and_expiry(self):
        self.files('manual.pdf','main.py')
        result=self.ask('preview organizing sample downloads by type')
        self.assertIn('manual.pdf',result['message'])
        self.assertNotIn('pending',result)
        self.assertFalse(self.s.approvals.items)
        for q in ('organize sample downloads except bananas','sort sample downloads by owner',
                  'organize only in sample downloads','sort sample downloads and delete the originals',
                  'organize sample downloads only PDFs and launch Chrome'):
            with self.subTest(q=q):
                self.assertNotIn('pending',self.ask(q))
        p=self.review('sort sample downloads by file type')
        with patch('time.monotonic',return_value=time.monotonic()+181):
            with self.assertRaises(ValueError):self.s.dispatch('confirm',p)
        self.assertEqual(len(list(self.root.iterdir())),2)

    def test_stress_batches_collisions_replay_and_edits(self):
        self.files(*(f'pic{i:04}.jpg' for i in range(512)))
        (self.root/'Images').mkdir()
        (self.root/'Images'/'pic0000.jpg').write_bytes(b'original')
        p=self.review('sort sample downloads by type')
        self.assertIn('504 more',p['preview'])
        self.assertIn('pic0000 (2).jpg',p['preview'])
        (self.root/'pic0003.jpg').write_text('changed')
        self.assertEqual([r['state'] for r in self.run_moves(p)['steps']],['done']*3+['failed']+['skipped']*4)
        with self.assertRaises(ValueError):self.s.dispatch('confirm',p)
        self.assertEqual((self.root/'Images'/'pic0000.jpg').read_bytes(),b'original')
        self.assertEqual((self.root/'Images'/'pic0000 (2).jpg').read_bytes(),b'pic0000.jpg')
        self.assertEqual(len(list(self.root.glob('*.jpg'))),509)

    def test_narrow_instructions_are_never_widened(self):
        self.files('invoice 1.pdf','receipt 01.pdf','desktop.png','view.js','code.py','notes.md')
        cases=[
            ('sort the PDFs in sample downloads',{'invoice 1.pdf','receipt 01.pdf'}),
            ('group sample downloads by extension except PDFs',{'desktop.png','view.js','code.py','notes.md'}),
            ('organize sample downloads into folders by file type but leave PDFs alone',
             {'desktop.png','view.js','code.py','notes.md'}),
            ('organize sample downloads, only invoices',{'invoice 1.pdf'}),
            ('sort sample downloads, only .js files',{'view.js'}),
            ('sort sample downloads, except receipts',{'invoice 1.pdf','desktop.png','view.js','code.py'}),
            ('sort sample downloads by type, only PDFs, images and code except Python',
             {'invoice 1.pdf','receipt 01.pdf','desktop.png','view.js'})]
        for q,want in cases:
            with self.subTest(goal=q):
                p=self.review(q)
                self.assertEqual({r['label'] for r in p['details']['rows']},want)
                if 'extension' in q:self.assertIn('PNG',p['preview'])
                self.s.cancel()

    def test_changed_destination_is_not_trusted(self):
        self.files('title.jpg')
        dest=self.root/'Images'
        dest.mkdir()
        p=self.review('sort sample downloads by type')
        dest.rename(self.root/'old')
        dest.mkdir()
        self.assertEqual(self.run_moves(p)['steps'][0]['state'],'failed')
        self.assertTrue((self.root/'title.jpg').exists())

    def test_stop_between_two_approved_moves(self):
        self.files('a.jpg','b.jpg','c.jpg')
        p=self.review('sort sample downloads by type')
        rename=os.rename
        def stop_after_one(*args):
            rename(*args)
            self.s.emergency_stop()
        with patch('organizer.os.rename',side_effect=stop_after_one):
            result=self.run_moves(p)
        self.assertEqual([r['state'] for r in result['steps']],['done','skipped','skipped'])
        self.assertTrue((self.root/'Images'/'a.jpg').is_file())
        self.assertTrue((self.root/'b.jpg').is_file())
        self.assertTrue((self.root/'c.jpg').is_file())

    def test_concurrent_approval_replay(self):
        from concurrent.futures import ThreadPoolExecutor
        self.files('one.jpg')
        p=self.review('sort sample downloads by type')
        def approve(i):
            try:return 'plan' in self.s.dispatch('confirm',p)
            except ValueError:return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(approve,range(64))),1)
        deadline=time.monotonic()+4
        while not self.s.plan.read()['done'] and time.monotonic()<deadline:time.sleep(.005)
        self.assertEqual(self.s.plan.read()['steps'][0]['state'],'done')
        self.assertEqual(len(list((self.root/'Images').iterdir())),1)
