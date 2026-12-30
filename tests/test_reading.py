"""Reading a whole page, honest scrolling, and what makes NYX quick and not stubborn. Found with the long chat of 29 December: 48 steps, six minutes, nothing read.
A pretend Chrome and a scripted AI, no network."""
import json,re,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
import brain,browser,models
import test_brain,test_browser

CHAT='\n'.join(f'Line {n} about '+('MACHINE AGE, closes 2 January' if n==700 else 'robots and other things') for n in range(900))
class Reading(test_browser.Web):
    def setUp(self):
        super().setUp();self.moves=[];self.at=0
        ask=self.e.ask
        def pages(method,session=None,seconds=0,**v):
            code=v.get('expression','')
            if m:=re.search(r'return MOVE\((.*)\)\}\)\(\)$',code):
                way,*words=json.loads('['+m[1]+']');self.moves.append((way,*filter(None,words)));was=self.at
                self.at={'end':9000,'top':0}.get(way,way if isinstance(way,int) else max(0,min(9000,was+(600 if way=='down' else -600))))
                return dict(result=dict(value=dict(was=was,at=self.at,moved=self.at-was,end=self.at>=9000,flat=False,found='zebra' not in words)))
            if 'return TIDY(' in code:return dict(result=dict(value=CHAT))
            return ask(method,session,seconds,**v)
        self.e.ask=pages;self.e.look.update(text=CHAT[:6000],**{'from':0,'all':len(CHAT)})
        self.addCleanup(patch.stopall);patch.object(time,'sleep',lambda s,real=time.sleep:real(min(s,.01))).start()
    def told(self,n):return next(json.loads(m['content']) for m in [m for m in self.script.seen[-1] if m['role']=='tool'][n:])
    def test_a_long_page_is_read_in_one_step(self):
        r=self.say('hey what does that chat say about the competitions',self.web('look'),self.web('read'),self.web('read',2),'[calm] One closes on 2 January.')
        self.assertIn('only a part: letters 0 to 6000 of',self.told(0)['window_now']['text_is']);one,two=self.told(1),self.told(2)
        self.assertIn('part 1 of 2',one['result']);self.assertGreater(len(one['details']),23000);self.assertEqual(one['details']+two['details'],CHAT);self.assertEqual(self.at,0);self.assertEqual(self.cards,[])
        self.assertEqual([s['title'] for s in r['steps'][1:]],['Read the whole page','Read the whole page, part 2'])
    def test_words_give_only_their_place(self):
        self.say('hey when does machine age close',self.web('read',0,'machine age'),'[calm] 2 January.');self.assertIn('closes 2 January',self.told(0)['details']);self.assertLess(len(self.told(0)['details']),3000)
    def test_he_saves_the_whole_page_as_a_file(self):
        r=self.say('hey save all of that chat',self.web('read',0,'save: NEXUS/Documents/Competitions'),'[happy] Saved.');self.assertEqual(r['steps'][0]['state'],'done',r['steps'])
        text=(self.pc.home/'NEXUS'/'Documents'/'Competitions.md').read_text(encoding='utf8');self.assertIn('https://shop.example/cart',text);self.assertTrue(text.rstrip().endswith(CHAT[-300:]));self.assertIn('study',self.told(0)['result'])
    def test_a_page_about_signing_in_is_not_read(self):
        self.e.look.update(secret=True,title='Sign in');self.say('hey read that',self.web('read'),'[calm] That is yours.');self.assertNotIn('robots and other',json.dumps(self.script.seen[-1]))
    def test_scrolling_tells_the_truth(self):
        self.at=9000;t=self.t
        self.assertIn('did not move',browser.scroll(t,'down'));self.assertEqual(browser.scroll(t,'up'),'Scrolled up.');self.assertIn('end of the page',browser.scroll(t,'end'));self.assertIn('stands at these words',browser.scroll(t,'down','MACHINE AGE'));self.assertIn('not on the page',browser.scroll(t,'down','zebra'))
        self.moves.clear();self.say('hey go to the end there',self.web('down',0,'end'),self.web('up',0,'top'),self.web('down',0,'MACHINE AGE'),'[calm] There.');self.assertEqual(self.moves,[('end',),('top',),('down','MACHINE AGE')])
    def test_a_page_that_holds_only_what_is_near_becomes_one_text(self):
        view=lambda a,b:'\n'.join(['Header',*(('same' if n%5==0 else f'row {n}') for n in range(a,b)),'Footer']);text=view(0,30)
        for a in range(20,200,20):text=browser.joined(text,view(a,a+30))
        self.assertEqual(text,view(0,210))
    def test_a_wrong_order_does_not_end_the_job(self):
        with patch.object(brain,'validate',lambda name,args:(name,args)):r=self.say('hey read that',('web',ValueError('"action" must be one of open')),self.web('read'),'[calm] Read.');self.assertEqual((r['error'],r['text'],[s['state'] for s in r['steps']]),('','Read.',['failed','done']))
    def test_leafing_through_a_page_is_ended(self):
        self.e.look['items']=[i for i in self.e.look['items'] if not i['secret']]
        r=self.say('hey tell me what stands in that chat',*[self.web(a) for _ in range(25) for a in ('down','see')]);self.assertLessEqual(len(r['steps']),17);self.assertEqual(r['error'],'')
        self.assertIn('web read',self.told(1)['hint']);self.assertTrue([m for m in self.script.seen[-1] if 'go in circles' in str(m['content'])])
    def test_only_the_newest_look_at_a_page_goes_along_whole(self):
        self.say('hey have a look there',self.web('look'),self.web('down'),'[calm] Fine.');a,b=self.told(0)['window_now'],self.told(1)['window_now']
        self.assertIsInstance(a['controls'],str);self.assertNotIn('text',a);self.assertIn('1 link: More robots',b['controls'])
    def test_an_open_page_is_not_fetched_by_command(self):
        r=self.say('hey read that chat',('powershell',dict(command="(Invoke-WebRequest 'https://shop.example/cart').Content",why='Get the text')),'[calm] Ok.');self.assertEqual((r['steps'][0]['state'],self.cards),('failed',[]));self.assertIn('web read',self.told(0)['failed'])
        self.assertFalse(brain.page_open('curl.exe -s ifconfig.me'))
