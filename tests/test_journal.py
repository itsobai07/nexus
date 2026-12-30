"""Found in the live test of 23 December: VLC, the administrator app, the windows inside NEXUS, a silent connection. And the log that now shows such things."""
import json,unittest
from unittest.mock import patch
import actions,brain,control,journal,nyx,run,shell,tasks,trust
from test_brain import Base

PAGE=dict(open='Files, Apps',front='Files',look='theme Ghost',views=dict(Files='Downloads\nreport.pdf\nholiday.jpg',Apps='Open now'))
class Windows(Base):
    def test_a_window_inside_nexus_comes_before_windows(self):
        self.pc.open('explorer','Files - File Explorer');self.pc.events.clear()
        for said,do,at in (('maximize files','maximize','files'),('Maximize the files window inside of you','maximize','files'),('please minimise files','minimize','files'),('close the apps window','close','apps'),('full screen files','maximize','files')):
            r=self.say(said,page=PAGE);self.assertEqual(r['ui'],[dict(do=do,at=at)],said)
        self.assertEqual(self.pc.events,[])
    def test_other_windows_and_wishes_are_left_to_the_rules(self):
        for said in ('close apps','maximize notepad','maximize browser','close files and chrome','i love files'):self.assertIsNone(run.own_window(said,PAGE),said)
        self.assertIsNone(run.own_window('maximize files',None));self.assertIsNone(run.own_window('maximize files',dict(open='no window')))
    def test_the_mind_sizes_and_reads_them(self):
        r=self.say('hey make that files thing bigger for me',('do',dict(sentence='maximize files')),'[calm] Big.',page=PAGE);self.assertEqual(r['ui'],[dict(do='maximize',at='files')])
        r=self.say('hey what is in front of you there',('nexus',dict(action='look',value='files')),'[calm] A report and a picture.',page=PAGE)
        self.assertIn('holiday.jpg',json.dumps(self.script.seen[-1]));self.assertNotIn('holiday.jpg',json.dumps(self.script.seen[0]))
        # A closed window opens first. Making one small that is not there still fails.
        r=self.say('hey make the settings thing bigger',('nexus',dict(action='maximize',value='settings')),'[calm] Big.',page=PAGE);self.assertEqual(([u['do'] for u in r['ui']],r['steps'][0]['state']),(['open','maximize'],'done'))
        r=self.say('hey put the settings thing away',('nexus',dict(action='minimize',value='settings')),'[worried] Not open.',page=PAGE);self.assertEqual((r['ui'],r['steps'][0]['state']),([],'failed'))

class Admin(Base):
    def setUp(self):
        super().setUp();self.pc.open('GCC','GIGABYTE CONTROL CENTER');self.pc.windows[-1]['admin']=True;self.pc.events.clear()
    def test_one_card_then_windows_asks(self):
        r=self.say('hey free up that gigabyte thing',('do',dict(sentence='close gcc')),'[calm] Gone.')
        self.assertEqual([c['title'] for c in self.cards],['End GCC as administrator?']);self.assertNotIn('always',self.cards[0]);self.assertTrue([e for e in self.pc.events if e[:2]==('window','close')])
        
    def test_cancel_and_no_never_count_as_done(self):
        self.say('hey free up that gigabyte thing',('do',dict(sentence='close gcc')),'[calm] Left it.',press='no');self.assertEqual(self.pc.events,[])
        with patch.object(tasks,'act',lambda *a:tasks.result(False,'You said No in the Windows question, or it ran out. GCC is still running.')):
            r=self.say('hey free up that gigabyte thing',('do',dict(sentence='close gcc')),'[worried] Still there.')
        self.assertEqual(r['steps'][0]['state'],'failed');self.assertIn('still running. Do not ask again',json.dumps(self.script.seen[-1]))
    def test_the_kali_machine_can_not_ask_for_it(self):
        with self.assertRaisesRegex(ValueError,'administrator'):self.s.review('close',self.pc.windows[-1]['id'],self.s.version,guest=True)
    def test_a_silent_command_proves_nothing(self):
        with patch.object(shell,'run',lambda *a,**k:('No output.','')):
            self.say('hey end that thing',('powershell',dict(command='Stop-Process -Name GCC',why='End it.')),'[calm] I look first.')
        self.assertIn('no proof',json.dumps(self.script.seen[-1]))

