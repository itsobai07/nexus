import json,os,signal,sys,threading,secrets,time,subprocess,urllib.parse,re
from dataclasses import replace
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import actions,brain,browser,journal,learned,rsalab,kali,phone,share,desk,door,explorer,hands,routines,store,trust,taskman,terminal,icons,stage,livemap,earthview,tasks,nyx,catalog,operations,file_requests,intent,monitor,workspaces,diagnostics,panels,interaction,errors,commands,understand,run,timers,followup,spoken,control,making,goal,shell,workshop,pin,wifiguard,unfinished,person,privacy

ROOT=Path(__file__).resolve().parent
WEB=ROOT/'web'
ASSETS={'/':'index.html',**{'/'+name:name for name in ['style.css','app.js','state.js','globe.js','voice.js','controller.js','icons.js','format.js','speech.js','handsfree.js']},
        '/desk':'desk/desk.html',**{'/desk/'+name:'desk/'+name for name in ['desk.css','tick.js','three.js','scene.js','hud.js','voice.js','nyx.js','door.js','desk.js','apps.js','files.js','lock.js','body.js','world.js','earth.js','hls.js','motion.js','cameras.js','guard.js','manager.js','rsa.js','kali.js','share.js','phone.js','first.js','terminal.js','reach.js']}}
def allowed(headers,addr,token):
    return (headers.get('Host')==addr and headers.get('Origin')=='http://'+addr
        and secrets.compare_digest(headers.get('X-NX','').encode(),token.encode()))
# Any wording that asks to stop also ends a running task. Better to stop one too many.
STOP_WORDS=re.compile(r'\b(?:stop|cancel|abort|halt)\b|توقف|توقّف|إلغاء|الغاء',re.I)
YES=re.compile(r'(?:yes|yeah|yep|yup|sure|ok|okay|right|correct)(?:[, ]+(?:please|thanks|do it|that))?[.!]*',re.I)
# A plain agreement, or a moment to think. The card simply stays.
KEEP=re.compile(r"(?:(?:yes|yeah|yep|ok(?:ay)?|sure)[, ]+)?(?:do|close|open|delete|move|click|send|approve|confirm|accept|press|organi[sz]e|lock) (?:it|that)[.! ]*|(?:wait|hold on|one (?:sec|second|moment)|hmm+|approve|confirm|let me (?:think|check|see))[.! ]*",re.I)
NO=re.compile(r"(?:no+|nope|nah|no thanks|no wait|wait no|don'?t|no,? don'?t|do not|cancel (?:it|that))[.!]*",re.I)
# These only tell or ask something, so "it" and "again" still mean the action before them.
TELLING={'answer','pc.battery','timer.show','timer.ask','alarm.ask','note.show','note.answer','nyx.help','suggest','chat.wrong','pc.storage','pc.heat','alarm.show','open.which'}
GUEST_KINDS={'lock','disconnect','reconnect','volume','close','force'}
MIND=re.compile(r'\w.*\b(?:no,? wait|wait,? no|no,? actually|actually,? no|no,? i mean|or no|no no)\b.*\w',re.I)
STOP_ONLY=re.compile(r'(?:(?:hey )?nyx[, ]+)?(?:(?:ok|okay|no|please|wait)[, ]+)*(?:stop|cancel|abort|halt|deny|enough|never ?mind|nvm)(?:[,.! ]+(?:stop|cancel|abort|halt|enough|it|that|this|now|please|pls|everything|all|nyx|the (?:task|plan|action)))*[.!]*|(?:توقف|توقّف|إلغاء|الغاء)[.!]*',re.I)
TASK_RUNNING='A task is still running. Press Stop, or wait for it to finish.'
PREFS=Path(os.environ.get('LOCALAPPDATA',Path.home()/'.config'))/'Nexus05'/'preferences.json'
def checked(p):
    import models
    allowed={
        'language':lambda v:v=='en',
        'station':lambda v:type(v)==bool,
        'reviewVoice':lambda v:type(v)==bool,
        'route':lambda v:v in ('auto','flash','pro','nvidia','local'),'freedom':lambda v:v in ('risky','ask'),
        'micId':lambda v:isinstance(v,str) and len(v)<=256,
        'offline':lambda v:type(v)==bool,
        'model':lambda v:isinstance(v,str) and models.route(dict(model=v),False)==v,
        'limit':lambda v:type(v)==int and 50<=v<=100,
        'drive':lambda v:isinstance(v,str) and len(v)<=1 and v in 'DEFGHIJKLMNOPQRSTUVWXYZ',
        'log':lambda v:type(v)==bool,
        'name':person.valid,'cage':lambda v:type(v)==bool,'speak':lambda v:type(v)==bool,'mute':lambda v:type(v)==bool,
        'routine':lambda v:isinstance(v,list) and len(v)<=3 and len(set(v))==len(v)
          and all(n in ('Chrome','Files','Notepad','Downloads') for n in v)
    }
    if not isinstance(p,dict) or not all(k in allowed and allowed[k](v) for k,v in p.items()):
        raise ValueError('Invalid setting.')
    return p

