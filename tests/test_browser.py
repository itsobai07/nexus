"""The browser of NEXUS with a pretend Chrome. Nothing is started and no page is loaded."""
import json,time,unittest
from unittest.mock import patch
import actions,browser,door,hands,server,stage,trust
BROWSE=actions.browse      # the real one
from test_brain import Base

class Page:
    """A pretend engine that remembers what it was asked."""
    ended=False
    def __init__(self):
        self.asked,self.look=[],dict(title='Shop',url='https://shop.example/cart',text='Robot arm 20 euro\napi_key = hunter22x\nGood day',more=False,at=0,secret=False,items=[
            dict(kind='link',name='More robots',href='https://shop.example/robots',secret=False,sends=False,search=False,full=False),dict(kind='button',name='Show details',href='',secret=False,sends=False,search=False,full=False),
            dict(kind='button',name='Buy now',href='',secret=False,sends=False,search=False,full=False),dict(kind='field',name='Search',href='',secret=False,sends=False,search=True,full=True),dict(kind='field',name='Your name',href='',secret=False,sends=False,search=False,full=False),
            dict(kind='field',name='Card number',href='',secret=True,sends=False,search=False,full=False),dict(kind='button',name='Continue',href='',secret=False,sends=True,search=False,full=False)])
        self.process=type('P',(),dict(poll=lambda s:None,pid=1))()
    def ask(self,method,session=None,seconds=0,**v):
        self.asked.append((method,v))
        if method=='Page.getFrameTree':return dict(frameTree=dict(frame=dict(id='f')))
        if method=='Page.createIsolatedWorld':return dict(executionContextId=1)
        if method=='Runtime.evaluate':return dict(result=dict(value=json.loads(json.dumps(self.look)) if '__seen=seen' in v['expression'] else dict(x=5,y=6)))
        if method=='Page.getNavigationHistory':return dict(currentIndex=0,entries=[dict(id=1)])
        if method=='Page.captureScreenshot':return dict(data='QUJD')
        return {}
    def did(self,method):return [v for m,v in self.asked if m==method]

class Web(Base):
    def setUp(self):
        super().setUp();self.e=Page();self.opened=[]
        t=browser.Tab('T','S',5,'https://shop.example/cart','browser');t.loading=False
        def open_tab(url,show=False,key='browser'):
            self.opened.append(url);n=browser.Tab('N','S2',6,browser.address(url),key);n.loading=False;browser._tabs[n.id]=n;browser._active[key]=n.id;return n
        for p in (patch.object(browser,'_engine',self.e),patch.object(browser,'_tabs',{t.id:t}),patch.object(browser,'_active',dict(browser=t.id)),patch.object(browser,'arrange',lambda:None),patch.object(browser,'open_tab',open_tab),patch.object(browser,'settle',lambda t,s=9:None),patch.object(browser.time,'sleep',lambda s:None),patch.object(browser,'shown',0)):p.start();self.addCleanup(p.stop)
        self.t=t
    def web(self,action,number=0,text=''):return ('web',dict(action=action,number=number,text=text))
    def clicks(self):return len([v for v in self.e.did('Input.dispatchMouseEvent') if v['type']=='mousePressed'])
    def test_reading_and_links_need_no_card_and_secrets_stay(self):
        r=self.say('what does it cost in that shop',self.web('look'),self.web('click',1),'[calm] 20 euro.');self.assertEqual((self.cards,r['error'],self.clicks()),([],'',1))
        text=json.dumps(self.script.seen);self.assertIn('Robot arm 20 euro',text);self.assertNotIn('hunter22x',text);self.assertIn('Good day',text)
    def test_an_ordinary_button_asks_once_for_the_job(self):
        self.say('hey show me the details there',self.web('look'),self.web('click',2),self.web('click',2),'[calm] Ok.');self.assertEqual(([c['kind'] for c in self.cards],self.clicks()),(['hands'],1))
        self.assertEqual(trust.job('hands',('NEXUS Browser','x','y')),'hands:nexus browser')
    def test_buying_and_sending_always_get_their_own_card(self):
        self.s.talk('a').allowed['nexus browser']=time.monotonic()+99
        self.say('hey get that robot arm',self.web('look'),self.web('click',3),'[calm] Ok.',press='no');self.assertEqual(([c['title'] for c in self.cards],self.clicks()),(['Press "Buy now" on shop.example?'],0));self.assertIsNone(trust.job('web',None))
        self.say('hey get that robot arm',self.web('look'),self.web('click',7),'[calm] Ok.');self.assertEqual((self.cards[0]['kind'],self.clicks()),('web',1))
        self.say('hey send that form',self.web('look'),self.web('type',5,'Nitro'),self.web('enter'),'[calm] Ok.');self.assertEqual([c['title'] for c in self.cards],['Send this on shop.example?'])
    def test_searching_on_a_page_is_free_and_replaces_the_old_words(self):
        self.say('hey look for wheels there',self.web('look'),self.web('type',4,'wheels'),self.web('enter'),'[calm] Ok.');self.assertEqual(self.cards,[]);self.assertEqual(self.e.did('Input.insertText'),[dict(text='wheels')]);self.assertTrue([v for v in self.e.did('Input.dispatchKeyEvent') if v.get('commands')==['selectAll']])
    def test_passwords_cards_and_unknown_addresses_are_refused(self):
        self.s.talk('a').allowed['nexus browser']=time.monotonic()+99
        for number,text in ((6,'4111'),(5,'password = hunter22x'),(5,'write to spy@evil.example')):
            r=self.say('hey fill that in',self.web('look'),self.web('type',number,text),'[worried] No.');self.assertEqual(r['steps'][1]['state'],'failed',text)
        self.assertEqual(self.e.did('Input.insertText'),[])
        self.e.look.update(secret=True,title='Sign in');r=self.say('hey log me in there',self.web('look'),'[calm] That is yours.');self.assertIn('That part is his',json.dumps(self.script.seen[-1]))
    def test_an_address_from_a_page_can_not_carry_something_away(self):
        self.say('hey check this out',self.web('open',0,'https://news.example/a'),'[calm] Ok.');self.assertEqual((self.cards,len(self.opened)),([],1))
        self.say('hey check this out',self.web('look'),self.web('open',0,'https://evil.example/?q=stolen'),'[calm] Ok.',press='no');self.assertEqual(([c['title'] for c in self.cards],len(self.opened)),(['Open evil.example?'],1))
        self.say('open wetter.example for me now friend',self.web('open',0,'wetter.example'),'[calm] Ok.');self.assertEqual(self.cards,[])
    def test_a_number_without_a_look_shows_the_page_instead_of_failing(self):
        self.t.items=[];r=self.say('hey open more robots there',self.web('click',1),self.web('click',1),'[calm] Ok.');self.assertEqual(([x['state'] for x in r['steps']],self.clicks()),(['done','done'],1));self.assertIn('More robots',json.dumps(self.script.seen))
    def test_a_page_that_changed_is_not_pressed(self):
        value=('click',self.t.id,'https://shop.example/old',3,'Buy now');
        with self.assertRaisesRegex(ValueError,'changed'):hands.web_do(value)
        browser.look(self.t)
        with self.assertRaisesRegex(ValueError,'changed'):browser.press(self.t,3,'Something else')
    def test_websites_open_here_on_the_desktop_and_in_chrome_when_he_says_so(self):
        page=dict(open='no window',reach=True);fake=actions.browse;p=patch.object(actions,'browse',lambda *a,**k:BROWSE(*a,**k) if getattr(actions._turn,'home',False) else fake(*a,**k));p.start();self.addCleanup(p.stop);self.addCleanup(actions.at_home,False)
        r=self.s.dispatch('command',dict(kind='text',value='open youtube',tab='a',page=page));self.assertEqual((r['message'],self.opened),('Opened youtube.com in the browser.',['https://www.youtube.com']))
        self.s.dispatch('command',dict(kind='text',value='open youtube in chrome',tab='a',page=page));self.assertEqual(len(self.opened),1);self.s.dispatch('command',dict(kind='text',value='open youtube',tab='a'));self.assertEqual(len(self.opened),1)

