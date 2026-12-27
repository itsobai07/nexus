"""One NYX, whichever way a sentence comes in. A pretend desktop page lives beside the companion, does what it is told and can also refuse, be slow or be locked.
Born from 27 December: from the phone "open settings" opened the ones of Windows, and "my settings are open" was not true."""
import threading,time,unittest
from unittest.mock import patch
import brain,door,phone as p,run,server
from test_phone import Phone
from world import MAP
class Ways(Phone):
    """The same sentences from the phone, with the desktop of NEXUS open on the laptop."""
    def setUp(self):
        super().setUp();self.done,self.open_,self.fails,self.mute,self.life=[],set(),'',False,True;self.was_=door.who;door.who='owner'
        self.map=dict(MAP);t=threading.Thread(target=self.live,daemon=True);t.start();self.addCleanup(lambda:(setattr(self,'life',False),t.join(3)))
        self.wait(lambda:self.s.desktop['map'] and self.s.living() is not None,'the desktop');self.pair()
    def live(self):
        did=set()
        while self.life:
            time.sleep(.03)
            if door.who!='owner':continue
            try:r=self.s.dispatch('status',dict(tab='desk',desk=True,page=dict(open=', '.join(sorted(self.open_)) or 'no window',front='the desktop',look='theme Ember'),map=self.map))
            except ValueError:continue
            for u in (r.get('outside') or {}).get('ui',[]):
                key=(r['outside']['id'],u['n'])
                if key in did or self.mute:continue
                did.add(key);self.done.append((u['do'],u.get('at')))
                if not self.fails and u['do']=='open':self.open_.add(u['at'].split(':')[0].title())
                self.s.dispatch('reached',dict(id=key[0],n=key[1],out=dict(failed=self.fails) if self.fails else dict(said='Done.',window=str(u.get('at')),text='It is open.')))
    def tell(self,text,*answers):
        n=len(p._chat);self.done.clear();self.talk(text,*answers);self.wait(lambda:len(p._chat)>n+1);return p._chat[-1]['text']
    def windows(self):return [e for e in self.pc.events if e[0] in ('settings','open','launch','start')]
    def test_open_settings_means_the_ones_of_nexus_here_too(self):
        for said in ('Open settings','open the settings','open your settings','show nexus settings','open settings please'):
            with self.subTest(said):self.assertIn('Settings is open',self.tell(said));self.assertEqual((self.done,self.windows()),([('open','settings')],[]))
    def test_every_page_there_is_opens_by_its_name(self):
        for window,parts in MAP.items():
            if not parts:continue
            with self.subTest(window):
                self.tell('hm, show me everything there is in that one, page by page',*[('nexus',dict(action='open',value=window+' > '+x if window!='World' else x)) for x in parts],'[calm] That was all.')
                self.assertEqual(self.done,[('open',x.casefold() if window=='World' else window.casefold()+': '+x.casefold()) for x in parts])
        for said,want in (('open the phone panel','settings: phone'),('Open phone settings','settings: phone'),('show me the services tab','task manager: services'),('open the workspaces page please','apps: workspaces'),('go to the login settings','settings: login')):
            with self.subTest(said):self.tell(said);self.assertEqual((self.done,self.windows()),([('open',want)],[]))
    def test_what_is_new_in_nexus_is_known_at_once(self):
        self.map=dict(MAP,Garden={'Roses':'water them'});self.s.desktop['map']={};self.wait(lambda:'Garden' in self.s.desktop['map'])
        self.tell('open the roses page');self.assertEqual(self.done,[('open','garden: roses')]);self.tell('what can you do with plants','[happy] I have a garden.');self.assertIn('Garden: Roses (water them)',str(self.script.seen[-1][0]))
    def test_he_never_says_done_when_it_did_not_happen(self):
        self.fails='It did not open.';self.assertIn('did not open',self.tell('open settings'))
        self.tell('that settings thing of yours, i want it',('nexus',dict(action='open',value='settings')),'[worried] It did not open.');self.assertEqual(self.s.job.steps[0]['state'],'failed')
        for action,value in (('theme','Ghost'),('body','nod'),('show','routines'),('lock','')):
            with self.subTest(action):self.tell('do the '+action+' thing for me, you know',('nexus',dict(action=action,value=value)),'[worried] It did not work.');self.assertEqual(self.s.job.steps[0]['state'],'failed')
        self.fails='';self.mute=True;real=self.s.carry_out
        with patch.object(self.s,'carry_out',lambda ui:real(ui,.2)):self.assertIn('may not be done',self.tell('open settings'))
        self.mute=False;time.sleep(.1);self.assertEqual(self.done,[])          # what came too late is not done afterwards
    def test_locked_is_said_and_windows_is_not_taken_instead(self):
        server.leave(self.s,{});self.assertIsNone(self.s.living());self.assertIn('locked',self.tell('open settings'));self.assertEqual((self.done,self.windows()),([],[]))
        self.tell('i want to see the settings of you',('nexus',dict(action='open',value='settings')),'[worried] NEXUS is locked.');self.assertEqual(self.s.job.steps[0]['state'],'failed');self.assertIn('NEXUS is locked',str(self.script.seen[-2][-1]))
    def test_the_ones_of_windows_still_open_when_he_names_them(self):
        self.tell('open windows settings');self.assertEqual(self.done,[]);self.assertTrue(self.windows())
        self.tell('hm not that',"[calm] Then which?");self.assertIn('the one of Windows, not of NEXUS',str(self.script.seen[-1]))
    def test_an_order_without_a_value_is_no_nonsense(self):
        self.tell('what can i change in you',('nexus',dict(action='settings',value='')),'[calm] A lot.');self.assertEqual(self.done,[('settings','all')])
        self.tell('hm open something',('nexus',dict(action='open',value='')),'[thinking] What?');self.assertEqual(self.s.job.steps[0]['state'],'failed')
    def test_opened_again_soon_needs_no_new_face(self):
        self.assertTrue(self.ask('hello')['inside']);self.ask('bye');self.assertFalse(self.ask('hello')['inside']);jar=dict(self.jar);self.jar.clear();self.assertFalse(self.ask('hello')['inside']);self.jar=jar