class Problems(Base):
    def test_the_same_failure_is_not_repeated_a_third_time(self):
        order=('files',dict(action='read',path='Desktop/nothing.txt',text=''));r=self.say('hey read that nothing file',order,order,order,'[worried] It is not there.')
        self.assertEqual([s['state'] for s in r['steps']],['failed']*3);self.assertIn('failed twice',self.tool()['failed'])
    def test_a_false_success_is_corrected_before_he_hears_it(self):
        order=('files',dict(action='read',path='Desktop/nothing.txt',text=''))
        r=self.say('hey read that nothing file',order,'[happy] Done, I read it all.','[worried] That file is not there.');self.assertEqual(r['text'],'That file is not there.');self.assertIn('did not work',json.dumps(self.script.seen[-1]))
        r=self.say('hey read that nothing file',order,'[worried] I could not find it.');self.assertEqual(len(self.script.seen),2)
        r=self.say('hey read that nothing file',order,'[happy] Done.','[happy] Done.');self.assertEqual(r['text'],'Done.')
    def test_after_cancel_no_other_command_and_never_more_than_three(self):
        with patch.object(shell,'run',lambda *a,**k:('ok','')):
            c=lambda n:('powershell',dict(command=f'Set-Thing {n}',why='Change it.'))
            self.say('hey change that thing',c(1),c(2),'[calm] Not changed.',press='no');self.assertEqual(len(self.cards),1);self.assertIn('refused',self.tool()['failed'])
            self.say('hey change that thing',c(1),c(2),c(3),c(4),'[calm] Not all of it.');self.assertEqual(len(self.cards),3)
    def test_his_files_go_to_the_bin_and_not_away_for_good(self):
        self.say('hey throw my old report away',('powershell',dict(command='Remove-Item "$env:USERPROFILE\\Documents\\report.pdf"',why='Delete.')),'[calm] Not that way.');self.assertEqual(self.cards,[]);self.assertIn('Recycle Bin',self.tool()['failed'])

class Thoughts(Base):
    def test_several_actions_of_one_thought_run_in_order(self):
        calls=[('do',dict(sentence='volume 30')),('do',dict(sentence='brightness 60'))]
        class Two:
            def __init__(self,value,cloud):
                self.n=len([m for m in value['messages'] if m['role']=='tool']);Two.seen=value['messages'];self.error='';self.cost=1;self.text='' if not self.n else '[happy] Both set.';self.action=None if self.n else calls
                self.thread,self.stop=brain.threading.Thread(),brain.threading.Event()
            def _(self):pass
        import models
        with patch.object(models,'Job',Two),patch.object(brain.threading.Thread,'is_alive',lambda t:False if t.name.startswith('Thread-') and not t.ident else True):
            r=self.s.dispatch('command',dict(kind='text',value='hey make the sound and the light nice',tab='a',route='flash',mind=True));m=self.s.job
            while not m.done:pass
        self.assertEqual((m.error,[s['state'] for s in m.steps],self.pc.level,self.pc.light),('',['done','done'],30,60));self.assertEqual(len([x for x in Two.seen if x['role']=='tool']),2)
    def test_the_stream_collects_them_and_a_broken_one_is_told(self):
        c=brain.Calls();part=lambda i,name,raw:dict(index=i,function=dict(name=name,arguments=raw))
        c.add(dict(delta=dict(tool_calls=[part(0,'do','{"sentence":"vol')])));c.add(dict(delta=dict(tool_calls=[part(0,None,'ume 30"}'),part(1,'do','{"nonsense":1}'),part(2,'format_c','{}'),part(99,'do','{}')])));c.add(dict(delta={},finish_reason='tool_calls'))
        a,b,d=c.finish();self.assertEqual(a,('do',dict(sentence='volume 30')));self.assertIsInstance(b[1],ValueError);self.assertIsInstance(d[1],ValueError);self.assertEqual(d[0],'do')
        self.assertIsNone(brain.Calls().finish());c=brain.Calls();c.add(dict(delta=dict(tool_calls=[part(0,'do','{}')])))
        with self.assertRaises(ValueError):c.finish()
    def test_bring_it_back_after_the_recycle_bin(self):
        back=[];self.s.remember_undo('the delete',lambda t:back.append(1) or 'It is back.');self.assertEqual(self.pc.ask('undo delete')['message'],'It is back.');self.assertEqual(back,[1])
    def test_no_just_asking_is_no_correction(self):
        for text in ('no just asking','no thanks','no need'):self.assertIsNone(journal.FIX.match(text),text)
        for text in ('no i meant files','no','wrong','but its still running'):self.assertTrue(journal.FIX.match(text),text)

