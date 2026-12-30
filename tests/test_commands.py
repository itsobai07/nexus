"""The shared list must stay complete. A new action, page or setting without an entry fails here."""
import ast,re,unittest
from pathlib import Path
import assistant_tools,commands,operations,run,server,understand
from test_phrases import rows

ROOT=Path(__file__).resolve().parents[1]
# Plumbing between the page and the companion, not something a person asks for.
INTERNAL={'setup','privacy','unfinished','resume','log','lines','reached','web','trust','world','store','routine','routines','command','confirm','deny','status','cancel','voice','resolve','settings','preferences','revoke','features','usage','watch','toggle',
          'text','stop','window_frame','snapshot_local','choose_file','review_match','open_folder_match','organize_match','cloud','inferred','interaction',
          'plan','door','guest','light','icons','stage','learned','rsa','kali','share','phone','wifi','pin'}
KNOWN={'taskman':'pc.processes','terminal':'nexus.terminal','monitor':'pc.processes','workspaces':'layout.arrange','catalog':'nexus.apps','alias':'app.open','prefer':'app.open','memory':'pc.memory','diagnostics':'pc.reports',
       'diagnostic':'pc.reports','minimize':'window.minimize','restore':'window.restore','maximize':'window.maximize','focus':'window.focus',
       'focusName':'window.focus','closeName':'app.close','launch':'app.open','screen_text':'page.read','enter':'nexus.login','leave':'nexus.lock','exit':'nexus.exit','look':'nexus.look'}

class List(unittest.TestCase):
    def test_entries_are_complete(self):
        for c in commands.COMMANDS.values():
            with self.subTest(c.id):
                self.assertRegex(c.id,r'^[a-z]+\.[a-z_]+$')
                self.assertIn(c.level,('now','ask'))
                self.assertTrue(c.title and c.group and c.place)
        self.assertEqual(len({c.step for c in commands.COMMANDS.values() if c.step}),len(commands.STEPS))
        with self.assertRaises(ValueError):commands.get('nothing')

    def test_everything_the_server_accepts_is_listed(self):
        accepted=set(server.OPERATIONS)|set(run.PRESSED)|set(run.APPROVED)|{'lock','disconnect','reconnect','vault','volume'}
        missing=[k for k in accepted if k not in INTERNAL and k not in KNOWN and k not in commands.KINDS and k!='layout']
        self.assertEqual(missing,[])
        for target in [*KNOWN.values(),*commands.KINDS.values(),*commands.MODES.values()]:commands.get(target)

    def test_every_page_and_setting_is_listed(self):
        page=(ROOT/'web'/'app.js').read_text(encoding='utf8')
        for name in re.findall(r"(\w+):\['\w+','\w+'\]",page.split('const pages=')[1].split('\n')[0]):commands.get('nexus.'+name)
        places=' '.join(c.place for c in commands.COMMANDS.values())
        settings=re.findall(r"line\([ab],'([^']+)'",page)+re.findall(r"toggle\('([A-Z][^']+)'",page)
        for label in settings:
            if label in ('Session','Workspace','Up to three apps','Speech input','Offline chat','DeepSeek','Snapshot test','Kali link'):continue
            self.assertIn(label,places,label)

    def test_every_understood_request_has_a_handler(self):
        source=(ROOT/'understand.py').read_text(encoding='utf8')
        for name in set(re.findall(r"Request\('([\w.]+)'",source)):self.assertIn(name,run.RUN)

    def test_understanding_cannot_act(self):
        source=(ROOT/'understand.py').read_text(encoding='utf8')
        for effect in ('Popen','startfile','.apps()','tasks.','.act(','.write','.launch(','.perform(','.review(','session'):self.assertNotIn(effect,source)

    def test_functions_stay_small(self):
        for name in ('server.py','understand.py','run.py','commands.py'):
            for node in ast.walk(ast.parse((ROOT/name).read_text(encoding='utf8'))):
                if isinstance(node,ast.FunctionDef):self.assertLessEqual(node.end_lineno-node.lineno+1,60,name+' '+node.name)

    def test_flash_sees_exactly_the_listed_steps(self):
        steps=assistant_tools.TOOLS[0]['function']['parameters']['properties']['steps']['items']['properties']['action']['enum']
        self.assertEqual(set(steps),{c.step for c in commands.COMMANDS.values() if c.step and c.model})
        self.assertNotIn('trash_file',steps)
        self.assertEqual(set(operations.REGISTRY),set(steps))

    def test_examples_are_real_sentences(self):
        table={text:(result,details) for text,result,details,_ in rows()}
        for c in commands.COMMANDS.values():
            for text in c.says:
                with self.subTest(c.id,text=text):
                    self.assertIn(text,table)
                    # Keeping an answer needs an answer first. test_making.py covers it.
                    if c.id!='file.keep':self.assertNotEqual(table[text][0],'chat')

    def test_search(self):
        self.assertEqual(commands.search('volume')[0].id,'volume.set')
        self.assertIn('nexus.station',[c.id for c in commands.search('station mode')])
        self.assertEqual(commands.search(''),[])
        self.assertEqual(commands.search('xyzzy'),[])
