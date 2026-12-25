"""Kali in NEXUS. No virtual machine is touched here: what would go to it is written down instead."""
import re,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import kali,kalitools as k,nyx,terminal
from test_brain import Base

class Kali(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.home=Path(t.name);self.sent=[]
        def remote(command,seconds=20,data=None,ip=None):self.sent.append(command);return self.answer
        self.answer=(0,'fine','')
        for p in (patch.object(nyx,'DATA',self.home),patch.object(kali,'remote',remote),patch.dict(kali._known,clear=True),patch.dict(kali._last,clear=True)):p.start();self.addCleanup(p.stop)
    def test_every_exercise_stays_inside_the_machine(self):
        for t in k.TOOLS.values():
            self.assertIn(t['group'],k.GROUPS)
            for e in t['tries'].values():
                line=k.line(e);self.assertTrue(e['read'] and all(why for _,why in e['parts']),line)
                for host in re.findall(r'\b\d+\.\d+\.\d+\.\d+\b|https?://([^/ :]+)',line):self.assertIn(host or '127.0.0.1',('127.0.0.1',))
                for ip in re.findall(r'\d+\.\d+\.\d+\.\d+',line):self.assertEqual(ip,'127.0.0.1')
                self.assertNotRegex(line,r'sudo|rm |[;&`$]')
                if '{file}' in line:self.assertIn(t['name'],k.SAMPLES)
        for _,_,steps in k.PATHS:
            for s in steps:name,e=s.split();self.assertIn(e,k.TOOLS[name]['tries'])
    def test_nothing_from_outside_becomes_a_command(self):
        for name,e,file in (('nmap; reboot','ports',''),('nmap','ports; reboot',''),('nmap','10.0.0.1',''),('file','kind','a b'),('file','kind','$(reboot)'),('file','kind','../../x'),('file','kind','-rf')):
            with self.assertRaises(ValueError,msg=(name,e,file)):kali.run(name,e,file)
        self.assertFalse(any('reboot' in c for c in self.sent))
        r=kali.run('NMAP','ports');self.assertEqual((r['line'],r['text']),('nmap 127.0.0.1','fine'));self.assertIn('timeout -k 3 55 nmap 127.0.0.1 2>&1',self.sent[-1])
        self.assertTrue(kali.command(*kali.found('file','kind'),'photo.jpg').endswith('~/nexus/files/photo.jpg'));self.assertNotIn('photo',kali.command(*kali.found('john','test'),'photo.jpg'))
    def test_a_file_goes_in_under_a_plain_name(self):
        f=self.home/'my $(holiday) photo.jpg';f.write_bytes(b'x')
        name=kali.bring(str(f))['file'];self.assertRegex(name,r'^[\w.-]+$');self.assertEqual(self.sent[-1],'cat > nexus/files/'+name);self.assertTrue(f.exists())
        with self.assertRaises(ValueError):kali.bring(str(self.home))
    def test_the_machine_is_known_by_its_key(self):
        self.assertIn('HostKeyAlias=nexus-kali',kali.options());self.assertIn('BatchMode=yes',kali.options());self.assertFalse(any(s[0]=='kali' for s in terminal.shells()))
        with patch.object(kali,'vm',return_value='8.8.8.8'),self.assertRaises(ValueError):kali.address(True)
    def test_offers(self):
        kali._known.update(have=['nmap','wireshark','hydra'],menu=[dict(name='x',program='nmap')])
        self.assertEqual(kali.offer('hydra'),'man hydra');self.assertEqual(kali.offer('lynis'),'sudo apt install lynis');self.assertEqual(kali.menu_line('x'),'man nmap')
        for bad in ('y','nmap; ls'):
            with self.assertRaises(ValueError):kali.menu_line(bad)
class Mind(Base):
    def test_nyx_runs_exercises_and_only_offers_the_rest(self):
        with patch.object(kali,'remote',return_value=(0,'22/tcp open ssh','')),patch.dict(kali._known,dict(have=['hydra']),clear=True):
            self.say('which ports are open on my kali',('kali',dict(action='run',tool='nmap',exercise='ports',path='')),'[calm] Only SSH.');self.assertIn('22/tcp open ssh',str(self.tool()))
            self.say('use hydra on a site',('kali',dict(action='run',tool='hydra',exercise='example.com',path='')),'[calm] No.');self.assertIn('not there',str(self.tool()))
if __name__=='__main__':unittest.main()
