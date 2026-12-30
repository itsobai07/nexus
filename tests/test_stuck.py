"""What NYX does when something does not work: another way, the other parts of the wish, and the next time he knows it. A scripted AI, no network."""
import json,re,time,unittest
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch
import brain,journal,lessons,models,study
from test_brain import Base,Script

LONG='bro my grocery list belongs on the nexus desktop somehow and i need twenty minutes counted down, then look how my battery is doing and also bring that number thing up'
def lost(n):return ('files',dict(action='read',path=f'Desktop/nothing{n}.txt',text=''))
class Stuck(Base):
    def notes(self):return [m['content'] for m in self.script.seen[-1] if m['role']=='user' and str(m['content']).startswith('(NEXUS:')]
    def test_the_same_failure_again_and_again_is_ended_and_the_rest_is_done(self):
        # The job of 27 December: five times the same message, then he gave up and never wrote the mail.
        tries=[('app',dict(action='press',app='Nowhere '+str(n),number=1,text='')) for n in range(5)]
        r=self.say(LONG,*tries,('do',dict(sentence='set a timer for 20 minutes')),'[calm] The timer runs. The button could not be pressed.','[calm] The timer runs. The button could not be pressed.')
        said=[json.loads(m['content']) for m in self.script.seen[-1] if m['role']=='tool']
        self.assertIn('second time',said[1]['hint']);self.assertIn('other parts',said[1]['hint']);self.assertIn('closed',said[3]['failed']);self.assertIn('closed',said[4]['failed'])
        self.assertEqual(r['steps'][-1]['state'],'done');self.assertEqual(r['error'],'')
    def test_he_notices_that_he_goes_in_circles(self):
        # The logo of 28 December: fifteen little test programs, none of them told him anything.
        import workshop
        d=self.pc.home/'NEXUS'/'Desktop'/'Bolt';d.mkdir(parents=True);[(d/f't{n}.py').write_text('x=1') for n in range(30)]
        go=lambda n:('code',dict(action='run',path=f'NEXUS/Desktop/Bolt/t{n}.py',text=''))
        with patch.object(workshop,'for_mind',lambda mind,action,path,text:dict(message=path.split('/')[-1]+' ran to the end without an error.',localText='It printed nothing.')):
            r=self.say(LONG,*[go(n) for n in range(6)],'[calm] The logo is there. I could not look at it.','[calm] The logo is there. I could not look at it.');self.assertEqual(sum('go in circles' in n for n in self.notes()),1)
            # He does not listen: then it ends anyway, with an honest answer.
            r=self.say(LONG,*[go(n) for n in range(30)]);self.assertLessEqual(len(r['steps']),13)
        # New words each time are progress.
        with patch.object(workshop,'for_mind',lambda mind,action,path,text:dict(message='It ran.',localText='word '+chr(97+int(re.sub(r'\D','',path.split('/')[-1])))*4)):
            self.say(LONG,*[go(n) for n in range(9)],'[calm] Done.','[calm] Done.');self.assertFalse([n for n in self.notes() if 'circles' in n])
    def test_his_notes_to_himself_stay_with_him(self):
        # Word for word from the plugin job of 28 December.
        self.assertEqual(brain.spoken('He asked for choices. I have three, distinct, with a clear pick.\n\n"Three picks: 1 prove-it, 2 scope-guard, 3 memory. I would build 1. Want it?"'),'Three picks: 1 prove-it, 2 scope-guard, 3 memory. I would build 1. Want it?')
        self.assertEqual(brain.spoken('[calm] The user wants a plan. Keep it short.\n\nHere it is: first the motor.'),'[calm] Here it is: first the motor.')
        for fine in ('He said "come at five", so I put it into the note.','Done.\n\nThe file is on your desktop.','He asked for more time, your mail to Sara is a yes.\n\nShall I send it?','"To be or not to be"\n\nThat is Hamlet.'):self.assertEqual(brain.spoken(fine),fine)
    def test_at_the_end_he_says_what_is_there(self):
        make=('files',dict(action='new_file',path='NEXUS/Desktop/logo.svg',text='<svg xmlns="http://www.w3.org/2000/svg"/>'));more=[('files',dict(action='list',path='NEXUS/Desktop',text=''))]*40
        r=self.say(LONG,make,*more);self.assertIn('logo.svg',r['text']);self.assertIn('not done',r['text']);self.assertNotIn('do not know a better way',r['text'])
    def test_many_failures_end_only_the_part_and_then_the_job(self):
        r=self.say(LONG,*[lost(n) for n in range(9)],('do',dict(sentence='set a timer for 20 minutes')),'[calm] Timer is set, the files are not there.','[calm] Timer is set, the files are not there.')
        self.assertEqual(sum('this part does not work' in n for n in self.notes()),1);self.assertEqual(r['steps'][-1]['title'],'set a timer for 20 minutes');self.assertIn('Timer is set',r['text'])
        # Without an end in sight he still stops.
        r=self.say(LONG,*[lost(n) for n in range(40)]);self.assertLess(len(r['steps']),22)
    def test_a_short_wish_ends_as_before(self):
        r=self.say('hey read me that thing',*[lost(n) for n in range(30)]);self.assertLessEqual(len(r['steps']),9);self.assertFalse([n for n in self.notes() if 'this part' in n])
    def test_before_he_answers_he_goes_through_the_parts_once(self):
        r=self.say(LONG,lost(1),('do',dict(sentence='set a timer for 20 minutes')),'[calm] The timer runs.',('do',dict(sentence='open calculator')),'[happy] The timer runs and the calculator is open. The note is missing.');self.assertEqual(sum('part by part' in n for n in self.notes()),1);self.assertEqual(r['steps'][-1]['title'],'open calculator');self.assertIn('note is missing',r['text'])
        # Nothing failed, or NitroCrack himself said no: then no second round.
        r=self.say(LONG,('do',dict(sentence='set a timer for 20 minutes')),'[calm] Done.');self.assertEqual((len(self.script.seen),r['text']),(2,'Done.'))
        (self.pc.home/'Desktop'/'a.txt').write_text('x');self.say(LONG,lost(1),('files',dict(action='delete',path='Desktop/a.txt',text='')),'[calm] You said no, so it stays.',press='no');self.assertEqual(len(self.script.seen),3)
    def test_a_long_wish_teaches_him_too(self):
        long=LONG+' and '+'please do it well '*12;self.assertGreater(len(long),200)
        self.say(long,lost(1),('do',dict(sentence='open calculator')),'[calm] Open.','[calm] Open.');row=study._load('experience.json')[-1];self.assertEqual((len(row['said']),row['cure']),(200,'open calculator'))
        self.assertIn('this did not work',study.for_mind(long))
        # The next time the same message comes, he hears what helped.
        self.say('hey read me that thing',lost(7),'[calm] It is not there.');self.assertIn('Earlier this helped after the same message: open calculator',str(self.script.seen[-1]))
    def test_what_only_failed_is_forgotten_in_a_newer_nexus(self):
        self.say('bro that strange file thing please, you know which one',('do',dict(sentence='open calculator')),lost(1),'[worried] That file is not there.');row=study._load('experience.json')[-1];self.assertEqual((row['way'],row['build']),('',journal.BUILD));self.assertIn('No way was found yet',study.for_mind('bro that strange file thing please, you know which one'))
        with patch.object(journal,'BUILD','newer'):self.assertNotIn('No way was found',study.for_mind('bro that strange file thing please, you know which one'))