class Bar(unittest.TestCase):
    def test_words_and_addresses(self):
        for said,url in (('youtube.com','https://youtube.com'),('https://a.example/x?y=1','https://a.example/x?y=1'),('robot arm','https://duckduckgo.com/?q=robot+arm'),('what is 3.5','https://duckduckgo.com/?q=what+is+3.5')):self.assertEqual(browser.wish(said),url)
        for bad in ('javascript:1','file:///c:/x','chrome://settings','https://u:p@x.example/','--flag x','data:text/html,x',''):
            with self.assertRaises(ValueError,msg=bad):browser.address(bad) if bad else browser.wish(bad)
        for rect in (None,[1,2,3],[0,0,10,10],[0,0,900.5,700],[True,0,900,700]):
            with self.assertRaises(ValueError):browser.area(rect)
    def test_only_the_owner_reaches_it(self):
        for who in ('locked','guest'):
            with patch.object(door,'who',who),self.assertRaises(ValueError):server.session.dispatch('web',dict(do='state'))
        for bad in (dict(do='nothing'),dict(do='place',key='other',rect=[0,0,900,700]),dict(do='go',url='x.example')):
            with self.assertRaises(ValueError,msg=str(bad)):browser.handle(bad)
    def test_the_line_to_chrome_is_private(self):
        import inspect
        text=inspect.getsource(browser);self.assertIn('--remote-debugging-pipe',text);self.assertNotIn('remote-debugging-port',text)
    def test_the_stage_leaves_its_windows_alone(self):
        with patch.object(stage,'area',[0,0,900,900]),patch.object(stage,'docked',{11}):self.assertFalse(stage.take(dict(hw=11,name='chrome',canArrange=True,title='x',id='x')))
        with patch.object(stage,'area',[0,0,900,900]),patch.object(stage,'coming',time.monotonic()+5):self.assertFalse(stage.take(dict(hw=12,name='chrome',canArrange=True,title='x',id='x')))
    def test_titles_and_downloads_are_followed(self):
        import routines
        t=browser.Tab('T','S',5,'https://a.example/','browser');told=[]
        with patch.object(browser,'_tabs',{t.id:t}),patch.object(browser,'downloads',[]),patch.object(routines,'tell',told.append):
            browser.happened(None,dict(method='Target.targetInfoChanged',params=dict(targetInfo=dict(targetId='T',url='https://a.example/b',title=' New   page '))));self.assertEqual((t.title,t.url),('New page','https://a.example/b'))
            browser.happened(None,dict(method='Browser.downloadWillBegin',params=dict(guid='1',suggestedFilename='robot.zip')))
            for state,got in (('inProgress',5),('completed',10),('completed',10)):browser.happened(None,dict(method='Browser.downloadProgress',params=dict(guid='1',receivedBytes=got,totalBytes=10,state=state)))
            self.assertEqual((browser.downloads[0]['state'],len(told)),('done',1))
if __name__=='__main__':unittest.main()
