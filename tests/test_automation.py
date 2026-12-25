import unittest
from unittest.mock import Mock,patch
import automation,tasks

def note(hw,title='Untitled - Notepad',active=False):
    row=tasks.window_row(5,1,hw,'Notepad',title,'Notepad',3)
    row.update(active=active,hung=False,state='normal')
    return row

class Guard(unittest.TestCase):
    def test_draft(self):
        for text in ['','\x00','a'*1201]:self.assertRaises(ValueError,automation.draft,text,lambda:False)
        self.assertRaises(ValueError,automation.draft,'Hi',lambda:True)

    def test_control(self):
        self.assertTrue(automation.editable('Edit',0,''))
        for args in [('Edit',32,''), ('Button',0,''),('Edit',0,'existing')]:
            self.assertFalse(automation.editable(*args))

    def run_draft(self,windows,blanks,cancel=lambda:False):
        """windows: what tasks.apps returns on each look. blanks: empty editors found on each look."""
        views,empty=iter(windows),iter(blanks)
        last=[windows[-1]]
        def apps():
            last[0]=next(views,last[0])
            return last[0]
        self.insert,self.add=Mock(return_value='done'),Mock(return_value=True)
        with patch('tasks.apps',side_effect=apps),patch('subprocess.Popen') as start,patch('automation.time.sleep'),\
             patch('automation.blank_editors',side_effect=lambda hw:next(empty,[])),\
             patch('automation.insert',self.insert),patch('automation.add_tab',self.add):
            try:return automation.draft('Hi',cancel)
            finally:self.started=start.call_count

    def test_new_empty_window_is_used_even_behind_another_app(self):
        self.assertEqual(self.run_draft([[],[note(9)]],[[77]]),'done')
        self.assertEqual(self.insert.call_args.args[:2],(note(9),77))
        self.add.assert_not_called()

    def test_restored_tabs_get_one_new_tab_and_are_never_filled(self):
        window=[note(9,'my notes.txt - Notepad')]
        self.assertEqual(self.run_draft([window,window],[[]]*9+[[78]]),'done')
        self.add.assert_called_once()
        self.assertEqual(self.insert.call_args.args[1],78)

    def test_no_blank_editor_or_unclear_window_types_nothing(self):
        for windows in ([[note(9,'a')],[note(9,'a')]],[[note(8),note(9)],[note(8),note(9)]],[[],[]]):
            with self.assertRaises(ValueError):self.run_draft(windows,[])
            self.insert.assert_not_called()
            self.assertEqual(self.started,1)
        self.add.assert_not_called()
