"""Phase 2.2. Native actions are simulated here, including host services and windows."""
import ctypes as c
from cards import always_ask
from pathlib import Path
import unittest
from unittest.mock import patch,Mock
import actions,catalog,launching,monitor,operations,server,tasks


def row(pid=19,hw=1,title='Report',app='editor'):
    return tasks.window_row(pid,17,hw,app,title,'CabinetWClass',42)


class Windows(unittest.TestCase):
    def setUp(self):
        always_ask(self)
        self.s=server.Session()
        self.rows=[row(20,1,'Documents','explorer'),row(20,2,'Downloads','explorer')]
        for name,value in [('tasks.apps',Mock(return_value=self.rows)),('tasks.act',Mock(return_value=tasks.result(True,'Done'))),
                           ('models.Job',Mock(side_effect=AssertionError('Unexpected cloud request')))]:
            guard=patch(name,value)
            guard.start()
            self.addCleanup(guard.stop)

    def ask(self,text,tab='main'):
        return self.s.dispatch('command',dict(value=text,tab=tab,route='flash'))

    def test_app_identity_beats_misleading_title(self):
        self.rows[:]=[row(title='Chrome',app='editor'),row(hw=2,app='firefox'),row(hw=3,app='Code')]
        self.assertEqual(operations.window_matches('Chrome'),[])
        self.assertEqual(operations.window_matches('Tor'),[])
        self.assertFalse(launching.relevant(self.rows[1],'Tor','firefox'))
        self.rows[1]['torBrowser']=True
        self.assertTrue(launching.relevant(self.rows[1],'Tor','firefox'))
        self.assertEqual(operations.window_matches('VS Code'),[self.rows[2]])

    def test_select_individual_folder(self):
        p=self.ask('Can you close the File Explorer window?')
        self.assertEqual([x['title'] for x in p['windowChoices']],['Documents','Downloads'])
        tasks.act.assert_not_called()
        p=self.ask('Close the Downloads window')['pending']
        self.assertIn('Downloads',p['title'])
        tasks.act.assert_not_called()
        self.s.dispatch('confirm',p)
        tasks.act.assert_called_once_with(self.rows[1]['id'],'close',2)

    def test_polite_folder_and_explorer_variants(self):
        self.rows.append(row(42,3,'Downloads','editor'))
        for phrase in ('Could you close the Downloads folder for me?', 'Close the Downloads folder window',
                       'close the explorer window for Downloads', 'can u close Downloads please',
                       'Close Windows Explorer showing the Downloads folder, please'):
            with self.subTest(phrase=phrase):
                p=self.ask(phrase)['pending']
                self.assertEqual(p['kind'],'close')
                self.assertIn('Downloads (PID 20)',p['title'])
                self.s.dispatch('cancel',{})
                with self.assertRaises(ValueError):self.s.dispatch('confirm',p)
        tasks.act.assert_not_called()

    def test_polite_window_and_followup(self):
        self.rows.append(row(42,3,'draft - Notepad','notepad'))
        self.ask('minimize Notepad please')
        tasks.act.assert_called_once_with(self.rows[2]['id'],'minimize',3)
        self.ask('Restore it for me, please')
        tasks.act.assert_called_with(self.rows[2]['id'],'restore',3)
        self.ask('focus Downloads folder')
        tasks.act.assert_called_with(self.rows[1]['id'],'focus',2)
        self.assertIn('Downloads',self.ask('close it please')['pending']['title'])
        self.assertEqual(tasks.act.call_count,3)

    def test_no_title_guess_after_topic_change_timeout_or_other_tab(self):
        self.rows.append(row(42,3,'That draft - Notepad','notepad'))
        for boundary in ('topic','timeout','tab','stop'):
            with self.subTest(boundary=boundary):
                self.ask('focus Downloads')
                tasks.act.reset_mock()
                if boundary=='topic':self.ask('show installed apps')
                if boundary=='timeout':self.s.window_reference=('main',0,self.rows[1]['id'])
                if boundary=='stop':self.s.emergency_stop()
                reply=self.ask('Minimize that window','other' if boundary=='tab' else 'main')
                self.assertIn('Which window',reply['message'])
                self.assertTrue(reply['private'])
                self.assertNotIn('pending',self.ask('Close that window'))
                tasks.act.assert_not_called()

    def test_question_keeps_which_window_it_means(self):
        self.ask('focus Downloads')
        self.assertIn('not told me your name',self.ask('who am i')['message'])
        self.ask('minimize it')
        tasks.act.assert_called_with(self.rows[1]['id'],'minimize',2)

    def test_ambiguous_folder_suffix_requires_choice(self):
        self.rows.append(row(20,3,'Downloads folder','explorer'))
        reply=self.ask('Close the Downloads folder')
        self.assertEqual(len(reply['windowChoices']),2)
        self.assertNotIn('pending',reply)
        tasks.act.assert_not_called()

    def test_changed_folder_title_invalidates_review(self):
        p=self.ask('Close File Explorer showing Documents')['pending']
        self.rows[0]['title']='Another location'
        with self.assertRaises(ValueError):self.s.dispatch('confirm',p)
        tasks.act.assert_not_called()

    def test_focus_arrange_and_followup(self):
        for phrase,op in [('Focus Downloads','focus'),('Minimize it','minimize'),
                          ('Restore it','restore'),('Maximize that window','maximize')]:
            self.ask(phrase)
            tasks.act.assert_called_with(self.rows[1]['id'],op,2)
        p=self.ask('Close it')['pending']
        self.assertIn('Downloads',p['title'])
        self.s.dispatch('cancel',{})
        self.assertEqual(tasks.act.call_count,4)

    def test_reference_invalid_after_close(self):
        self.ask('minimize Documents')
        self.rows.pop(0)
        self.assertNotIn('pending',self.ask('close it'))
        self.assertEqual(tasks.act.call_count,1)

    def test_store_apps_are_one_closable_window_each(self):
        frame,core='ApplicationFrameWindow','Windows.UI.Core.CoreWindow'
        def raw(pid,hw,name,title,cls):return tasks.window_row(pid,1,hw,name,title,cls,5)
        rows=tasks.join_store_windows([
            raw(7,1,'ApplicationFrameHost','Settings',frame),raw(8,2,'SystemSettings','Settings',core),
            raw(7,3,'ApplicationFrameHost','Calculator',frame),raw(9,4,'CalculatorApp','Calculator',core),
            raw(7,5,'ApplicationFrameHost','Photos',frame),raw(10,6,'TextInputHost','Windows Input Experience',core),
            raw(11,7,'chrome','Settings - Google Chrome','Chrome_WidgetWin_1')])
        rows=tasks.group_windows(rows)
        self.assertEqual([(r['name'],r['hw']) for r in rows],
            [('SystemSettings',1),('CalculatorApp',3),('ApplicationFrameHost',5),('chrome',7)])
        for r in rows[:3]:self.assertTrue(r['canClose'] and r['canArrange'] and not r['end'],r)
        self.rows[:]=rows
        p=self.ask('Close Settings')['pending']
        self.s.dispatch('confirm',p)
        tasks.act.assert_called_once_with(rows[0]['id'],'close',1)
        with self.assertRaises(ValueError):self.s.dispatch('command',dict(kind='force',value=rows[0]['id']))
        self.assertTrue(launching.relevant(rows[0],'Settings','systemsettings'))

    def test_store_app_in_use_is_named_from_inside_its_frame(self):
        rows=[tasks.window_row(7,1,1,'ApplicationFrameHost','Settings','ApplicationFrameWindow',5)]
        self.assertEqual(tasks.join_store_windows(rows,lambda hw:'SystemSettings')[0]['name'],'SystemSettings')
        self.assertTrue(rows[0]['canClose'])

    def test_it_means_the_app_that_was_just_opened(self):
        window=row(50,9,'Settings','SystemSettings')
        self.rows.append(window)
        with patch('actions.launch',return_value=launching.Outcome('Settings is open.',True,window)):self.ask('open settings')
        self.ask('minimize it')
        tasks.act.assert_called_once_with(window['id'],'minimize',9)

    def test_unpaired_store_and_shell_windows_stay_protected(self):
        lone=tasks.join_store_windows([tasks.window_row(8,1,2,'SystemSettings','Settings','Windows.UI.Core.CoreWindow',5)])
        self.assertFalse(lone[0]['canClose'])
        self.assertFalse(tasks.window_row(7,1,1,'ApplicationFrameHost','Odd','OtherClass',5)['canClose'])

    def test_shared_and_shell_protected(self):
        for target in self.rows:
            with self.assertRaises(ValueError):self.s.dispatch('command',dict(kind='force',value=target['id']))
        tasks.act.assert_not_called()

    def test_force_requires_recent_approved_close_of_same_window(self):
        self.rows[:]=[row()]
        key=self.rows[0]['id']
        def force():return self.s.dispatch('command',dict(kind='force',value=key))
        with self.assertRaises(ValueError):force()
        self.s.dispatch('confirm',self.ask('close editor')['pending'])
        p=force()['pending']
        hw,_,title=self.s.closed[key]
        self.s.closed[key]=(hw,0,title)
        with self.assertRaises(ValueError):self.s.dispatch('confirm',p)
        self.assertEqual(tasks.act.call_count,1)
        self.s.dispatch('confirm',self.ask('close editor')['pending'])
        self.rows[0]['title']='Different document'
        with self.assertRaises(ValueError):force()
        self.assertEqual(tasks.act.call_count,2)

    def test_monitor_local_queries(self):
        data=dict(processes=[dict(name='Editor',cpu=12)],services=[dict(state='Running')])
        self.rows[0]['hung']=True
        with patch('monitor.snapshot',return_value=data):
            for text,section,expected in [('show processes','processes','1 visible'),('show services','services','1 of 1'),
                    ('what is using the most CPU?','processes','12%'),('show frozen apps','processes','explorer'),
                    ('show installed apps','installed','installed'),('show running apps','windows','open windows')]:
                info=self.ask(text)
                self.assertEqual(info['section'],section)
                self.assertTrue(info['private'])
                self.assertIn(expected,info['message'])

    def test_launch_description_review(self):
        entries=[catalog.Entry('Visual Studio Code','Start','vscode'),catalog.Entry('Cursor','Desktop','cur.lnk')]
        with patch('catalog.inventory',return_value={e.key:e for e in entries}),patch('catalog.aliases',return_value={}),patch('catalog.launch') as launch:
            result=self.ask('Open my code editor')
            self.assertEqual(len(result['appChoices']),2)
            launch.assert_not_called()
            pending=self.s.dispatch('command',dict(kind='indexed',value=entries[1].key))['pending']
            launch.assert_not_called()
            self.s.dispatch('confirm',pending)
            self.assertEqual([c.args[0] for c in launch.call_args_list],[entries[1]])

    def test_failed_builtin_uses_the_installed_app_by_itself(self):
        alt=catalog.Entry('Google Chrome','Start','ChromeApp')
        with patch('actions.launch',side_effect=actions.LaunchUnavailable('Missing')),patch('catalog.inventory',return_value={alt.key:alt}),patch('catalog.launch',return_value=launching.Outcome('Google Chrome is open.',True)) as launch:
            self.assertEqual(self.ask('open Chrome')['message'],'Google Chrome is open.')
            self.assertEqual([c.args[0] for c in launch.call_args_list],[alt])

    def test_observe_only_real_changes(self):
        self.rows[:]=[row(app='Chrome')]
        before=[dict(self.rows[0])]
        with patch('launching.time.sleep'):
            self.assertFalse(launching.observe('Chrome',before,exe='chrome',attempts=1).verified)
            self.rows[0]['active']=True
            self.assertTrue(launching.observe('Chrome',before,exe='chrome',attempts=1).verified)
            self.rows[0]['hung']=True
            self.assertFalse(launching.observe('Chrome',[],exe='chrome',attempts=1).verified)
            self.assertFalse(launching.observe('Settings',[],exe='systemsettings',attempts=1).verified)
            self.assertFalse(launching.observe('Kali',[],exe='vmware',attempts=1).verified)
            with self.assertRaises(ValueError):launching.observe('Chrome',[],cancelled=lambda:True)

    def test_launch_unverified_halts_queue(self):
        run=operations.Run([dict(action='open',target='GCC'),dict(action='volume',target='17')])
        with patch('actions.launch',return_value=launching.Outcome('No visible GCC window',False)),patch('actions.windows_volume') as audio:
            run.work()
            self.assertEqual([s['state'] for s in run.rows],['failed','skipped'])
            audio.assert_not_called()


