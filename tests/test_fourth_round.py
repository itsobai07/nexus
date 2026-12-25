"""Sentences from NitroCrack's Phase 3 test on 22 December, and the same mistakes in other words."""
import os,time,unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import file_requests,followup,interaction,launching,making,timers,workspaces
from world import World,control

class Pc(unittest.TestCase):
    def setUp(self):
        self.pc=World();self.addCleanup(self.pc.close);self.pc.reset()
    def card(self,text,**extra):
        r=self.pc.ask(text,**extra)
        self.assertIn('pending',r,(text,r))
        return r['pending']
    def typed(self):return [e for e in self.pc.events if e[0]=='control']

class Writing(Pc):
    STORY='The door was open again.\n\nNobody lived there any more.'
    def test_described_text_is_written_first_and_shown_on_the_card(self):
        self.pc.fields='### Message body | written\n'+self.STORY
        for text in ('fill the draft of gmail with a story you generate as a fantasy drama creepy semi-long story','fill the message body with  a story you generate as a fantasy drama creepy semi-long story',
                     'write a short email about my exam in the body','put a story about dragons in the body of the email','fill the email with a poem'):
            with self.subTest(text=text):
                self.pc.events.clear();p=self.card(text)
                self.assertEqual(p['preview'],self.STORY);self.assertIn('Message Body',p['title']);self.assertEqual(self.typed(),[])
        self.pc.confirm(p);self.assertEqual(self.typed()[0][2:],('Message Body',self.STORY))

    def test_exact_words_stay_exact(self):
        for text,wanted in (('fill the subject with did you hear this yesterday','did you hear this yesterday'),('fill the subject with a story about my trip','a story about my trip'),
                            ('fill the message body with "a story about cats"','a story about cats'),
                            ('type into the message body: a story you generate','a story you generate'),('fill the body with can you write back','can you write back')):
            with self.subTest(text=text):
                self.pc.events.clear();self.assertEqual(self.card(text)['preview'],wanted);self.assertNotIn(('writes',),self.pc.events)

    def test_nothing_is_written_without_a_field_or_without_flash(self):
        self.pc.events.clear()
        self.assertIn('only fill empty fields',self.pc.ask('fill the notes box with a story you generate')['message'])
        self.assertIn('needs Flash',self.pc.ask('fill the message body with a story you generate',route='local')['message'])
        self.assertEqual(self.pc.events,[])

    def test_too_long_or_failed_text_is_never_typed(self):
        for answer in ('### Message body | written\n'+'word '*800,''):
            self.pc.fields=answer;self.assertNotIn('pending',self.pc.ask('fill the message body with a story you generate'))
        with patch('filling.ask',side_effect=ValueError('Stopped.')):self.assertNotIn('pending',self.pc.ask('fill the message body with a story you generate'))

    def test_the_first_compose_box_may_need_a_few_seconds(self):
        items=self.pc.trees[self.pc.windows[0]['id']]['items'];late=[i for i in items if i['op']=='fill'];items[:]=[i for i in items if i['op']!='fill']
        naps=[]
        def nap(seconds):
            naps.append(seconds)
            if len(naps)==8:items.extend(late)
        self.assertIn('No matching empty field',self.pc.ask('fill the subject with hi')['message'])
        with patch('interaction.time.sleep',nap):
            self.pc.confirm(self.card('click compose'));self.assertIn('Subject',self.card('fill the subject with hi')['title'])

    def test_a_subject_is_one_short_line(self):
        self.pc.fields='### Subject | written\nDid you\nhear this?'
        self.assertEqual(self.card('fill the subject with something funny')['preview'],'Did you hear this?')

class Snapshot(Pc):
    def test_a_page_with_a_new_title_is_still_the_window_in_use(self):
        ui=self.pc.session.ui;chrome=self.pc.windows[0]
        def share():ui.frame=dict(id='f',tab='a',expires=time.monotonic()+120,row=dict(chrome),items=[],fields=[control('Message Body','Edit','fill')],partial=False)
        share();chrome['title']='Inbox (84) - Gmail - Google Chrome'
        self.assertIn('Message Body',self.card('fill the message body with hello',frameId='f')['title'])
        share();chrome['state']='minimized'
        self.assertIn('Share a fresh window',self.pc.ask('fill the message body with hello',frameId='f')['message'])

class OpenAndDo(Pc):
    def test_open_and_click_waits_for_the_page(self):
        real,count=self.pc.probe,[0]
        def slow(window,stop,action=None,**k):
            count[0]+=1
            if count[0]>4:self.pc.trees[window['id']]['items']=[control('NYX Test')]
            return real(window,stop,action,**k)
        with patch('interaction.probe',slow):p=self.card('open chrome and click on NYX test')
        self.assertIn('NYX Test',p['title']);self.assertEqual(self.pc.events[0],('launch','Chrome'));self.assertEqual(self.typed(),[])

    def test_other_ways_to_say_it(self):
        for text,wanted in (('open notepad and write hello','hello'),('open notepad then type hello in it','hello'),('switch to chrome and fill the subject with hi','hi')):
            self.pc.reset();self.assertEqual(self.card(text)['preview'],wanted,text)
        self.assertIn('Compose',self.card('focus chrome, then click compose')['title'])

    def test_a_missing_button_ends_with_an_answer(self):
        r=self.pc.ask('open chrome and click on NYX test')
        self.assertIn('Chrome is open. No matching control',r['message'])

    def test_two_named_apps_close_with_one_card(self):
        for text in ('close notepad and spotify','close notepad and close spotify'):self.assertEqual(self.card(text)['title'],'Close these 2 windows?')

