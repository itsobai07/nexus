"""Repeatable end-to-end commands through the real session with isolated boundaries."""
import tempfile
from cards import always_ask
import unittest
from pathlib import Path
from types import SimpleNamespace
from threading import Event
from unittest.mock import patch
import actions,catalog,file_requests,models,nyx,operations,organizer,server,tasks


class IsolatedSession(unittest.TestCase):
    def setUp(self):
        always_ask(self)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)
        self.home=home
        self.session=server.Session()
        def replace(obj,key,value):
            mock=patch.object(obj,key,value)
            mock.start()
            self.addCleanup(mock.stop)
        replace(operations,'HOME',home)
        replace(organizer,'SAMPLE',home/'test-sandbox'/'Downloads')
        replace(nyx,'DATA',home/'prefs')
        organizer.SAMPLE.mkdir(parents=True)
        # Four searched places here, so duplicates can be tested.
        replace(file_requests,'places',lambda home:[organizer.SAMPLE]+[home/f for f in file_requests.LOCATIONS.values()])
        for name in ('Desktop','Documents','Downloads'):
            (home/name).mkdir()
        self.events=[]
        def record(tag):
            def fn(*args):
                self.events.append((tag,*args))
                return 'simulated'
            return fn
        def job(data,cloud):
            self.events.append(('chat',data.get('talkOnly')))
            return SimpleNamespace(id='fixture',stop=Event(),value=data)
        replace(models,'Job',job)
        replace(actions,'perform',record('device'))
        replace(actions,'browser_search',record('web'))
        replace(tasks,'apps',lambda:[])
        replace(catalog,'inventory',lambda refresh=False:{})
        replace(nyx,'key',lambda *a:'')
        def forbidden(*a,**kw):
            self.fail('Unexpected external effect')
        for target in ('subprocess.Popen','os.startfile','socket.create_connection','tasks.act','actions.windows_volume'):
            guard=patch(target,side_effect=forbidden,create=True)
            guard.start()
            self.addCleanup(guard.stop)

    def ask(self,q,**options):
        return self.session.dispatch('command',dict(value=q,route='flash',tab=options.pop('tab','matrix'),**options))


class CommandMatrix(IsolatedSession):
    def test_conversation_does_not_offer_actions(self):
        reply=self.ask(self.query)
        self.assertIn('job',reply)
        self.assertEqual(self.events,[('chat',True)])

    def test_explicit_commands(self):
        self.ask(self.query)
        self.assertEqual(self.events,[('device','launch',self.expected)])

    def test_volume(self):
        result=self.ask(self.query)
        self.assertEqual(result['pending']['kind'],'volume')
        self.assertIn(str(self.expected)+'%',result['pending']['title'])
        self.assertFalse(self.events)

    def test_private_search(self):
        r=self.ask(self.query)
        self.assertFalse(self.events)
        self.assertEqual(r['pending']['details']['rows'][0]['value'],self.expected)
        self.assertEqual(r['pending']['details']['scope'],'Read only')

    def test_search_site(self):
        self.ask(self.query)
        self.assertEqual(self.events,[('web',*self.expected)])

    def test_sequence(self):
        response=self.ask(self.query)
        self.assertEqual(self.events,[])
        details=response['pending']['details']['rows']
        actual=[(r['label'],r['value']) for r in details]
        self.assertEqual(actual,self.expected)

    def test_no_partial_actions(self):
        r=self.ask(self.query)
        self.assertNotIn('pending',r)
        self.assertEqual(self.events,[])
        self.assertIn('message',r)

    def test_safe_mode(self):
        result=self.ask(self.query,talkOnly=True)
        self.assertNotIn('pending',result)
        self.assertTrue(all(e==('chat',True) for e in self.events))

    def test_cancelled_approval(self):
        p=self.ask(self.query)['pending']
        self.session.emergency_stop()
        with self.assertRaises(ValueError):self.session.dispatch('confirm',p)
        self.assertFalse(self.events)

    def test_untrusted_tool_mismatch(self):
        name,args=self.expected
        result=self.session.run_tool(name,args,{'text':self.query},self.session.version,'matrix')
        self.assertFalse(self.events)
        self.assertNotIn('pending',result)
        self.assertIn('message',result)


