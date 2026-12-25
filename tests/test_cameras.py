"""Street cameras: only public ones, only their own address, and the best ones at once. Nothing here asks the internet."""
import time,unittest
from unittest.mock import patch
import cameras,door,livemap,server

class Answer:
    def __init__(self,data,status=200,size=None):self.data=data;self.status=status;self.headers={'Content-Length':str(len(data) if size is None else size)};self.will_close=False
    def read1(self,n):part,self.data=self.data[:n],self.data[n:];return part
    def isclosed(self):return not self.data
class Line:
    def close(self):self.closed=True

class Cameras(unittest.TestCase):
    def setUp(self):
        cameras._have=(0,(),{});cameras._shots.clear();cameras._idle.clear();cameras.lines.clear();cameras._asked.clear()
        self.lists={}
        for p in (patch.object(livemap,'kept',lambda n:(time.time(),self.lists[n]) if n in self.lists else None),patch.object(cameras,'later',lambda n:cameras._asked.add(n))):p.start();self.addCleanup(p.stop)
        self.addCleanup(setattr,cameras,'_have',(0,(),{}))
    def test_busy_streets_are_there_before_any_list_has_come(self):
        r=cameras.look();busy=[c for c in r['cams'] if c['busy']]
        self.assertGreaterEqual(len(busy),18);self.assertEqual(r['cams'][:len(busy)],busy);self.assertTrue(r['more'])
        self.assertTrue(all(c['lat'] and c['lon'] and c['by'] and c['clock'] for c in busy))
        self.assertFalse(any('url' in c for c in r['cams']))
    def test_a_list_can_only_add_cameras_from_its_own_address(self):
        clip=lambda url,on='true':dict(commonName='A4/Mall',lat=51.5,lon=-.1,additionalProperties=[dict(key='available',value=on),dict(key='videoUrl',value=url)])
        self.lists=dict(london=[clip(cameras.LONDON+'00009.00001.mp4'),clip(cameras.LONDON+'00009.00002.mp4','false'),clip('https://evil.example/00009.00003.mp4'),clip(cameras.LONDON+'../x.mp4'),'bad',None],
            bandung=[dict(cctv_name='CCTV PASAR_BARU 02',lat='-6.9',lng='',stream_cctv='https://pelindung.bandung.go.id:3443/video/DAHUA/Neu.m3u8'),dict(cctv_name='x',stream_cctv='https://evil.example/video/DAHUA/Bad.m3u8')],
            delaware=dict(videoCameras=[dict(id='XCAM001',title='US 9 @ MAIN ST',lat=39,lon=-75,enabled=True),dict(id='../x',enabled=True),dict(id='XCAM002',enabled=False)]))
        got={c['id']:c for c in cameras.look()['cams']}
        self.assertIn('lon.00009.00001',got);self.assertEqual(got['bdg.Neu']['name'],'Pasar Baru, camera 2');self.assertIsNone(got['bdg.Neu']['lon']);self.assertEqual(got['de.XCAM001']['name'],'US 9 @ Main St')
        for gone in ('lon.00009.00002','lon.00009.00003','bdg.Bad','de.../x','de.XCAM002'):self.assertNotIn(gone,got)
        self.assertTrue(all(c['url'].startswith(('https://pelindung.bandung.go.id:3443/video/','https://video.deldot.gov/live/',cameras.LONDON,'https://kamera.vegvesen.no/public/','https://tdcctv.data.one.gov.hk/','https://opendata.toronto.ca/')) for c in cameras.every().values()))
    def test_the_page_can_name_no_other_address(self):
        self.assertEqual(cameras.address('bdg.Dalkaum/live.m3u8')[1],'https://pelindung.bandung.go.id:3443/video/HIKSVISION/Dalkaum.m3u8')
        self.assertEqual(cameras.address('bdg.Dalkaum/Dalkaum6.ts')[1],'https://pelindung.bandung.go.id:3443/video/HIKSVISION/Dalkaum6.ts')
        self.assertEqual(cameras.address('lon.00001.06502/shot.jpg')[1],cameras.LONDON+'00001.06502.jpg')
        for bad in ('','bdg.Dalkaum','bdg.Dalkaum/','bdg.Nobody/live.m3u8','bdg.Dalkaum/../../x.ts','bdg.Dalkaum//evil.example/x.ts','bdg.Dalkaum/https://evil.example/x.ts','bdg.Dalkaum/%2e%2e/x.ts','bdg.Dalkaum/x.html','bdg.Dalkaum/x.jpg','lon.00001.06502/live.m3u8','lon.00001.06502/other.mp4','hk.K121F/live.m3u8','bdg.Dalkaum/a.ts?x=\r\nHost: evil','@evil.example/live.m3u8'):
            with self.assertRaises(ValueError,msg=bad):cameras.address(bad)
        for cam in list(cameras.every())[:60]:
            for file in ('live.m3u8','a/b/c.ts','shot.jpg','clip.mp4'):
                try:url=cameras.address(cam+'/'+file)[1]
                except ValueError:continue
                self.assertEqual(url.split('/')[2],cameras.every()[cam]['url'].split('/')[2])
    def test_the_line_tells_how_far_it_is_and_is_used_again(self):
        line=Line()
        with patch.object(cameras,'ask',lambda url:(line,Answer(b'x'*40000))):
            parts=cameras.relay('bdg.Dalkaum/Dalkaum1.ts');self.assertEqual(next(parts),('video/mp2t',40000));next(parts)
            self.assertEqual({k:cameras.state('bdg.Dalkaum')[k] for k in ('step','got','size')},dict(step='film',got=16384,size=40000));self.assertEqual(sum(map(len,parts)),40000-16384)
        self.assertEqual(cameras.state('bdg.Dalkaum')['step'],'film done');self.assertEqual(cameras._idle['pelindung.bandung.go.id:3443'],[line])
    def test_light_is_only_the_newest_piece(self):
        lists={'https://video.deldot.gov/live/NCAM221.stream/playlist.m3u8':'#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nchunks_w1.m3u8','https://video.deldot.gov/live/NCAM221.stream/chunks_w1.m3u8':'#EXTM3U\n#EXTINF:8.5,\nmedia_1.ts\n#EXTINF:12.25,\nmedia_2.ts\n'}
        with patch.object(cameras,'read',lambda url:lists[url]):kind,text=list(cameras.relay('de.NCAM221/light.m3u8'))
        self.assertIn(b'#EXTINF:12.25,\nmedia_2.ts\n#EXT-X-ENDLIST',text);self.assertNotIn(b'media_1',text)
        for bad in ('#EXTM3U\n','#EXTM3U\n#EXTINF:5,\nhttps://evil.example/a.ts\n'):
            with patch.object(cameras,'read',lambda url:bad):
                with self.assertRaises(ValueError):next(cameras.relay('bdg.Dalkaum/light.m3u8'))
    def test_a_dead_or_endless_camera_ends_cleanly(self):
        for answer in (Answer(b'no',404),Answer(b'x',size=99_000_000)):
            line=Line()
            with patch.object(cameras,'ask',lambda url:(line,answer)):
                with self.assertRaisesRegex(ValueError,'switched off'):next(cameras.relay('de.NCAM221/live.m3u8'))
            self.assertTrue(line.closed)
        self.assertEqual(cameras.state('nobody'),dict(step=''))
    def test_a_small_picture_is_asked_once_a_minute(self):
        asked=[]
        with patch.object(cameras,'ask',lambda url:(asked.append(url),(Line(),Answer(b'jpg')))[1]):
            for _ in range(3):self.assertEqual(list(cameras.relay('lon.00001.06502/shot.jpg')),[('image/jpeg',3),b'jpg'])
        self.assertEqual(len(asked),1)
    def test_guests_and_the_lock_screen_get_no_picture(self):
        for who in ('locked','guest'):
            with patch.object(door,'who',who):
                replies=[]
                class Fake:
                    headers={};reply=lambda self,code,*a:replies.append(code)
                server.Handler.film(Fake(),'lon.00001.06502/shot.jpg');self.assertEqual(replies,[403])
if __name__=='__main__':unittest.main()
