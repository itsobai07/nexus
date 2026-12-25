"""Optional local integration test. Only acts on its own disposable fixture."""
import os,sys,tempfile,subprocess,threading,time
os.environ['NYX_NO_LOG']='1'
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tasks,interaction,server,launching

def read_busy_page(exe,labels):
    with subprocess.Popen([exe,str(labels)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          creationflags=subprocess.CREATE_NO_WINDOW) as app:
        guard=threading.Timer(30,app.kill)
        guard.start()
        try:
            hw,birth=map(int,app.stdout.readline().split())
            row=tasks.window_row(app.pid,birth,hw,'fixture','NYX accessibility fixture','Form',0)
            started=time.monotonic()
            items,lines,partial=interaction.scan(row,lambda:False)
            seconds=time.monotonic()-started
            print(labels,'labels / controls',[i['name'] for i in items],'/ text',len(lines),'/ partial',partial,'/',round(seconds,2),'s')
            assert 'Next' in [i['name'] for i in items] and not partial,'Controls hidden behind page text'
            assert seconds<5
        finally:
            try:app.communicate(b'\n',timeout=3)
            except subprocess.TimeoutExpired:app.kill();app.wait()
            guard.cancel()

def check():
    interaction.helper()
    with tempfile.TemporaryDirectory(prefix='NYX-fixture-') as folder:
        compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
        exe=Path(folder)/'fixture.exe'
        subprocess.run([compiler,'/nologo','/r:System.Windows.Forms.dll','/r:System.Drawing.dll',
            '/out:'+str(exe),Path(__file__).with_name('InteractionFixture.cs')],check=True,timeout=12)
        for labels in (0,150,500):read_busy_page(exe,labels)
        with subprocess.Popen([exe],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              creationflags=subprocess.CREATE_NO_WINDOW) as app:
            guard=threading.Timer(30,app.kill)
            guard.start()
            try:
                hw,birth=map(int,app.stdout.readline().split())
                row=tasks.window_row(app.pid,birth,hw,'fixture','NYX accessibility fixture','Form',0)
                with patch('tasks.apps',return_value=[row]),patch('models.Job',side_effect=AssertionError('cloud')):
                    s=server.Session()
                    def ask(q):return s.dispatch('command',dict(tab='test',value=q,route='flash'))
                    r=ask('inspect fixture')
                    print('Isolated window inspection:',r)
                    assert 'Protected' not in str(r) and 'masked' not in str(r)
                    assert '503' in r['localText'] and 'Next' in r['localText']
                    frame=s.dispatch('command',dict(kind='window_frame',tab='test',value=dict(id=row['id'],title=row['title'])))
                    p=s.dispatch('command',dict(tab='test',frameId=frame['frameId'],
                        value='fill the search with "how is the weather today"'))['pending']
                    assert p['preview']=='how is the weather today' and p['frameBox'],p
                    result=s.dispatch('confirm',dict(tab='test',id=p['id']))
                    assert result['message'].startswith(('Filled "','Verified')),result
                    # NYX may replace the text it typed itself, on a card that says so.
                    p=ask('fill Search in fixture with Another text')['pending']
                    assert p['title'].startswith('Replace the text in "Search"'),p
                    assert s.dispatch('confirm',dict(tab='test',id=p['id']))['message']=='Filled "Search".'
                    # Any other text, such as one the user typed or edited, is refused.
                    interaction._typed[row['id']]=[('Search','Another text that the user changed')]
                    assert 'pending' not in ask('fill Search in fixture with Overwrite')
                    print('Verified text, replaced its own text and refused to overwrite any other text')
                    frame=s.dispatch('command',dict(kind='window_frame',tab='test',value=dict(id=row['id'],title=row['title'])))
                    assert frame['image'].startswith('data:image/png;base64,') and frame['count']==1
                    p=s.dispatch('command',dict(tab='test',frameId=frame['frameId'],
                        value='press the button that you see in the snap shot that is in the left'))
                    assert 'pending' in p,p
                    x,y,w,h=p['pending']['frameBox']
                    assert 0<x<30 and 0<y<55 and w>0 and h>0
                    print('Verified native frame and left button highlight',x,y,w,h)
                    result=s.dispatch('confirm',dict(tab='test',id=p['pending']['id']))
                    assert 'Page two' in ask('inspect fixture')['localText'],result
                    print('Verified transition on fixture')
                    # Same disposable HWND, exercising the Chromium traversal path.
                    row['name']='chrome'
                    with patch('actions.launch',return_value=launching.observe('Chrome',[],exe='chrome',attempts=1)):
                        opened=ask('open chrome')
                    assert opened.get('localTarget') and s.ui.frame is None,opened
                    p=ask('click on Omar')['pending']
                    assert 'Open Omar profile' in str(p['details']) and 'frameId' not in p,p
                    result=s.dispatch('confirm',dict(tab='test',id=p['id']))
                    assert 'Fixture chosen' in ask('inspect Chrome')['localText'],result
                    print('Verified open chrome -> click on Omar without snapshot on simulated browser fixture')
            finally:
                if app.poll() is None:
                    try:app.communicate(b'\n',timeout=3)
                    except subprocess.TimeoutExpired:app.kill();app.wait()
                guard.cancel()
if __name__=='__main__':check()