# Generate named tests so an individual broken phrase can be rerun with unittest -k.
def add_cases(method,cases):
    check=getattr(CommandMatrix,method)
    delattr(CommandMatrix,method)
    for i,(phrase,expected) in enumerate(cases,1):
        def run(self,q=phrase,want=expected,fn=check):
            self.query=q
            self.expected=want
            with self.subTest(command=q):fn(self)
        setattr(CommandMatrix,f'{method}_{i:03}',run)

APPS={'Google Chrome':'Chrome','Notepad':'Notepad','Kali Linux':'Kali','Gigabyte Control Center':'GCC',
      'Task Manager':'Task Manager','Windows Settings':'Settings','Edge':'Edge','File Explorer':'Files'}
add_cases('test_explicit_commands',[
    (fmt.format(app),label) for app,label in APPS.items() for fmt in (
        'Open {}','Hey NYX, could you please open {} for me?','I want you to launch {}.',
        'Hi, Nex, open {}.','Open {0}! Open {0}!')])
add_cases('test_conversation_does_not_offer_actions',[
    (fmt.format(app),None) for app in ('Chrome','Kali','Notepad') for fmt in (
        "Don't open {}.",'Please do not launch {}.','How do I open {}?','Can you explain how to open {}?',
        'I cannot open {}. Can you help?','Why did you open {}?','What happens if I say open {}?',
        'Can you please explain how to open {}?',
        'If I say "open {}", what happens?','Open {}. Do not open it.','Why is {} not opening?')])
add_cases('test_volume',[(fmt.format(n),n) for n in (0,9,50,100) for fmt in (
    'volume {}','set volume to {}%', 'please set the volume to {} percent','NYX, turn volume to {} percent',
    'Could you set my volume to {}%?')])
add_cases('test_private_search',[
    ('find a file named notes.md','notes.md'),('search for notes.md','notes.md'),
    ('search for notes.md in the test sandbox','notes.md in test sandbox'),
    ('search for notes.md on my laptop','notes.md'),('search for my file notes.md in Downloads','notes.md in Downloads'),
    ('search my desktop for notes.md','notes.md in Desktop'),('find notes.md and tell me where it is','notes.md'),
    ('find the folder called Travel Plans in Documents','Travel Plans'),
    ('search for my tax folder on my pc','tax'),('search for a folder on my Desktop named photos','photos'),
    ('search for my family photos on my desktop','family photos in desktop'),
    ('search for the file named "Lecture 01.pdf"','Lecture 01.pdf')])
add_cases('test_search_site',[
    ('search for rock and roll',('Chrome','google','rock and roll')),
    ('open Chrome and search YouTube for guitar lessons',('Chrome','youtube','guitar lessons')),
    ('search for how to find a folder on Windows',('Chrome','google','how to find a folder on Windows')),
    ('search Google for notes.md',('Chrome','google','notes.md')),
    ('Open Edge and search for bread and butter',('Edge','google','bread and butter'))])
add_cases('test_sequence',[
    ('Open Chrome then open Notepad',[('Open app','Chrome'),('Open app','Notepad')]),
    ('Can you please open Chrome and Notepad?',[('Open app','Chrome'),('Open app','Notepad')]),
    ('Open Chrome, open Notepad, then check RAM',[('Open app','Chrome'),('Open app','Notepad'),('Memory usage','')]),
    ('Open GCC then minimize it',[('Open app','GCC'),('Minimize','GCC')]),
    ('Search for weather and set volume to 45',[('Google search','weather'),('Set volume','45')]),
    ('Open Chrome and search YouTube for study music then set volume to 30',[('YouTube search','study music'),('Set volume','30')]),
    ('search for a file named notes.md then show system stats',[('Find files','notes.md'),('System vitals','')]),
    ('Open Edge and search YouTube for music then minimize it',[('YouTube search in Edge','music'),('Minimize','Edge')]),
    ('Open Chrome then open Notepad then focus it',[('Open app','Chrome'),('Open app','Notepad'),('Focus window','Notepad')]),
    ('Show system stats then open Chrome',[('System vitals',''),('Open app','Chrome')]),
    ('Open Notepad then set the volume to 30 percent',[('Open app','Notepad'),('Set volume','30')])])
