import tempfile,unittest
from cards import always_ask
from pathlib import Path
from unittest.mock import patch
import server,workspaces as ws
from test_windows_phase import row

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        always_ask(self)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s=server.Session()
        self.rows=[dict(row(22,i,t,'explorer'),screen=1,rect=[40,40,640,520],state='normal')
                   for i,t in enumerate(('Downloads','University','Programming'),1)]
        self.ids=[r['id'] for r in self.rows]
        self.screens=[[0,0,1200,900],[-1000,0,0,700]]
        for k,v in [('nyx.DATA',Path(tmp.name)),('workspaces.inventory',lambda:(self.screens,self.rows))]:
            m=patch(k,v);m.start();self.addCleanup(m.stop)
        m=patch('workspaces.place',return_value=True)
        self.place=m.start();self.addCleanup(m.stop)
    def ask(self,text):
        return self.s.dispatch('command',dict(value=text,tab='t'))
    def action(self,mode,**kw):
        return self.s.dispatch('command',dict(kind='layout',value=dict(mode=mode,**kw)))['pending']
    def confirm(self,p):
        return self.s.dispatch('confirm',p)
    def test_move_one_display_and_replay(self):
        p=self.ask('Can you move Downloads to monitor 2?')['pending']
        self.place.assert_not_called()
        self.confirm(p)
        plan=self.place.call_args.args[0]
        self.assertEqual(plan['id'],self.ids[0])
        self.assertTrue(-1000<=plan['rect'][0]<plan['rect'][2]<=0)
        with self.assertRaises(ValueError):self.confirm(p)
        self.place.assert_called_once()
    def test_save_reload_and_forget(self):
        p=self.action('save',ids=self.ids,name='UNI')
        self.confirm(p)
        self.s=server.Session()
        self.assertEqual(self.s.dispatch('workspaces',{})['groups'][0]['name'],'UNI')
        self.confirm(self.ask('Restore workspace UNI')['pending'])
        self.assertEqual(self.place.call_count,3)
        self.confirm(self.action('forget',name='UNI'))
        self.assertFalse(self.s.dispatch('workspaces',{})['groups'])
    def test_ambiguity_and_missing_monitor(self):
        for phrase in ('move Explorer to monitor 2','move Downloads to monitor 3'):
            r=self.ask(phrase)
            self.assertNotIn('pending',r)
            self.assertTrue(r['private'])
        self.place.assert_not_called()
    def test_title_change_or_disconnected_display(self):
        for change in (lambda:self.rows[1].update(title='Changed'),self.screens.pop):
            p=self.action('tile',ids=self.ids,screen=2)
            change()
            with self.assertRaises(ValueError):self.confirm(p)
        self.place.assert_not_called()
    def test_cancel_and_partial_failure(self):
        p=self.ask('Arrange my windows')['pending']
        self.s.dispatch('cancel',{})
        with self.assertRaises(ValueError):self.confirm(p)
        self.place.assert_not_called()
        self.place.side_effect=[True,False]
        r=self.confirm(self.action('tile',ids=self.ids,screen=1))
        self.assertIn('1 of 3',r['message'])
        self.assertEqual(self.place.call_count,2)
    def test_stop_and_protected(self):
        def stop(*args):
            self.s.emergency_stop()
            return True
        self.place.side_effect=stop
        r=self.confirm(self.action('tile',ids=self.ids,screen=1))
        self.assertIn('1 of 3',r['message'])
        self.place.assert_called_once()
        self.rows[0]['canArrange']=False
        with self.assertRaises(ValueError):self.action('tile',ids=self.ids,screen=1)
    def test_missing_and_duplicate_after_reopen(self):
        self.confirm(self.action('save',ids=self.ids,name='Desk'))
        before=self.rows.pop()
        self.assertNotIn('pending',self.ask('restore workspace Desk'))
        self.rows.extend([dict(before,id='new1'),dict(before,id='new2')])
        self.assertNotIn('pending',self.ask('restore workspace Desk'))
        self.place.assert_not_called()
    def test_named_pair_and_mixed_case_group(self):
        p=self.ask('Arrange Downloads and University side by side on monitor 2')['pending']
        self.assertEqual(len(p['details']['rows']),2)
        self.confirm(p)
        self.assertEqual([call.args[0]['id'] for call in self.place.call_args_list],self.ids[:2])
        self.assertTrue(all(call.args[0]['screen']==2 for call in self.place.call_args_list))
        self.confirm(self.ask('Save workspace UNI')['pending'])
        self.assertIn('UNI',ws.load())

    def test_tile_bounds(self):
        for n in range(1,9):
            tiles=ws.tiles(self.screens[1],n)
            self.assertEqual(len(tiles),n)
            for i,(l,t,r,b) in enumerate(tiles):
                self.assertTrue(-1000<=l<r<=0 and 0<=t<b<=700)
                for x,y,z,q in tiles[:i]:self.assertTrue(r<=x or z<=l or b<=y or q<=t)