class Monitor(unittest.TestCase):
    def test_usage_after_two_samples_and_pid_reuse(self):
        entries=[dict(pid=i,parent=i-1,name='x') for i in [3,4,5]]
        values={3:(10,9000000,30),4:(15,3000000,7)}
        rows,current=monitor.sample(entries,values.get,{(3,10):1000000,(4,9):0},2,4)
        self.assertEqual(rows[0]['cpu'],10.0)
        self.assertIsNone(rows[1]['cpu'])
        self.assertIsNone(rows[2]['mb'])
        self.assertEqual([r['depth'] for r in rows],[0,1,2])
        self.assertNotIn((4,9),current)

    def test_cycles_and_expired_parent(self):
        entries=[dict(pid=1,parent=2,birth=1),dict(pid=2,parent=1,birth=1),dict(pid=3,parent=4,birth=4),dict(pid=4,parent=9,birth=8)]
        rows=monitor.tree(entries)
        self.assertEqual(sorted(r['pid'] for r in rows),[1,2,3,4])
        self.assertIsNone(next(r['parent'] for r in rows if r['pid']==3))

    def test_unavailable_is_not_zero(self):
        with patch('monitor.snapshot',return_value=dict(processes=[],services=[])):
            self.assertIn('unavailable',monitor.summary('services'))
            self.assertIn('unavailable',monitor.summary('processes'))

    @unittest.skipUnless(tasks.win,'Windows service API')
    def test_service_buffer_parsing_and_handle_cleanup(self):
        svc=monitor.Service(name='example',display='Example service',state=4,pid=112)
        fake=Mock()
        fake.OpenSCManagerW.return_value=1
        def read(*args):
            c.memmove(args[4],c.byref(svc),c.sizeof(svc))
            args[7]._obj.value=1
            return 1
        fake.EnumServicesStatusExW.side_effect=read
        with patch('monitor.scm',fake):
            self.assertEqual(monitor.services(),[dict(name='example',display='Example service',state='Running',pid=112)])
        fake.CloseServiceHandle.assert_called_once()