class Session:
    TASK_RUNNING=TASK_RUNNING
    def __init__(self):
        self.ui=interaction.Controller()
        self.approvals=actions.Approvals()
        self.pending=None
        self.job=None
        self.lock=threading.RLock()
        self.peer=None
        self.version=0
        self.closed={}
        self.stop_signal=0
        self.transcription=None
        self.final_version=None
        self.app_reference=None
        self.window_reference=None
        self.job_tab=None
        self.plan=None
        self.plan_tab=None
        self.last_removal=None
        self.file_question=None
        self.search_context=None
        self.before=None
        self.last=None
        self.together=(0,())    # everything the last sentence did, with its ways back
        self.suggestion=None
        self.did=None
        self.after=None         # (approval id, time, request body, sentence) of the step that follows a card
        self.made=None          # (tab, FileRef, Wish) of the file NYX wrote last
        self.stayed=False
        self.trial=None         # number of the job he tests with this sentence
        self.talks={}           # tab: brain.Talk, the conversation of that tab
        self.desktop=dict(at=0,page={},map={})      # the living desktop page: when it was seen, what is open, and what there is in NEXUS
        self.errand=None        # what it does for a sentence that came from another place, such as his iPhone
        self.asking=(None,None)
        self.trusting=(None,None)   # card id and the job its button "Always allow" would free
        self.expired=None
    def cancel(self,keep_reference=False,keep_plan=False):
        with self.lock:
            if not keep_reference:
                self.ui.view=None
                self.ui.live=None
                self.app_reference=None
                self.window_reference=None
                self.file_question=None
                self.search_context=None
            self.version+=1
            if self.transcription:self.transcription.set()
            if self.job:self.job.stop.set()
            if self.plan and not keep_plan:self.plan.stop.set()
            self.job=None
            self.approvals.clear()
            self.pending=self.expired=None
    def deny(self,key):
        """Drop one review and return to where the user was before asking for it."""
        with self.lock:
            if isinstance(key,str) and self.pending and self.pending['id']==key:
                self.approvals.clear()
                title,kind,self.pending,self.expired=self.pending.get('title'),self.pending.get('kind'),None,None
                self.back()
                if kind=='resume':unfinished.forget()
                if isinstance(self.job,brain.Mind) and self.job.decide(key,dict(denied=True)):return dict(job=self.job.id,version=self.version)
                journal.add(how='card',card=title,answer='Cancel')
        return dict(message='Cancelled. Nothing was done.')
    def back(self,again=False):
        """Return to the window and lists the last request started from. Expiry times stay."""
        if not self.before:return
        self.ui.live,self.window_reference,self.ui.view,self.file_question,self.search_context=self.before
        # Give "Ask again" a usable window. The click itself is checked and reviewed again.
        if again and self.ui.live:self.ui.live=replace(self.ui.live,expires=max(self.ui.live.expires,time.monotonic()+60))
    def remember_undo(self,title,back=None,seconds=300):
        """Keep how to reverse the latest change. Without a way back, undo says so instead of reversing something older.
        What one sentence did belongs together: "sound 30 and screen 60" is undone as a whole."""
        with self.lock:
            old=self.last
            # Files he had made stay one step each, so a small correction does not take the whole folder away.
            # What he does with the mouse is one step each as well.
            saying=isinstance(self.job,brain.Mind) and not self.job.done or self.running()
            mine=list(self.together[1]) if old and saying and self.together[0]==self.version and time.monotonic()<=old[2] and not title.startswith(('the file ','the new f')) else []
            # The place holder of a card makes room for what really happened.
            if mine and mine[-1]==('the last action',None):mine.pop()
            if title in ('the last action','the last step') and back is None and mine:mine.append(('the last action',None)) if title=='the last action' else None
            else:mine.append((title,back))
            ways=[x for x in mine if x[1]]
            def everything(turn):
                said,wrong=[],[]
                for name,way in reversed(ways):
                    try:r=way(turn);said.append(str(r.get('message') if isinstance(r,dict) else r))
                    except (ValueError,OSError) as error:wrong.append(name+(' ('+str(error)[:90]+')' if isinstance(error,ValueError) else ''))
                if not said:raise ValueError('It did not work for '+', '.join(wrong)+'.')
                return ' '.join(said)+(' Not undone: '+', '.join(wrong)+'.' if wrong else '')+(" The rest of it can't be undone." if len(ways)<len([x for x in mine if x[0]!='the last action']) else '')
            self.last=(title if len(mine)==1 or not ways else ' and '.join(dict.fromkeys(n for n,_ in ways)),(ways[0][1] if len(mine)==1 else everything) if ways else None,time.monotonic()+seconds)
            self.together=(self.version,mine)
    def undo(self,turn):
        with self.lock:last,self.last=self.last,None
        self.back()
        if not last or time.monotonic()>last[2]:return dict(message='There is nothing to undo.')
        if not last[1]:return dict(message="That can't be undone.")
        try:result=last[1](turn)
        except (ValueError,OSError) as error:return dict(message='Not undone. '+(str(error) if isinstance(error,ValueError) else 'Windows could not change it back.'))
        return result if isinstance(result,dict) else dict(message=result)
    def running(self):
        return bool(self.plan and not self.plan.read()['done'])
    def keep_context(self,live,window,ticket):
        """A question is not a new task. Keep its window, but never an old numbered list."""
        with self.lock:
            if ticket!=self.version:return
            if live:self.ui.live=replace(live,choices=None)
            self.window_reference=window
    def emergency_stop(self):
        with self.lock:
            self.ui.watch=None
            self.ui.frame=None
            self.stop_signal+=1
            self.stayed=control.stay()
            self.did=None
            self.cancel()
        # His own programs too: a server or a script would go on alone. Beside the answer, because Windows needs a moment for each.
        threading.Thread(target=workshop.stop_all,daemon=True).start()
    def dispatch(self,op,b):
        handler=OPERATIONS.get(op)
        if not handler:raise ValueError('Unknown request.')
        if op=='status' and '--desk' in sys.argv:
            import away
            away.sign(phone.busy)
        if not door.allows(op):raise ValueError('NEXUS is locked.' if door.who=='locked' else 'Not for guests.')
        # Whatever comes to the front now was asked for here, so it belongs on the stage.
        if op in ('command','confirm','resolve') and stage.on():stage.expect()
        result=handler(self,b)
        if op in ('command','confirm','resolve') and isinstance(result,dict) and 'say' not in result:
            line=spoken.line(result)
            if line:result['say']=line
        return result

    def reached(self,b):
        """The desktop page did what NYX asked and says what is there now."""
        job,errand=self.job,self.errand
        if errand and errand['id']==b.get('id') and isinstance(b.get('out'),dict) and b.get('n') in range(len(errand['ui'])):errand['out'][b['n']]=b['out'];errand['done'].set()
        if isinstance(job,brain.Mind) and job.id==b.get('id') and isinstance(b.get('out'),dict):job.reached(b.get('n'),b['out'])
        return {}

    def living(self):
        """The desktop of NEXUS, when it is open right now and can do something."""
        return self.desktop['page'] if door.full() and time.monotonic()-self.desktop['at']<6 else None
    def seen_desktop(self,b):
        """What the desktop page says about itself. NYX knows NEXUS from here, so he can never know less than what is really there."""
        page,book=b.get('page'),b.get('map');d=self.desktop
        d.update(at=time.monotonic(),page={k:brain.clean(v,300) for k,v in page.items() if k in ('open','front','look') and isinstance(v,str)} if isinstance(page,dict) else {})
        if isinstance(book,dict):d['map']={brain.clean(w,40):{brain.clean(p,60):brain.clean(about,600) for p,about in list(parts.items())[:40] if isinstance(about,str)} for w,parts in list(book.items())[:40] if isinstance(parts,dict)}
    def outside(self):
        """What the desktop has to do for a sentence from another place."""
        e,job=self.errand,self.job
        if e:return dict(id=e['id'],ui=[u for u in e['ui'] if u['n'] not in e['out']])
        if isinstance(job,brain.Mind) and job.tab=='phone' and not job.done:
            left=[u for u in list(job.ui) if u.get('n') is not None and u['n'] not in job.replies]
            if left:return dict(id=job.id,ui=left)
    def carry_out(self,ui,seconds=9):
        """Let the desktop do what a rule decided, and hear that it really happened."""
        if not self.living():raise ValueError(brain.CLOSED)
        e=self.errand=dict(id=secrets.token_hex(10),ui=[dict(u,n=n) for n,u in enumerate(ui)],out={},done=threading.Event());end=time.monotonic()+seconds
        try:
            while len(e['out'])<len(ui):
                if time.monotonic()>end:raise ValueError('The desktop of NEXUS did not answer, so it may not be done.')
                e['done'].wait(.05);e['done'].clear()
            bad=next((o['failed'] for o in e['out'].values() if o.get('failed')),None)
            if bad:raise ValueError(str(bad)[:300])
        finally:
            if self.errand is e:self.errand=None

    def settings(self,b):
        try:
            p=json.loads(PREFS.read_text(encoding='utf-8'))
            if isinstance(p,dict):
                if p.get('model')!='qwen3.5:4b':p.pop('model',None)
                for old in ('language','rate','voice','fish'):p.pop(old,None)
            return checked(p)
        except (OSError,ValueError,TypeError):return {}

    def preferences(self,b):
        with self.lock:
            checked(b)
            # A page that does not know the name must not forget it.
            if (kept:=person.name()) and 'name' not in b:b=dict(b,name=kept)
            if b:
                PREFS.parent.mkdir(exist_ok=True,parents=True)
                tmp=PREFS.with_suffix('.tmp')
                tmp.write_text(json.dumps(b),encoding='utf-8')
                tmp.replace(PREFS)
            else:PREFS.unlink(missing_ok=True)
            panels.station=b.get('station',False)
        return {}

    def revoke(self,b):
        if self.peer:self.peer()
        return {}

    def status(self,b):
        import telemetry,models,voice
        tab=b.get('tab')
        rang=timers.due()+timers.rung() if tab else []
        if rang:panels.attention()
        # Nobody else learns which windows are open or what a reminder says.
        if not door.full():return desk.outside(telemetry.snapshot(),rang)
        with self.lock:
            if self.pending and not self.approvals.valid(self.pending['id']):
                self.expired=(self.pending['id'],self.pending.get('tab',tab))
                self.pending=None
                self.back(again=True)
            info=dict(who=door.who,rang=rang,timers=timers.running(),alarms=timers.alarms(),expired=self.expired[0] if self.expired and self.expired[1]==tab else None,
                forceReady=[key for key,(_,expiry,_) in self.closed.items() if expiry>time.monotonic()],
                pending=self.pending if not self.pending or self.pending.get('tab',tab)==tab else None,
                plan=self.plan.read() if self.plan else None,answer=self.job.read() if self.job else None,
                undo=self.last[0] if self.last and self.last[1] and time.monotonic()<=self.last[2] else None,
                emergency=self.stop_signal,cached=models.cached_tags(),speech='whisper.cpp' if voice.engine() else 'Windows speech',
                cloud=models.count(),paired=bool(self.peer),version=self.version)
        if b.get('desk') is True and tab:
            self.seen_desktop(b);info.update(outside=self.outside(),wantsMap=not self.desktop['map'],share=share.ask_card(),phone=phone.here(),events=routines.events(),browser=browser.shown,music=control.music())
        now=telemetry.snapshot()
        if stage.on():now=dict(now,apps=[dict(r,staged=r['hw'] in stage._mine) for r in now['apps']])
        return {**info,**now}

    def interrupt(self,b):
        """Stop, New chat, or the microphone button, which keeps tasks and the window in use."""
        mic=b.get('startingMic') is True
        if not b.get('startingMic'):self.ui.watch=self.ui.frame=None
        with self.lock:
            if not mic:self.did=None
            reviewing=mic and self.pending
            self.cancel(keep_reference=mic,keep_plan=mic)
            if reviewing:self.back()
            if b.get('fresh') is True:
                self.talks.clear()
                if self.plan:self.plan.tab=object()
                self.last_removal=None
        return dict(message='Stopped.',version=self.version)

    def hear(self,b):
        import voice
        with self.lock:
            version=b.get('version',self.version)
            if version!=self.version or (b.get('partial') and self.final_version==version):raise ValueError('Stopped.')
            if not b.get('partial') and not b.get('listen'):self.final_version=version
            if self.transcription:self.transcription.set()
            stop=self.transcription=threading.Event()
        try:
            start=time.monotonic()
            params=(b['audio'],b.get('language','en'),stop)
            quality={'careful':b.get('careful') is True}
            text=voice.transcribe(*params,quality) if b.get('quality') and not b.get('partial') else voice.transcribe(*params)
            if stop.is_set():raise ValueError('Stopped.')
            result=dict(text=text,ms=round((time.monotonic()-start)*1000))
            if quality.get('review'):result['review']=True
            if not b.get('partial') and text:journal.add(how='heard',seconds=round(result['ms']/1000,1),unsure=result.get('review'))
            return result
        finally:
            with self.lock:
                if self.transcription is stop:self.transcription=None

    def resolve(self,b):
        """Flash asked for one action. Take it exactly once, in the tab that asked."""
        with self.lock:
            job=self.job
            if (not job or job.id!=b.get('id') or self.job_tab!=b.get('tab')
                    or not job.read().get('actionReady') or job.model!=nyx.FLASH
                    or job.value.get('talkOnly') or getattr(job,'snapshot',False) or time.monotonic()-job.start>45):
                raise ValueError('Action expired or cancelled.')
            name,args=job.action
            job.action=None
            ticket=self.version
        result=self.run_tool(name,args,job.value,ticket,b.get('tab'))
        # The next short sentence may refer to this action too, exactly as if NYX had understood it alone.
        done={'open_app':('app.open',args),'close_app':('window.named',dict(op='close',label=args.get('app'))),'focus_app':('window.named',dict(op='focus',label=args.get('app'))),
              'set_volume':('volume.set',dict(level=args.get('percent'))),'search_browser':('web.search',args),'run_plan':('task',args),'powershell':('pc.shell',args),'work_in_app':('goal.start',args)}.get(name)
        if done:self.note_done(run.Turn(self,ticket,b.get('tab'),b),job.value.get('text',''),*done,result)
        return result

    def confirm(self,b):
        with self.lock:
            owner,title=self.pending and self.pending.get('tab'),self.pending and self.pending.get('title')
            kind,v=self.approvals.take(b['id'],True)
            self.pending=None
            if owner and b.get('tab') and owner!=b['tab']:raise ValueError('Approve this in the NYX tab that asked.')
            ticket=self.version
            if b.get('always') is True and self.trusting[0]==b['id'] and self.trusting[1]:trust.add(self.trusting[1])
        after,self.after=self.after,None
        mind=self.job if isinstance(self.job,brain.Mind) and self.job.waiting==b['id'] else None
        try:
            if mind:mind.press()
            result=run.carry_out(self,kind,v,ticket,self.plan_tab if kind=='plan' else b.get('tab'))
        except Exception as error:
            if not mind:raise
            # NYX waits for this answer. Whatever happened, he has to hear it.
            if not isinstance(error,(ValueError,OSError)):errors.record('after a card',error)
            result=run.private(str(error) if isinstance(error,ValueError) else 'Windows refused.' if isinstance(error,OSError) else 'Something went wrong. It is not done.',failed=True)
        if not mind:journal.add(how='card',card=title,answer='pressed. '+str(result.get('message') or 'Started.'))
        # The mind asked for this and goes on with the result.
        if mind and mind.decide(b['id'],result):return dict(job=mind.id,version=ticket)
        if not after or after[0]!=b['id'] or time.monotonic()>after[1] or ticket!=self.version or not result.get('localTarget') or 'I stopped at' in str(result.get('message')):return result
        turn=self.begin_turn(after[2],'text',after[3])
        try:following=self.carry(turn,after[3])
        except ValueError as error:following=run.private(str(error))
        return following if following.get('pending') else dict(following,message=str(result.get('message') or '')+' '+str(following.get('message') or ''))

    def begin_turn(self,b,kind,said):
        """Note what was in use, then end what a new request replaces."""
        tab=b.get('tab')
        with self.lock:
            # A new request while one is open starts from the same window as the open one.
            if self.pending:self.back()
            question=self.file_question
            if question and (question[0]!=tab or time.monotonic()>question[1]):question=None
            app=self.app_reference
            if app and (app[0]!=tab or time.monotonic()>app[1]):app=None
            turn=run.Turn(self,0,tab,b,self.ui.live,self.window_reference,self.ui.view,question,self.search_context,app)
            stopping=kind=='stop' or kind=='text' and isinstance(said,str) and STOP_WORDS.search(said)
            self.cancel(keep_plan=not stopping)
            self.before=(turn.live,turn.window,turn.view,turn.question,turn.search)
            turn.ticket=self.version
            self.asking=(turn.ticket,tab)
            if self.did and self.did.tab!=tab:self.did=None
        return turn

    def command(self,b):
        kind,said=b.get('kind','text'),b.get('value','')
        # "Job 7: open my mouse app" belongs to the test in docs/thirty-jobs.md. NYX only sees the sentence.
        trial=journal.TRIAL.fullmatch(said) if kind=='text' and isinstance(said,str) else None
        self.trial=int(trial[1]) if trial else None
        if trial:said=trial[2];b=dict(b,value=said)
        if kind=='text' and isinstance(said,str) and STOP_ONLY.fullmatch(' '.join(said[:200].split())):
            # Right after "set a timer" or an alarm, "cancel it" means that. Stop always wins while something is running.
            last=self.did
            if not (last and last.command in ('timer.set','alarm.set') and last.tab==b.get('tab') and time.monotonic()<last.ends and not self.pending and not self.running()
                    and not self.job and re.search(r'\b(?:it|that|this)\W*$',said)):
                self.emergency_stop()
                return dict(message='Stopped.'+(' The PC stays on.' if self.stayed else '')+(' Your timer keeps running. Say "cancel the timer" to end it.' if timers.running() else ''))
        answered=self.answer_card(b,said) if kind=='text' and isinstance(said,str) else None
        if answered:return answered
        guess,self.suggestion=self.suggestion,None
        if kind=='text' and guess and guess[0]==b.get('tab') and time.monotonic()<guess[1] and isinstance(said,str):
            if YES.fullmatch(said.strip()):said=guess[2]
            elif NO.fullmatch(said.strip()):return dict(message='Okay. Tell me what you want instead.')
        turn=self.begin_turn(b,kind,said)
        if kind!='text':
            pressed=run.PRESSED.get(kind) if isinstance(kind,str) else None
            result=pressed(turn,said) if pressed else self.review(kind,said,turn.ticket,tab=turn.tab)
            journal.add(how='button',card=str(kind),answer=result.get('message') or 'A card opened.')
            return result
        if not isinstance(said,str) or not 1<=len(said)<=3000:raise ValueError('Enter up to 3000 characters.')
        begun=time.monotonic();scene=journal.before() if b.get('mind') is True else None
        page=b.get('page')
        actions.at_home(isinstance(page,dict) and page.get('reach') is True and not actions.OTHERS.search(said))
        try:result=(unfinished.said(self,turn,said) if run.thinks(turn) else None) or run.own_window(said,b.get('page'),self.desktop['map']) or self.carry(turn,said)
        except (ValueError,OSError) as error:
            journal.rules(said,dict(message=str(error),failed=True),time.monotonic()-begun,job=self.trial)
            raise
        if isinstance(result,dict) and not result.get('job'):journal.rules(said,result,time.monotonic()-begun,self.plan,self.trial,scene)
        # What the rules did alone is part of the conversation too, so "it" and "again" mean the same thing to the mind.
        if run.thinks(turn) and isinstance(result,dict) and not result.get('job'):self.talk(turn.tab).heard(said,result['message']+(' (the one inside NEXUS)' if result.get('ui') else ' (the one of Windows, not of NEXUS)' if result['message'] in ('Settings is open.','File Explorer is open.','Task Manager is open.') else '') if result.get('message') else ('A card asks him: '+result['pending']['title'] if result.get('pending') else 'Started.'))
        return result

    def answer_card(self,b,said):
        """A plain yes or no while a card is open is about that card. Only its own button approves it."""
        with self.lock:
            p=self.pending
            if not p or p.get('tab',b.get('tab'))!=b.get('tab'):return None
        if NO.fullmatch(said.strip()) or followup.BAD.fullmatch(said.strip(' .!')):return dict(self.deny(p['id']),private=True)
        if YES.fullmatch(said.strip()) or KEEP.fullmatch(said.strip()):return dict(message='The card is still open. Press its button to approve it.',pending=p)

    def carry(self,turn,said):
        # Only the user's own sentence is read. A model reply or the supplied history never becomes a command.
        b,last=turn.body,self.did if self.did and self.did.tab==turn.tab else None
        turn.last=last=last if last and time.monotonic()<last.ends else None
        made=self.made if self.made and self.made[0]==turn.tab else None
        context=understand.Context(turn.tab,b.get('talkOnly') is True,b.get('history',[]),turn.window,turn.question,turn.search,turn.app,
                                   turn.live.row['name'].casefold() if turn.live and turn.live.tab==turn.tab and time.monotonic()<turn.live.expires else '',last,made,
                                   self.plan if isinstance(self.plan,goal.Goal) and self.plan.tab==turn.tab else None)
        # He changed his mind in the middle of the sentence. The rules would take all of it as a name.
        if run.thinks(turn) and MIND.search(said):return run.think(turn,said)
        for request in understand.understand(said,context):
            # A reworded sentence that means nothing leaves the original one to be read as usual.
            if turn.depth and request.command=='chat':return None
            # Help, guesses and questions back are what the mind does better than any rule.
            if request.command in run.ASIDE and run.thinks(turn):return run.think(turn,said)
            result=run.RUN[request.command](turn,**request.args)
            if result is None:continue
            # The rules gave up. NYX's mind reads the sentence again, with everything it knows.
            if run.thinks(turn) and run.lost(request,result):return run.think(turn,said)
            if request.command!='instead':self.note_done(turn,said,request.command,request.args,result)
            return result
        raise ValueError('Unknown request.')

    def talk(self,tab):
        with self.lock:
            while len(self.talks)>8:self.talks.pop(next(iter(self.talks)))
            return self.talks.setdefault(tab,brain.Talk())

    def note_done(self,turn,said,command,args,result):
        """Keep what was just done, so the next short sentence can refer to it. It stays on this PC and in this tab."""
        if command=='device':command={'site':'web.open'}.get(args['kind'],args['kind'])
        elif command=='task' and len(args['steps'])==1:command=commands.STEPS[args['steps'][0]['action']].id
        elif command.startswith('window.') and 'op' in args:command={'close':'app.close'}.get(args['op'],'window.'+args['op'])
        elif command=='window.maybe':command='window.focus'
        windows=tuple((w['id'],w['title']) for w in result.get('windowChoices',()))
        if command in TELLING and not turn.wants and not windows:return
        op=result['windowChoices'][0]['action'] if windows else ''
        # Talking with the AI starts something new. "More" after an answer is about the answer.
        self.did=None if command in ('chat','chat.undo') else followup.Last(turn.tab,time.monotonic()+followup.MEMORY,said,command,args,
            'I asked for your approval first.' if result.get('pending') else result.get('message') or 'I ran it as a task. Tasks shows the result.' ,
            turn.target,windows,op,turn.wants)

    def offer_apps(self,apps,message,ticket):
        with self.lock:
            if self.version!=ticket:raise ValueError('Stopped.')
        return dict(message=message,private=True,appChoices=[dict(id=a.launchers[0].key,name=a.name,source=a.launchers[0].source) for a in apps])

    def remember_window(self,tab,row,ticket):
        with self.lock:
            if ticket==self.version:
                self.window_reference=(tab,time.monotonic()+followup.MEMORY,row['id'])

    def opened(self,outcome,ticket,tab):
        window=getattr(outcome,'window',None)
        if window:self.remember_window(tab,window,ticket)
        if window and window.get('admin') and 'already open' in str(outcome):
            shown=panels.manage(window,'focus')
            if shown['ok']:return dict(message=shown['message'])
        bound=self.ui.bind(self,ticket,tab,getattr(outcome,'window',None),warm=True)
        return dict(message=str(outcome),**({'localTarget':True} if bound else {}))

    def launch_request(self,name,ticket,app=None,tab=None):
        """Open one app. NYX moves on to its other launchers by itself and gives the real reason if none works."""
        if not app and (not isinstance(name,str) or name not in actions.LAUNCH):raise ValueError('Choose an installed app.')
        stopped=lambda:self.version!=ticket
        with actions.stoppable(stopped):
            try:outcome=catalog.launch_app(app,stopped) if app else actions.perform('launch',name)
            except actions.LaunchUnavailable as error:
                other=None if app else catalog.find(name)
                if not isinstance(other,catalog.App):return dict(message=str(error))
                try:outcome=catalog.launch_app(other,stopped)
                except actions.LaunchUnavailable as error:return dict(message=str(error))
        window=getattr(outcome,'window',None)
        if window:
            import hands
            hands.called[(app.name if app else name).casefold()]=window['name'].casefold()
        return self.opened(outcome,ticket,tab)

    def window_request(self,op,label,ticket,tab):
        rows=operations.window_matches(label)
        if not rows:return dict(message='No accessible window matched. Check the Windows list in Apps.',section='windows',private=True)
        if len(rows)>1 or rows[0].get('loose'):
            if len({r.get('hw') for r in rows})!=len(rows):raise ValueError('Window list changed. Please refresh Apps.')
            return self.offer_windows(op,rows)
        return self.target_window(op,rows[0],ticket,tab)

    def offer_windows(self,op,rows):
        return dict(section='windows',message='No app with that name is open. A browser page mentions it. Choose it only if you mean that page.' if len(rows)==1 else f'Found {len(rows)} matching windows. Choose one, or say its number.',private=True,
                    windowChoices=[dict(id=r['id'],title=r.get('title') or r['name'],pid=r['pid'],action=op)
                                   for r in rows if op!='close' or r.get('canClose',r['end'])])

    def target_window(self,op,row,ticket,tab):
        if op=='close':
            try:shown=self.review('close',row['id'],ticket)
            except ValueError:
                # Refused, but "it" is still that window.
                self.remember_window(tab,row,ticket)
                raise
            with self.lock:
                # "No, minimize it" while this card is open means the window on the card.
                if self.pending and self.before:self.before=(self.before[0],(tab,time.monotonic()+followup.MEMORY,row['id']),*self.before[2:])
            return shown
        if ticket!=self.version:raise ValueError('Stopped.')
        before=row.get('state')
        result=panels.manage(row,op)
        if result['ok']:
            if op in ('minimize','maximize'):self.remember_undo('the window change',run.window_back(row,op,before))
            self.remember_window(tab,row,ticket)
            if tab and op in ('focus','restore','maximize'):
                fresh=next((w for w in tasks.apps() if w['id']==row['id']),None)
                if self.ui.bind(self,ticket,tab,fresh):
                    return dict(message=result['message'],localTarget=True)
        else:self.remember_window(tab,row,ticket)
        return dict(message=result['message'],**({} if result['ok'] else dict(failed=True)))

    def review_file(self,change,ticket,tab):
        try:change.verify()
        except OSError:raise ValueError('File unavailable. Ask again with the full path.') from None
        return self.review('plan',None,ticket,tab=tab,change=change)
    def run_tool(self,name,args,request,ticket,tab,approved=False):
        import assistant_tools
        assistant_tools.validate(name,args)
        text=request.get('text','')
        app=args.get('app')
        with self.lock:
            if ticket!=self.version:raise ValueError('Stopped.')
        if name=='nyx_command':return run.meant(run.Turn(self,ticket,tab,{},self.ui.live),args['sentence'])
        if intent.tool_conflict(text,name,args):
            return dict(message='I did nothing, because the action I found did not match your request. Try naming the app, window or folder, for example "close the receipts folder".',private=True)
        if re.search(r'\b(?:delete|trash|remove|recycle)\b',text,re.I) and name=='run_plan' and any(s['action']=='find_file' for s in args['steps']):
            return dict(message='No files changed. To remove one file, use "Delete" followed by its exact name from Tasks.',private=True)
        if re.search(r'\b'+file_requests.SORT+r'\b',text,re.I) and re.search(r'\b(?:folder|desktop|downloads|files|directory|documents)\b',text,re.I):
            if name!='run_plan' or args['steps'][0]['action'] not in ('organize_folder','organize_downloads','sample_downloads'):
                return dict(message='No files moved. Specify one folder, for example "Organize the Receipts folder on Desktop".',private=True)
        # Steps chosen by the model are shown first unless they only read something on this PC.
        if name=='run_plan':return self.review('plan',args['steps'],ticket,tab=tab,card=any(s['action'] not in ('stats','memory','find_file','find_folder') for s in args['steps']))
        if name=='work_in_app':
            # The goal is always the user's own sentence. The AI only names the app.
            return run.start_goal(run.Turn(self,ticket,tab,{},self.ui.live),text,args['app'])
        if name=='powershell':
            with self.lock:said=args['why'] if ticket==self.version else ''
            return run.powershell(self,args['command'],said,ticket,tab)
        if name=='memory_usage':
            return dict(message=actions.perform('memory',''),private=True)
        if name=='set_volume':return self.review('volume',args['percent'],ticket,card=str(args['percent']) not in re.findall(r'\d+',text))
        # The model may only skip the review when the user's own words ask for this.
        asked=not approved and app==actions.single_app(text) or app==request.get('lastApp')
        if name=='focus_app' and not approved and not (asked and re.search(r'\b(?:focus|switch|go|show|bring|open|back)\b',text,re.I)):
            return self.review('inferred',(name,args,tab),ticket)
        if name in ('focus_app','close_app'):
            return self.window_request('close' if name=='close_app' else 'focus',app,ticket,tab)
        if name=='open_app':
            if not approved and (actions.correction(text) or not asked or not re.search(r'\b(?:open|start|launch|run|bring|pull up|show|need|use)\b',text,re.I)):
                return self.review('inferred',(name,args,tab),ticket)
            result=self.launch_request(app,ticket,tab=tab)
            if result.get('appChoices'):return result
        elif name=='search_browser':
            query=nyx.safe_text(args['query'])
            if not approved and (query.casefold() not in text.casefold() or not re.search(r'\b(?:search|look|find|google|youtube|browse|show)\b',text,re.I)):
                return self.review('inferred',(name,args,tab),ticket)
            app=args['browser']
            result=self.opened(actions.browser_search(app,args['site'],query),ticket,tab)
        else:raise ValueError('Unknown action.')
        with self.lock:
            if ticket==self.version:self.app_reference=(tab,time.monotonic()+45,app,True)
        return result
    def diagnostic(self,v,ticket):
        key,admin=diagnostics.checked(v)
        if admin:
            if not diagnostics.installed():
                return dict(section='diagnostics',private=True,message='Diagnostics service is not installed. Use a standard report or see the setup guide.')
            return self.review('diagnostic',v,ticket)
        return diagnostics.answer(key,False,lambda:self.version!=ticket)

    def check_force(self,key,row):
        target,expiry,title=self.closed.get(key,(None,0,None))
        if row['hw']!=target or row.get('title')!=title or time.monotonic()>=expiry:
            raise ValueError('Request Close first. If the app is stuck, try Force quit within two minutes.')

    def prepare(self,kind,v,guest,transfer,change,sort_options):
        """Check one request and describe it. Returns the checked value, a title and the details for its card."""
        if guest and kind not in GUEST_KINDS:raise ValueError('Use the Windows panel.')
        if kind=='plan':
            if change:v=[dict(action='restore_file' if change.restoring else 'trash_file',target='',transfer=change)]
            else:v=operations.prepare(v,sort_options) if sort_options else operations.prepare(v)
            details=operations.review_details(v)
            return v,details['title'],details
        if kind=='layout':return workspaces.prepare(v)
        if kind=='diagnostic':
            key,admin=diagnostics.checked(v)
            if not admin:raise ValueError('Choose a protected report.')
            return v,'Read '+diagnostics.TITLES[key]+' with administrator access?',dict(scope='Windows / Read only',button='Continue to Windows',warning=True,
                explanation='Windows will request elevation to start the NEXUS service for this report. The service stops after one request.',
                rows=[dict(label='Report',value=diagnostics.TITLES[key]),dict(label='Destination',value='This local panel only')])
        if kind=='indexed':
            app=catalog.owner(v) if isinstance(v,str) else None
            if not app:raise ValueError('Refresh the app list.')
            # The launcher the user picked goes first.
            app=catalog.App(app.name,tuple(sorted(app.launchers,key=lambda e:e.key!=v)))
            return app,'Open '+app.name+'?',None
        if kind=='inferred':
            name,args,_=v
            return v,('Open '+args['app']+'?' if name=='open_app' else 'Switch to '+args['app']+'?' if name=='focus_app' else
                      'Search '+args['site'].title()+' in '+args['browser']+' for this query?'),None
        if kind=='cloud':return self.prepare_cloud(v,transfer)
        if kind=='draft':
            if not isinstance(v,str) or not v.strip() or len(v)>1200:raise ValueError('Check text length.')
            return v,'Start a blank Notepad document and insert this draft?',None
        if kind in ('power','bin','closeall','keys'):return control.card(kind,v)
        if kind in ('hands','shortcut','files'):return hands.card(kind,v)
        if kind in ('store','update'):return store.card(v) if kind=='store' else livemap.watch().update_card(v)
        if kind in ('web','work'):return (hands.web_card if kind=='web' else workshop.card)(v)
        if kind=='end':return taskman.card(v)
        if kind=='term':return terminal.card(v if isinstance(v,tuple) else terminal.checked(v))
        if kind=='fans':return v,'Read the fans as administrator?',dict(scope='This PC',button='Read them',explanation='Only a program with administrator rights may ask your laptop for its fan speed. Windows asks you once more itself, for Windows PowerShell from Microsoft. Press Yes there. It only reads and changes nothing.')
        if kind in ('service','share'):return (share.card if kind=='share' else taskman.service_card)(v)
        if kind in ('routine','resume'):return routines.card(v) if kind=='routine' else unfinished.card(unfinished.wanted(self,v))
        if kind=='make':return making.card(v)
        if kind=='goal':
            said,key=v
            row=next((r for r in tasks.apps() if r['id']==key),None)
            if not row:raise ValueError('That window closed.')
            return (said,row),*goal.card(said,row)
        if kind=='shell':
            checked,said=v
            return checked,'Run this PowerShell command?',dict(scope='Windows PowerShell',button='Run',warning=True,explanation=(said+' ' if said else '')+'It asks because '+checked.why+'. It runs with your normal rights for up to 30 seconds. The output stays on this PC.',
                rows=[dict(label='Command',value=checked.command),dict(label='What it does',value=shell.effect(checked.command))])
        if kind=='close' and not guest:
            row=actions.target(v)
            if row.get('admin') and row['end']:
                return (v,row['hw'],row.get('title')),'End '+row['name']+' as administrator?',dict(scope='Windows / Administrator',button='End it',warning=True,
                    explanation='This app runs with administrator rights, so Windows asks you once more itself. The question is for "Terminates Processes" from Microsoft. Press Yes there. What is not saved in the app is lost.',
                    rows=[dict(label='App',value=row['name']),dict(label='Window',value=row.get('title') or row['name'])])
        v,title=actions.prepare(kind,v)
        if kind in ('close','force'):
            row=actions.target(v)
            if kind=='force':self.check_force(v,row)
            v=(v,row['hw'],row.get('title'))
        return v,title,None

    def prepare_cloud(self,v,transfer):
        import models
        v=models.validate(v)
        if v.get('provider')=='flash' and not transfer and 'image' not in v:raise ValueError('Use the Flash conversation route.')
        target={'flash':'DeepSeek Flash','pro':'DeepSeek Pro','nvidia':'NVIDIA Super VL'}[v.get('provider','nvidia')]
        if not v.get('image'):return v,'Send the displayed content to '+target+'?',None
        cost='Paid request. Your DeepSeek spending limits apply. ' if v.get('provider')=='flash' else ''
        return v,'Send this snapshot and question to '+target+'?',dict(scope='One snapshot / '+target,
            button='Send to '+('Flash' if v.get('provider')=='flash' else 'Super VL'),
            explanation=cost+'Only this frame and question will be shared. This replaces the previous snapshot. '
                'NYX uses the question and answer as text for follow-ups in this tab. New chat clears them.')

    def review(self,kind,v,ticket,guest=False,transfer=False,tab=None,change=None,sort_options=None,card=False):
        if kind=='plan' and not guest and self.running():return dict(message=TASK_RUNNING,private=True)
        try:v,title,details=self.prepare(kind,v,guest,transfer,change,sort_options)
        except operations.NoChanges as e:return dict(message=str(e),private=True)
        if not guest and not tab and self.asking[0]==ticket:tab=self.asking[1]
        if ticket!=self.version:raise ValueError('Cancelled.')
        if not guest and not card and commands.level(kind,v)=='now':return run.carry_out(self,kind,v,ticket,tab)
        # A job he allowed for good with the button on an earlier card.
        # From his phone every card is asked for, also the ones he allowed for good at the desk.
        job=trust.job(kind,v) if not guest and not card and tab!='phone' else None
        if job and job in trust.allowed() or not guest and not card and not trust.risky(kind,v) and trust.free():return run.carry_out(self,kind,v,ticket,tab)
        with self.lock:
            if ticket!=self.version:raise ValueError('Cancelled.')
            if guest:
                if self.pending:raise ValueError('Windows request pending.')
                title='Kali request / '+title
            self.pending=p=self.approvals.offer(kind,v,title)
            self.expired=None
            if details:p['details']=details
            self.trusting=(p['id'],job)
            if job:p['always']=trust.words(job)
            if kind=='plan':
                self.plan_tab=tab
                summary=v[0].get('report','')
                p['preview']=(summary+'\n\n' if summary else '')+'\n'.join(f'{i}. {operations.describe(s)}' for i,s in enumerate(v,1))
            if kind=='inferred':p['preview']=v[1].get('query','')
            if kind in ('draft','cloud'):p['preview']=v
            if tab and not guest:p['tab']=tab
            return dict(pending=p)
    def begin(self,v,cloud,ticket):
        import models
        with self.lock:
            if self.version!=ticket:raise ValueError('Cancelled.')
            self.job=models.Job(v,cloud)
            return dict(job=self.job.id,version=ticket)