class Names(unittest.TestCase):
    def test_what_nyx_may_mark_is_really_there(self):
        import re
        from pathlib import Path
        text=(Path(brain.__file__).parent/'web'/'desk'/'nyx.js').read_text(encoding='utf8');line=next(l for l in text.splitlines() if l.startswith('const PLACE='))
        for name in brain.SHOW:self.assertRegex(line,r"[{,](?:'"+re.escape(name)+"'|"+re.escape(name)+r"):\(\)=>",name)
    def test_a_place_by_many_words(self):
        for said,want in (('settings','settings'),('the settings window','settings'),('settings: Phone','settings: phone'),('Settings > glass blur','settings: look'),('phone panel','settings: phone'),('iphone settings','settings: phone'),('settings of phone','settings: phone'),('task manager/performance','task manager: performance'),('keys','settings: keys'),('RSA: keys','rsa: keys'),('my pc','my pc'),('all of kali','kali: all of kali')):
            with self.subTest(said):self.assertEqual(brain.spot(brain.place(said,MAP) or ('nothing','')),want)
        for said in ('','bluetooth settings','settings: banana','garden','x: y','chrome'):self.assertIsNone(brain.place(said,MAP),said)
    def test_other_apps_keep_their_words(self):
        for said in ('open bluetooth settings','open the settings of chrome','open sound settings','open windows phone settings','open the last page','show the next tab'):self.assertIsNone(run.own_window(said,dict(reach=True,open=''),MAP),said)
# Only the helpers of the pretend phone are used here; its own tests run in test_phone.py.
for n in [n for n in vars(Phone) if n.startswith('test_')]:setattr(Ways,n,None)
del Phone
if __name__=='__main__':unittest.main()
