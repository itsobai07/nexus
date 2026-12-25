"""Long random sessions and refusals on the pretend PC. Fixed seeds, so a failure can be repeated."""
import random,threading,time,unittest
import commands
from world import World

# Effects that must never happen without an approval.
GUARDED={'control','draft','lock','disconnect','reconnect','vault','power','empty'}
def guarded(event):return event[0] in GUARDED or event[0]=='shell' and not event[1].casefold().startswith('get-') or event[0]=='writes' or event[0]=='window' and event[1] in ('close','force')

SAY=['focus chrome','switch to spotify','click next','click send','click gmail','fill the subject with hello','the second one','2','1','click it','close it','close notepad','close spotify',
     'minimize it','minimize chrome','restore it','what time is it','hi','tell me about cats','volume 40','louder','mute','unmute','undo','battery','set a timer for 5 minutes','show timers',
     'cancel all timers','open spotify','open notepad','open chrome and set volume to 20','minimize notepad and minimize spotify','save note buy milk','find report.pdf','open report.pdf',
     'delete report.pdf','undo delete','delete it','opne chrome','yes','no','open chrome later','search for cats, no dont','stop','never mind','what can you do','minimize all windows',
     'lock my laptop','type hello in the message','inspect spotify','open my cv','draft hello','go to spotify','go to example.com',
     'no','wrong','again','more','less','no 40','i meant spotify','no close it','not chrome, spotify','none of them','the first one','the gmail one','open it','delete it','bring it back','send it','type hello',
     'open receipts folder','close the receipts folder','what did you do','5 x 10','on the calculator','times 2','ok','do it','open the folder','receipts','make it 10 minutes','close all windows','go back','shut down my pc','cancel','empty the recycle bin','close this tab','paste it','scroll down','brightness 40','brighter','pause','close them','remind me to study','at 5','wake me up at 7','cancel it','goal: write an email draft in chrome','go on','run powershell get-date','run powershell Remove-Item x','make a folder called school',
     'open notepad and write a poem about the sea','make it shorter','where is it','open it']