def new_pin(s,b):
    """From the settings, so only for the owner who is in."""
    if b.get('do')=='set':return pin.choose(b.get('new'),b.get('old'),door.by_phone())
    return dict(set=pin.chosen(),free=door.by_phone())
def setup(s,b):
    """The first start: a name, an own PIN, the keys, and what this PC has. Without a login only as long as nobody ever used this NEXUS."""
    import ready
    do=b.get('do');first=door.starting()
    if not door.full() and not first:return dict(first=False)
    if do=='name':
        if not person.valid(b.get('name')):raise ValueError('A name has 1 to 40 letters.')
        s.preferences(dict(s.settings({}),name=b['name']))
    elif do=='pin':
        if not first:raise ValueError('Change the PIN in Settings, Login.')
        pin.choose(b.get('new'))
    elif do=='key':
        nyx.keep_key(b.get('provider'),b.get('key'));nyx.forget_balance()
    elif do=='enter':
        if not first:raise ValueError('Open NEXUS with your PIN.')
        door.first_enter();return dict(who=door.who)
    elif do not in (None,'state'):raise ValueError('Unknown request.')
    left=nyx.credit().get('left') if do=='key' and b.get('provider')=='deepseek' else None
    return dict(first=first,name=person.name(),pin=pin.chosen(),keys=dict(deepseek=bool(nyx.key('deepseek')),fish=bool(nyx.key('fish'))),works=None if do!='key' or b.get('provider')!='deepseek' else left is not None,left=left,**(ready.report() if do in (None,'state') else {}))
