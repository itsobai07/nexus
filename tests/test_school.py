"""NYX's school: lessons, what he remembers, exact calculation, and changing files. No AI and no internet."""
import json,unittest
from types import SimpleNamespace
from unittest.mock import patch
import brain,browser,hands,learned,lessons,models,nyx,reckon,server
from test_brain import Base

class Lessons(Base):
    def test_the_right_lessons_come_along(self):
        for said,first in (('make me a cost list in excel','excel'),('why is my pc so slow','pc'),('play some lofi on youtube','video'),('average.py does not work, fix it','code'),('write a mail to sara','mail'),('is my network hacked','network')):self.assertIn(first,lessons.fitting(said),said)
        self.assertEqual(lessons.fitting('thanks bro'),[]);self.assertTrue(all(len(lessons.text(n))<2600 for n in lessons.NAMES))
        with self.assertRaises(ValueError):lessons.text('cooking')
    def test_easy_orders_stay_quick(self):
        for said in ('sound 30','open spotify','thanks bro','close all windows except chrome','what time is it'):self.assertFalse(lessons.hard(said),said)
        for said in ('fix average.py','why is my pc slow','make an excel budget','which is cheaper'):self.assertTrue(lessons.hard(said),said)
    def test_he_thinks_first_when_it_is_hard_or_goes_wrong(self):
        seen=[]
        def job(v,cloud):seen.append(v.get('effort'));return script(v,cloud)
        from test_brain import Script
        script=Script(('files',dict(action='read',path='Desktop/nothing.py',text='')),('files',dict(action='read',path='Desktop/nothing2.py',text='')),'[calm] No.')
        with patch.object(models,'Job',job):
            self.pc.ask('hey tell me something nice',mind=True)
            import time;end=time.monotonic()+4
            while not self.s.job.done and time.monotonic()<end:time.sleep(.01)
        self.assertEqual(seen,[None,'low','low'])
        self.say('why is my pc so slow','[calm] ok');self.assertIn('LIKE A TECHNICIAN'.lower(),str(self.script.seen[0]).lower())
    def test_what_he_thought_goes_back_with_the_next_question(self):
        self.assertEqual(models.validate(dict(brain=True,text='x',provider='flash',messages=[],again=False,effort='low'))['effort'],'low')
        with self.assertRaises(ValueError):models.validate(dict(brain=True,text='x',provider='flash',messages=[],again=False,effort='huge'))

class Orders(Base):
    def test_a_missing_detail_is_no_reason_to_refuse(self):
        self.assertEqual(brain.validate('files',dict(action='tidy',path='NEXUS/Downloads')),('files',dict(action='tidy',path='NEXUS/Downloads',text='')))
        self.assertEqual(brain.validate('web',dict(action='look'))[1],dict(action='look',number=0,text=''))
        for bad in (('files',dict(action='explode',path='x')),('files',dict(action='read',path='x',sudo=True)),('powershell',dict(why='x')),('fly',{})):
            with self.assertRaises(ValueError,msg=bad):brain.validate(*bad)
    def test_a_senseless_order_is_seen_in_the_steps(self):
        with patch.object(models,'Job',lambda v,c:SimpleNamespace(error='',text='' if len(v['messages'])<4 else '[calm] ok',action=[('files',ValueError('"action" must be one of'))] if len(v['messages'])<4 else None,thread=SimpleNamespace(is_alive=lambda:False,join=lambda t:None),stop=SimpleNamespace(set=lambda:None),cost=1)):
            self.pc.ask('hey sort that',mind=True)
            import time;end=time.monotonic()+4
            while not self.s.job.done and time.monotonic()<end:time.sleep(.01)
            self.assertEqual(self.s.job.read()['steps'][0]['state'],'failed')