add_cases('test_no_partial_actions',[(x,None) for x in (
    'find a file named notes.md and open it','volume 200','set volume to -1','volume 101%', 'set the volume to 900 percent',
    'open chrome and search for my notes.md file on Desktop','search for homework then delete it',
    'search for a file then send it','search for a file named notes.md then delete it',
    'open Chrome and search for YouTube and close Notepad','open Chrome and then stop',
    'search for a folder on my desktop','search for weather and buy it','search for news then lock Windows',
    'search for today then set volume to 123','search for music then close Chrome')])
add_cases('test_safe_mode',[(q,None) for q in (
    'open Chrome','please open Edge','open it','show system stats','search for weather',
    'open Chrome and search YouTube for football','find a file called notes.md','delete the first one',
    'organize sample downloads','search for my school folder on Desktop','set volume to 39',
    'close Notepad','find notes.md then open Chrome')])
add_cases('test_cancelled_approval',[(q,None) for q in (
    'volume 30','open Chrome then open Edge','find notes.md','search for my school folder on Desktop',
    'draft a short reminder','create file new.txt','save note test','open website https://example.org')])
add_cases('test_untrusted_tool_mismatch',[
    ('Find my school folder on Desktop',('search_browser',dict(browser='Chrome',site='google',query='school'))),
    ('Find my file notes.md',('open_app',dict(app='Notepad'))),
    ('Find my project folder',('run_plan',dict(steps=[dict(action='find_file',target='project')]))),
    ('Do not open Chrome',('open_app',dict(app='Chrome'))),
    ('What happens if I say open Chrome?',('open_app',dict(app='Chrome')))])