def leave(s,b):
    """Lock NEXUS. Cards and answers end, timers and alarms go on."""
    door.lock()
    stage.setup(None,False)
    browser.hide()
    s.cancel()
    # What he said on his phone goes on, also when the desk locks.
    import away
    away.close_in(phone.busy)
    kept=s.talks.get('phone');s.talks.clear()
    if kept:s.talks['phone']=kept
    return dict(who=door.who)
OPERATIONS={
    'door':lambda s,b:desk.door_facts(),'setup':setup,'privacy':lambda s,b:privacy.handle(s,b),'enter':lambda s,b:door.enter(b.get('profile'),b.get('pin')),'pin':new_pin,'wifi':lambda s,b:wifiguard.switch(b['on']) if type(b.get('on')) is bool else wifiguard.facts(),'leave':leave,'exit':lambda s,b:door.leave_nexus(),
    'look':lambda s,b:desk.look(b.get('set')),'light':lambda s,b:dict(light=desk.control.brightness()),'guest':lambda s,b:desk.guest(b),
    'lines':lambda s,b:spoken.TOUCH,'icons':lambda s,b:icons.wanted(b),'world':lambda s,b:livemap.look(b),'web':lambda s,b:browser.handle(b),'files':explorer.handle,'trust':lambda s,b:trust.handle(b),'routines':lambda s,b:routines.handle(b),'stage':lambda s,b:panels.attention() or {} if b.get('call') is True else stage.setup(b.get('rect'),b.get('front')) or dict(floats=stage.floats()),
    'command':Session.command,'unfinished':unfinished.handle,'confirm':Session.confirm,'deny':lambda s,b:s.deny(b.get('id')),'status':Session.status,
    'cancel':Session.interrupt,'voice':Session.hear,'resolve':Session.resolve,'settings':Session.settings,
    'preferences':Session.preferences,'revoke':Session.revoke,'watch':lambda s,b:s.ui.poll(b),'toggle':lambda s,b:door.toggle(),
    'features':lambda s,b:dict(actions=[dict(action=k,label=l,hint=h) for k,(l,h) in operations.REGISTRY.items()]),
    'diagnostics':lambda s,b:dict(titles=diagnostics.TITLES,installed=diagnostics.installed()),
    'workspaces':lambda s,b:workspaces.public(),'monitor':lambda s,b:monitor.snapshot(b.get('refresh') is True),
    'catalog':lambda s,b:catalog.public(b.get('refresh') is True),'alias':lambda s,b:catalog.alias(b.get('id'),b.get('alias')),
    'prefer':lambda s,b:catalog.remember(b.get('id')),
    'memory':lambda s,b:nyx.memory(b),'usage':lambda s,b:nyx.credit(),'log':lambda s,b:journal.handle(b),'learned':lambda s,b:learned.handle(b),'rsa':lambda s,b:rsalab.handle(s,b),'kali':lambda s,b:kali.handle(s,b),'share':lambda s,b:share.handle(s,b),'phone':lambda s,b:phone.handle(s,b),'reached':Session.reached,'taskman':lambda s,b:taskman.handle(b),'terminal':terminal.handle}