class Random(unittest.TestCase):
    def setUp(self):
        self.pc=World()
        self.addCleanup(self.pc.close)

    def test_long_sessions_keep_every_promise(self):
        for seed in range(6):
            with self.subTest(seed=seed):self.session(seed,350)

    def session(self,seed,steps):
        pick=random.Random(seed)
        pc=self.pc.reset()
        s=pc.session
        dead=set()
        for step in range(steps):
            tab=pick.choice('aaab')
            before,pending=len(pc.events),s.pending
            action=pick.choices(['say','confirm','deny','stop','expire','old','mic','fresh','other tab','reopen'],[60,14,5,3,2,3,3,1,3,6])[0]
            allowed=False
            try:
                if action=='say':
                    text=pick.choice(SAY)
                    pc.ask(text,tab=tab)
                elif action=='confirm' and pending:
                    allowed=pending['id'] not in dead
                    s.dispatch('confirm',dict(id=pending['id'],tab=pending.get('tab','a')))
                    dead.add(pending['id'])
                elif action=='deny' and pending:
                    s.dispatch('deny',dict(id=pending['id'],tab=tab))
                    dead.add(pending['id'])
                elif action=='stop':
                    s.emergency_stop()
                    if pending:dead.add(pending['id'])
                elif action=='expire' and pending:
                    kind=s.approvals.items[pending['id']]
                    s.approvals.items[pending['id']]=(time.monotonic()-1,*kind[1:])
                    s.dispatch('status',dict(tab=tab))
                    dead.add(pending['id'])
                    self.assertIsNone(s.pending)
                elif action=='old' and dead:
                    s.dispatch('confirm',dict(id=pick.choice(sorted(dead)),tab='a'))
                    self.fail('a used approval worked again')
                elif action=='mic':s.dispatch('cancel',dict(startingMic=True,tab=tab))
                elif action=='fresh':s.dispatch('cancel',dict(fresh=True,tab=tab))
                elif action=='other tab' and pending and pending.get('tab'):
                    s.dispatch('confirm',dict(id=pending['id'],tab='zz'))
                    self.fail('another tab approved it')
                elif action=='reopen' and len(pc.windows)<6:pc.open(pick.choice(['notepad','Spotify']),'Extra '+str(step),[])
            except ValueError:
                if action=='confirm' and pending:dead.add(pending['id'])
            pc.finish()
            risky=[e for e in pc.events[before:] if guarded(e)]
            if not allowed:self.assertEqual(risky,[],(seed,step,action))
            else:
                # One card may close several windows, and it lists each of them.
                self.assertLessEqual(len(risky),len(pending['details']['rows']) if pending['kind']=='closeall' else 1,(seed,step))
                for event in risky:
                    if event[0]=='control':self.assertIn(event[1],str(pending['details']),(seed,step))
            if s.pending:self.assertIn(s.pending['id'],s.approvals.items)

    def test_refusals_and_stories_never_act(self):
        forms=['do not {}','dont {}',"don't you dare {}",'please never {}','i said do not {}','you should not {}','no need to {}','i dont want you to {}','{}, never mind','{} just kidding','{}, no dont',
               '"{}"','he said "{}"','my friend told me {}','{} said the teacher','{} is what he said','what does "{}" mean','what if i {}','how do i {}','why did you {}','should i {}','can i {}','maybe {}',
               'yesterday i tried to {} and it crashed','imagine you {}','example: {}','suppose i {}','did you {}','{} later','{} when i tell you','{} is a bad idea','{} was a mistake']
        asks=['open chrome','launch spotify','close notepad','minimize chrome','click send','fill the subject with hello','delete report.pdf','set volume to 20','louder','mute','take a screenshot',
              'set a timer for 5 minutes','search for cats','open youtube','open report.pdf','lock my laptop','minimize all windows','open notepad and set volume to 20','tile my windows',
              'shut down my pc','empty the recycle bin','close all windows','paste it','scroll down','brightness 40','pause the music','wake me up at 7','close this tab','run powershell get-date','make a folder called school','open notepad and write a poem about the sea']
        literal=('{} later','{} when i tell you','{} is a bad idea','{} was a mistake','{} said the teacher','{} is what he said','{}, never mind','{} just kidding','{}, no dont')
        acted=[]
        for ask in asks:
            for form in forms:
                # Typed text may really end in these words, and it is shown on a card first.
                if ask.startswith(('fill','run powershell')) and form in literal:continue
                # A web search may end in these words too, and it changes nothing on this PC.
                if ask.startswith('search') and form in ('{} said the teacher','{} is a bad idea','{} was a mistake'):continue
                text=form.format(ask)
                self.pc.reset()
                try:reply=self.pc.ask(text)
                except ValueError:continue
                self.pc.finish()
                if [e for e in self.pc.events if e[0]!='chat'] or 'pending' in reply:acted.append(text)
        self.assertEqual(acted,[])

    def test_many_threads_never_run_anything_twice(self):
        pc=self.pc.reset()
        s,failures,granted=pc.session,[],[]
        start=threading.Barrier(8)
        def work(n):
            pick=random.Random(n)
            start.wait()
            for _ in range(60):
                try:
                    op=pick.choice(['say','say','confirm','confirm','status','deny','cancel'])
                    p=s.pending
                    if op=='say':pc.ask(pick.choice(['click next','close notepad','volume 30','what time is it','minimize it','undo','louder','2']),tab=pick.choice('ab'))
                    elif op=='status':s.dispatch('status',dict(tab='a'))
                    elif p and op=='confirm':
                        s.dispatch('confirm',dict(id=p['id'],tab=p.get('tab','a')))
                        granted.append(p['id'])
                    elif p and op=='deny':s.dispatch('deny',dict(id=p['id'],tab='a'))
                    elif op=='cancel':s.dispatch('cancel',{})
                except ValueError:pass
                except Exception as error:failures.append(repr(error))
        threads=[threading.Thread(target=work,args=(n,),daemon=True) for n in range(8)]
        for t in threads:t.start()
        for t in threads:t.join(20)
        self.assertFalse(any(t.is_alive() for t in threads),'deadlock')
        self.assertEqual(failures,[])
        self.assertEqual(len(granted),len(set(granted)))
        self.assertLessEqual(len([e for e in pc.events if guarded(e)]),len(granted))