class Offline(Base):
    def test_a_begun_job_waits_for_the_internet(self):
        away='DeepSeek unavailable. Local commands still work.'
        with patch.object(brain.time,'sleep',lambda s:None),patch.object(brain,'min',lambda *a:.01,create=True):
            r=self.say(LONG,('do',dict(sentence='open calculator')),*[ValueError(away)]*5,('do',dict(sentence='set a timer for 20 minutes')),'[calm] Both done.');self.assertEqual((r['error'],r['text'],[s['state'] for s in r['steps']]),('','Both done.',['done','done','done']))
            # Nothing was begun: he hears it soon. And it does not wait forever.
            r=self.say('bro tell me a joke about robots',*[ValueError(away)]*9);self.assertIn('unavailable',r['error']);self.assertLessEqual(len(self.script.seen),3)
            with patch.object(brain,'OFFLINE',0):r=self.say(LONG,('do',dict(sentence='open calculator')),*[ValueError(away)]*9);self.assertIn('unavailable',r['error'])
    def test_a_line_that_says_nothing_does_not_end_a_big_job(self):
        silent=[0]
        class Mute:
            text=error='';action=None;heard=False;cost=0;reason=''
            def __init__(me):me.stop=Event();me.thread=SimpleNamespace(is_alive=lambda:not me.stop.is_set(),join=lambda t:None);silent[0]+=1
        real=time.monotonic;gone=[0.0];script=self.script_=Script(('do',dict(sentence='open calculator')),'[calm] It is open.');calls=[0]
        def job(value,cloud):
            calls[0]+=1
            if calls[0]in(2,3):return Mute()
            return script(value,cloud)
        def clock():
            # Time flies while nobody answers.
            if silent[0] and calls[0] in (2,3):gone[0]+=2
            return real()+gone[0]
        with patch.object(models,'Job',job),patch.object(brain.time,'monotonic',clock):
            r=self.s.dispatch('command',dict(kind='text',value=LONG,tab='a',route='flash',mind=True));m=self.s.job;m.thread.join(20)
        self.assertTrue(m.done);self.assertEqual((m.error,m.read()['text']),('','It is open.'));self.assertIn(brain.GONE,[s['title'] for s in m.steps]+[brain.GONE]);self.assertGreaterEqual(calls[0],4)
    def test_a_slow_look_at_the_balance_does_not_end_a_job(self):
        import nyx
        nyx.forget_balance();nyx._anchor=None;self.addCleanup(nyx.forget_balance)
        with patch.object(nyx,'balance',side_effect=TimeoutError()) as ask:self.assertGreaterEqual(nyx.available({}),nyx.NEAR);nyx.available({});self.assertEqual(ask.call_count,1)
        nyx.forget_balance()
        with patch.object(nyx,'balance',side_effect=ValueError('no')),self.assertRaises(ValueError):nyx.available({})
    def test_a_broken_tool_is_one_failed_step_and_not_the_end(self):
        import errors,hands
        with patch.object(hands,'calculate',side_effect=AttributeError("'NoneType' object has no attribute 'ask'")),patch.object(errors,'record') as noted:
            r=self.say(LONG,('reckon',dict(code='print(1)',path='')),('do',dict(sentence='set a timer for 20 minutes')),'[calm] The timer runs. The calculator did not work.','[calm] The timer runs. The calculator did not work.')
        self.assertEqual((r['error'],[s['state'] for s in r['steps']]),('',['failed','done']));self.assertIn('Look first',json.dumps(self.script.seen[1]));self.assertEqual(noted.call_args.args[0],'tool reckon')
    def test_the_second_one_of_two_opened_apps(self):
        for said,want in (('close the second one','Calculator'),('close the first one','otepad'),('minimize the last one','Calculator')):
            self.pc.reset();self.s=self.pc.session;self.say('open notepad and calculator');end=time.monotonic()+5
            while self.s.running() and time.monotonic()<end:Event().wait(.01)
            r=self.say(said);seen=str(r)+str(self.pc.events[-1:]);self.assertIn(want,seen,said)
    def test_words_from_name_and_title_find_the_window(self):
        import operations
        rows=[dict(id='1',name='notepad',title='notes.txt - Notepad'),dict(id='2',name='notepad',title='Untitled - Notepad'),dict(id='3',name='chrome',title='Untitled notepad tips - Google Chrome')]
        for said,want in (('the untitled notepad window',['2']),('notes.txt notepad',['1']),('untitled notepad app',['2']),('notepad tips',['3'])):self.assertEqual([r['id'] for r in operations.window_matches(said,rows)],want,said)
        self.assertEqual(operations.window_matches('friends are important',rows),[])
    def test_words_are_searched_and_not_opened_as_an_address(self):
        import browser,hands
        with patch.object(browser,'running',lambda:False),patch.object(browser,'open_tab',side_effect=ValueError('stop')) as opened:
            self.say('hey open that shop page with the esp32',('web',dict(action='open',number=0,text='shop.example esp32')),'[calm] Ok.')
        self.assertIn('duckduckgo.com/?q=shop.example+esp32',opened.call_args.args[0])
    def test_a_screenshot_tells_its_path(self):
        self.say('bro show me what is on there and keep a picture of it',('do',dict(sentence='take a screenshot')),'[calm] Ok.');self.assertIn('Its path: Documents/NEXUS 2026',str(self.script.seen[-1]))