session=Session()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def reply(self,code,content,typ='application/json'):
        if not isinstance(content,bytes):content=json.dumps(content).encode()
        self.send_response(code)
        self.send_header('Content-Type',typ+'; charset=utf-8')
        self.send_header('Content-Length',str(len(content)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self' data: blob:; frame-src http://localhost:*; frame-ancestors 'self'; base-uri 'none'; object-src 'none'; form-action 'none'")
        self.end_headers()
        try:self.wfile.write(content)
        except OSError:pass
    def do_GET(self):
        if self.headers.get('Host')!=self.server.addr:return self.reply(403,{})
        if self.path.startswith('/cam/'):return self.film(self.path[5:])
        file=ASSETS.get(self.path)
        if not file or not (WEB/file).is_file():return self.reply(404,{})
        raw=(WEB/file).read_bytes().replace(b'@@TOKEN@@',self.server.token.encode())
        if file.endswith('.html'):raw=raw.replace(b'@@PANEL@@',self.server.addr.rsplit(':',1)[-1].encode())
        self.reply(200,raw,{'js':'application/javascript','css':'text/css','html':'text/html','jpg':'image/jpeg'}[file.split('.')[-1]])
    def film(self,path):
        """The picture of a public camera, sent on as it comes."""
        if not door.full() or self.headers.get('Sec-Fetch-Site','same-origin')!='same-origin':return self.reply(403,{})
        import cameras
        parts=cameras.relay(path)
        try:kind,size=next(parts)
        except ValueError as error:return self.reply(502,{'error':str(error)})
        self.close_connection=True
        try:
            self.connection.settimeout(30)
            self.send_response(200)
            self.send_header('Content-Type',kind)
            if size:self.send_header('Content-Length',str(size))
            self.send_header('Cache-Control','private, max-age=50' if kind=='image/jpeg' else 'no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.end_headers()
            for part in parts:self.wfile.write(part)
        except (OSError,ValueError):pass
        finally:parts.close()
    def speech(self,body):
        if self.server.dispatch!=session.dispatch or not door.full():return self.reply(403,{})
        started=False
        issue='empty'
        try:
            text=body['text']
            # A filler is only useful at once.
            if body.get('ready') is True and not spoken.saved(text):raise nyx.SpeechError('later')
            # Sent on as it arrives. A stream that breaks has no end mark, so the page knows it is incomplete.
            for chunk in spoken.stream(text,body.get('first') is True):
                if not started:
                    # An interrupted provider stream must not look like a clean EOF.
                    self.protocol_version='HTTP/1.1'
                    self.send_response(200)
                    self.send_header('Transfer-Encoding','chunked')
                    self.send_header('Content-Type','application/octet-stream')
                    self.send_header('Cache-Control','no-store')
                    self.send_header('Connection','close')
                    self.end_headers()
                    started=True
                self.wfile.write(b'%x\r\n'%len(chunk)+chunk+b'\r\n')
            if started:
                self.wfile.write(b'0\r\n\r\n')
                if self.server.opened:spoken.prepare()
        except nyx.SpeechError as error:issue=error.issue
        except TimeoutError:issue='timeout'
        except OSError:issue='network'
        except ValueError:issue='text'
        except Exception as exc:
            issue='provider'
            errors.record('speech',exc)
        if not started:self.reply(503,{'error':'Free voice unavailable.','voiceIssue':issue})
        self.close_connection=True
    def do_POST(self):
        if not allowed(self.headers,self.server.addr,self.server.token):return self.reply(403,{})
        self.server.heard=time.monotonic()
        try:
            self.connection.settimeout(8)
            size=int(self.headers.get('Content-Length','0'))
            if not 1<=size<=2000000:return self.reply(413,{})
            body=json.loads(self.rfile.read(size))
            if not isinstance(body,dict):return self.reply(400,{})
            if self.path=='/speech':return self.speech(body)
            if self.path=='/earth':return self.reply(200,earthview.start(self.server.addr)) if door.full() else self.reply(403,{})
            if self.path=='/warm':
                # The user is typing or talking, so a spoken reply is near.
                if self.server.opened and door.full():threading.Thread(target=nyx.warm_voice,daemon=True).start()
                return self.reply(200,{})
            result=self.server.dispatch(self.path[1:],body)
        except (json.JSONDecodeError,UnicodeError,TypeError,KeyError):return self.reply(400,{'error':'Invalid request.'})
        except ValueError as exc:return self.reply(400,{'error':str(exc)[:220]})
        except Exception as exc:
            errors.record(self.path[1:],exc)
            return self.reply(500,{'error':'Operation unavailable. Check the target app and permissions.'})
        self.reply(200,result)

def lonely(http,end=lambda:os._exit(0),pause=time.sleep):
    """His window was closed, but this program would go on for days, unseen, and still move his windows. After three minutes without a window it ends by itself."""
    alone=0
    while True:
        pause(20)
        seen=any(t.startswith(panels.marker) for _,_,t in tasks.windows())
        busy=any(not t.done and not terminal.free(t) for t in list(terminal._open.values()))
        alone=0 if seen or busy or time.monotonic()-http.heard<45 else alone+1
        if alone>=9:
            stage.release();browser.stop();terminal.close_all();earthview.stop()
            return end()

def serve(dispatch):
    http=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    http.addr='127.0.0.1:'+str(http.server_port)
    http.token=secrets.token_hex(32)
    http.dispatch=dispatch
    http.heard=time.monotonic()
    # Tests never get here, so they never prepare or warm the real voice.
    http.opened='--open' in sys.argv
    url='http://'+http.addr
    print(url,flush=True)
    if '--open' in sys.argv and tasks.win:
        tasks.real_pixels()
        panels.marker=f'NEXUS // Command [{http.server_port}]'
        panels.station=session.dispatch('settings',{}).get('station',False)
        if '--desk' in sys.argv:
            import away
            door.who='locked';away.live=True
            door.starting()         # decided now, before this start writes its first line anywhere
            url+='/desk'
            stage.tidy()
            nyx.sweep()
            unfinished.waiting(session)     # deletes a job that is too old, also when nobody logs in
            threading.Thread(target=lonely,args=(http,),daemon=True).start()
            threading.Thread(target=desk.prepare,daemon=True).start()
            routines.start()
            phone.begin(session)
            wifiguard.begin()
        threading.Thread(target=tasks.shortcut,args=(url,session.emergency_stop),daemon=True).start()
        tasks.openapp(url)
        threading.Thread(target=tasks.spread,daemon=True).start()
    if '--open' in sys.argv and not tasks.win:
        import webbrowser
        webbrowser.open(url)
    # Closing the companion's own window ends the stage too, or apps would stay above everything.
    if hasattr(signal,'SIGBREAK') and threading.current_thread() is threading.main_thread():signal.signal(signal.SIGBREAK,lambda *a:(stage.release(),browser.stop(),os._exit(0)))
    try:http.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        stage.release()
        browser.stop()
        http.server_close()
if __name__=='__main__':
    if '--paired' in sys.argv:
        import pairing
        pairing.start(session)
    serve(session.dispatch)
