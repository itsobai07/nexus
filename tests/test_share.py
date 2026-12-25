"""Sending between devices. Both sides run here on the loopback address with a real encrypted connection, in a temporary folder."""
import http.client,json,ssl,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
import door,explorer,nyx,share as s
from test_brain import Base

class Send(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.home=Path(t.name);self.store=self.home/'NEXUS'
        for p in (patch.object(nyx,'DATA',self.home),patch.object(explorer,'storage',lambda:self.store),patch.object(door,'full',lambda:self.open),patch.dict(s.devices,clear=True),patch.dict(s._calls,clear=True),patch.dict(s._on,clear=True)):p.start();self.addCleanup(p.stop)
        self.open=True;s.moves.clear();s.asking=None
        cert,key,mark=s.identity();c=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);c.load_cert_chain(cert,key);self.server=s.Server(('127.0.0.1',0),s.Door);self.server.secure=c;s._on['servers']=[self.server]
        threading.Thread(target=self.server.serve_forever,kwargs=dict(poll_interval=.05),daemon=True).start();self.addCleanup(lambda:(self.server.shutdown(),self.server.server_close()))
        self.port=self.server.server_address[1];s.devices[mark]=dict(id=mark,name='Phone',model='Test',kind='mobile',ip='127.0.0.1',port=self.port,protocol='https',at=time.monotonic());self.mark=mark
    def answer(self,yes):
        end=time.monotonic()+5
        while not s.ask_card():
            if time.monotonic()>end:raise AssertionError('nobody asked')
            time.sleep(.02)
        a=s.ask_card();s.handle(None,dict(do='answer',id=a['id'],yes=yes));return a
    def over(self,way):
        end=time.monotonic()+8
        while True:
            m=next((m for m in s.moves if m['way']==way),None)
            if m and m['state'] in ('done','bad'):return m
            if time.monotonic()>end:raise AssertionError(str(s.moves))
            time.sleep(.02)
    def ask(self,path,body,**head):
        h=s.line('127.0.0.1',self.port,'https');h.request('POST',s.API+path,body if isinstance(body,bytes) else json.dumps(body),head);r=h.getresponse();return r.status,r.read()
    def test_files_and_folders_arrive_whole_and_marked(self):
        d=self.home/'trip';(d/'day 1').mkdir(parents=True);(d/'day 1'/'photo.jpg').write_bytes(b'\xff\xd8'+b'p'*700_000);(d/'note.txt').write_text('hello')
        s.send('Phone',[str(d)]);a=self.answer(True);self.assertEqual((a['count'],a['name'][:8]),(2,'NEXUS on'));self.assertEqual(self.over('out')['state'],'done');self.assertEqual(self.over('in')['state'],'done')
        got=self.store/'Downloads'/'trip';self.assertEqual((got/'day 1'/'photo.jpg').read_bytes(),(d/'day 1'/'photo.jpg').read_bytes());self.assertEqual((got/'note.txt').read_text(),'hello')
        self.assertIn('ZoneId=3',Path(str(got/'note.txt')+':Zone.Identifier').read_text());self.assertFalse(list((self.store/'Downloads').glob('.nexus-*')))
        s.moves.clear();s.send('Phone',[str(d/'note.txt')]);self.answer(True);self.over('in');s.moves.clear();s.send('Phone',[str(d/'note.txt')]);self.answer(True);self.over('in');self.assertTrue((self.store/'Downloads'/'note (2).txt').is_file())
    def test_a_message_is_shown_and_not_saved(self):
        s.send('Phone',text='https://example.com');self.assertEqual(self.answer(True)['text'],'https://example.com');self.assertEqual(self.over('out')['state'],'done');self.assertEqual(self.over('in')['text'],'https://example.com');self.assertFalse(list((self.store/'Downloads').iterdir()))
    def test_nothing_is_written_without_his_yes(self):
        f=self.home/'a.txt';f.write_text('x');s.send('Phone',[str(f)]);self.answer(False);self.assertIn('said no',self.over('out')['say']);self.assertFalse(list((self.store/'Downloads').iterdir()))
        self.open=False;s.moves.clear();s.send('Phone',[str(f)]);self.assertEqual(self.over('out')['state'],'bad');self.assertIsNone(s.ask_card())
    def test_names_never_lead_out(self):
        for name,want in (('../../x.txt','x.txt'),('C:\\Windows\\a.dll','C_/Windows/a.dll'),('a/../../b','a/b'),('con.txt','_con.txt'),('x.txt:evil','x.txt_evil'),('photo\u202egpj.exe','photo_gpj.exe'),('/etc/passwd','etc/passwd')):self.assertEqual(s.safe(name).as_posix(),want)
        for name in ('','..','/','...',5):self.assertIsNone(s.safe(name))
    def test_strangers_are_refused(self):
        for ip in ('8.8.8.8','224.0.0.167','0.0.0.0','x','169.254.1.1','::1'):self.assertFalse(s.near(ip),ip)
        self.assertEqual(self.ask('upload?sessionId=a&fileId=0&token=b',b'x')[0],403)
        for body in ([],dict(info={},files={}),dict(info={},files={'0':dict(fileName='a',size=-1)}),dict(info={},files={'0':dict(fileName='..',size=1)}),dict(info={},files={'0':dict(fileName='a',size='1')})):self.assertEqual(self.ask('prepare-upload',body)[0],400,body)
        self.assertEqual(self.ask('nothing',b'')[0],404);codes=[self.ask('register',dict(alias='x'))[0] for _ in range(22)];self.assertIn(429,codes)
    def test_a_wrong_token_size_or_fingerprint_stops_it(self):
        out={};t=threading.Thread(target=lambda:out.update(r=self.ask('prepare-upload',dict(info=dict(alias='P'),files={'0':dict(id='0',fileName='a.txt',size=4,fileType='x',sha256='0'*64)}))));t.start();self.answer(True);t.join(5);r=json.loads(out['r'][1]);q=f"upload?sessionId={r['sessionId']}&fileId=0&token="
        self.assertEqual(self.ask(q+'wrong',b'abcd')[0],403);self.assertEqual(self.ask(q+r['files']['0'],b'abc')[0],400);self.assertEqual(self.ask(q+r['files']['0'],b'abcd')[0],422);self.assertFalse(list((self.store/'Downloads').iterdir()))
        with self.assertRaisesRegex(ValueError,'Another device'):s.line('127.0.0.1',self.port,'https',mark='AB'*32)
    def test_his_words_for_a_device(self):
        s.devices.clear()
        for i,(n,m,k) in enumerate((('Nice Pear','Pixel 9','mobile'),('Old one','Linux','desktop'))):s.devices[str(i)]=dict(id=str(i),name=n,model=m,kind=k,ip='192.168.1.2',port=1,protocol='https',at=i)
        for said,want in (('nice pear','0'),('Pixel 9','0'),('my phone','0'),('laptop','1'),('0','0')):self.assertEqual(s.chosen(said)['id'],want,said)
        s.devices['2']=dict(s.devices['0'],id='2',name='Green Apple')
        for said in ('my phone','','tv'):
            with self.assertRaises(ValueError,msg=said):s.chosen(said)
    def test_only_home_addresses_of_this_pc(self):
        text=b'Ethernet adapter ProtonVPN:\r\n\r\n   IPv4 Address. . . : 10.2.0.2\r\n   Subnet Mask . . : 255.255.255.255\r\n\r\nWireless LAN adapter Wi-Fi:\r\n\r\n   IPv4 Address. . . : 192.168.1.7\r\n   Subnet Mask . . : 255.255.255.0\r\n\r\nEthernet adapter vEthernet (WSL):\r\n\r\n   IPv4 Address. . : 172.30.208.1\r\n   Subnet Mask . . : 255.255.240.0\r\n'
        with patch('subprocess.run') as run:run.return_value.stdout=text;self.assertEqual(s.homes(),['192.168.1.7'])
class Mind(Base):
    def test_nyx_sends_only_after_a_card(self):
        with patch.dict(s.devices,{'P':dict(id='P',name='My phone',model='Pixel',kind='mobile',ip='192.168.1.9',port=1,protocol='https',at=time.monotonic())},clear=True),patch.object(s,'send',side_effect=lambda *a:self.sent.append(a) or dict(state='done',device='My phone',say='')):
            self.sent=[];(self.pc.home/'Desktop'/'cv.pdf').write_text('x');do=('share',dict(action='send',device='my phone',what='Desktop/cv.pdf'))
            self.say('send my cv to my phone',do,'[calm] Fine.',press='no');self.assertEqual(len(self.cards),1);self.assertIn('cv.pdf',str(self.cards[0]));self.assertFalse(self.sent)
            self.say('send my cv to my phone',do,'[calm] It is there.');self.assertEqual(len(self.sent),1)
if __name__=='__main__':unittest.main()