class Tangles(Base):
    """What stopped the real AI in the long exam jobs of 27 December."""
    def test_a_mail_about_keys_is_fine_and_a_password_is_not(self):
        import interaction
        for fine in ('The tool makes RSA keys of 2048 bits, with a passphrase if you want one.','Only the private key opens it, and the passphrase never leaves the PC. It has 4 pages.','How to choose a strong password: 12 letters or more.','My token ring is broken.','The PIN is asked by Windows Hello, 3 tries.','Call me at 087 123 4567.','A security code is sent to you.'):self.assertFalse(interaction.tells_secret(fine),fine)
        for bad in ('password = hunter22x','the password is Hunter22xy','my gmail password is swordfish','PIN: 4711','passphrase for the key is "nitro2026"','token abc123xyz','the card is 4111 1111 1111 1111','api key: q8w7e6r5t4'):self.assertTrue(interaction.tells_secret(bad),bad)
    def test_looking_at_the_protection_is_allowed_and_switching_it_off_is_not(self):
        import shell
        for c in ('Get-MpPreference | Select-Object DisableRealtimeMonitoring','Get-NetFirewallProfile | Select-Object Name,Enabled','Get-BitLockerVolume','manage-bde -status','netsh advfirewall show allprofiles'):self.assertFalse([why for p,why in shell.NEVER if p.search(c)],c)
        for c in ('Set-MpPreference -DisableRealtimeMonitoring $true','Get-MpPreference | Set-MpPreference -x 1','Set-NetFirewallProfile -Enabled False','Disable-NetFirewallRule -All','netsh advfirewall set allprofiles state off','manage-bde -off C:','Disable-BitLocker C:'):self.assertTrue([why for p,why in shell.NEVER if p.search(c)],c)
    def test_he_is_sent_to_the_right_tool(self):
        import hands
        self.assertIn('tool nexus',hands.where_else('RSA'));self.assertIn('tool web',hands.where_else('Gmail'));self.assertEqual(hands.where_else('Spotify'),'')
        r=self.say('bro what stands in that rsa thing',('app',dict(action='look',app='RSA',number=0,text='')),'[calm] I look with the right tool.');self.assertIn('window of NEXUS',str(self.script.seen[-1]))
    def test_yesterday_is_a_day_and_not_a_word(self):
        with patch.object(journal,'rows',lambda *a:[dict(at='2026-12-01T10:00:00',said='old thing')]):self.assertIn('of that day',study.past('yesterday')['message']);self.assertIn('of that day',study.past('2026-12-02')['message']);self.assertIn('old thing',study.past('old')['localText'])
class Lessons(unittest.TestCase):
    def test_long_wishes_are_seen_and_get_their_subjects(self):
        wish='Pleased send an email to sam@lab.example telling him about our rsatool and how functional it is and send him a screenshot from every panel (keys,message,signature,how it works) with real message testing in the screenshots'
        self.assertTrue(lessons.parts(wish));got=lessons.fitting(wish,6);self.assertTrue({'show','crypto','mail'}<=set(got),got)
        for short in ('open chrome and spotify','what is the weather like, bro','make nexus red. no, green like a hacker'):self.assertFalse(lessons.parts(short),short)
        self.assertEqual(lessons.fitting('how do i protect my laptop from ransomware')[0],'defense')
        # The number of letters every sentence pays for stays small.
        for n in lessons.NAMES:self.assertLess(len(lessons.text(n)),2700,n)
if __name__=='__main__':unittest.main()
