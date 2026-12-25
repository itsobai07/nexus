"""One entry per app, automatic fallback, and honest reasons."""
import tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import actions,catalog,launching,operations,server

def entry(name,source,target=None):return catalog.Entry(name,source,target or name.lower()+'.'+source.lower().replace(' ',''))
OPEN=launching.Outcome('It is open.',True)
SLOW=launching.Outcome("I asked Windows to open it. I couldn't confirm a visible window.",False)

class Apps(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.items=[entry('Paint','Start','Paint!App'),entry('Paint','Start shortcut'),entry('Paint','Desktop'),entry('Notepad++','Start','npp!App'),
                    entry('Visual Studio Code','Start','code!App'),entry('Paint Help','Start','paint.chm'),entry('Paint Website','Start','https://example.test')]
        for name,value in [('nyx.DATA',Path(temp.name)),('catalog.inventory',lambda refresh=False:{e.key:e for e in self.items})]:
            guard=patch(name,value);guard.start();self.addCleanup(guard.stop)

    def test_each_app_once_best_launcher_first(self):
        apps=catalog.apps()
        self.assertEqual(sorted(apps),['notepad++','paint','visual studio code'])
        self.assertEqual([e.source for e in apps['paint'].launchers],['Start','Start shortcut','Desktop'])
        rows=catalog.public()['apps']
        self.assertEqual([r['name'] for r in rows],['Notepad++','Paint','Visual Studio Code'])
        self.assertEqual(len(rows[1]['launchers']),3)

    def test_any_mix_of_launchers_gives_an_app_or_a_choice(self):
        self.items=[]
        for n,mix in enumerate([(3,4,0,0),(2,2,0,0),(2,0,0,0),(3,1,0,0),(2,1,0,0),(0,0,1,1),(1,0,0,0),(0,1,0,0),(1,1,1,1)]):
            for count,source in zip(mix,('Start','Start shortcut','App Paths','Desktop')):
                self.items+=[entry(f'Fixture {n}',source,f'{source}/{n}/{k}') for k in range(count)]
        for n in range(9):
            app=catalog.find(f'fixture {n}')
            self.assertIsInstance(app,catalog.App)
            self.assertTrue(app.launchers)
        self.assertEqual(catalog.find('nothing like this'),[])

    def test_choice_is_remembered_and_alias_wins(self):
        shortcut=self.items[1]
        catalog.remember(shortcut.key)
        self.assertEqual(catalog.find('paint').launchers[0],shortcut)
        catalog.alias(self.items[2].key,'draw')
        self.assertEqual(catalog.find('draw').launchers[0],self.items[2])
        for bad in ('missing',None,5):
            with self.assertRaises(ValueError):catalog.remember(bad)

    def start(self,*results):
        tried=[]
        def launch(item,cancelled=None):
            tried.append(item.source)
            result=results[len(tried)-1]
            if isinstance(result,Exception):raise result
            return result
        with patch('catalog.launch',side_effect=launch):
            try:answer=server.Session().dispatch('command',dict(value='open paint',tab='a',route='flash'))['message']
            except ValueError as error:answer=str(error)
        return tried,answer

    def test_broken_launchers_are_skipped_and_the_good_one_is_kept(self):
        broken=actions.LaunchUnavailable('its file is missing')
        self.assertEqual(self.start(broken,OPEN),(['Start','Start shortcut'],'It is open.'))
        self.assertEqual(self.start(OPEN)[0],['Start shortcut'])

    def test_a_slow_app_is_never_opened_twice(self):
        tried,answer=self.start(SLOW,OPEN)
        self.assertEqual(tried,['Start'])
        self.assertIn("couldn't confirm",answer)

    def test_the_real_reason_is_given(self):
        tried,answer=self.start(*[actions.LaunchUnavailable('Windows blocked it')]*3)
        self.assertEqual(len(tried),3)
        self.assertEqual(answer,'Paint did not open: Windows blocked it.')

    def test_windows_errors_become_plain_reasons(self):
        for code,words in [(2,'missing'),(5,'blocked'),(740,'administrator'),(99999,'could not start')]:
            error=OSError()
            error.winerror=code
            with patch('os.startfile',side_effect=error,create=True),patch('tasks.apps',return_value=[]):
                with self.assertRaisesRegex(actions.LaunchUnavailable,words):catalog.launch(self.items[0])
        error=OSError();error.winerror=1223
        with patch('os.startfile',side_effect=error,create=True),patch('tasks.apps',return_value=[]):
            with self.assertRaisesRegex(ValueError,'cancelled'):catalog.launch(self.items[0])

    def test_program_that_closes_at_once_counts_as_failed(self):
        path=entry('Tool','App Paths','C:/tool.exe')
        self.items.append(path)
        for code,failed in ((1,True),(0,False),(None,False)):
            with patch('subprocess.Popen',return_value=SimpleNamespace(pid=5,poll=lambda:code)),patch('tasks.apps',return_value=[]),patch('launching.observe',return_value=SLOW):
                if failed:
                    with self.assertRaises(actions.LaunchUnavailable):catalog.launch(path)
                else:self.assertEqual(catalog.launch(path),SLOW)

    def test_the_same_names_work_inside_a_task(self):
        self.items=[self.items[4]]
        steps=operations.prepare([dict(action='open',target='code editor')])
        self.assertEqual(steps[0]['target'],'Visual Studio Code')
        self.items.append(entry('Notepad++','Start','npp!App'))
        with self.assertRaisesRegex(ValueError,'Which app do you mean'):operations.prepare([dict(action='open',target='code editor')])

    def test_stop_between_launchers(self):
        stopped=[]
        def launch(item,cancelled=None):
            stopped.append(1)
            raise actions.LaunchUnavailable('x')
        with patch('catalog.launch',side_effect=launch),self.assertRaisesRegex(ValueError,'Stopped'):
            catalog.launch_app(catalog.find('paint'),lambda:bool(stopped))
        self.assertEqual(len(stopped),1)