class Files(Pc):
    LONG='PC_Building_Simulator_Esports.Expansion[site.com].rar.fdmdownload'
    def setUp(self):
        super().setUp();self.down=self.pc.home/'Downloads'
        for name,count in ((self.LONG,3000),('clip.mp4',2000),('IMG_1.MOV',900),('notes.txt',10),('book.pdf',500)):(self.down/name).write_bytes(b'x'*count)
    def names(self,text):
        r=self.pc.ask(text)
        return [Path(c['path']).name for c in r.get('choices',())]

    def test_kinds_sizes_and_ages(self):
        for text,wanted in (('what videos do i have in the downloads folder',{'clip.mp4','IMG_1.MOV'}),('show me the pdfs in my downloads',{'book.pdf'}),('list mp4 files in downloads',{'clip.mp4'}),
                            ('do i have any photos in downloads',set())):self.assertEqual(set(self.names(text)),wanted,text)
        for text in ('which files in my downloads is the biggest in size','what is the biggest file in my downloads','biggest files in downloads?','list files in my downloads by size'):
            self.assertEqual(self.names(text)[:2],[self.LONG,'clip.mp4'],text)
        self.assertEqual(self.names('what is the smallest file in downloads')[0],'notes.txt')
        self.assertNotIn(('chat','tools'),self.pc.events)

    def test_the_list_can_be_used(self):
        r=self.pc.ask('what videos do i have in the downloads folder')
        self.assertIn('2 videos in Downloads, 2.8 KB together',r['message']);self.assertIn('2 KB',str([c['note'] for c in r['choices']]))
        first=Path(r['choices'][0]['path']).name;self.pc.ask('open the first one');self.assertEqual([Path(e[1]).name for e in self.pc.events if e[0]=='open'],[first])

    def test_a_short_follow_up_changes_one_part(self):
        self.names('what videos do i have in the downloads folder')
        self.assertEqual(self.names('which one is the biggest')[0],'clip.mp4')
        self.assertEqual(self.names('and the pdfs'),['book.pdf'])
        self.assertEqual(self.names('what about my documents'),['report.pdf'])

    def test_other_questions_stay_questions(self):
        for text in ('what is the biggest file in the world','what is the oldest video','what documents do i have about school','how many days are in a year','what is the biggest country'):
            self.pc.events.clear();self.pc.ask(text);self.assertIn(('chat','tools'),self.pc.events,text)

    def test_a_name_without_its_end_is_found(self):
        self.pc.ask('can you give me the file path of '+self.LONG[:-9]);self.pc.finish()
        self.assertIn(self.LONG,self.pc.session.plan.read()['outcome'])
        # Removing a file still needs its whole name.
        self.assertNotIn('pending',self.pc.ask('delete '+self.LONG[:-9]))

    def test_the_ai_may_ask_for_every_file_of_one_type(self):
        for term,wanted in (('Downloads/*.mp4',['clip.mp4']),('*.pdf',['book.pdf','invoice1.pdf','report.pdf']),('Downloads/*.avi',[])):
            self.assertEqual(sorted(r.path.name for r in file_requests.search(self.pc.home,term,lambda:False,similar=[])[0]),wanted)

class Placing(unittest.TestCase):
    def test_a_window_that_renames_or_moves_itself_while_loading(self):
        item=dict(id='7',hw=7,title='Visual Studio Code',rect=[0,0,900,1000],state='normal');at=[[50,50,600,600]];asked=[]
        def move(h,after,x,y,w,b,flags):asked.append(1);at[0]=[x,y,x+w,y+b] if len(asked)>1 else at[0];return 1
        def where(h,rect):r=rect._obj;r.left,r.top,r.right,r.bottom=at[0];return 1
        user=SimpleNamespace(IsZoomed=lambda h:0,IsIconic=lambda h:0,SetWindowPos=move,GetWindowRect=where)
        with patch('workspaces.tasks.u',user,create=True),patch('workspaces.time.sleep'),patch('workspaces.tasks.apps',return_value=[dict(id='7',title='Welcome - Visual Studio Code',canArrange=True)]):
            self.assertTrue(workspaces.place(item,lambda:False));self.assertEqual(len(asked),2)
        with patch('workspaces.tasks.u',user,create=True),patch('workspaces.time.sleep'),patch('workspaces.tasks.apps',return_value=[dict(id='8',title='Visual Studio Code',canArrange=True)]):self.assertFalse(workspaces.place(item,lambda:False))

class AfterMidnight(unittest.TestCase):
    def test_tomorrow_stays_tomorrow(self):
        class Early(datetime):
            @classmethod
            def now(cls,tz=None):return cls(2026,12,23,0,40)
        last=followup.Last('a',time.monotonic()+60,'remind me tomorrow to study','alarm.ask',dict(label='study',day='tomorrow'),wants='remind me at {}')
        with patch('timers.datetime',Early):
            text=followup.asked('6',last,lambda s:False)[1]['text']
            self.assertIn('tomorrow',text);self.assertEqual(timers.moment('6 tomorrow',daytime=True).day,24)
