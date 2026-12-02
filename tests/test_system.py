import json
import os
import tempfile
import unittest
from unittest.mock import patch
from incidentlab.simulator import simulate, intervene, SERVICES, FAULTS
from incidentlab.ml import Models, features
from incidentlab.agent import Investigator, validate_report, generate_report
from incidentlab.server import Application
from incidentlab.storage import AuditStore

class IncidentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models=Models(count=210)
        cls.agent=Investigator(cls.models)
    def test_reproducible_and_ground_truth_separated(self):
        a=simulate(42); b=simulate(42)
        self.assertEqual(a.observation,b.observation)
        self.assertNotIn('truth',a.observation)
        self.assertNotIn('fault',a.observation)
        self.assertNotIn('root',a.observation)
    def test_dependencies_receive_propagated_failure(self):
        e=simulate(42,'slow_query')
        for s in ('database','inventory','checkout','gateway'):
            self.assertGreater(e.observation['telemetry'][-1]['services'][s]['latency_ms'],e.observation['telemetry'][0]['services'][s]['latency_ms']+40)
    def test_injected_faults_detected_and_ranked(self):
        for fault in FAULTS:
            if not FAULTS[fault]['roots']: continue
            with self.subTest(fault=fault):
                e=simulate(777,fault)
                result=self.models.investigate(e.observation)
                self.assertTrue(result['detected'])
                self.assertIn(e.truth['root'],[r['service'] for r in result['ranking'][:3]])
    def test_healthy_case_has_no_action(self):
        result=self.agent.run(simulate(42,'healthy').observation)
        self.assertFalse(result['analysis']['detected'])
        self.assertIsNone(result['plan'])
    def test_intervention_requires_correct_service_and_action(self):
        e=simulate(19,'pool_exhaustion',root='inventory')
        wrong,success=intervene(e,'payment','reset_pool')
        self.assertFalse(success); self.assertTrue(wrong.truth['active'])
        after,success=intervene(e,'inventory','reset_pool')
        self.assertTrue(success); self.assertFalse(after.truth['active'])
        self.assertFalse(self.models.investigate(after.observation)['detected'])
    def test_arbitrary_command_rejected(self):
        with self.assertRaises(ValueError): intervene(simulate(),'database','rm -rf /')
    def test_report_references_observed_evidence(self):
        result=self.agent.run(simulate(42).observation)
        ids={e['id'] for e in result['evidence']}
        validate_report(result['report'],ids)
        self.assertTrue(result['plan'])
        self.assertTrue(set(result['plan']['evidence_ids']).issubset(ids))
    def test_hallucinated_citation_rejected(self):
        report={'summary':'test','hypotheses':[{'service':'database','explanation':'x','evidence_ids':['FAKE']}],'next_steps':[]}
        with self.assertRaises(ValueError): validate_report(report,{'EV-1'})
    def test_llm_cannot_add_executable_fields(self):
        report={'summary':'test','hypotheses':[],'next_steps':[],'command':'restart'}
        with self.assertRaises(ValueError): validate_report(report,set())
    def test_missing_llm_configuration_falls_back(self):
        with patch.dict(os.environ,{},clear=True):
            result=self.agent.run(simulate().observation,use_llm=True)
        self.assertEqual(result['generation']['status'],'fallback')
        self.assertTrue(result['report']['summary'])
    def test_mock_llm_protocol(self):
        class Response:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,n):return json.dumps({'choices':[{'message':{'content':json.dumps({'summary':'Observed elevated latency.','hypotheses':[{'service':'database','explanation':'Metrics elevated.','evidence_ids':['EV-1']}],'next_steps':['Review metrics']})}}],'usage':{'total_tokens':99}}).encode()
        with patch.dict(os.environ,{'INCIDENT_LLM_URL':'http://localhost:11434/v1/chat/completions','INCIDENT_LLM_MODEL':'test'}),patch('urllib.request.urlopen',return_value=Response()):
            report,metadata=generate_report({},[{'id':'EV-1'}],[])
        self.assertEqual(metadata['usage']['total_tokens'],99)
        self.assertEqual(report['hypotheses'][0]['service'],'database')
    def test_remote_plaintext_provider_rejected(self):
        with patch.dict(os.environ,{'INCIDENT_LLM_URL':'http://example.com/v1/chat/completions','INCIDENT_LLM_MODEL':'x'}):
            with self.assertRaises(ValueError): generate_report({},[],[])
    def test_severity_validation(self):
        for severity in [0,5,float('nan')]:
            with self.assertRaises(ValueError):simulate(severity=severity)
    def test_approval_is_explicit_and_one_use(self):
        with tempfile.TemporaryDirectory() as d:
            # Reuse trained models, but exercise the real application and audit store.
            with patch('incidentlab.server.Models',return_value=self.models):app=Application(d)
            incident=app.create({'seed':42,'fault':'pool_exhaustion'})
            result=app.investigate({'id':incident['id']})
            payload={'id':incident['id'],'plan_token':result['plan_token']}
            with self.assertRaises(ValueError):app.approve(payload)
            payload['approved']=True
            recovered=app.approve(payload)
            self.assertTrue(recovered['recovered'])
            with self.assertRaises(ValueError):app.approve(payload)
            self.assertEqual(app.audit.list()[0]['kind'],'recovery_approved')
    def test_audit_survives_reopen_and_handles_quoted_ids(self):
        with tempfile.TemporaryDirectory() as d:
            store=AuditStore(d+'/audit.db');store.append("case'42",'test',{'a':1})
            self.assertEqual(AuditStore(d+'/audit.db').list("case'42")[0]['payload'],{'a':1})

if __name__=='__main__':unittest.main()
