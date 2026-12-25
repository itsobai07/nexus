"""Opening a website is local, reviewed, and leaves its window ready for the next click."""
import copy,unittest
from unittest.mock import Mock,patch
import actions,launching,server,tasks

def row(hw,title):
    item=tasks.window_row(42,1,hw,'chrome',title,'Chrome_WidgetWin_1',2)
    item.update(hung=False,state='normal',active=True)
    return item

class Sites(unittest.TestCase):
    def setUp(self):
        self.s=server.Session()
        self.windows=[]
        self.opened=[]
        def start(command,*a,**k):
            self.opened.append(str(command[-1]))
            self.windows.append(row(70+len(self.opened),'Example - Google Chrome'))
        browser=type('Exe',(),dict(is_file=lambda s:True,stem='chrome'))()
        for name,value in [('actions.LAUNCH',{**actions.LAUNCH,'Chrome':[browser,'--new-window']}),
                           ('tasks.apps',lambda:copy.deepcopy(self.windows)),('subprocess.Popen',start),
                           ('interaction.scan',lambda *a:([dict(name='Docs',role='Hyperlink',op='invoke',key='d',area='top left')],[],False)),
                           ('catalog.inventory',lambda refresh=False:{}),('models.Job',Mock(side_effect=AssertionError('cloud')))]:
            guard=patch(name,value);guard.start();self.addCleanup(guard.stop)

    def ask(self,text):
        return self.s.dispatch('command',dict(value=text,tab='a',route='flash'))

    def test_addresses_open_at_once_and_can_be_clicked(self):
        for text,url in [('type a URL example.test','https://example.test'),('go to example.test','https://example.test'),
                         ('open example.test/docs','https://example.test/docs'),('visit https://example.test','https://example.test'),
                         ('open the website www.example.test in chrome','https://www.example.test'),
                         ('open gmail in chrome','https://mail.google.com'),('open gmail','https://mail.google.com'),
                         ('Open YouTube please','https://www.youtube.com'),('nyx can you open github','https://github.com')]:
            with self.subTest(text=text):
                result=self.ask(text)
                self.assertNotIn('pending',result)
                self.assertIn(url.split('/')[2],result['message'])
                self.assertEqual(self.opened,[url])
                self.assertTrue(result['localTarget'])
                self.assertIn('Docs',str(self.ask('click docs')['pending']))
                self.opened.clear();self.windows.clear()

    def test_files_negations_and_unsafe_addresses_never_open(self):
        for text in ("don't open example.test",'how do I open youtube','open notes.md','open cv.pdf','go to file:///c:/x','open javascript:alert(1)',
                     'go to http://user:pass@example.test','go to example.test and delete my files','my friend said go to example.test'):
            with self.subTest(text=text),patch('models.Job') as job:
                job.return_value.id='j'
                try:reply=self.ask(text)
                except ValueError:continue
                self.assertNotEqual((reply.get('pending') or {}).get('kind'),'site')
                self.assertEqual(self.opened,[])

    def test_search_results_window_is_ready_for_a_click(self):
        self.assertIn('search to Chrome',self.ask('search for black holes')['message'])
        self.assertIn('Docs',str(self.ask('click docs')['pending']))