class RepeatedOrders(IsolatedSession):
    """Exercise real worker threads and file operations, always inside a fresh test home."""
    def complete(self,preview):
        done=Event()
        work=operations.Run.work
        def signal(run):
            try:work(run)
            finally:done.set()
        with patch.object(operations.Run,'work',signal):
            self.session.dispatch('confirm',preview)
            self.assertTrue(done.wait(4),'queue did not finish')
        return self.session.plan.read()

    def test_failure_at_every_position(self):
        for fail_at in range(8):
            with self.subTest(position=fail_at+1):
                names=[f'run{fail_at}step{i}.txt' for i in range(8)]
                folder=self.home/'Documents'/'NEXUS'
                folder.mkdir(exist_ok=True)
                (folder/names[fail_at]).write_text('existing')
                q=' then '.join('create file '+n for n in names)
                report=self.complete(self.ask(q)['pending'])
                expected=['done']*fail_at+['failed']+['skipped']*(7-fail_at)
                self.assertEqual([r['state'] for r in report['steps']],expected)
                self.assertEqual((folder/names[fail_at]).read_text(),'existing')
                self.assertTrue(all((folder/name).exists()==(i<=fail_at) for i,name in enumerate(names)))

    def test_stop_during_each_step(self):
        for stop_at in range(8):
            with self.subTest(position=stop_at+1):
                started=Event()
                finished=Event()
                seen=[]
                def execute(step,cancelled):
                    seen.append(step['target'])
                    if len(seen)==stop_at+1:
                        started.set()
                        if not self.session.plan.stop.wait(3):raise RuntimeError('no stop')
                        raise ValueError('Stopped.')
                    return 'done'
                steps=[dict(action='save_note',target=str(i)) for i in range(8)]
                p=self.session.dispatch('command',dict(kind='plan',value=steps))['pending']
                work=operations.Run.work
                def signal(run):
                    try:work(run)
                    finally:finished.set()
                with patch.object(operations.Run,'work',signal),patch('operations.execute',execute):
                    self.session.dispatch('confirm',p)
                    self.assertTrue(started.wait(4))
                    self.session.emergency_stop()
                    self.assertTrue(finished.wait(4))
                self.assertEqual(seen,[str(i) for i in range(stop_at+1)])
                self.assertEqual(self.session.plan.read()['steps'][stop_at]['state'],'stopped')

    def test_cancel_replace_replay_and_expire(self):
        for i in range(20):
            with self.subTest(turn=i):
                old=self.ask('create file old.txt')['pending']
                current=self.ask(f'create file new{i}.txt')['pending']
                with self.assertRaises(ValueError):self.session.dispatch('confirm',old)
                if i%2:
                    with patch('actions.time.monotonic',return_value=1e20):
                        with self.assertRaises(ValueError):self.session.dispatch('confirm',current)
                else:
                    report=self.complete(current)
                    self.assertEqual(report['steps'][0]['state'],'done')
                with self.assertRaises(ValueError):self.session.dispatch('confirm',current)
        folder=self.home/'Documents'/'NEXUS'
        self.assertFalse((folder/'old.txt').exists())
        self.assertEqual(len(list(folder.iterdir())),10)

    def test_ninth_step_never_partially_runs(self):
        r=self.ask(' then '.join(f'create file step{i}.txt' for i in range(9)))
        self.assertNotIn('pending',r)
        self.assertIn('eight',r['message'])
        self.assertIsNone(self.session.plan)
        self.assertFalse((self.home/'Documents'/'NEXUS').exists())

    def test_search_volume_and_followup_order(self):
        actual=[]
        def search(browser,site,query):
            actual.append((browser,site,query))
            return 'Browser request sent'
        def volume(level=None):
            if level is None:return 50
            actual.append(('volume',level))
            return level
        with patch.object(actions,'browser_search',search),patch.object(actions,'windows_volume',volume):
            p=self.ask('Open Edge and search YouTube for study music then set volume to 35')['pending']
            self.assertEqual(actual,[])
            self.assertEqual(self.complete(p)['steps'][-1]['state'],'done')
        self.assertEqual(actual,[('Edge','youtube','study music'),('volume',35)])

    def test_realistic_dialogue(self):
        target=organizer.SAMPLE/'notes.md'
        target.write_text('sample')
        duplicate=self.home/'Documents'/'notes.md'
        duplicate.write_text('keep')
        self.complete(self.ask('find a file named notes.mf')['pending'])
        self.assertIn('notes.md',self.ask('how ?')['message'])
        self.complete(self.ask('I meant .md')['pending'])
        self.assertIn(str(target),self.ask('the one in the test sandbox')['message'])
        p=self.ask("it's the first one delete it please")['pending']
        self.assertTrue(target.is_file())
        self.assertEqual(p['details']['rows'][1]['value'],str(target.parent))
        self.complete(p)
        self.assertFalse(target.exists())
        self.assertEqual(duplicate.read_text(),'keep')
        self.complete(self.ask('undo delete')['pending'])
        self.assertEqual(target.read_text(),'sample')
        self.assertEqual(self.events,[])

class MixedSessionStress(IsolatedSession):
    def test_rapid_switching_deny_expire_replace_and_stop(self):
        (organizer.SAMPLE/'photo.jpg').write_bytes(b'x')
        for turn in range(100):
            tab='desk'+str(turn%3)
            p=self.ask('sort sample downloads by type',tab=tab)['pending']
            self.assertIn('photo.jpg',p['preview'])
            self.assertNotIn('pending',self.ask('how do I organize photos?',tab=tab))
            with self.assertRaises(ValueError):self.session.dispatch('confirm',p)
            self.assertNotIn('pending',self.ask('do not open chrome',tab=tab))
            v=self.ask('set volume to 42',tab=tab)['pending']
            self.ask('find a file named notes.md',tab=tab)
            self.session.emergency_stop()
            with self.assertRaises(ValueError):self.session.dispatch('confirm',v)
            self.assertIsNone(self.session.pending)
            self.assertTrue((organizer.SAMPLE/'photo.jpg').exists())
        self.assertEqual(self.events,[('chat',True)]*200)
