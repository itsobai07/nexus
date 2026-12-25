"""The login is kept on the server. Nothing here opens the real Windows Hello or locks the real PC."""
import json,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
import desk,door,panels,server,telemetry,timers

NOW=dict(cpu=5,ram=40,network=1.5,connected=True,volume=30,up=9,host='PC',sample=1,free=10,disk=50,rammax=32,apps=[dict(title='Private window')],top=[(1,'secret')])

class Door(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        for p in (patch.object(desk,'LOOK',Path(temp.name)/'x'/'desk.json'),patch.object(telemetry,'snapshot',lambda:dict(NOW)),patch.object(door,'who','locked'),patch.object(door,'visited',False),
                  patch.object(timers,'due',lambda:[]),patch.object(timers,'rung',lambda:[]),patch.object(panels,'attention',lambda:None),patch('door.tasks.apps',lambda:[])):
            p.start();self.addCleanup(p.stop)
        self.s=server.Session();self.run=self.s.dispatch
    def hello(self,answer):
        p=patch.object(door,'hello',lambda *a,**k:answer);p.start();self.addCleanup(p.stop)

    def test_every_operation_is_closed_unless_it_is_on_the_list(self):
        for who,allowed in (('locked',door.LOCKED),('guest',door.GUEST)):
            door.who=who
            for op in server.OPERATIONS:
                if op in allowed:continue
                with self.assertRaisesRegex(ValueError,'locked|guests',msg=(who,op)):self.run(op,{})
        # The list itself holds nothing that reads or changes private things.
        self.assertEqual(door.GUEST,{'door','enter','status','toggle','exit','look','leave','guest'})

    def test_status_tells_an_outsider_no_names(self):
        with patch.object(timers,'rung',lambda:[dict(id='1',label='call Sara',alarm='7:00 AM',missed=False)]):
            for who in ('locked','guest'):
                door.who=who;text=json.dumps(self.run('status',dict(tab='a')))
                self.assertNotIn('Private',text);self.assertNotIn('secret',text);self.assertNotIn('Sara',text);self.assertIn('7:00 AM',text)
        self.assertNotIn('Private',json.dumps(desk.door_facts()))

    def test_only_a_yes_from_windows_opens_it(self):
        for answer in ('canceled','retries','busy','unset','blocked','missing','timeout','error','',' yes','no'):
            self.hello(answer);r=self.run('enter',dict(profile='owner'));self.assertEqual((r['who'],door.who),('locked','locked'),answer);self.assertTrue(r['message'])
        self.hello('yes');self.assertEqual(self.run('enter',dict(profile='owner')),dict(who='owner'))
        self.run('settings',{})

    def test_other_profiles_do_not_exist(self):
        for name in ('lab','secret','admin',None,'',1,['owner']):
            with self.assertRaises(ValueError):self.run('enter',dict(profile=name))
        self.assertEqual(door.who,'locked')

    def test_a_guest_cannot_become_the_owner_without_windows(self):
        self.run('enter',dict(profile='guest'));self.assertEqual(door.who,'guest')
        self.hello('yes')
        with self.assertRaises(ValueError):self.run('enter',dict(profile='owner'))
        self.assertEqual(door.who,'guest')
        self.run('leave',{});self.assertEqual(door.who,'locked');self.run('enter',dict(profile='owner'));self.assertEqual(door.who,'owner')

    def test_an_answer_for_an_older_question_is_worth_nothing(self):
        def slow(*a,**k):
            door.lock();return 'yes'
        with patch.object(door,'hello',slow),self.assertRaises(ValueError):self.run('enter',dict(profile='owner'))
        self.assertEqual(door.who,'locked')

    def test_windows_is_asked_once_at_a_time(self):
        start,end=threading.Event(),threading.Event()
        def slow(*a,**k):start.set();end.wait(2);return 'canceled'
        with patch.object(door,'hello',slow):
            t=threading.Thread(target=lambda:self.run('enter',dict(profile='owner')));t.start();start.wait(2)
            with self.assertRaisesRegex(ValueError,'already asking'):self.run('enter',dict(profile='owner'))
            end.set();t.join(2)

    def test_locking_ends_cards_but_not_alarms(self):
        door.who='owner'
        self.s.pending=self.s.approvals.offer('power','shutdown','Shut down?');self.s.pending['tab']='a'
        with patch.object(timers,'drop_alarms') as drop:self.run('leave',{});drop.assert_not_called()
        self.assertIsNone(self.s.pending);self.assertEqual(door.who,'locked')

    def test_leaving_after_a_guest_locks_windows(self):
        with patch('actions.perform') as did,patch.object(panels,'hide',return_value=True):
            self.run('exit',{});did.assert_not_called()
            self.run('enter',dict(profile='guest'));self.run('leave',{})
            self.run('exit',{});did.assert_called_once_with('lock','')
            did.reset_mock();panels.toggle();did.assert_called_once_with('lock','')
            self.hello('yes');self.run('enter',dict(profile='owner'));did.reset_mock();self.run('exit',{});did.assert_not_called()

    def test_a_guest_has_music_and_sound_only(self):
        with self.assertRaises(ValueError):self.run('guest',dict(media='pause'))
        door.who='guest'
        with patch('desk.control.media',return_value='paused') as media,patch('desk.actions.windows_volume',side_effect=lambda v:v):
            self.assertEqual(self.run('guest',dict(media='pause'))['message'],'Paused.');self.assertEqual(self.run('guest',dict(volume=20)),dict(volume=20))
            for bad in (dict(volume=101),dict(volume='5'),dict(volume=True),dict(launch='Chrome'),{}):
                with self.assertRaises(ValueError,msg=bad):self.run('guest',bad)
            self.assertEqual(media.call_count,1)

    def test_the_look_is_kept_and_checked(self):
        door.who='owner'
        self.assertEqual(self.run('look',{}),desk.START);self.assertTrue(self.run('look',dict(set=dict(night=True,glass=0)))['night'])
        self.assertEqual(self.run('look',{})['glass'],0)
        for bad in (dict(night=1),dict(glass=41),dict(glass=True),dict(accent='Rainbow'),dict(accent=['Ember']),dict(other=1),[],'x'):
            with self.assertRaises(ValueError,msg=bad):self.run('look',dict(set=bad))
        desk.LOOK.write_text('{"night":"x"');self.assertEqual(self.run('look',{}),desk.START)
        door.who='guest';self.run('look',{})
        with self.assertRaises(ValueError):self.run('look',dict(set=dict(night=True)))

    def test_the_old_panel_has_no_login(self):
        door.who='open';self.run('settings',{});self.assertEqual(self.run('enter',dict(profile='owner')),dict(who='open'))

class Pages(unittest.TestCase):
    def test_the_desktop_files_are_served_and_nothing_else(self):
        import http.client
        web=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);web.addr='127.0.0.1:'+str(web.server_port);web.token='t'*64;web.dispatch=lambda op,b:{};web.opened=False
        threading.Thread(target=web.serve_forever,daemon=True).start();self.addCleanup(web.server_close);self.addCleanup(web.shutdown)
        def get(path):
            c=http.client.HTTPConnection(web.addr,timeout=5);c.request('GET',path);r=c.getresponse();body=r.read();c.close();return r,body
        r,page=get('/desk');self.assertEqual(r.status,200);self.assertIn(b'NEXUS // Command ['+str(web.server_port).encode(),page);self.assertNotIn(b'@@',page)
        self.assertIn("frame-ancestors 'self'",r.headers['Content-Security-Policy']);self.assertNotIn('unsafe-eval',r.headers['Content-Security-Policy'])
        for name in ('desk.css','three.js','scene.js','hud.js','desk.js','door.js'):self.assertEqual(get('/desk/'+name)[0].status,200,name)
        for bad in ('/desk/','/desk/check.js','/desk/../server.py','/desk/desk.html','/desk.json','/tests/desk/check.js'):self.assertEqual(get(bad)[0].status,404,bad)

    def test_three_keeps_its_license(self):self.assertIn('MIT License',(server.WEB/'desk'/'three.js').read_text(encoding='utf8')[:200])

class Program(unittest.TestCase):
    def test_a_program_that_fails_is_never_a_yes(self):
        class Out:
            returncode=1
            def communicate(self,timeout):return b'yes',None
        with patch.object(door,'program',lambda:'x'),patch('door.subprocess.Popen',lambda *a,**k:Out()),patch('door.tasks.win',True):self.assertEqual(door.hello('ask',0),'error')
        with patch.object(door,'program',side_effect=OSError),patch('door.tasks.win',True):self.assertEqual(door.hello('ask',0),'error')

if __name__=='__main__':unittest.main()