class Laptop(Base):
    def test_the_fans_need_the_card_and_windows(self):
        import device
        with patch.object(device,'fans_known',lambda:True),patch.object(device,'fans',lambda:'Your fans turn at 2,100 rpm.'):
            p=self.pc.ask('how fast are my fans')['pending'];self.assertIn('administrator',p['title']);self.assertEqual(self.pc.confirm(p)['message'],'Your fans turn at 2,100 rpm.')
        self.assertEqual(device.fan_words(dict(getRpm1=0x3408,getRpm2=0x9808,getRpm3=0,getCpuTemp=61)),'Your fans turn at 2,100 and 2,200 rpm. The processor is at 61 °C.');self.assertEqual(device.fan_words({}),'Your fans stand still.');self.assertEqual(device.fan_words(dict(getRpm1='x',getRpm2=-4,getCpuTemp=999)),'Your fans stand still.')
    def test_nexus_steps_aside_for_an_administrator_app(self):
        import panels
        gcc=dict(id='g',hw=5,name='GCC',admin=True);me=dict(id='n',hw=6,name='msedge',title='NEXUS // Command [1]',active=True);left=[]
        with patch.object(panels,'marker','NEXUS // Command [1]'),patch.object(tasks,'apps',lambda:[me,gcc]),patch.object(tasks,'act',lambda *a:tasks.result(False,tasks.ADMIN)),patch.object(panels,'hide',lambda c,leaving=False:left.append(leaving) or True),patch.object(tasks,'focus',lambda hw:None):r=panels.manage(gcc,'focus')
        self.assertTrue(r['ok']);self.assertIn('Ctrl + Alt + N',r['message']);self.assertEqual(left,[True])

class Reach(Base):
    """The desktop page answers what it did."""
    def go(self,*answers,out=None):
        from threading import Thread
        from test_brain import Event
        stop=Event();seen=[]
        def page():
            done=0
            while not stop.wait(.002):
                m=self.s.job
                for u in (m.ui[done:] if m and hasattr(m,'ui') else ()):
                    if m.ui.index(u)<done:continue
                    done+=1;seen.append(u)
                    if u.get('n') is not None:self.s.dispatch('reached',dict(id=m.id,n=u['n'],out=out))
        t=Thread(target=page,daemon=True);t.start()
        try:return self.say('hey do that thing in nexus',*answers,page=dict(PAGE,reach=True)),seen
        finally:stop.set();t.join(1)
    def test_he_hears_what_the_window_shows_now(self):
        r,seen=self.go(('nexus',dict(action='press',value='3')),'[calm] List view.',out=dict(said='Pressed "Tiles or list".',window='Files',text='report.pdf',controls=['1 button: Back']))
        self.assertEqual(seen,[dict(do='press',at=3,n=0)]);self.assertEqual((self.tool()['result'],self.tool()['window_now']['controls']),('Pressed "Tiles or list".',['1 button: Back']))
    def test_a_refused_button_is_a_failure(self):
        r,seen=self.go(('nexus',dict(action='set',value='Keep a log = off')),'[worried] That is yours to change.',out=dict(failed='"Keep a log" is his to change.'));self.assertEqual(r['steps'][0]['state'],'failed')
    def test_bad_values_never_reach_the_page(self):
        for action,value in (('press','the red one'),('folder','C:\\nowhere\\x'),('folder','\\\\evil\\share'),('folder','Desktop/../..')):
            r,seen=self.go(('nexus',dict(action=action,value=value)),'[worried] That did not work.',out={});self.assertEqual(seen,[],value)
    def test_an_old_page_says_so(self):
        self.say('hey do that thing in nexus',('nexus',dict(action='press',value='3')),'[worried] It can not.',page=PAGE);self.assertIn('can not do that',self.tool()['failed'])

class Music(unittest.TestCase):
    def setUp(self):
        self.row=dict(id='1-2-3',pid=7,hw=3,name='vlc',title='halal beats - VLC media player',admin=False);self.on={7};self.sent=[];self.deaf=False
        def order(hw,msg,w,l,*rest):
            self.sent.append(l.value>>16)
            if not self.deaf:self.on={7} if l.value>>16 in (46,11,12) else set()
        for p in (patch.object(tasks,'apps',lambda:[dict(self.row)]),patch.object(actions,'sounding',lambda s=0:set(self.on)),patch.object(control.time,'sleep'),patch.object(control,'powershell',lambda *a:self.windows),patch.object(control,'_resting',(None,0)),
                  patch.object(control.c.windll.user32,'SendMessageTimeoutW',order),patch.object(control,'strike',self.fail)):p.start();self.addCleanup(p.stop)
        self.windows='quiet'
    def test_vlc_is_paused_played_and_skipped(self):
        say=lambda k:control.media_said(k,control.media(k))
        self.assertEqual([say('pause'),say('pause')],['Paused VLC. It is silent now.','Nothing is playing.']);self.assertEqual([say('play'),say('next'),say('previous')],['Playing.','Next song.','Previous song.']);self.assertEqual(self.sent,[47,46,11,12])
    def test_a_player_that_does_not_listen_is_not_called_paused(self):
        self.deaf=True
        with self.assertRaisesRegex(ValueError,'still playing'):control.media('pause')
    def test_other_sound_is_named(self):
        self.row['name']='game';self.assertEqual(control.media_said('pause',control.media('pause')),'No player is on, but I hear game.');self.assertEqual(self.sent,[])

