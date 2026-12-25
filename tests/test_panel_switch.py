import unittest
from unittest.mock import patch,Mock
import panels,server,tasks
from test_windows_phase import row

class PanelSwitch(unittest.TestCase):
    def setUp(self):
        title='NEXUS // Command [4567]'
        self.panel=dict(row(33,7,title,'msedge'),active=True,state='maximized')
        self.a=dict(row(34,8,'University','explorer'),active=False,state='normal')
        self.b=dict(row(34,9,'Downloads','explorer'),active=False,state='normal')
        self.rows=[self.panel,self.a,self.b]
        mocks={'tasks.apps':Mock(side_effect=lambda:self.rows),'tasks.act':Mock(side_effect=self.change),
               'panels.marker':title,'panels.station':False,'panels.hide':Mock(return_value=False)}
        for path,value in mocks.items():
            guard=patch(path,value);guard.start();self.addCleanup(guard.stop)
        self.s=server.Session()
    def change(self,key,op,hw):
        target=next(w for w in self.rows if w['id']==key and w['hw']==hw)
        if op=='focus':
            for w in self.rows:w['active']=w is target
        target['state']={'minimize':'minimized','maximize':'maximized','restore':'normal'}.get(op,target['state'])
        return tasks.result(True,'Verified')
    def send(self,value):return self.s.dispatch('command',dict(value=value,tab='desk'))
    def test_return_and_toggle(self):
        self.send('maximize Downloads')
        self.assertTrue(self.b['active'])
        self.assertEqual(self.b['state'],'maximized')
        self.assertTrue(panels.toggle()['ok'])
        self.assertTrue(self.panel['active'])
        self.rows=[self.panel,self.b,self.a]
        self.assertTrue(self.s.dispatch('toggle',{})['ok'])
        self.assertTrue(self.b['active'])
    def test_minimize_shows_next_not_minimized_target(self):
        self.send('minimize University')
        self.assertTrue(self.b['active'])
        self.assertEqual(self.a['state'],'minimized')
    def test_station_does_not_auto_switch(self):
        with patch('panels.station',True):
            self.send('restore Downloads')
            self.assertTrue(self.panel['active'])
            tasks.act.assert_called_once()
    def test_background_request_never_hides_another_window(self):
        self.panel['active']=False
        self.a['active']=True
        self.send('maximize Downloads')
        tasks.act.assert_called_once()
        panels.hide.assert_not_called()
    def test_panel_identity_and_focus_failure(self):
        self.panel['title']='NEXUS // Command [9876]'
        self.assertFalse(panels.toggle()['ok'])
        self.panel['title']=panels.marker
        tasks.act.side_effect=lambda *a:tasks.result(False,'Windows kept the current focus.')
        self.assertFalse(panels.toggle()['ok'])
        panels.hide.assert_called_once()
    def test_single_window_minimize_returns_to_desktop(self):
        self.rows=[self.panel,self.a]
        panels.hide.return_value=True
        self.send('Minimize University')
        panels.hide.assert_called_once()
    def test_station_setting_boolean(self):
        self.assertTrue(server.checked({'station':True})['station'])
        with self.assertRaises(ValueError):server.checked({'station':1})
    def test_reveal_only_verified_layout_siblings(self):
        panels.hide.return_value=True
        windows=Mock()
        windows.GetForegroundWindow.return_value=self.panel['hw']
        with patch.object(tasks,'u',windows,create=True),patch.object(tasks,'H',lambda n:n,create=True):
            self.assertEqual(panels.reveal(self.panel,[self.a,self.b],lambda:False),'')
        self.assertEqual([call.args[:2] for call in windows.SetWindowPos.call_args_list],[(9,7),(8,7)])
        panels.hide.assert_called_once_with(self.panel)
    def test_layout_respects_stop_station_and_foreground_change(self):
        panels.reveal(self.panel,[self.a],lambda:True)
        with patch('panels.station',True):
            panels.reveal(self.panel,[self.a],lambda:False)
        self.panel['active']=False
        panels.reveal(self.panel,[self.a],lambda:False)
        panels.hide.assert_not_called()
