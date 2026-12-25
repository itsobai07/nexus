"""Short, loose and nickname app names, with names taken from a real PC."""
import unittest
from unittest.mock import patch
import brain,catalog,operations
NAMES='''GCC|GIGABYTE Control Center|Proton VPN|UrbanVPN|Visual Studio|Visual Studio Code|Code|Google Chrome|Microsoft Edge|Blender 5.2|Docker Desktop|Git Bash|Git GUI|GitHub Desktop|NVIDIA App|NVIDIA GeForce NOW|Epic Games Launcher|Call of Duty WWII|Free Download Manager|Opera GX Browser|911 Operator|MSI Afterburner|MSI Afterburner skin format reference|Snipping Tool|SnippingTool|ChatGPT|PowerPoint|Word|EXCEL|Task Manager|Sound Recorder|Windows Defender Firewall with Advanced Security|Unity|Play FIFA 23|Marvel's Spider-Man Miles Morales|Python 3.13 (64-bit)|Python 3.13 Manuals (64-bit)|WhatsApp|News|Journal'''.split('|')
class Names(unittest.TestCase):
    def setUp(self):
        p=patch.object(catalog,'inventory',lambda refresh=False:{e.key:e for e in (catalog.Entry(n,'Start',n+'!App') for n in NAMES)});p.start();self.addCleanup(p.stop)
    def test_a_short_name_opens_the_app(self):
        for said,app in {'gigabyte':'GIGABYTE Control Center','gigabyte control':'GIGABYTE Control Center','proton':'Proton VPN','vsc':'Visual Studio Code','blender':'Blender 5.2','docker':'Docker Desktop','github':'GitHub Desktop','git hub':'GitHub Desktop','geforce':'NVIDIA GeForce NOW','nvidia':'NVIDIA App',
            'epic':'Epic Games Launcher','cod':'Call of Duty WWII','fdm':'Free Download Manager','opera':'Opera GX Browser','afterburner':'MSI Afterburner','chat gpt':'ChatGPT','gpt':'ChatGPT','ppt':'PowerPoint','fifa':'Play FIFA 23','spider man':"Marvel's Spider-Man Miles Morales",'python':'Python 3.13 (64-bit)','snipping':'SnippingTool','whats':'WhatsApp','the docker app':'Docker Desktop'}.items():
            found=catalog.find(said);self.assertIsInstance(found,catalog.App,said);self.assertEqual(found.name.replace(' ',''),app.replace(' ',''),said)
    def test_two_that_fit_are_shown_to_choose(self):self.assertEqual({a.name for a in catalog.find('vpn')},{'Proton VPN','UrbanVPN'});self.assertGreater(len(catalog.find('git')),1)
    def test_ordinary_words_are_no_apps(self):
        for said in ('the door','my day','new tab','music','my code','what','wait what','sound','fire','a file','my mind','world war','up','it','water','my heart','the news of today','hello','control','my manager'):self.assertEqual(catalog.find(said),[],said)
    def test_open_windows_are_found_the_same_way(self):
        rows=[dict(id=str(i),name=n,title=t,canClose=True) for i,(n,t) in enumerate((('ProtonVPN.Client','Home'),('ChatGPT','ChatGPT'),('chrome','chat gpt tricks - Google Chrome'),('Code','main.py - Visual Studio Code'),('vlc','beats - VLC media player')))]
        for said,name in {'proton':'ProtonVPN.Client','vsc':'Code','vlc player':'vlc','google chrome':'chrome'}.items():self.assertEqual([r['name'] for r in operations.window_matches(said,rows)],[name],said)
        for said in ('the code','music','the door','control center'):self.assertEqual(operations.window_matches(said,rows),[],said)
    def test_the_mind_knows_his_apps(self):
        with patch.object(brain,'_known',''):text=brain.knows()
        self.assertIn('Blender 5.2',text);self.assertNotIn('Manuals',text);self.assertLess(len(text),40000)
if __name__=='__main__':unittest.main()
