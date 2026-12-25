"""One sentence about several fields, typing mistakes, steps that follow a card, and changes to NYX's own text."""
import copy,unittest
from unittest.mock import patch
import filling,interaction
from world import World
BOTH='fill the To field with sample@example.com and the subject field with Long story'

class Filling(unittest.TestCase):
    def setUp(self):
        self.pc=World();self.addCleanup(self.pc.close);self.pc.reset();interaction._typed.clear()
    def card(self,text,**extra):
        r=self.pc.ask(text,**extra);self.assertIn('pending',r,(text,r));return r['pending']
    def typed(self):return [e[2:] for e in self.pc.events if e[0]=='control']

    def test_two_fields_are_one_card_and_two_entries(self):
        p=self.card(BOTH)
        self.assertEqual(p['title'],'Fill 2 fields in chrome?');self.assertEqual(p['preview'],'To recipients\nsample@example.com\n\nSubject\nLong story');self.assertEqual(self.typed(),[])
        self.assertIn('"To recipients", "Subject"',self.pc.confirm(p)['message'])
        self.assertEqual(self.typed(),[('To recipients','sample@example.com'),('Subject','Long story')]);self.assertNotIn(('writes',),self.pc.events)

    def test_a_missing_field_types_nothing(self):
        items=self.pc.trees[self.pc.windows[0]['id']]['items'];items[:]=[i for i in items if i['name']!='Subject']
        self.assertIn('no empty "subject"',self.pc.ask(BOTH)['message']);self.assertEqual(self.typed(),[])

    def test_a_field_that_disappears_stops_the_rest(self):
        p=self.card(BOTH);items=self.pc.trees[self.pc.windows[0]['id']]['items'];items[:]=[i for i in items if i['name']!='Subject']
        self.assertIn('I stopped at Subject',self.pc.confirm(p)['message']);self.assertEqual(len(self.typed()),1)

    def test_a_field_may_move_but_not_become_another_one(self):
        p=self.card(BOTH)
        for i in self.pc.trees[self.pc.windows[0]['id']]['items']:
            if i['name']=='Subject':i['box']=[9,9,9,9]
        self.assertEqual(len(self.typed()),0);self.pc.confirm(p);self.assertEqual(len(self.typed()),2)

    def test_typing_mistakes_are_read_by_the_ai_with_the_whole_sentence(self):
        self.pc.ask(BOTH);self.pc.fields='### Message body | written\nThe bell rang.\n\nNobody heard it.'
        p=self.card('fill the message body with a long creepy drama fantasy stpry')
        self.assertEqual(p['preview'],'The bell rang.\n\nNobody heard it.')
        self.assertIn('stpry',self.pc.asked);self.assertIn('[Subject]\nLong story',self.pc.asked)

    def test_a_field_ends_where_the_next_instruction_starts(self):
        for text in ('fill the to field with a@b.co, the subject with Exam week and write a short story about a robot in the body',
                     'fill the to with a@b.co and the subject with Exam week, then type a nice story in the message',
                     'fill the subject with "Exam week" and the to with a@b.co and add a story to the body'):
            self.assertEqual(filling.several(text),[],text)
        # Quoted words are the text itself, whatever they say.
        self.assertEqual(filling.several('fill the to with a@b.co and the subject with "read and write the message"')[1].text,'read and write the message')
        self.assertEqual(filling.several('fill the to with a@b.co and the subject with read and write')[1].text,'read and write')

    def test_plain_words_never_need_the_ai(self):
        for text in ('fill the body with hello my friend how are you','fill the subject with rock and roll','type see you at 5 in the message body','fill the body with "a long creepy stpry"'):
            self.pc.events.clear();self.card(text);self.assertNotIn(('writes',),self.pc.events,text)

    def test_words_that_only_look_like_a_description_stay_exact(self):
        self.pc.fields='### Message body | exact\na letter arrived for you'
        self.assertEqual(self.card('type a letter arrived for you in the message body')['preview'],'a letter arrived for you')

    def test_the_ai_cannot_invent_words_or_an_address(self):
        said='fill the to with a@b.co and write a story in the body'
        for answer in ('### To | exact\nevil@x.co\n### Body | written\nHi.','### To | written\nevil@x.co\n### Body | written\nHi.','### Subject | exact\nBuy now','Sure! ### To | exact\na@b.co','nothing','### Body | written\n','### Body | written\n'+'x '*1600,
                       '### Body | written\nHi.\n### body | written\nHo.'):
            with self.subTest(answer=answer[:30]):self.assertRaises(ValueError,filling.read,answer,said)
        self.assertEqual([p.text for p in filling.read('### To | exact\na@b.co\n### Body | written\nHi "you".',said)],['a@b.co','Hi "you".'])
        self.pc.fields='### To | exact\nevil@x.co\n### Body | written\nHi.'
        self.assertNotIn('pending',self.pc.ask(said));self.assertEqual(self.typed(),[])

    def test_an_address_never_swallows_an_instruction(self):
        self.assertTrue(filling.unsure('a@b.co and something else','To'));self.assertFalse(filling.unsure('a@b.co, c@d.co and e@f.co','To'))

    def test_nyx_changes_its_own_text_and_nothing_else(self):
        self.pc.confirm(self.card('fill the message body with a story you generate'))
        box=next(i for i in self.pc.trees[self.pc.windows[0]['id']]['items'] if i['name']=='Message Body');box['full']=True
        self.assertEqual(interaction.typed_in(self.pc.windows[0]['id']),['A text by the AI.'])
        self.pc.fields='### Message body | written\nA longer text by the AI.'
        for text in ('make it longer','no write a real story','i meant a real story'):
            p=self.card(text);self.assertIn('Replace the text in "Message Body"',p['title']);self.assertIn('[Message Body]\nA text by the AI.' if text=='make it longer' else 'A longer text',self.pc.asked)
        self.pc.events.clear();self.pc.confirm(p);self.assertEqual(self.typed(),[('Message Body','A longer text by the AI.')])
        # An empty field with the same name is always preferred.
        empty=dict(copy.deepcopy(box),full=False,key='other')
        self.assertEqual([f['key'] for f in interaction.snapshot_click.field_matches([box,empty],'body',self.pc.windows[0])],['other'])

    def test_other_requests_after_filling_stay_what_they_are(self):
        self.pc.confirm(self.card('fill the message body with a story you generate'))
        for text in ('make it 50','add a timer for 5 minutes','make it full screen','what is the time','thanks'):
            self.pc.events.clear();self.pc.ask(text);self.assertNotIn(('writes',),self.pc.events,text)

    def test_revising_needs_a_text_from_this_tab(self):
        self.pc.ask('make it longer');self.assertNotIn(('writes',),self.pc.events)
        self.pc.confirm(self.card('fill the message body with a story you generate'));self.pc.events.clear()
        self.pc.ask('make it longer',tab='b');self.assertNotIn(('writes',),self.pc.events)

    def test_each_step_has_its_own_card(self):
        p=self.card('click compose and fill the to with sample@example.com and the subject with hi and send it')
        self.assertIn('Compose',p['title']);self.assertIn('After this',str(p['details']))
        p=self.pc.confirm(p)['pending'];self.assertEqual(p['title'],'Fill 2 fields in chrome?')
        p=self.pc.confirm(p)['pending'];self.assertIn('Send',p['title'])
        self.assertEqual([n for n,_ in self.typed()],['Compose','To recipients','Subject'])

    def test_a_cancelled_or_replaced_step_ends_the_rest(self):
        first=self.card('click compose and fill the subject with hi');self.pc.session.dispatch('deny',dict(id=first['id'],tab='a'))
        self.assertNotIn('pending',self.pc.confirm(self.card('click next')))
        self.card('click compose and fill the subject with hi');self.pc.ask('stop');self.pc.ask('focus chrome')
        self.assertNotIn('pending',self.pc.confirm(self.card('click next')))

    def test_no_flash_says_so(self):
        self.assertIn('needs Flash',self.pc.ask('fill the to with a@b.co and write a story in the body',route='local')['message'])
        self.assertEqual(self.card(BOTH,route='local')['title'],'Fill 2 fields in chrome?')