# The tests of the browser itself run in their own file.
for n in dir(test_browser.Web):
    if n.startswith('test'):setattr(Reading,n,None)
class Stubborn(test_brain.Base):
    def test_when_nothing_goes_on_he_thinks_deeper_once(self):
        lost=lambda n:('files',dict(action='read',path=f'Desktop/nothing{n}.txt',text=''));asked=[]
        with patch.object(brain.Mind,'advise',lambda me,trouble='':(asked.append(trouble),setattr(me,'advised',True))):
            self.say('hey what stands in that file',*[lost(n) for n in range(5)],'[worried] It is not there.',route='auto')
        self.assertEqual(asked,['stuck'])
    def slow(self,*signs):
        """Answers that come after so many seconds, one for each question. None is lost."""
        made=[]
        class Job:
            def __init__(me,value,cloud):
                me.after=signs[len(made)];made.append(me);me.again=value['again'];me.stop=threading.Event();me.heard=False;me.error='';me.action=None;me.text='';me.cost=5
                def answer():
                    if me.stop.wait(me.after if me.after is not None else 3):return
                    me.heard=True;me.text='[calm] Here.'
                me.thread=threading.Thread(target=answer,daemon=True);me.thread.start()
        with patch.object(models,'Job',Job),patch.object(brain,'LOST',.15),patch.object(brain,'LINE',10**9):
            self.s.dispatch('command',dict(kind='text',value='hey tell me a story',tab='a',route='flash',mind=True));m=self.s.job;m.thread.join(5)
        return m.read(),made
    def test_one_lost_question_gets_exactly_one_second_one(self):
        brain.SIGNS.clear();r,made=self.slow(None,.05);self.assertEqual((r['text'],len(made),made[0].stop.is_set(),made[1].again),('Here.',2,True,True))
        brain.SIGNS.clear();r,made=self.slow(.5,.6);self.assertEqual((r['text'],len(made)),('Here.',2))
    def test_a_line_that_is_slow_for_everything_is_not_filled_further(self):
        brain.SIGNS.clear();brain.SIGNS.extend([.3]*4);self.addCleanup(brain.SIGNS.clear)
        r,made=self.slow(.4);self.assertEqual((r['text'],len(made)),('Here.',1))
class Quick(unittest.TestCase):
    def test_a_lost_question_is_really_asked_a_second_time(self):
        gate=models.Gate();now=time.monotonic();gate.enter(now)
        with self.assertRaises(ValueError):gate.enter(now)
        gate.enter(now,again=True);gate.exit();self.assertTrue(gate.busy);gate.exit();self.assertFalse(gate.busy);gate.exit();self.assertFalse(gate.busy)
    def test_a_key_without_a_name_does_not_break_the_page(self):
        # Edge sends such an event when it fills in a field by itself.
        root=Path(brain.__file__).parent/'web'
        for f in root.rglob('*.js'):self.assertNotIn('e.key.toLowerCase()',f.read_text(encoding='utf8',errors='replace'),f.name)
if __name__=='__main__':unittest.main()