class Faces(unittest.TestCase):
    def test_a_mood_nobody_knows_is_not_shown(self):self.assertEqual(brain.face('[hmm] GCC is alive.'),('','GCC is alive.'));self.assertEqual(brain.face('[1] First'),('','[1] First'))

class Log(Base):
    def lines(self):return journal.rows()
    def test_words_steps_and_cards_are_written(self):
        self.pc.open('GCC','GIGABYTE');self.pc.windows[-1]['admin']=True
        self.say('hey free up that gigabyte thing',('do',dict(sentence='close gcc')),'[happy] Gone.');self.say('volume 30');self.say('but its still running','[worried] Let me look.')
        a,b,c=[r for r in self.lines() if r.get('said')][-3:]
        self.assertEqual((a['how'],a['answer'],a['cards'],b['how']),('mind','Gone.',[dict(title='End GCC as administrator?',answer='pressed')],'rules'));self.assertEqual(a['steps'][0]['title'],'close gcc')
        self.assertIn('he corrected it',journal.report([a,c]));self.assertIn('HIM: volume 30',journal.talk(self.lines()))
    def test_real_use_in_numbers(self):
        ok,bad=dict(title='A',state='done'),dict(title='B',state='failed');row=lambda said,*steps,**k:dict(dict(at='2026-12-30T10:00:00',build='abc1234',how='mind',said=said,steps=list(steps),seconds=4.0,cost=5000,cards=[]),**k)
        text=journal.numbers([row('one',ok),row('two',bad,ok,cards=[1],again=2,sent_back=1),row('three',ok),row('no i meant four',ok),row('five',ok,dict(title='Check what I made',state='failed'))]);line=text.split('\n')[1].split()
        self.assertEqual(line,['abc1234','5','40','2','50','1','0','0.2','2','1','1','4.0','0.50'])
    def test_the_thirty_jobs_are_counted(self):
        self.say('Job 3: volume 30');self.assertEqual(self.pc.level,30)
        self.say('job 4 hey what do you think','[calm] Good.');self.say('wrong')
        self.say('job 4, hey what do you think','[calm] Better.')
        self.say('job 6: end task backup');self.s.dispatch('deny',dict(id=self.s.pending['id']))
        order=('files',dict(action='read',path='Desktop/nothing.txt',text=''));self.say('job 7: hey read that nothing file',order,'[worried] It is not there.')
        self.say('job 31: volume 20');self.say('my job 3 years ago was nice','[calm] Oh.')
        found=[r for r in self.lines() if r.get('job')];self.assertEqual([(r['job'],r['said'][:8]) for r in found],[(3,'volume 3'),(4,'hey what'),(4,'hey what'),(6,'end task'),(7,'hey read')])
        text=journal.jobs(self.lines());self.assertTrue(text.startswith('2 of 30 jobs work, 24 are needed. 1 worked at the first try, 26 are not tried'),text);self.assertIn('BAD  6.',text);self.assertIn('you said: wrong',text)
    def test_keys_are_hidden_and_the_switch_and_delete_work(self):
        key='sk-'+'a1'*20;self.say('please keep this wonderful thing '+key,'[worried] No '+key)
        self.assertNotIn(key,json.dumps(self.lines()));self.assertTrue(self.lines())
        self.s.dispatch('log',dict(clear=True));self.assertEqual(self.lines(),[])
        nyx.DATA.mkdir(exist_ok=True);(nyx.DATA/'preferences.json').write_text('{"log":false}');self.say('volume 30');self.assertEqual(self.lines(),[])
    def test_a_broken_disk_never_breaks_an_answer(self):
        with patch.object(journal.Path,'open',side_effect=OSError):self.assertEqual(self.say('hey my friend how is it','[calm] Good.')['text'],'Good.')
if __name__=='__main__':unittest.main()
