from unittest.mock import patch
import unittest,secrets,json
import diagnostics as dg,server,pairing

class Reports(unittest.TestCase):
    def setUp(self):
        self.s=server.Session()
        self.sample=dict(rows=[['Test','OK']],errors=[],limited=False)
        for key,value in [('diagnostics.collect',self.sample),('diagnostics.installed',True)]:
            guard=patch(key,return_value=value);mock=guard.start();self.addCleanup(guard.stop)
            if key.endswith('collect'):self.collect=mock
        guard=patch('models.Job',side_effect=AssertionError('unexpected model'))
        guard.start();self.addCleanup(guard.stop)
    def ask(self,text):
        return self.s.dispatch('command',dict(value=text,route='flash',tab='win'))
    def action(self,key,admin=False):
        return self.s.dispatch('command',dict(kind='diagnostic',value=dict(key=key,admin=admin)))
    def test_local_queries(self):
        for phrase,key in [('Check my laptop health','health'),('Show Defender status','defender'),
            ('Show scan results','defender'),('show system events','events'),('show my startup apps','startup'),
            ('list scheduled tasks','tasks'),('show network connections','network'),('show hardware information','hardware'),
            ('show process origins','origins')]:
            with self.subTest(phrase=phrase):
                reply=self.ask(phrase)
                self.assertEqual(reply['section'],'diagnostics')
                self.assertTrue(reply['private'])
                self.assertEqual(reply['report']['key'],key)
                self.assertFalse(self.collect.call_args.args[1])
    def test_admin_review_bound_to_approved_report(self):
        p=self.ask('Show services as administrator')['pending']
        self.assertIn('Windows services',p['title'])
        self.collect.assert_not_called()
        result=self.s.dispatch('confirm',dict(id=p['id'],key='other'))
        self.assertEqual(result['report']['key'],'services')
        self.assertTrue(self.collect.call_args.args[1])
        with self.assertRaises(ValueError):self.s.dispatch('confirm',p)
        self.collect.assert_called_once()
    def test_cancel_stop_expiry_and_guest(self):
        for event in ('deny','expire','stop'):
            p=self.action('events',True)['pending']
            if event=='deny':self.s.dispatch('cancel',{})
            if event=='stop':self.s.emergency_stop()
            if event=='expire':self.s.approvals.items[p['id']]=(0,'diagnostic',{})
            with self.assertRaises(ValueError):self.s.dispatch('confirm',p)
        with self.assertRaises(ValueError):pairing.Guest(self.s).call('command',dict(kind='diagnostic',value={'key':'events','admin':True}),secrets.token_hex(16))
        with self.assertRaises(ValueError):self.s.review('diagnostic',dict(key='events',admin=True),0,guest=True)
        self.collect.assert_not_called()
    def test_invalid_requests(self):
        for body in [dict(key='services',admin=True,cmd='run'),dict(key='service stop',admin=True),dict(key='events',admin=1),{},None,dict(key='health',admin=True)]:
            with self.assertRaises(ValueError):self.s.dispatch('command',dict(kind='diagnostic',value=body))
        self.collect.assert_not_called()
    def test_missing_service(self):
        with patch('diagnostics.installed',return_value=False):
            r=self.action('services',True)
            self.assertIn('not installed',r['message'])
            self.assertNotIn('pending',r)
        self.collect.assert_not_called()
    def test_stop_during_query_discards_results(self):
        def stop(*args):
            self.s.emergency_stop()
            return self.sample
        self.collect.side_effect=stop
        with self.assertRaises(ValueError):self.action('network')
    def test_corrupt_response(self):
        for data in ['oops','[]','{}','{"rows":[["a"]],"errors":[],"limited":false}']:
            with self.assertRaises(ValueError):dg.decode(data)
    def test_no_guessing(self):
        for text in ['do not show network connections','why is defender turned off','stop Windows services','show events and restart Windows','show services as administrator then open chrome','run a scan','show startp apps']:
            self.assertIsNone(dg.request(text))
    def test_health_does_not_invent_missing_values(self):
        with patch('telemetry.snapshot',return_value=dict(cpu=None,ram=95,free=32,apps=[])),patch('monitor.snapshot',return_value=dict(processes=[],services=[],errors=['Denied'])):
            data=dg.health()
        self.assertIn('Unavailable',str(data['rows']))
        self.assertIn('95%',str(data['rows']))
        self.assertIn('Denied',data['errors'])

class NativeReports(unittest.TestCase):
    def test_native_report_allowlist_and_pipe_policy(self):
        import subprocess,tempfile,actions,tasks
        from pathlib import Path
        if not tasks.win:return
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'Probe.exe'
            csc=actions.SYS.parent/'Microsoft.NET'/'Framework64'/'v4.0.30319'/'csc.exe'
            result=subprocess.run([str(csc),'/nologo','/target:exe','/main:Probe','/define:TEST_PIPE','/r:System.ServiceProcess.dll','/r:System.Management.dll','/r:System.Web.Extensions.dll','/out:'+str(out),str(dg.SOURCE),str(Path(__file__).with_name('ReportProbe.cs'))],capture_output=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stdout)
            probe=subprocess.run([str(out),'--policy'],capture_output=True,timeout=18)
            self.assertEqual(probe.returncode,0,probe.stderr)
            self.assertEqual(probe.stdout.strip(),b'OK')
            rejected=subprocess.run([str(dg.build()),'--local','invalid'],capture_output=True,timeout=5)
            self.assertEqual(rejected.returncode,2)