class Edit(Base):
    CODE='def average(n):\n    total = 0\n    for x in n:\n        total += x\n    return total / len(m)\n'
    def setUp(self):super().setUp();self.f=self.pc.home/'Desktop'/'average.py';self.f.write_bytes(self.CODE.replace('\n','\r\n').encode())
    def fix(self,text):return ('files',dict(action='edit',path='Desktop/average.py',text=text))
    def test_his_file_is_changed_after_a_card_that_shows_the_lines(self):
        r=self.say('average.py is broken bro',self.fix('    return total / len(m)\n=>\n    return total / len(n)'),'[proud] ok');lines=self.cards[0]['details']['rows'][1]['value']
        self.assertEqual((self.cards[0]['title'],lines),('Change average.py?','-    return total / len(m)\n+    return total / len(n)'));self.assertIn('len(n)',self.f.read_text());self.assertIn(b'\r\n',self.f.read_bytes());self.assertIn('No mistakes',r['steps'][0]['result'])
        self.assertIn('old text',self.pc.ask('undo')['message']);self.assertIn('len(m)',self.f.read_text())
    def test_no_means_no_and_a_file_that_changed_meanwhile_is_left_alone(self):
        self.say('average.py is broken bro',self.fix('len(m)\n=>\nlen(n)'),'[calm] ok',press='no');self.assertIn('len(m)',self.f.read_text())
        with self.assertRaisesRegex(ValueError,'changed in the meantime'):hands.write_over(self.s,self.f,'something else','x')
    def test_loose_spaces_fit_and_wrong_lines_do_not(self):
        old=self.CODE;self.assertIn('        total += x * 2',hands.changed(old,'total += x\n=>\ntotal += x * 2'));self.assertIn('n = 1',hands.changed('a\nb\n','a\n=>\nn = 1\n---\nb\n=>\nc'))
        for bad,why in (('zebra\n=>\nx','not in the file'),('n\n=>\nx','several times'),('no arrow','exact old lines'),('total = 0\n=>\ntotal = 0','changes nothing')):
            with self.assertRaisesRegex(ValueError,why):hands.changed(old,bad)
    def test_dangerous_kinds_are_refused(self):
        (self.pc.home/'Desktop'/'a.bat').write_text('echo 1')
        self.say('do that thing',('files',dict(action='edit',path='Desktop/a.bat',text='echo 1\n=>\ndel x')),'[calm] ok');self.assertIn('failed',self.tool())
    def test_his_own_web_page_opens_by_its_path(self):
        (self.pc.home/'Desktop'/'cat.html').write_text('<h1>Mimi</h1>');opened=[]
        with patch.object(browser,'open_tab',side_effect=lambda u,*a,**k:opened.append(browser.address(u)) or SimpleNamespace(id='t',url=u)),patch.object(browser,'settle',lambda *a:None),patch.object(browser,'look',return_value=dict(page='Mimi')):
            self.say('show me my page',('web',dict(action='open',text='Desktop/cat.html')),'[calm] ok')
        self.assertTrue(opened[0].startswith('file:///') and opened[0].endswith('cat.html'))
        for bad in ('file:///C:/Windows/win.ini','javascript:alert(1)'):
            with self.assertRaises(ValueError,msg=bad):browser.address(bad)

class Sums(unittest.TestCase):
    def test_exact_and_alone(self):
        table='product,pieces,price\nServo,40,8.5\nESP32,75,9\nMotor,12,22\nServo,50,8.5\n'
        self.assertEqual(reckon.run('print(sum(float(r["pieces"])*float(r["price"]) for r in rows))',table),'1704.0');self.assertEqual(reckon.run('from datetime import date\nprint((date(2027,3,1)-date(2027,2,1)).days)'),'28')
        for bad,why in (('x=1','printed nothing'),('print(1/0)','ZeroDivision'),('import json\nprint(json.decoder.scanner.c_make_scanner)\njson.load.x','stopped')):
            with self.assertRaisesRegex(ValueError,why):reckon.run(bad)

class Reckon(Base):
    def test_a_table_is_calculated_exactly(self):
        (self.pc.home/'Desktop'/'sales.csv').write_text('product,pieces,price\nServo,40,8.5\nESP32,75,9\nMotor,12,22\nServo,50,8.5\n')
        with patch.object(reckon,'run',side_effect=lambda code,text:'1704' if 'Servo,40' in text else 'no text'):self.say('how much did i sell',('reckon',dict(code='print(sum(float(r["pieces"])*float(r["price"]) for r in rows))',path='Desktop/sales.csv')),'[calm] ok');self.assertIn('1704',str(self.tool()))
    def test_it_only_calculates(self):
        for bad in ('open("x")','import os','().__class__','getattr(1,"x")','import random\nrandom._os','import csv\ncsv.sys','eval("1")','class A:pass','"{0.__class__}".format(1)','print(1','x'*7000):
            with self.assertRaises(ValueError,msg=bad):reckon.check(bad)

class Learned(Base):
    def test_he_remembers_and_forgets_what_he_was_told(self):
        self.say('my robot is called Bolt and has 6 servos',('remember',dict(action='add',text='His robot is called Bolt and has 6 servos')),'[calm] Got it.');self.assertIn('Bolt',brain.knows());self.assertIn('Bolt',self.s.dispatch('learned',{})['rows'][0]['text'])
        learned.add('His robot is called Bolt and has 8 servos');self.assertEqual([r['text'] for r in learned.rows()],['His robot is called Bolt and has 8 servos'])
        learned.forget('robot bolt');self.assertNotIn('Bolt',brain.knows())
    def test_no_secrets_and_no_floods(self):
        for bad in ('His password is hunter22','The PIN is 1234','x','a'*300,'api_key = sk-1234567890abcdef1234567890abcdef'):
            with self.assertRaises(ValueError,msg=bad):learned.add(bad)
        for n in range(90):learned.add('Number '+str(n)+' '+chr(97+n%26)*5+str(n*7)+' thing')
        self.assertLessEqual(len(learned.rows()),learned.MOST);self.s.dispatch('learned',dict(clear=True));self.assertEqual(learned.rows(),[])
    def test_guests_see_nothing(self):
        with patch.object(server.door,'who','guest'),self.assertRaises(ValueError):self.s.dispatch('learned',{})
if __name__=='__main__':unittest.main()
