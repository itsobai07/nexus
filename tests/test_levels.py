"""What happens at once, what asks first, and what can be undone. Section 3 of the approved design."""
import time,unittest
from unittest.mock import patch
import actions,commands,file_requests,nyx,operations,tasks
from world import World

NOW={'app.open','web.open','web.search','web.youtube','web.edge_search','web.edge_youtube','window.focus','window.minimize','window.maximize','window.restore',
     'layout.arrange','layout.move','layout.save','layout.restore','file.find','folder.find','file.create','volume.set','pc.stats','pc.memory',
     'pc.processes','pc.services','pc.reports','note.save','note.show'}
ASK={'app.close','app.force','page.click','page.fill','page.snapshot','text.draft','file.trash','file.restore','folder.organize',
     'folder.organize_downloads','folder.organize_sample','layout.forget','wifi.disconnect','wifi.reconnect','vault.lock','pc.lock','pc.admin_reports'}

class Levels(unittest.TestCase):
    def setUp(self):
        self.pc=World()
        self.addCleanup(self.pc.close)
        self.pc.reset()

    def do(self,text,**extra):
        try:reply=self.pc.ask(text,**extra)
        except ValueError as error:return dict(message=str(error))
        self.pc.finish()
        return reply

    def test_the_approved_table(self):
        for name in NOW:self.assertEqual(commands.get(name).level,'now',name)
        for name in ASK:self.assertEqual(commands.get(name).level,'ask',name)

    def test_asking_commands_change_nothing_before_approval(self):
        seen=set()
        for name in ASK:
            for text in commands.get(name).says:
                with self.subTest(name,text=text):
                    self.pc.reset()
                    reply=self.do(text)
                    self.assertEqual(self.pc.events,[])
                    if 'pending' in reply:
                        seen.add(name)
                        self.pc.session.dispatch('deny',dict(id=reply['pending']['id'],tab='a'))
                        with self.assertRaises(ValueError):self.pc.confirm(reply['pending'])
                        self.assertEqual(self.pc.events,[])
        self.assertGreaterEqual(len(seen),8,seen)

    def test_safe_commands_show_no_card(self):
        for name in NOW:
            for text in commands.get(name).says:
                with self.subTest(name,text=text):
                    self.pc.reset()
                    self.assertNotIn('pending',self.do(text))

    def test_one_asking_step_makes_the_whole_task_ask(self):
        self.assertNotIn('pending',self.do('open notepad and set volume to 20'))
        self.pc.reset()
        steps=[dict(action='volume',target='20'),dict(action='draft',target='hello')]
        reply=self.pc.session.dispatch('command',dict(kind='plan',value=steps,tab='a'))
        self.assertIn('pending',reply)
        self.assertEqual(self.pc.events,[])

    def test_own_click_on_close_needs_no_card_but_nyx_asks(self):
        note=self.pc.windows[1]['id']
        self.assertIn('pending',self.do('close notepad'))
        self.assertEqual(self.pc.events,[])
        self.pc.session.dispatch('command',dict(kind='close',value=note,tab='a'))
        self.assertEqual(self.pc.events,[('window','close','notes.txt - Notepad')])
        with self.assertRaises(ValueError):self.pc.session.dispatch('command',dict(kind='force',value=self.pc.windows[0]['id'],tab='a'))

    def test_stop_still_ends_a_task_without_a_card(self):
        real=operations.execute
        def first(step,cancelled):
            result=real(step,cancelled)
            self.pc.session.emergency_stop()
            return result
        with patch('operations.execute',side_effect=first):self.do('minimize notepad and minimize spotify')
        self.assertEqual(self.pc.events,[('window','minimize','notes.txt - Notepad')])

    def model(self,text,name,**args):
        self.pc.reset()
        job=self.pc.ask(text)
        real=self.pc.session.job
        real.id,real.action,real.read='job',(name,args),lambda:dict(actionReady=True)
        self.pc.events.clear()
        reply=self.pc.session.dispatch('resolve',dict(id=job['job'],tab='a'))
        self.pc.finish()
        return reply

    def test_the_model_only_skips_the_card_when_the_user_asked(self):
        self.assertIn('pending',self.model('i cannot hear anything','set_volume',percent=80))
        self.assertEqual(self.pc.events,[])
        self.assertNotIn('pending',self.model('make the sound 80 for my music','set_volume',percent=80))
        self.assertEqual(self.pc.events,[('volume',80)])
        self.assertIn('pending',self.model('my day was long','run_plan',steps=[dict(action='open_url',target='https://example.test')]))
        self.assertIn('pending',self.model('my day was long','run_plan',steps=[dict(action='open',target='Spotify')]))
        self.assertEqual(self.pc.events,[])
        self.assertNotIn('pending',self.model('is my pc fine','run_plan',steps=[dict(action='stats',target='')]))

    def test_undo_restores_each_change_once(self):
        for text,after in [('volume 80',lambda:self.pc.level==30),('minimize notepad',lambda:self.pc.windows[1]['state']=='normal'),
                           ('maximize notepad',lambda:self.pc.windows[1]['state']=='normal'),
                           ('save note buy milk',lambda:not nyx.memory({}).get('facts')),
                           ('create file notes.txt',lambda:not (self.pc.home/'Documents'/'NEXUS'/'notes.txt').exists())]:
            with self.subTest(text=text):
                self.pc.reset()
                self.do(text)
                self.assertFalse(after())
                self.assertTrue(self.pc.session.dispatch('status',dict(tab='a'))['undo'])
                self.assertNotIn('Not undone',self.do('undo')['message'])
                self.assertTrue(after())
                self.assertEqual(self.do('undo')['message'],'There is nothing to undo.')

    def test_it_still_means_the_same_window_after_undo(self):
        self.do('minimize notepad')
        self.do('undo')
        self.assertIn('notes.txt',self.do('close it')['pending']['title'])

    def test_undo_refuses_when_things_moved_on(self):
        self.do('volume 80')
        self.pc.level=55
        self.assertIn('changed since',self.do('undo')['message'])
        self.assertEqual(self.pc.level,55)
        self.do('create file notes.txt')
        path=self.pc.home/'Documents'/'NEXUS'/'notes.txt'
        path.write_text('important')
        self.assertIn('Not undone',self.do('undo that')['message'])
        self.assertEqual(path.read_text(),'important')
        self.do('minimize notepad')
        del self.pc.windows[1]
        self.assertIn('no longer open',self.do('undo')['message'])
        self.do('volume 10')
        title,back,_=self.pc.session.last
        self.pc.session.last=(title,back,time.monotonic()-1)
        self.assertEqual(self.do('undo')['message'],'There is nothing to undo.')

    def test_undo_never_reaches_past_something_it_cannot_undo(self):
        self.do('volume 80')
        self.do('open spotify')
        self.assertEqual(self.do('undo')['message'],"That can't be undone.")
        self.assertEqual(self.pc.level,80)
        self.do('volume 20')
        self.do('what time is it')
        self.do('undo')
        self.assertEqual(self.pc.level,80)

    @unittest.skipUnless(tasks.win,'Windows rename')
    def test_undo_of_a_removal_asks_before_moving_the_file_back(self):
        path=self.pc.home/'Documents'/'report.pdf'
        self.pc.confirm(self.do('delete report.pdf')['pending'])
        self.pc.finish()
        self.assertFalse(path.exists())
        reply=self.do('undo')
        self.assertIn('pending',reply)
        self.assertFalse(path.exists())
        self.pc.confirm(reply['pending'])
        self.pc.finish()
        self.assertTrue(path.exists())
