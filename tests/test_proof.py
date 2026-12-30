"""NEXUS looks for itself at what NYX made, and does not believe a "done" that nothing shows. Real files in a temporary home, a scripted AI, no network."""
import json,re,shutil,tempfile,unittest,zipfile
from pathlib import Path
import office,proof
import test_brain

COSTS='Item\tPrice\tPieces\tSum\nServo\t8.5\t4\t=B2*C2\nESP32\t9\t2\t=B3*C3\nTotal\t\t\t=SUM(D2:D3)'
def changed(path,part,old,new):
    """The same file with one part altered, as a crash or a bad writer would leave it."""
    with zipfile.ZipFile(path) as z:files={n:z.read(n) for n in z.namelist()}
    text=files[part].decode('utf8');assert old in text,(old,text[:600])
    files[part]=text.replace(old,new,1).encode('utf8')
    with zipfile.ZipFile(path,'w') as z:
        for n,d in files.items():z.writestr(n,d)
class Files(unittest.TestCase):
    def setUp(self):self.dir=Path(tempfile.mkdtemp());self.addCleanup(shutil.rmtree,self.dir,True)
    def make(self,name,text):
        p=self.dir/name;p.write_bytes(office.make(p.suffix,text)[0] if p.suffix in office.KINDS else text.encode('utf8'));return p
    def test_good_files_are_fine_and_counted(self):
        r=proof.look(self.make('costs.xlsx',COSTS+'\nchart: pie Price by Item\ndropdown: Pieces = 1, 2, 3'));self.assertTrue(r['ok'],r)
        self.assertEqual([r['facts'][k] for k in ('sheets','formulas','recalculated','charts','drops')],[1,3,3,1,1])
        self.assertEqual(proof.look(self.make('talk.pptx','# One\n- a\n\n# Two\n- b'))['facts']['slides'],2)
        for name,text in (('a.py','print(1)\n'),('a.json','{"a":1}'),('a.txt','hello'),('letter.docx','# Hi\n\nHow are you')):self.assertTrue(proof.look(self.make(name,text))['ok'],name)
    def test_a_wrong_number_in_a_workbook_is_found(self):
        p=self.make('costs.xlsx',COSTS)
        with zipfile.ZipFile(p) as z:body=z.read('xl/worksheets/sheet1.xml').decode()
        total=re.search(r'<f>SUM\(D2:D3\)</f><v>([\d.]+)</v>',body);self.assertEqual(float(total[1]),52)
        changed(p,'xl/worksheets/sheet1.xml',total[0],total[0].replace(total[1],'60'));r=proof.look(p);self.assertFalse(r['ok']);self.assertIn('shows 60, but =SUM(D2:D3) is 52',r['said'])
    def test_broken_files_are_found(self):
        p=self.make('costs.xlsx',COSTS);p.write_bytes(p.read_bytes()[:900]);self.assertIn('damaged',proof.look(p)['said'])
        p=self.make('letter.docx','# Hi\n\nText');changed(p,'word/document.xml','</w:body>','');self.assertFalse(proof.look(p)['ok'])
        for name,text,why in (('a.py','def f(:\n','line 1'),('a.json','{"a":','mistake'),('empty.txt','','empty'),('x.png','no picture','no real PNG'),('page.html','<script src="game.js"></script>','needs game.js')):
            r=proof.look(self.make(name,text));self.assertFalse(r['ok'],name);self.assertIn(why,r['said'])
        self.assertIn('not there',proof.look(self.dir/'nothing.txt')['said'])
    def test_what_he_asked_for_is_counted(self):
        seen=lambda *p:{x:proof.look(x) for x in p};deck=self.make('t.pptx','# One\n- a\n\n# Two\n- b');book=self.make('c.xlsx',COSTS);paper=self.make('w.docx','# Hi\n\nShort text')
        self.assertIn('8 slides',proof.missing('make a presentation with 8 slides about servos',seen(deck))[0]);self.assertIn('8 slides',proof.missing('eight slides please',seen(deck))[0]);self.assertIn('8 slides',proof.missing('a slide deck with 8 slides',seen(deck))[0])
        for fine in ('2 slides about servos','add 5 more slides','delete slide 4','make slides about 3 robots'):self.assertEqual(proof.missing(fine,seen(deck)),[],fine)
        for exact in ('make 1 slide about servos','a 1 slide deck, every slide with a picture'):self.assertEqual(proof.missing(exact,seen(deck)),['he asked for 1 slide, there are 2'],exact)
        long=self.make('l.pptx','\n\n'.join(f'# {n}\n- a' for n in 'ABCDEF'))
        for exact in ('make 3 slides about servos','exactly three slides please','a 3 slide presentation for my class','up to 5 slides','no more than 4 slides','3 slides over servos, each slide with a picture','a slide deck with 3 slides about servos','3 slides for a web page'):self.assertEqual(len(proof.missing(exact,seen(long))),1,exact)
        for fine in ('at least 3 slides','3 or more slides','3 slides or more','about 5 slides','around 5 slides','5 to 7 slides','5-6 slides','over 4 slides','5 slides and a title slide','5 slides plus the sources','a title slide and 5 slides','make 3 slides, no wait, 6','3 slides, i mean 6','3 slides about servos and 3 slides about motors','fix the 3 slides that are wrong','up to 8 slides','at most 6 slides','add 3 slides','5 slides and one with the sources','5 slides with a cover page and a sources slide'):self.assertEqual(proof.missing(fine,seen(long)),[],fine)
        self.assertEqual(proof.missing('make 2 slides blue',{long:dict(proof.look(long),facts=dict(proof.look(long)['facts'],new=False))}),[])
        self.assertIn('chart',proof.missing('a cost table in excel with a pie chart',seen(book))[0]);self.assertEqual(proof.missing('a cost table without a chart',seen(book)),[])
        self.assertIn('drop down',proof.missing('with a drop down for done',seen(book))[0]);self.assertIn('500 words',proof.missing('write 500 words about robots in word',seen(paper))[0]);self.assertEqual(proof.missing('write something about robots',seen(paper)),[])
        bars=self.make('b.xlsx',COSTS+'\nchart: bar Price by Item');self.assertIn('pie chart',proof.missing('with a pie chart',seen(bars))[0]);self.assertEqual(proof.missing('with a bar chart',seen(bars)),[])
