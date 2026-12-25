"""The Live World: fixed sources, checked data, nothing private leaves, nothing for guests."""
import json,struct,tempfile,time,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch
import door,livemap as world,server

class WorldTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        for p in (patch.object(world.nyx,'DATA',Path(folder.name)),patch.dict(world._have,clear=True)):p.start();self.addCleanup(p.stop)
    def answers(self,**data):
        asked=[]
        def fetch(name):
            asked.append(name)
            if isinstance(data.get(name),Exception):raise data[name]
            if name not in data:raise urllib.error.URLError('offline')
            return data[name]
        p=patch.object(world,'fetch',fetch);p.start();self.addCleanup(p.stop);return asked
    PORTS={'0':dict(rank=1,targetport=22,records=194116,targets=9,sources=6068),'1':dict(targetport='<b>',records=1),'date':'2026-12-23','limit':5}
    def test_a_source_is_asked_rarely_and_its_last_answer_is_kept(self):
        asked=self.answers(ports=self.PORTS)
        world.gates();world.gates();self.assertEqual(asked.count('ports'),1)
        world._have.clear();world.source('ports');self.assertEqual(asked.count('ports'),1)
        at,data=world._have['ports'];world._have['ports']=(at-99999,data)
        with patch.object(world,'fetch',side_effect=urllib.error.URLError('x')) as gone:
            self.assertEqual(world.source('ports')[1],data);world.source('ports');self.assertEqual(gone.call_count,1)
    def test_without_internet_it_says_so(self):
        self.answers()
        for part in ('hits',):
            with self.assertRaisesRegex(ValueError,'answer'):world.look(dict(part=part))
    def test_only_known_scenes_and_only_https_sources(self):
        for bad in ('x',None,['pc'],{'a':1}):
            with self.assertRaises(ValueError):world.look(dict(part=bad))
        self.assertTrue(all(u.startswith('https://') for u,_,_ in world.SOURCES.values()))
        with self.assertRaises(urllib.error.URLError):world.SameHost().redirect_request(world.urllib.request.Request('https://isc.sans.edu/a'),None,302,'',{},'https://evil.example/a')
    def test_attacks_name_countries_but_never_the_victims(self):
        v=lambda c,**k:dict(dict(country=c,victim='Secret Ltd',activity='Healthcare',group='g',attackdate='2026-12-22T10:00:00'),**k)
        self.answers(victims=[v('US'),v('US',activity='Not Found'),v('de'),v(''),v('XX'),'bad'],attackers=[dict(ip='89.248.163.200',attacks=50),dict(ip='x',attacks=9)])
        with patch.object(world,'owners',lambda rows:{'89.248.163.200':'BG'}):r=world.look(dict(part='hits'))
        self.assertEqual([(t['code'],t['n']) for t in r['targets']],[('US',2),('DE',1)]);self.assertEqual([(o['code'],o['n']) for o in r['origins']],[('BG',50)])
        self.assertEqual((r['total'],r['since']),(5,'2026-12-22'));self.assertNotIn('Secret',str(r))
    def test_weak_spots_on_this_pc_come_first_and_only_whole_names_count(self):
        import catalog
        hole=lambda product,day:dict(cveID='CVE-1',vendorProject='M',product=product,vulnerabilityName='n',shortDescription='s',requiredAction='u',dateAdded=day)
        self.answers(holes=dict(vulnerabilities=[hole('Office','2026-12-20'),hole('Router X','2026-12-22'),hole('WinRAR','2026-01-02')],dateReleased='2026-12-22T1'))
        App=type('App',(),{});a,b=App(),App();a.name,b.name='WinRAR','LibreOffice Writer'
        with patch.object(catalog,'apps',return_value=dict(a=a,b=b)):r=world.holes()
        self.assertEqual([(h['product'],h['here']) for h in r['holes']],[('WinRAR',True),('Router X',False),('Office',False)])
        self.answers(holes=dict(vulnerabilities=[hole('Backup','2026-12-20'),hole('Chromium V8','2026-12-19'),hole('Kernel','2026-12-18')],dateReleased='2026-12-20'));world._have.clear();world._file('holes').unlink()
        a.name,b.name='Windows Backup','Google Chrome'
        with patch.object(catalog,'apps',return_value=dict(a=a,b=b)):r=world.holes()
        self.assertEqual([h['product'] for h in r['holes'] if h['here']],['Chrome and Edge'])
    def test_doors_of_this_pc_are_named_only_when_others_can_reach_them(self):
        def row(local,port,pid,state=2):return struct.pack('<I',state)+bytes(map(int,local.split('.')))+struct.pack('>H',port)+b'\0\0'+bytes(8)+struct.pack('<I',pid)
        raw=struct.pack('<I',4)+row('0.0.0.0',445,4)+row('127.0.0.1',8080,7)+row('192.168.1.5',22,7)+row('0.0.0.0',80,7,5)
        with patch.object(world,'table',lambda f:raw if f==2 else struct.pack('<I',0)),patch.object(world,'names',lambda:{4:'System',7:'sshd'}):self.assertEqual(world.listening(),{445:'System',22:'sshd'})
    def test_windows_rows_are_read_and_grouped_by_app(self):
        def row(state,ip,port,pid):return struct.pack('<II',state,0)+struct.pack('<I',0)+bytes(map(int,ip.split('.')))+struct.pack('>H',port)+b'\0\0'+struct.pack('<I',pid)
        raw=struct.pack('<I',4)+row(5,'140.82.121.4',443,7)+row(5,'140.82.121.4',443,7)+row(5,'127.0.0.1',80,7)+row(5,'192.168.1.9',445,99)
        with patch.object(world,'table',lambda f:raw if f==2 else struct.pack('<I',0)),patch.object(world,'names',lambda:{7:'chrome'}):
            apps=world.connections()
        self.assertEqual([(a['app'],a['count']) for a in apps],[('chrome',2),('Windows',1)]);self.assertEqual(apps[0]['ends'],[dict(ip='140.82.121.4',port=443,n=2,home=False,what='secure web')]);self.assertTrue(apps[1]['ends'][0]['home'])
    def test_guests_and_the_lock_screen_see_nothing(self):
        for who in ('locked','guest'):
            with patch.object(door,'who',who):
                with self.assertRaises(ValueError):server.session.dispatch('world',dict(part='cams'))
if __name__=='__main__':unittest.main()
