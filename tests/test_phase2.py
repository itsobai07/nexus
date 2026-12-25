import json,os,tempfile,threading,time,unittest
from cards import always_ask
from pathlib import Path
from unittest.mock import patch
import assistant_tools,catalog,file_requests,launching,nyx,operations,organizer,server,tasks

def step(action,target=''):return dict(action=action,target=target)

def finish(session):
    deadline=time.monotonic()+5
    while not session.plan.read()['done'] and time.monotonic()<deadline:time.sleep(.01)
    result=session.plan.read()
    assert result['done'],result
    return result['steps']

class LocalTests(unittest.TestCase):
    def setUp(self):
        always_ask(self)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        for obj,name,value in [(operations,'HOME',self.home),(nyx,'DATA',self.home/'data'),(organizer,'SAMPLE',self.home/'sample'/'Downloads'),
                               # Four searched places here, so duplicates and limits can be tested.
                               (file_requests,'places',lambda home:[organizer.SAMPLE]+[home/f for f in file_requests.LOCATIONS.values()])]:
            p=patch.object(obj,name,value)
            p.start()
            self.addCleanup(p.stop)
        organizer.SAMPLE.mkdir(parents=True)
        self.session=server.Session()

    def test_remember_and_recall_after_restart(self):
        with patch('models.Job',side_effect=AssertionError('cloud')),patch('actions.launch',side_effect=AssertionError('launch')):
            def ask(text,**extra):
                return self.session.dispatch('command',dict(value=text,tab='main',route='flash',**extra))
            phrase='NYX, please remember that my project uses Raspberry Pi and then open Chrome'
            p=ask(phrase)['pending']
            self.assertFalse(nyx.memory({}))
            self.session.dispatch('cancel',{})
            with self.assertRaises(ValueError):self.session.dispatch('confirm',dict(id=p['id'],tab='main'))
            self.assertFalse(nyx.memory({}))
            p=ask(phrase)['pending']
            self.session.dispatch('confirm',dict(id=p['id'],tab='main'))
            self.assertEqual(len(finish(self.session)),1)
            self.assertEqual(nyx.memory({})['facts'],['my project uses Raspberry Pi and then open Chrome'])
            self.session=server.Session()
            result=ask('what do you remember about Raspberry Pi?')
            self.assertTrue(result['private'])
            self.assertIn('open Chrome',result['message'])
            self.assertNotIn('Chrome',ask('what do you remember about biology?')['message'])
            self.assertNotIn('pending',ask('remember that my password is 123456'))
            self.assertNotIn('pending',ask('remember that this is private',talkOnly=True))
            nyx.memory(dict(save={}))
            self.assertNotIn('Chrome',ask('what do you remember?')['message'])

    def test_flash_plan_review_once(self):
        tool=assistant_tools.ToolStream()
        args=json.dumps(dict(steps=[step('new_file','practice.py'),step('find_file','practice'),step('save_note','Try the new file')]))
        tool.add(dict(delta=dict(tool_calls=[dict(index=0,function=dict(name='run_plan',arguments=args[:15]))])))
        tool.add(dict(delta=dict(tool_calls=[dict(index=0,function=dict(arguments=args[15:]))]),finish_reason='tool_calls'))
        name,values=tool.finish()
        pending=self.session.run_tool(name,values,{},0,'test')['pending']
        path=self.home/'Documents'/'NEXUS'/'practice.py'
        self.assertFalse(path.exists())
        self.assertIn('practice.py',pending['preview'])
        self.session.dispatch('confirm',pending)
        rows=finish(self.session)
        self.assertEqual([r['state'] for r in rows],['done']*3)
        self.assertIn('practice.py',rows[1]['detail'])
        self.assertIn('Try the new file',nyx.memory({})['facts'])
        with self.assertRaises(ValueError):self.session.dispatch('confirm',pending)

    def test_validation(self):
        for bad in ([],[step('stats')]*9,[step('shell','whoami')],[step('open_url','file:///test')],
                    [step('volume','-5')],[step('new_file','../x.py')],[step('new_file','CON.txt')],
                    [step('save_note','password=abc')],[step('stats','extra')],[step('sample_downloads'),step('stats')],
                    [dict(action='stats',target='',move='oops')]):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                assistant_tools.validate('run_plan',dict(steps=bad))

    def test_existing_file_stops_plan(self):
        folder=self.home/'Documents'/'NEXUS'
        folder.mkdir(parents=True)
        path=folder/'a.txt'
        path.write_text('existing')
        run=operations.Run(operations.prepare([step('new_file','a.txt'),step('save_note','do not run')]))
        run.work()
        self.assertEqual([r['state'] for r in run.read()['steps']],['failed','skipped'])
        self.assertEqual(path.read_text(),'existing')
        self.assertFalse(nyx.memory({}))

    def test_cancel_before_approval_and_during_run(self):
        pending=self.session.dispatch('command',dict(value='Open Notepad then check RAM'))['pending']
        self.session.emergency_stop()
        with self.assertRaises(ValueError):self.session.dispatch('confirm',pending)
        run=self.session.plan=operations.Run([step('stats'),step('memory')])
        def first(s,stop):
            self.session.emergency_stop()
            return 'First action finished'
        with patch('operations.execute',side_effect=first) as execute:run.work()
        self.assertEqual(execute.call_count,1)
        self.assertEqual(run.read()['steps'][1]['state'],'skipped')

    def run_with_message(self,message,**extra):
        """Start three steps, send one message during the first, then let them finish."""
        entered,release=threading.Event(),threading.Event()
        def work(step,cancelled):
            entered.set()
            release.wait(3)
            return 'ok'
        s=server.Session()
        rows=[tasks.window_row(n,1,n,name,name,'W',1) for n,name in enumerate(('chrome','notepad','code'),1)]
        with patch('operations.execute',side_effect=work),patch('tasks.apps',return_value=rows),patch('models.Job') as job:
            job.return_value.id='j'
            ask=lambda text,**kw:s.dispatch('command',dict(value=text,tab='a',route='flash',**kw))
            p=ask('minimize chrome and minimize notepad and minimize code')['pending']
            s.dispatch('confirm',dict(id=p['id'],tab='a'))
            self.assertTrue(entered.wait(2))
            reply=s.dispatch('cancel',extra) if extra else ask(message)
            release.set()
            end=time.monotonic()+3
            while not s.plan.read()['done'] and time.monotonic()<end:time.sleep(.01)
            return [r['state'] for r in s.plan.read()['steps']],reply

    def test_question_keeps_the_plan(self):
        for text in ('what time is it','hi','tell me about black holes'):
            with self.subTest(text=text):self.assertEqual(self.run_with_message(text)[0],['done']*3)
        self.assertEqual(self.run_with_message('',startingMic=True)[0],['done']*3)

    def test_every_way_of_saying_stop_ends_the_plan(self):
        for text in ('Stop','cancel','NYX, stop','please stop it now','stop the task','no wait, cancel that','abort','\u062a\u0648\u0642\u0641'):
            with self.subTest(text=text):self.assertEqual(self.run_with_message(text)[0],['done','skipped','skipped'])
        self.assertEqual(self.run_with_message('',fresh=True)[0],['done','skipped','skipped'])

    def test_second_plan_waits_for_the_first(self):
        states,reply=self.run_with_message('minimize code and minimize chrome')
        self.assertEqual(states,['done']*3)
        self.assertNotIn('pending',reply)
        self.assertEqual(reply['message'],'A task is still running. Press Stop, or wait for it to finish.')

    def test_window_identity_and_explorer(self):
        a,b=tasks.group_windows([tasks.window_row(89,2,h,'explorer','Folder '+str(h),'CabinetWClass',123) for h in (11,12)])
        self.assertNotEqual(a['id'],b['id'])
        self.assertTrue(a['canClose'] and b['canArrange'])
        self.assertFalse(a['end'] or b['end'])
        self.assertFalse(tasks.window_row(89,2,10,'explorer','Desktop','Progman',12)['canClose'])
        with patch('tasks.apps',return_value=[a,b]) as apps,patch('tasks.act') as act:
            pending=self.session.review('close',b['id'],self.session.version)['pending']
            self.assertIn('Folder 12',pending['title'])
            apps.return_value=[a]
            with self.assertRaises(ValueError):self.session.dispatch('confirm',pending)
            act.assert_not_called()
        group=tasks.group_windows([tasks.window_row(32,3,h,'editor','tab','Editor',10) for h in (1,2)])
        self.assertFalse(any(w['end'] for w in group))

    def test_catalog_review(self):
        a=catalog.Entry('Visual Studio Code','Start','VSCode')
        b=catalog.Entry(a.name,'Desktop','code.lnk')
        with patch('catalog.inventory',return_value={a.key:a,b.key:b}),patch('catalog.launch') as launch:
            launch.return_value=launching.Outcome('Visual Studio Code is open.',True)
            self.assertEqual(catalog.find('VS Code').launchers,(a,b))
            catalog.alias(b.key,'my editor')
            self.assertEqual(catalog.find('my editor').launchers,(b,a))
            pending=self.session.dispatch('command',dict(value='Can you open VS Code for me?'))['pending']
            self.assertEqual(pending['title'],'Open Visual Studio Code?')
            launch.assert_not_called()
            self.session.dispatch('confirm',pending)
            self.assertEqual(launch.call_args.args[0],a)

    def test_no_implicit_actions(self):
        for text in ['do not open chrome then check ram','how do I organize my downloads','you opened settings not gcc']:
            self.assertIsNone(operations.parse(text))
        with patch('organizer.propose') as scan,patch('models.Job'):
            self.session.dispatch('command',dict(value='Organize sample downloads',talkOnly=True,route='flash'))
            scan.assert_not_called()
        self.assertEqual(operations.parse('save note read and then check RAM'),[step('save_note','read and then check RAM')])

    def test_sample_preview_is_private_and_read_only(self):
        root=organizer.SAMPLE
        (root/'test.py').write_text('sample')
        with patch('models.Job') as cloud:
            p=self.session.dispatch('command',dict(value='Organize sample downloads',route='flash'))['pending']
            cloud.assert_not_called()
        self.assertIn(str(root),p['preview'])
        self.assertIn('SAMPLE',p['title'])
        self.assertFalse((root/'Programming').exists())
        self.session.dispatch('cancel',{})
        with self.assertRaises(ValueError):self.session.dispatch('confirm',p)
        self.assertTrue((root/'test.py').is_file())

    @unittest.skipUnless(os.name=='nt','Windows rename semantics')
    def test_full_goal(self):
        root=self.home/'Downloads'
        root.mkdir()
        for name in ['Math Lecture 4.pdf','app.cpp','notes.md','shopping.txt']:
            (root/name).write_text(name)
        (root/'Programming').mkdir()
        (root/'Programming'/'app.cpp').write_text('old')
        q='NYX, organize my Downloads folder, separate university documents from programming projects and show me what you found.'
        p=self.session.dispatch('command',dict(value=q,route='flash'))['pending']
        self.assertIn('REAL',p['title'])
        self.assertIn('app (2).cpp',p['preview'])
        self.session.dispatch('confirm',p)
        self.assertEqual([r['state'] for r in finish(self.session)],['done','done'])
        self.assertEqual((root/'Programming'/'app.cpp').read_text(),'old')
        self.assertEqual((root/'Programming'/'app (2).cpp').read_text(),'app.cpp')
        self.assertEqual((root/'University'/'Math Lecture 4.pdf').read_text(),'Math Lecture 4.pdf')
        self.assertTrue((root/'notes.md').exists())
        self.assertTrue(self.session.dispatch('command',dict(value=q))['private'])

    @unittest.skipUnless(os.name=='nt','Windows rename semantics')
    def test_conflict_after_review(self):
        root=organizer.SAMPLE
        for name in ('app.cpp','next.cpp'):(root/name).write_text(name)
        p=self.session.dispatch('command',dict(value='Organize sample downloads'))['pending']
        (root/'Programming').mkdir()
        (root/'Programming'/'app.cpp').write_text('keep this')
        self.session.dispatch('confirm',p)
        rows=finish(self.session)
        self.assertEqual([r['state'] for r in rows],['failed','skipped'])
        self.assertEqual((root/'Programming'/'app.cpp').read_text(),'keep this')
        self.assertTrue((root/'app.cpp').exists())

    @unittest.skipUnless(os.name=='nt','Windows rename semantics')
    def test_transient_lock_retry(self):
        root=organizer.SAMPLE
        (root/'app.cpp').write_text('test')
        prepared=operations.prepare([step('sample_downloads')])[0]
        rename=os.rename
        def once(src,dest):
            if move.call_count>1:return rename(src,dest)
            err=PermissionError()
            err.winerror=32
            raise err
        with patch('organizer.os.rename',side_effect=once) as move:
            self.assertIn('after retry',operations.execute(prepared,lambda:False))
        self.assertEqual(move.call_count,2)

    @unittest.skipUnless(os.name=='nt','Windows rename semantics')
    def test_file_changed_after_review(self):
        root=organizer.SAMPLE
        path=root/'app.cpp'
        path.write_text('a')
        prepared=operations.prepare([step('sample_downloads')])[0]
        path.write_text('changed!')
        with self.assertRaisesRegex(ValueError,'Source changed'):
            operations.execute(prepared,lambda:False)
        self.assertTrue(path.exists())

    def request(self,text,tab='main'):
        return self.session.dispatch('command',dict(value=text,tab=tab,route='flash'))

    def approve(self,pending):
        self.session.dispatch('confirm',dict(id=pending['id']))
        finish(self.session)
        return self.session.plan.read()

    @unittest.skipUnless(os.name=='nt','Windows rename semantics')
    def test_organize_remove_undo(self):
        root=organizer.SAMPLE
        filename='UNI Physics Lecture 01.md'
        (root/filename).write_text('lecture')
        (root/'another.py').write_text('source')
        with patch('models.Job') as cloud:
            preview=self.request('orgnize sample downloads')['pending']
            self.assertEqual(preview['details']['button'],'Move 2 files')
            self.assertEqual(len(preview['details']['rows']),2)
            self.assertIn('Verified',self.approve(preview)['outcome'])
            self.assertIn('Several',self.request('delete it')['message'])
            question='delete the UNI Physics Lecture 01.md you just organized'
            p=self.request(question)['pending']
            self.assertEqual(p['details']['rows'][0]['value'],filename)
            self.session.dispatch('cancel',{})
            original=root/'University'/filename
            self.assertTrue(original.exists())
            p=self.request(question)['pending']
            self.assertIn('NYX Trash',self.approve(p)['outcome'])
            self.assertFalse(original.exists())
            self.assertEqual((original.parent/'NYX Trash'/filename).read_text(),'lecture')
            self.assertIn('No recent',self.request('undo delete','another')['message'])
            self.approve(self.request('find file absent.txt')['pending'])
            self.assertIn('Restored',self.approve(self.request('undo delete')['pending'])['outcome'])
            self.assertEqual(original.read_text(),'lecture')
            cloud.assert_not_called()

    def test_delete_context_and_replacement(self):
        base=self.home/'Documents'
        base.mkdir()
        item=base/'lecture.md'
        item.write_text('first')
        report=self.approve(self.request('find file lecture.md')['pending'])
        self.assertIn('Found 1 matching file',report['outcome'])
        self.assertNotIn('pending',self.request('delete it','other'))
        p=self.request('delete it')['pending']
        item.write_text('changed after approval preview')
        report=self.approve(p)
        self.assertEqual(report['steps'][0]['state'],'failed')
        self.assertTrue(item.exists())
        self.assertNotIn('pending',self.request('delete it'))

    def test_project_is_protected(self):
        root=self.home/'Desktop'/'Example'
        (root/'build').mkdir(parents=True)
        (root/'source.py').write_text('sample')
        with patch('models.Job') as cloud:
            result=self.request('Orgnize the Example folder found on Desktop')
            self.assertIn('software project',result['message'])
            self.assertIn('No files moved',result['message'])
            self.assertNotIn('pending',result)
            self.assertTrue((root/'source.py').is_file())
            cloud.assert_not_called()

    @unittest.skipUnless(os.name=='nt','Windows rename semantics')
    def test_named_folder(self):
        folder=self.home/'Desktop'/'My Papers'
        folder.mkdir(parents=True)
        (folder/'Math Lecture.md').write_text('a')
        p=self.request('please organize the My Papers folder on my desktop')['pending']
        self.assertEqual(p['details']['folder'],str(folder))
        self.assertEqual(p['details']['button'],'Move 1 file')
        self.assertIn('University',self.approve(p)['outcome'])
        self.assertTrue((folder/'University'/'Math Lecture.md').is_file())

    def test_boundaries_and_no_false_success(self):
        for name in ('Desktop/..','Desktop/../Private','C:/test','Desktop/NYX Trash','Desktop/a:b','Desktop/.git'):
            with self.assertRaises(ValueError):operations.prepare([step('organize_folder',name)])
        for text in ('Organize the receipts folder','delete it','delete ../test.md'):
            with patch('models.Job') as cloud:
                self.assertNotIn('pending',self.request(text))
                cloud.assert_not_called()
        for q in ('Please organize the archives folder','delete the document'):
            r=self.session.run_tool('run_plan',dict(steps=[step('find_file','test')]),{'text':q},self.session.version,'main')
            self.assertNotIn('pending',r)
        result=self.approve(self.request('find file nothinghere.txt')['pending'])
        self.assertIn('No matches',result['outcome'])

    def test_sample_description_or_path_without_previous_plan(self):
        path=organizer.SAMPLE/'notes.md'
        path.write_text('sample')
        duplicate=self.home/'Downloads'/'notes.md'
        duplicate.parent.mkdir()
        duplicate.write_text('real')
        with patch('models.Job') as cloud,patch('actions.perform') as app:
            for goal in ['can you delete the file named notes.md in the Downloads folder in the test-sandbox folder',
                         'delete this '+str(path),f'Delete the file "{path}"','delete notes.md from sample Downloads',
                         'remove notes.md in the test-sandbox folder']:
                with self.subTest(goal=goal):
                    p=self.request(goal)['pending']
                    self.assertEqual(p['details']['rows'][1]['value'],str(path.parent))
                    self.session.dispatch('cancel',{})
            self.assertEqual(self.request('find file first')['private'],True)
            self.assertNotIn('pending',self.request('delete this'))
            p=self.request(str(path))['pending']
            self.assertEqual(p['details']['rows'][0]['value'],path.name)
            self.session.dispatch('cancel',{})
            self.assertEqual(path.read_text(),'sample')
            self.assertEqual(duplicate.read_text(),'real')
            self.assertEqual(self.request(str(path))['pending']['details']['button'],'Search files')
            cloud.assert_not_called()
            app.assert_not_called()

    def test_duplicates_and_truncated_search(self):
        target=organizer.SAMPLE/'notes.md'
        target.write_text('a')
        for i in range(14):
            folder=self.home/'Documents'/str(i)
            folder.mkdir(parents=True)
            (folder/'notes.md').write_text('b')
            (folder/'othernotes.md').write_text('c')
        with patch('models.Job') as cloud:
            p=self.request('Find notes.md')['pending']
            r=self.approve(p)
            self.assertIn('More than 12',r['outcome'])
            paths=r['steps'][0]['paths']
            self.assertEqual(paths[0],str(target))
            self.assertEqual(len(paths),12)
            self.assertTrue(all(Path(p).name=='notes.md' for p in paths))
            for q in ('delete this','notes.md','delete notes.md','delete the notes.md file you just orgnized'):
                result=self.request(q)
                self.assertNotIn('pending',result)
                self.assertEqual([item['path'] for item in result['choices']],paths)
            p=self.request('2')['pending']
            self.assertEqual(p['details']['rows'][1]['value'],str(Path(paths[1]).parent))
            self.session.dispatch('cancel',{})
            choice=self.request('delete it')['choices'][0]
            p=self.session.dispatch('command',dict(kind='choose_file',value=choice['id'],tab='main'))['pending']
            self.assertEqual(p['details']['rows'][1]['value'],str(target.parent))
            self.session.dispatch('cancel',{})
            self.assertTrue(target.exists())
            cloud.assert_not_called()

    def test_result_buttons_recheck_identity_and_tab(self):
        path=organizer.SAMPLE/'notes.md'
        path.write_text('original')
        r=self.approve(self.request('notes.md')['pending'])
        selector=dict(kind='review_match',value=dict(plan=r['id'],step=0,index=0))
        with self.assertRaises(ValueError):self.session.dispatch('command',dict(selector,tab='other'))
        p=self.session.dispatch('command',dict(selector,tab='main'))['pending']
        self.assertEqual(p['details']['button'],'Move to NYX Trash')
        self.session.dispatch('cancel',{})
        path.write_text('modified since search')
        with self.assertRaises(ValueError):self.session.dispatch('command',dict(selector,tab='main'))
        self.assertTrue(path.exists())

    def test_path_guards_and_follow_up_expiry(self):
        root=organizer.SAMPLE
        (root/'notes.md').write_text('sample')
        (root/'NYX Trash').mkdir()
        (root/'NYX Trash'/'notes.md').write_text('old')
        outside=self.home/'other.md'
        outside.write_text('outside')
        for path in (outside,root/'..'/'Downloads'/'notes.md',root/'NYX Trash'/'notes.md',
                     str(root/'notes.md')+':stream',r'\\host\share\notes.md',r'\\?\C:\test.txt'):
            with self.subTest(path=path):
                self.assertNotIn('pending',self.request('delete this '+str(path)))
        self.request('delete this')
        self.session.dispatch('cancel',dict(fresh=True))
        self.assertEqual(self.request('notes.md')['pending']['details']['button'],'Search files')
        self.assertTrue(outside.exists())

    def test_find_named_file_then_contextual_correction(self):
        path=organizer.SAMPLE/'notes.md'
        path.write_text('fixture')
        with patch('models.Job') as cloud,patch('actions.browser_search') as web:
            typo=self.request('find a file named notes.mf')['pending']
            self.assertEqual(typo['details']['rows'],[dict(label='Exact filename',value='notes.mf')])
            self.assertIn('Did you mean notes.md?',self.approve(typo)['outcome'])
            why=self.request('how ?')
            self.assertTrue(why['private'])
            self.assertIn('exact filename "notes.mf"',why['message'])
            self.assertIn('notes.md',why['message'])
            correction=self.request('I meant .md')['pending']
            self.assertEqual(correction['details']['rows'][0]['value'],'notes.md')
            self.assertIn(str(path),self.approve(correction)['outcome'])
            self.assertIn('notes.md',self.request('how?')['message'])
            self.assertIn(str(path),self.request('where did you find it?')['message'])
            self.assertEqual(str(path),self.request('the one in the test-sandbox')['message'])
            self.assertEqual(self.request('find it again')['pending']['details']['rows'][0]['value'],'notes.md')
            cloud.assert_not_called()
            web.assert_not_called()

    def test_file_requests_extract_the_target(self):
        for query,target in [
            ('find a file named notes.md','notes.md'),
            ('NYX, could you locate the document called "Lecture notes.md" for me?', 'Lecture notes.md'),
            ('search for a file named notes.md','notes.md'),
            ('please look for my file titled notes.md','notes.md'),
            ('find a file named notes','notes'),
            ('find the notes.md file','notes.md'),
            ('find file "a file named notes.md"','a file named notes.md')]:
            with self.subTest(query=query),patch('models.Job') as cloud,patch('actions.browser_search') as web:
                p=self.request(query)['pending']
                self.assertEqual(p['details']['rows'][0]['value'],target)
                self.assertEqual(p['details']['rows'][0]['label'],'Exact filename' if '.' in target else 'Name contains')
                cloud.assert_not_called()
                web.assert_not_called()
        steps=operations.parse('find a file named notes.md then check ram')
        self.assertEqual(steps,[step('find_file','notes.md'),step('memory')])

    def test_followup_private_and_limited_to_search(self):
        (organizer.SAMPLE/'notes.md').write_text('sample')
        with patch('models.Job') as cloud:
            self.approve(self.request('find a file named notes.mf')['pending'])
            self.assertEqual(self.request('yes')['pending']['details']['rows'][0]['value'],'notes.md')
            cloud.assert_not_called()
            self.approve(self.request('find a file named notes.md')['pending'])
            self.request('how?',tab='different')
            self.assertTrue(cloud.called)
            self.assertNotIn('notes.md',str(cloud.call_args))
            self.approve(self.request('find notes.md')['pending'])
            self.request('Hi')
            self.assertNotIn('message',self.request('how?'))

    def test_distinguish_search_conversation_and_browser(self):
        import file_requests
        for q in ('How do I find a file named notes.md?', 'find a solution to my homework',
                  "I can't find notes.md", 'find notes.md on Google','do not find a file named notes.md'):
            self.assertIsNone(file_requests.find_command(q))
        with patch('actions.browser_search',return_value='sent') as browser:
            self.request('Search Google for notes.md')
            browser.assert_called_once_with('Chrome','google','notes.md')
        self.assertNotIn('pending',self.request('find the file I downloaded yesterday'))

    def test_desktop_folder_not_browser_or_matching_files(self):
        folder=self.home/'Desktop'/'rsatool'
        folder.mkdir(parents=True)
        (folder/'rsatool.txt').write_text('test')
        (self.home/'Downloads'/'rsa-tool').mkdir(parents=True)
        with patch('models.Job') as cloud,patch('actions.browser_search') as web:
            for query in ['search for my rsa tool folder its probably on the Desktop',
                          'find for my rsa tool folder its probably on the Desktop',
                          'find for my rsatool folder its probably on the Desktop',
                          "find the RSA_Tool folder, it's probably on my desktop"]:
                p=self.request(query)['pending']
                self.assertEqual(p['details']['button'],'Search folders')
                self.assertEqual(p['details']['rows'][1]['value'],'Desktop')
                result=self.approve(p)
                self.assertEqual(result['steps'][0]['paths'],[str(folder)])
                self.assertEqual(result['steps'][0]['action'],'find_folder')
            with patch('os.startfile',create=True) as start:
                self.request('open it')
                start.assert_called_once_with(str(folder))
            cloud.assert_not_called()
            web.assert_not_called()

    def test_folder_context_and_direct_path(self):
        folder=self.home/'Desktop'/'rsatool'
        (folder/'build').mkdir(parents=True)
        (folder/'source.py').write_text('unchanged')
        with patch('models.Job') as cloud:
            for q in [f'can you please organize this folder "{folder}"','organize this folder named rsatool']:
                reply=self.request(q)
                self.assertIn('software project',reply['message'])
                self.assertIn(str(folder),reply['message'])
            self.approve(self.request('find my rsa tool folder on desktop')['pending'])
            self.assertIn('software project',self.request('organize this folder')['message'])
            self.approve(self.request('find my rsa tool folder on desktop')['pending'])
            self.assertIn('software project',self.request('organize the first one')['message'])
            self.assertEqual((folder/'source.py').read_text(),'unchanged')
            cloud.assert_not_called()

    def test_organize_from_search_exact_and_ambiguous(self):
        folder=self.home/'Desktop'/'Classes'/'My Notes'
        folder.mkdir(parents=True)
        doc=folder/'Math Lecture.md'
        doc.write_text('lecture')
        self.approve(self.request('find the my notes folder on desktop')['pending'])
        p=self.request('organize it')['pending']
        self.assertEqual(p['details']['folder'],str(folder))
        self.session.dispatch('cancel',{})
        other=self.home/'Documents'/'My_Notes'
        other.mkdir(parents=True)
        reply=self.request('organize this folder named My Notes')
        self.assertNotIn('pending',reply)
        self.assertIn(str(other),reply['message'])
        self.assertEqual(self.request(f'Organize this folder "{folder}"')['pending']['details']['folder'],str(folder))
        self.assertTrue(doc.exists())

    def test_first_one_uses_the_visible_order_with_approval(self):
        sample=organizer.SAMPLE/'notes.md'
        sample.write_text('a')
        folder=self.home/'Desktop'
        folder.mkdir()
        other=folder/'notes.md'
        other.write_text('b')
        with patch('models.Job') as cloud:
            rows=self.approve(self.request('find the notes.md file')['pending'])['steps'][0]
            p=self.request('its the first one delete it please')['pending']
            self.assertEqual(p['details']['rows'][1]['value'],str(Path(rows['paths'][0]).parent))
            self.assertTrue(sample.exists())
            self.session.dispatch('cancel',{})
            self.approve(self.request('find notes.md')['pending'])
            self.assertNotIn('pending',self.request('delete the 3rd one'))
            self.approve(self.request('find notes.md')['pending'])
            p=self.request('delete the second one')['pending']
            self.assertEqual(p['details']['rows'][1]['value'],str(folder))
            other.write_text('different')
            self.assertEqual(self.approve(p)['steps'][0]['state'],'failed')
            self.assertTrue(other.exists())
            cloud.assert_not_called()

    def test_folder_results_never_go_to_trash(self):
        folder=self.home/'Desktop'/'New_Folder'
        folder.mkdir(parents=True)
        result=self.approve(self.request('search for my new folder folder on desktop')['pending'])
        self.assertNotIn('pending',self.request('delete the first one'))
        with self.assertRaises(ValueError):
            self.session.dispatch('command',dict(tab='main',kind='review_match',value=dict(plan=result['id'],step=0,index=0)))
        self.assertTrue(folder.exists())
