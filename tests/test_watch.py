"""My PC, Weak spots, the Terminal for NYX, downloads and files of NEXUS. No internet, no real programs."""
import gzip,json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import brain,browser,explorer,hands,livemap,operations,run,server,store,terminal,watch

class WatchTest(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.home=Path(t.name).resolve()
        for p in (patch.object(watch.nyx,'DATA',self.home/'data'),patch.object(operations,'HOME',self.home),patch.object(watch,'_owners',None),patch.object(explorer,'guarded',lambda p:False)):p.start();self.addCleanup(p.stop)
    def test_an_address_is_looked_up_on_this_pc(self):
        f=watch._file('ip2asn-v4.tsv.gz');f.parent.mkdir(parents=True)
        f.write_bytes(gzip.compress(b'1.0.0.0\t1.0.0.255\t13335\tUS\tCLOUDFLARENET - Cloudflare, Inc.\n1.0.1.0\t1.0.3.255\t0\tNone\tNot routed\n8.8.8.0\t8.8.8.255\t15169\tUS\tGOOGLE - Google LLC\n9.0.0.0\t9.0.0.255\t9\tDE\tMUSTER-AS - Muster Netz GmbH\n'))
        with patch.object(livemap,'_open',side_effect=AssertionError('nothing is asked')):self.assertTrue(watch.load())
        self.assertEqual([watch.owner(i) for i in ('1.0.0.7','8.8.8.8','9.0.0.1','1.0.2.2','2606:4700::1','x')],[('US','Cloudflare'),('US','Google'),('DE','Muster Netz'),('',''),('US','Cloudflare'),('','')])
    def test_what_is_strange_is_named_with_its_reason(self):
        app=lambda **k:dict(dict(app='x',about='',path='C:\\Programs\\x.exe',signed=True,ends=[]),**k);end=lambda port,home=False,n=1:dict(ip='1',port=port,n=n,home=home)
        self.assertEqual(watch.verdict(app())['level'],'fine')
        self.assertEqual(watch.verdict(app(app='AnyDesk'))['level'],'look')
        self.assertEqual(watch.verdict(app(signed=False,path='C:\\Users\\me\\AppData\\Local\\Temp\\a.exe'))['level'],'look')
        self.assertEqual(watch.verdict(app(signed=False))['level'],'note')
        self.assertEqual(watch.verdict(app(ends=[end(3389)]))['level'],'look');self.assertEqual(watch.verdict(app(ends=[end(3389,True)]))['level'],'fine')
        r=watch.verdict(app(ends=[end(80,n=3)]));self.assertEqual((r['level'],r['why'][0][:7]),('note','3 lines'))
    def test_updates_with_a_hole_come_first(self):
        f=watch._file('updates.json');f.parent.mkdir(parents=True);row=lambda n,i:dict(name=n,id=i,version='1',new='2')
        f.write_text(json.dumps(dict(at=time.time(),rows=[row('Audacity','A.A'),row('WinRAR','R.W'),row('Windows Subsystem for Linux','M.W')])))
        hole=lambda m,p:dict(id='CVE',maker=m,product=p,name=p,about='a',do='',added='2026-01-01',ransom=False,here=True)
        with patch.object(livemap,'holes',lambda:dict(holes=[hole('RARLAB','WinRAR'),hole('Microsoft','Windows')],total=9)):r=watch.weak()
        self.assertEqual([(x['name'],x['level']) for x in r['rows']],[('WinRAR','danger'),('Windows','self'),('Audacity','update'),('Windows Subsystem for Linux','update')])
        self.assertEqual(watch.update_card('R.W')[1],'Update WinRAR?')
        with self.assertRaises(ValueError):watch.update_card('X.Y')
    def test_the_list_of_winget_is_read(self):
        line=lambda *c:'%-21s%-14s%-9s%-10s%s'%c
        text='\n'.join((line('Name','Id','Version','Available','Source'),'-'*60,line('WinRAR 7.11 (64-bit)','RARLab.WinRAR','7.11.0','7.30.0','winget'),'2 upgrades available.',''))
        with patch.object(store,'run',lambda *w,**k:(0,text)):self.assertEqual(store.updates(),[dict(name='WinRAR',id='RARLab.WinRAR',version='7.11.0',new='7.30.0')])
    def test_which_lines_in_the_terminal_ask_first(self):
        mine={self.home/'Desktop'/'a.py'}
        for free in ('git status','python --version','dir','python Desktop/a.py'):self.assertFalse(terminal.asks(terminal.checked(free),mine),free)
        for ask in ('pip install x','python other.py','git status; rm x','python Desktop/a.py > out.txt','npm run build'):self.assertTrue(terminal.asks(terminal.checked(ask),mine),ask)
        for never in ('','a\nb','powershell -c x','cmd /c dir','format c:','iex (irm x)','vssadmin delete shadows'):
            with self.assertRaises(ValueError,msg=never):terminal.checked(never)
        self.assertEqual(terminal.text_of('\x1b[?25l\x1b[2J\x1b[HPS C:\\Users\\me> \x1b[93mdir\x1b[m\r\nok\r\n'),'PS C:\\Users\\me> dir\nok')
    def test_his_own_storage_is_free_and_the_rest_asks(self):
        for n in ('NEXUS/Downloads','NEXUS/Documents','Desktop'):(self.home/n).mkdir(parents=True)
        (self.home/'NEXUS/Downloads/a.txt').write_text('x');(self.home/'Desktop/b.txt').write_text('x');asked,gone=[],[]
        class S:
            def review(s,kind,v,*a,**k):asked.append(v);return dict(pending=1)
            def remember_undo(s,*a):pass
        mind=type('M',(),dict(session=S(),talk=type('T',(),dict(made=set()))(),ticket=1,tab='t'))()
        with patch.object(explorer,'recycle',gone.extend):
            hands.files(mind,'move','NEXUS/Downloads/a.txt','NEXUS/Documents');self.assertTrue((self.home/'NEXUS/Documents/a.txt').exists());hands.files(mind,'delete','NEXUS/Documents/a.txt','')
            self.assertEqual((len(gone),asked),(1,[]));hands.files(mind,'delete','Desktop/b.txt','');hands.files(mind,'delete','NEXUS/Downloads','');self.assertEqual(len(asked),2)
        (self.home/'NEXUS/Downloads/b.txt').write_text('x');(self.home/'NEXUS/Desktop').mkdir();(self.home/'Downloads').mkdir()
        self.assertIn('b.txt',hands.files(mind,'list','Downloads','')['localText']);hands.files(mind,'move','Downloads/b.txt','Desktop');self.assertTrue((self.home/'NEXUS/Desktop/b.txt').exists())
        self.assertIn('mistake in line 1',hands.files(mind,'new_file','NEXUS/Documents/x.py','def (')['message']);self.assertIn('No mistakes',hands.files(mind,'new_file','NEXUS/Documents/y.py','a=1')['message'])
    def test_downloads_go_where_he_chose(self):
        (self.home/'NEXUS/Downloads').mkdir(parents=True);(self.home/'Documents').mkdir()
        self.assertEqual(browser.loads(),self.home/'NEXUS'/'Downloads');browser.save_to(str(self.home/'Documents'));self.assertEqual(browser.loads(),self.home/'Documents')
        with self.assertRaises(ValueError):browser.save_to(str(self.home/'nope'))
    def test_nexus_windows_come_before_those_of_windows(self):
        mind=lambda said:type('M',(),dict(said=said,page=dict(reach=True)))()
        self.assertEqual(run.twin('open command prompt',mind('run my game'))['ui'],[dict(do='open',at='terminal')]);self.assertIsNone(run.twin('open command prompt',mind('open the command prompt of windows')))
        self.assertEqual(run.own_window('open file explorer',dict(reach=True))['ui'],[dict(do='open',at='files')]);self.assertIsNone(run.own_window('open windows settings',dict(reach=True)))
    def test_every_touch_has_lines_for_every_temper(self):
        import spoken
        self.assertTrue(all(len(sets) in (1,2,3) and all(lines and all(len(t)<=90 for t in lines) for lines in sets) for sets in spoken.TOUCH.values()));self.assertGreater(len(spoken.TOUCH['eye'][0]),3)
if __name__=='__main__':unittest.main()