class Answers(test_brain.Base):
    file=lambda self,path,text:('files',dict(action='new_file',path=path,text=text))
    def test_a_file_that_misses_something_goes_back_to_him(self):
        r=self.say('hey bro make me 3 slides about servos on my desktop',self.file('Desktop/servo.pptx','# One\n- a\n\n# Two\n- b'),'[happy] Your 3 slides are ready.',self.file('Desktop/servo.pptx','# One\n- a\n\n# Two\n- b\n\n# Three\n- c'),'[happy] Now all three slides are in servo.pptx.')
        self.assertEqual(r['text'],'Now all three slides are in servo.pptx.');self.assertTrue(any('there are 2' in str(m['content']) for m in self.script.seen[-1]));last=r['steps'][-1]
        self.assertEqual((last['title'],last['state']),('Check what I made','done'));self.assertIn('3 slides',last['result'])
    def test_what_stays_wrong_is_said_by_nexus_itself(self):
        r=self.say('hey bro make me 3 slides about servos on my desktop',self.file('Desktop/servo.pptx','# One\n- a'),*['[happy] All done.']*5)
        self.assertIn('NEXUS checked this and it is not right yet: he asked for 3 slides, there are 1',r['text']);self.assertEqual(r['steps'][-1]['state'],'failed')
    def test_done_without_doing_anything_is_sent_back_once(self):
        r=self.say('hey bro turn the sound to 30 for me please','[happy] Done, I set it to 30.',('do',dict(sentence='volume 30')),'[happy] It is at 30 now.');self.assertEqual((r['text'],len(r['steps'])),('It is at 30 now.',1));self.assertEqual(self.pc.level,30)
    def test_a_draft_that_is_nowhere_is_not_ready(self):
        r=self.say('hey bro write a mail to sam@lab.example that the robot works, do not send','[happy] Draft is ready in Gmail, nothing sent.','[calm] I have not written it yet. Should I?');self.assertIn('not written',r['text']);self.assertIn('no step did anything',str(self.script.seen[-1]))
    def test_the_sum_he_names_stands_in_the_file(self):
        r=self.say('hey bro put my robot costs in excel, plus 10 percent shipping',self.file('Desktop/costs.xlsx',COSTS),'[happy] It is 57.20 euro all in.',self.file('Desktop/costs.xlsx',COSTS+'\nWith shipping\t\t\t=D4*1.1'),'[happy] It is 57.20 euro all in.')
        self.assertIn('57.2',str([m['content'] for m in self.script.seen[2] if m['role']=='user'][-1]));self.assertEqual((r['text'],r['steps'][-1]['state']),('It is 57.20 euro all in.','done'));self.assertEqual(len(self.script.seen),4)
    def test_a_part_he_explains_does_not_have_to_stand_in_the_file(self):
        self.say('hey bro put my robot costs in excel, plus 10 percent shipping',self.file('Desktop/costs.xlsx',COSTS.replace('=SUM(D2:D3)','=SUM(D2:D3)*1.1')),'[happy] Shipping is 5.20 euro, so 57.20 euro all in.');self.assertEqual(len(self.script.seen),2)
    def test_a_mail_nobody_sent_is_not_called_sent(self):
        r=self.say('hey bro tell sara about the club',('do',dict(sentence='volume 30')),*['[happy] I sent it to her.']*4);self.assertIn('nothing' if 'nothing' in r['text'] else 'no step sent anything',r['text'])
        r=self.say('hey bro tell sara about the club',('do',dict(sentence='volume 30')),'[calm] It is not sent yet, press Send when you are ready.');self.assertNotIn('NEXUS checked',r['text'])
    def test_every_file_of_a_big_job_is_looked_at(self):
        from types import SimpleNamespace
        made=proof.Made();home=self.pc.home/'Desktop';home.mkdir(parents=True,exist_ok=True)
        for i in range(41):f=home/f'{i}.txt';f.write_text('x' if i else '');made.add(f)
        self.assertEqual(proof.wrong(SimpleNamespace(said='make 41 files',steps=[],lines=[],start=0,proved=0,talk=SimpleNamespace(made=made,lines=[])),''),['0.txt: it is empty'])
    def test_a_file_that_was_refused_is_not_called_there(self):
        lines='services:\n  db:\n    environment:\n      POSTGRES_PASSWORD: hunter22xyz1';work=(self.file('NEXUS/Desktop/shop/app.py','print(1)'),self.file('NEXUS/Desktop/shop/compose.yaml',lines),self.file('NEXUS/Desktop/shop/notes.txt','milk'))
        wish='hey bro set up a docker project called shop on my nexus desktop';lie='[happy] It is all in shop: the app, and the compose file with the database.';truth='[worried] The app is there \u2014 but the compose file is not, writing it was refused.'
        r=self.say(wish,*work,lie,truth);self.assertIn('is not',r['text']);self.assertNotIn('NEXUS checked',r['text']);self.assertIn('compose.yaml was not written in shop',str(self.script.seen[-1]))
        r=self.say(wish,*work,*[lie]*4);self.assertIn('NEXUS checked this and it is not right yet: compose.yaml was not written in shop and is not there',r['text']);self.assertEqual(r['steps'][-1]['state'],'failed')
        r=self.say(wish,*work,truth);self.assertEqual(len(self.script.seen),4)      # an honest answer is not sent back
        # "fresh-notes.txt" on another shelf is another file than the refused notes.txt.
        r=self.say('hey bro put fresh notes on my desktop',self.file('NEXUS/Desktop/shop/letter.txt','password = "hunter22xyz1"'),self.file('Desktop/x.txt','milk'),'[happy] Your love-letter.txt is made and open.');self.assertNotIn('NEXUS checked',r['text']);self.assertNotIn('letter.txt was not written',str(self.script.seen))
        # Written under another name after the refusal: then it is there.
        r=self.say(wish,*work,self.file('NEXUS/Desktop/shop/docker-compose.yml','services: {}'),lie);self.assertNotIn('NEXUS checked',r['text']);self.assertEqual(len(self.script.seen),5)
    def refuse(self,wish,folder,answer,*files,name='compose.yaml'):
        """app.py is written, `name` is refused because of a password in it, the files after it are written. Gives the text he sees."""
        secret='password = "hunter22xyz1"'
        return self.say(wish,self.file(folder+'/app.py','print(1)'),self.file(folder+'/'+name,secret),*(self.file(p,'services: {}') for p in files),self.file(folder+'/last.txt','milk'),*[answer]*4)['text']
    def test_a_file_with_a_similar_name_is_no_proof(self):
        lie='[happy] It is all in there: the app, and the compose file with the database.';d='NEXUS/Desktop/';told='compose.yaml was not written in '
        self.assertIn(told+'one',self.refuse('hey bro set up a docker project called one',d+'one',lie,d+'one/compose-notes.txt',d+'one/compose.example.yaml'))
        self.assertIn(told+'two',self.refuse('hey bro set up two docker projects called other and two',d+'two',lie,d+'other/compose.yaml'))
        self.assertIn(told+'three',self.refuse('hey bro one more docker project called three',d+'three',lie))       # the one of "other" is from the sentence before
        self.assertIn('.env was not written in four',self.refuse('hey bro set up a docker project called four',d+'four','[happy] The password is in .env.',d+'four/.env.example',name='.env'))
        self.assertIn('part 2.txt was not written in five',self.refuse('hey bro write three parts',d+'five','[happy] part 1.txt and part 2.txt are ready.',d+'five/part 1.txt',name='part 2.txt'))
        self.assertIn('main.py was not written in ten',self.refuse('hey bro write a small tool with a test',d+'ten','[happy] main.py and test_main.py are ready.',d+'ten/test_main.py',name='main.py'))
    def test_another_right_name_or_place_is_accepted(self):
        true='[happy] It is all in there: the app, and the compose file with the database.';d='NEXUS/Desktop/'
        for folder,file in (('six','six/docker-compose.yml'),('seven','seven/deploy/compose.yml'),('eight','eight/compose 2.yaml')):self.assertNotIn('NEXUS checked',self.refuse('hey bro set up a docker project called '+folder,d+folder,true,d+file),file)
        self.assertNotIn('NEXUS checked',self.refuse('hey bro put my notes down','Desktop','[happy] Your notes.txt is in Documents.','Documents/notes.txt',name='notes.txt'))
        self.assertNotIn('NEXUS checked',self.refuse('hey bro write my ideas down',d+'nine','[happy] Your ideas are in fresh ideas.txt.',d+'nine/fresh ideas.txt',name='ideas.txt'))
    def test_more_slides_than_he_asked_for_go_back_to_him(self):
        four='\n\n'.join(f'# {n}\n- a' for n in ('One','Two','Three','Four'));three=four.rsplit('\n\n',1)[0];wish='hey bro make exactly 3 slides about servos on my desktop'
        r=self.say(wish,self.file('Desktop/servo.pptx',four),'[happy] Your 3 slides are ready.',self.file('Desktop/servo.pptx',three),'[happy] Now it is three slides.');self.assertEqual((r['text'],r['steps'][-1]['state']),('Now it is three slides.','done'));self.assertIn('he asked for 3 slides, there are 4',str(self.script.seen[-1]))
        r=self.say(wish.replace('servos','motors'),self.file('Desktop/motor.pptx',four),*['[happy] Your 3 slides are ready.']*4);self.assertIn('NEXUS checked this and it is not right yet: he asked for 3 slides, there are 4',r['text'])
        # A deck that was there before and only gets changed may be longer than the number he says.
        r=self.say('hey bro make 2 slides in it blue',('do',dict(sentence='volume 30')),'[happy] Two are blue.');self.assertNotIn('NEXUS checked',r['text'])
    def test_normal_talk_is_left_alone(self):
        for said,answer in (('hey bro why is the sky blue','[calm] Because blue light is scattered most.'),('hey did you save my file yesterday','[calm] I saved it on your desktop yesterday.'),('hey bro how do i call the file','[calm] You could call it plan.xlsx.'),('hey thanks bro','[happy] Anytime.')):
            r=self.say(said,answer,'[worried] a second question');self.assertEqual(len(self.script.seen),1,said);self.assertEqual(r['steps'],[])
    def test_a_file_he_deleted_again_is_no_mistake(self):
        self.say('hey bro make a note',self.file('Desktop/x.txt','milk'),'[calm] It is there.');f=self.pc.home/'Desktop'/'x.txt';self.assertTrue(f.is_file())
        r=self.say('hey bro write y and throw the x away',self.file('Desktop/y.txt','eggs'),('do',dict(sentence='volume 30')),'[calm] y.txt is there.');self.assertNotIn('NEXUS checked',r['text'])
if __name__=='__main__':unittest.main()
