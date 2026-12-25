"""Always allow, routines, watching and installing apps. Nothing real is installed, closed or waited for."""
import json,sys,tempfile,time,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import actions,door,nyx,operations,routines,server,store,trust
from world import World

class Home(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.home=Path(t.name)
        for p in (patch.object(nyx,'DATA',self.home/'data'),patch.object(routines,'_rows',None),patch.object(routines,'_thread',object()),patch.dict(routines._seen,clear=True)):p.start();self.addCleanup(p.stop)
        routines._events.clear()

class TrustTest(Home):
    def test_only_harmless_jobs_can_be_allowed_for_good(self):
        self.assertEqual(trust.job('hands',('Code','title','said')),'hands:code');self.assertEqual(trust.job('files',('move','a','b')),'files');self.assertIsNone(trust.job('hands',('Chrome','title','said')),'web pages may hold orders')
        for kind,value in (('files',('delete','a','')),('shell',('x','y')),('power','shutdown'),('bin',''),('store',('install',{})),('routine',{}),('interaction',{}),('force','x'),('closeall',[]),('shortcut',()),('cloud',{}),('disconnect',''),('goal',())):self.assertIsNone(trust.job(kind,value),kind)
        for bad in ('shell','hands:','hands:a\nb','power','files2'):
            with self.assertRaises(ValueError):trust.add(bad)
        (self.home/'data').mkdir();(self.home/'data'/'trusted.json').write_text(json.dumps(['shell','hands:code',5,'files']));self.assertEqual(trust.allowed(),['hands:code','files'])
    def pc(self):
        pc=World();self.addCleanup(pc.close);pc.reset()
        p=patch.object(trust,'_file',lambda:self.home/'trusted.json');p.start();self.addCleanup(p.stop);return pc
    def test_the_button_frees_this_job_and_settings_takes_it_back(self):
        pc=self.pc();first=pc.ask('close notepad')['pending'];self.assertEqual(first['always'],'Close Notepad')
        pc.session.confirm(dict(id=first['id'],tab=first.get('tab'),always=True));self.assertEqual(trust.allowed(),['close:notepad'])
        pc.reset();self.assertNotIn('pending',pc.ask('close notepad'))
        pc.reset();self.assertIn('pending',pc.ask('close spotify'),'another app still asks')
        self.assertEqual(server.session.dispatch('trust',{})['jobs'],[dict(id='close:notepad',name='Close Notepad')]);server.session.dispatch('trust',dict(forget='close:notepad'))
        pc.reset();self.assertIn('pending',pc.ask('close notepad'))
    def test_a_plain_yes_or_an_old_card_frees_nothing(self):
        pc=self.pc();p=pc.ask('close notepad')['pending'];pc.ask('yes always allow it')
        with self.assertRaises(ValueError):pc.session.confirm(dict(id='wrong',always=True))
        self.assertEqual(trust.allowed(),[])

class RoutineTest(Home):
    def test_only_clear_routines(self):
        self.assertEqual(routines.checked(dict(when='daily',detail='7:30 fri, mon',task='open spotify'))['detail'],'07:30 mon,fri')
        for bad in (dict(when='daily',detail='25:00',task='x'),dict(when='daily',detail='07:30',task=''),dict(when='opens',detail='',task='x'),dict(when='battery',detail='200'),dict(when='sometimes'),dict(when='daily',detail='07:30 someday',task='x')):
            with self.assertRaises(ValueError,msg=bad):routines.checked(bad)
    def test_every_morning_once(self):
        routines.add(dict(when='daily',detail='07:30 wed',task='open spotify'))
        wednesday=datetime(2026,12,23,7,30,5);routines.look(wednesday);routines.look(wednesday.replace(second=40));got=routines.events()
        self.assertEqual([(e['order']) for e in got],['open spotify']);routines.look(datetime(2026,12,24,7,30));self.assertEqual(routines.events(),[],'thursday is not chosen')
        routines.look(datetime(2026,12,30,7,40));self.assertEqual(routines.events(),[],'ten minutes late is too late')
    def test_an_order_that_waited_behind_the_lock_is_only_mentioned(self):
        routines.tell('It is 07:30.','close everything');routines._events[0]['at']-=700;e=routines.events()[0];self.assertEqual(e['order'],'');self.assertIn('close everything',e['text']);self.assertEqual(routines.events(),[])
    def test_watching_downloads_waits_until_the_file_is_whole(self):
        (self.home/'Downloads').mkdir();(self.home/'Downloads'/'old.zip').write_text('x');routines.add(dict(when='download'))
        with patch.object(operations,'HOME',self.home):
            routines.look();f=self.home/'Downloads'/'new.zip';(self.home/'Downloads'/'new.zip.crdownload').write_text('x');routines.look();f.write_text('a');routines.look();f.write_text('ab');routines.look();self.assertEqual(routines.events(),[])
            routines.look();routines.look();self.assertEqual([e['text'] for e in routines.events()],['new.zip is in Downloads now.'])
    def test_battery_says_it_once_until_it_was_full_again(self):
        import device
        routines.add(dict(when='battery',detail='20'));level=dict(percent=18,plugged=False,charging=False)
        with patch.object(device,'battery',lambda:dict(level)):
            routines.look();routines.look();self.assertEqual(len(routines.events()),1);level.update(percent=80,plugged=True);routines.look();level.update(percent=10,plugged=False);routines.look();self.assertEqual(len(routines.events()),1)
    def test_apps_and_new_programs(self):
        apps=[dict(name='Notepad',title='x',hung=False)];net=[dict(app='chrome',count=1,ends=[])]
        import livemap
        for r in (dict(when='opens',detail='Spotify',task='volume 30'),dict(when='closes',detail='notepad',task='say Save your work'),dict(when='online'),dict(when='hung')):routines.add(r)
        with patch.object(routines.tasks,'apps',lambda:apps),patch.object(livemap,'connections',lambda:net):
            routines.look();self.assertEqual(routines.events(),[]);apps[:]=[dict(name='Spotify',title='y',hung=True)];net.append(dict(app='strange',count=1,ends=[]));routines._seen['online_at']=-99
            routines.look();got=routines.events();self.assertEqual(sorted((e['text'],e['order']) for e in got),[('Save your work',''),('Spotify is open.','volume 30'),('strange went online for the first time since NEXUS started.','')])
            routines.look();routines.look();self.assertEqual(len(routines.events()),1,'an app that hangs is told once')
    def test_switches_and_the_page(self):
        r=server.session.dispatch('routines',dict(watch='download'))['routines'];self.assertEqual(r[0]['title'],'When a download is finished');server.session.dispatch('routines',dict(switch=r[0]['id'],on=False));routines._rows=None
        self.assertFalse(routines.rows()[0]['on']);self.assertEqual(server.session.dispatch('routines',dict(remove=r[0]['id']))['routines'],[])
        with patch.object(door,'who','guest'):
            with self.assertRaises(ValueError):server.session.dispatch('routines',{})

class StoreTest(Home):
    TEXT='\r   - \r   \\ \rName                       Id                         Version    Match\n-----------------------------------------------------------------------------\nVLC media player           VideoLAN.VLC               3.0.24     Moniker: vlc\npympress                   Cimbali.pympress           1.8.6      Tag: vlc\n'
    def test_the_right_app_is_found(self):
        with patch.object(store,'run',lambda *w,**k:(0,self.TEXT)):self.assertEqual(store.find('vlc'),[dict(name='VLC media player',id='VideoLAN.VLC',version='3.0.24')]);self.assertEqual(len(store.find('media thing')),2)
        for bad in ('','--id x','a"b','x'*80,'a&&b;c'):
            with self.assertRaises(ValueError,msg=bad):store.find(bad)
    def test_installing_runs_in_the_background_and_reports(self):
        ran=[]
        def run(*w,**k):ran.append(w);return 0,'Successfully installed'
        with patch.object(store,'run',run):
            store.carry_out(('install',dict(name='VLC',id='VideoLAN.VLC',version='3')));end=time.time()+3
            while not routines._events and time.time()<end:time.sleep(.01)
        self.assertEqual(ran[0][:4],('install','--id','VideoLAN.VLC','--exact'));self.assertEqual(routines.events()[0]['text'],'VLC is installed.')
if __name__=='__main__':unittest.main()
