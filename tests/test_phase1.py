import json, tempfile, unittest, threading
from pathlib import Path
from unittest.mock import patch, MagicMock
import server, models, nyx

class PhaseOne(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = patch.object(nyx, 'DATA', Path(temp.name))
        folder.start()
        self.addCleanup(folder.stop)
        gate = patch.object(models,'gate',models.Gate())
        gate.start()
        self.addCleanup(gate.stop)
        self.s = server.Session()

    def test_local_first(self):
        with patch('models.Job') as job:
            for t in ('Hello!', 'Hi NYX', 'What is my name?'):
                self.assertIn('NitroCrack', self.s.dispatch('command',dict(value=t,route='flash'))['message'])
            for t in ('What time is it?', 'Memory usage', 'Stop'):
                self.assertIn('message',self.s.dispatch('command',dict(value=t,route='flash')))
            job.assert_not_called()

    def test_secrets(self):
        p=nyx.DATA/'test.env'
        for data in ('abc1234567890','DEEPSEEK_API_KEY="abc1234567890"'):
            p.write_text(data)
            self.assertEqual(nyx.read_key(p, 'DEEPSEEK_API_KEY'),'abc1234567890')
        p.write_text('one\ntwo')
        self.assertFalse(nyx.read_key(p, 'DEEPSEEK_API_KEY'))
        self.assertRaises(ValueError,nyx.safe_text,'password: do not send')

    def test_budget_persistent(self):
        for balance in (499999,500001):
            self.assertRaises(ValueError,nyx.reserve,1000,balance)
        self.assertEqual((nyx.CAP,nyx.FLOOR),(1600000,500000))
        slot=nyx.reserve(1590000,3000000)
        self.assertRaises(ValueError,nyx.reserve,10001,3000000)
        nyx.settle(slot,100)
        self.assertEqual(nyx.spending()['spent'],100)
        self.assertRaises(ValueError,nyx.reserve,1600000,3000000)

    def test_memory(self):
        data={'preferences':['Short replies'],'projects':['NEXUS']}
        self.s.dispatch('memory',{'save':data})
        self.assertEqual(server.Session().dispatch('memory',{}),data)
        self.assertRaises(ValueError,self.s.dispatch,'memory',{'save':{'facts':['password: test']}})
        self.s.dispatch('memory',{'save':{}})
        self.assertEqual(self.s.dispatch('memory',{}),{})

    def test_flash(self):
        with patch('nyx.key',return_value='fake-secret'),patch('nyx.balance',return_value=1370000),patch('http.client.HTTPSConnection') as conn:
            r=conn.return_value.getresponse.return_value
            r.status=200
            r.readline.side_effect=[b'data: {"choices":[{"delta":{"content":"Hi"}}]}\n',
                    b'data: {"choices":[],"usage":{"prompt_tokens":45,"completion_tokens":2}}\n',b'data: [DONE]\n']
            self.s.dispatch('command',{'route':'flash','value':'Tell me a joke'})
            j=self.s.job
            j.thread.join(2)
            self.assertEqual(j.error,'')
            self.assertEqual(j.text,'Hi')
            body=json.loads(conn.return_value.request.call_args.args[2])
            self.assertIn('NitroCrack',body['messages'][0]['content'])
            self.assertEqual(body['thinking']['type'],'disabled')
            self.assertEqual(body['model'],'deepseek-flash')
            self.assertTrue(nyx.spending()['spent'])
            self.assertNotIn('fake-secret',str(j.read()))

    def test_reserve_blocks_post(self):
        with patch('nyx.key',return_value='fake-secret'),patch('nyx.balance',return_value=500000),patch('http.client.HTTPSConnection') as conn:
            self.s.dispatch('command',{'route':'flash','value':'tell me a story'})
            self.s.job.thread.join(1)
            conn.return_value.request.assert_not_called()
            self.assertIn('reserve',self.s.job.error)

    def simulate_flash(self,text,name,args,reason='tool_calls',**options):
        def chunk(delta,finish=None):
            obj=dict(choices=[dict(delta=delta,finish_reason=finish)])
            return b'data: '+json.dumps(obj).encode()+b'\n'
        raw=json.dumps(args)
        frames=[chunk({'tool_calls':[dict(index=0,id='abc',type='function',function=dict(name=name,arguments=raw[:4]))]}),
                chunk({'tool_calls':[dict(index=0,function=dict(arguments=raw[4:]))]}),
                chunk({},reason),b'data: {"choices":[],"usage":{"prompt_tokens":900,"completion_tokens":33}}\n',
                b'data: [DONE]\n']
        with patch('nyx.key',return_value='fake-secret'),patch('nyx.balance',return_value=1370000),patch('http.client.HTTPSConnection') as conn:
            response=conn.return_value.getresponse.return_value
            response.status=200
            response.readline.side_effect=frames
            self.s.dispatch('command',dict(value=text,route='flash',tab='here',**options))
            job=self.s.job
            job.thread.join(2)
            self.assertTrue(job.done)
            body=json.loads(conn.return_value.request.call_args.args[2])
            return job.read(),dict(id=job.id,tab='here'),body

    def test_flash_context_and_single_execution(self):
        with patch('actions.launch',return_value='Sent to VMware.') as launch:
            self.s.dispatch('command',dict(value='Open Kali',tab='here'))
            launch.reset_mock()
            job,ticket,body=self.simulate_flash('Could you bring that one back for me?',
                'open_app',{'app':'Kali'},history=['I was working on my lab','Tell me more.'])
            self.assertTrue(job['actionReady'],job)
            self.assertIn('Kali',body['messages'][0]['content'])
            self.assertIn('lab',body['messages'][1]['content'])
            self.assertIn('open_app',[t['function']['name'] for t in body['tools']])
            launch.assert_not_called()
            self.assertRaises(ValueError,self.s.dispatch,'resolve',dict(ticket,tab='other'))
            self.assertEqual(self.s.dispatch('resolve',ticket)['message'],'Sent to VMware.')
            self.assertRaises(ValueError,self.s.dispatch,'resolve',ticket)
            launch.assert_called_once_with('Kali')

    def test_talk_mode_does_not_offer_or_accept_actions(self):
        job,ticket,body=self.simulate_flash('Open Kali','open_app',{'app':'Kali'},talkOnly=True)
        self.assertNotIn('tools',body)
        self.assertFalse(job['actionReady'])
        self.assertRaises(ValueError,self.s.dispatch,'resolve',ticket)

    def test_stop_prevents_action(self):
        job,ticket,_=self.simulate_flash('Get my browser ready','open_app',{'app':'Chrome'})
        self.assertTrue(job['actionReady'])
        self.s.cancel()
        self.assertRaises(ValueError,self.s.dispatch,'resolve',ticket)

    def test_approval_for_inferred_app(self):
        with patch('actions.launch',return_value='Notepad is open.') as launch:
            job,ticket,_=self.simulate_flash('I need a blank place to type','open_app',{'app':'Notepad'})
            offer=self.s.dispatch('resolve',ticket)['pending']
            launch.assert_not_called()
            self.assertIn('Notepad',offer['title'])
            self.s.dispatch('confirm',{'id':offer['id']})
            launch.assert_called_once_with('Notepad')

    def test_flash_search_with_explicit_query(self):
        with patch('actions.browser_search',return_value='Sent.') as search:
            job,ticket,_=self.simulate_flash('Find guitar lessons on YouTube in my browser',
                'search_browser',dict(site='youtube',query='guitar lessons',browser='Chrome'))
            self.s.dispatch('resolve',ticket)
            search.assert_called_once_with('Chrome','youtube','guitar lessons')

    def test_unapproved_search_is_shown(self):
        with patch('actions.browser_search') as search:
            job,ticket,_=self.simulate_flash('Find more about that',
                'search_browser',dict(site='google',query='university',browser='Chrome'))
            offer=self.s.dispatch('resolve',ticket)['pending']
            self.assertEqual(offer['preview'],'university')
            search.assert_not_called()

    def test_partial_tool_cannot_run(self):
        job,ticket,_=self.simulate_flash('Could you get me my browser?','open_app',{'app':'Chrome'},reason='length')
        self.assertFalse(job['actionReady'])
        self.assertRaises(ValueError,self.s.dispatch,'resolve',ticket)

    def test_arbitrary_executable_is_rejected(self):
        job,ticket,_=self.simulate_flash('Get me a text editor','open_app',{'app':'unknown.exe'})
        self.assertFalse(job['actionReady'])
        self.assertRaises(ValueError,self.s.dispatch,'resolve',ticket)

    def test_pro_manual(self):
        with patch('models.Job') as job:
            r=self.s.dispatch('command',{'route':'pro','value':'Help write code'})
            self.assertIn('Pro',r['pending']['title'])
            job.assert_not_called()
            self.s.cancel()
            self.assertRaises(ValueError,self.s.dispatch,'confirm',{'id':r['pending']['id']})

    def test_close_is_local_and_needs_review(self):
        app=dict(id='abc',name='chrome',pid=1,hw=42,end=True)
        with patch('tasks.apps',return_value=[app]) as apps,patch('tasks.act') as act,patch('models.Job') as job:
            request=dict(value='Close Chrome.',route='flash')
            r=self.s.dispatch('command',request)
            self.assertEqual(r['pending']['kind'],'close')
            self.s.emergency_stop()
            self.assertRaises(ValueError,self.s.dispatch,'confirm',{'id':r['pending']['id']})
            apps.return_value=[app,dict(app,id='xyz')]
            self.assertRaises(ValueError,self.s.dispatch,'command',request)
            act.assert_not_called()
            job.assert_not_called()

    def test_fragmented_short_response(self):
        with patch('nyx.key',return_value='fixture'),patch('http.client.HTTPSConnection') as client:
            response=client.return_value.getresponse.return_value
            response.status=200
            response.getheader.return_value='audio/pcm'
            response.read1.side_effect=[b'ab']*1024+[b'']
            self.assertEqual(len(b''.join(nyx.fish('Window minimized.'))),2048)

    def test_fish_free_natural_speed(self):
        with patch('nyx.key',return_value='fake'),patch('http.client.HTTPSConnection') as client:
            conn=client.return_value
            response=conn.getresponse.return_value
            response.status=200
            response.getheader.return_value='audio/pcm'
            response.read1.side_effect=[b'1234',b'']
            self.assertEqual(list(nyx.fish('Hello, NitroCrack.')),[b'1234'])
            method,path,body,headers=conn.request.call_args.args
            self.assertEqual((method,path,headers['model']),('POST','/v1/tts','s3-pro-free'))
            self.assertNotIn('prosody',json.loads(body))
            self.assertEqual(json.loads(body)['reference_id'],'3a282488a59c4557b2ae958250d3d9a5')
            response.status=402
            self.assertRaises(ValueError,list,nyx.fish('Hello.'))
            self.assertRaises(ValueError,list,nyx.fish('\u0645\u0631\u062d\u0628\u0627'))
            self.assertEqual(conn.request.call_count,2)

    def test_a_cut_answer_costs_little_and_notes_stay_local(self):
        nyx.memory({'save':{'facts':['local data only']}})
        with patch('nyx.key',return_value='fake-secret'),patch('nyx.balance',return_value=1370000),patch('http.client.HTTPSConnection') as conn:
            r=conn.return_value.getresponse.return_value
            r.status=200
            r.readline.return_value=b''
            self.s.dispatch('command',dict(route='flash',value='Tell me a joke'))
            j=self.s.job
            j.thread.join(2)
            self.assertIn('interrupted',j.error)
            seen=nyx.spending();self.assertEqual(seen['held'],0);self.assertTrue(0<seen['spent']<20000,seen)
            self.assertNotIn(b'local data only',conn.return_value.request.call_args.args[2])
