"""Controlled experiments on actual services, with synthetic-model transfer evaluation."""
import json,secrets,threading,time
from pathlib import Path
import numpy as np
from shopping.services import NAMES,_context
from ml.pipeline.prediction_pipeline import Models
from generative_ai.investigator import Investigator

FAULTS={'inventory_delay': {'service': 'inventory', 'kind': 'delay', 'label': 'Inventory: slow responses'}, 'inventory_failure': {'service': 'inventory', 'kind': 'failure', 'label': 'Inventory: service outage'}, 'database_delay': {'service': 'database', 'kind': 'delay', 'label': 'Database: slow responses'}, 'database_failure': {'service': 'database', 'kind': 'failure', 'label': 'Database: service outage'}, 'payment_delay': {'service': 'payment', 'kind': 'delay', 'label': 'Payment: slow responses'}, 'payment_failure': {'service': 'payment', 'kind': 'failure', 'label': 'Payment: service outage'}, 'checkout_delay': {'service': 'checkout', 'kind': 'delay', 'label': 'Checkout: slow responses'}, 'checkout_failure': {'service': 'checkout', 'kind': 'failure', 'label': 'Checkout: service outage'}, 'gateway_delay': {'service': 'gateway', 'kind': 'delay', 'label': 'Gateway: slow responses'}, 'gateway_failure': {'service': 'gateway', 'kind': 'failure', 'label': 'Gateway: service outage'}, 'payment_timeout': {'service': 'payment', 'kind': 'timeout', 'label': 'Payment authorization deadline'}, 'database_timeout': {'service': 'database', 'kind': 'timeout', 'label': 'Database-service deadline'}, 'inventory_intermittent': {'service': 'inventory', 'kind': 'intermittent', 'label': 'Intermittent inventory errors'}, 'payment_intermittent': {'service': 'payment', 'kind': 'intermittent', 'label': 'Intermittent payment errors'}, 'gateway_throttle': {'service': 'gateway', 'kind': 'throttle', 'label': 'Gateway rate limiting (429)'}, 'payment_decline': {'service': 'payment', 'kind': 'decline', 'label': 'Demo payment declined (402)'}, 'checkout_conflict': {'service': 'checkout', 'kind': 'conflict', 'label': 'Checkout stock conflict (409)'}, 'checkout_bad_response': {'service': 'checkout', 'kind': 'bad_response', 'label': 'Invalid dependency response (502)'}, 'healthy': {'service': None, 'kind': 'none', 'label': 'Healthy control'}}
DEPENDENCIES={'gateway':['checkout'],'checkout':['inventory','payment'],'inventory':['database'],'payment':['database'],'database':[]}
class Lab:
    def __init__(self,service):
        self.service=service;self.lock=threading.RLock();self.state={'status':'idle','faults':FAULTS};self.approval=None
        path=Path(__file__).parents[1]/'ml/final_model/model.joblib'
        self.models=Models.from_artifact(path) if path.exists() else Models()
        self.investigator=Investigator(self.models)
        self.history=Path(__file__).parent/'runtime/experiments';self.history.mkdir(parents=True,exist_ok=True)
    def snapshot(self):
        with self.lock:return json.loads(json.dumps(self.state))
    def set_fault(self,service,kind):return self.service.call(service,'/_fault',{'kind':kind})
    def clear(self):
        for s in NAMES:self.set_fault(s,'none')
    def start(self,payload):
        fault=payload.get('fault','inventory_delay')
        if fault not in FAULTS:raise ValueError('Unknown experiment')
        with self.lock:
            if self.state['status'] in {'running','recovering','awaiting_recovery'}:raise ValueError('Finish or recover the current experiment first.')
            self.state={'status':'running','id':secrets.token_hex(6),'fault':fault,'faults':FAULTS,'window':0,'phase':'baseline'}
            self.approval=None
            threading.Thread(target=self.execute,args=(fault,bool(payload.get('use_llm',False))),daemon=True).start()
            return {'id':self.state['id'],'status':'running'}
    def sample(self):
        spans=[]
        for _ in range(2):
            _context.trace=secrets.token_hex(12)
            trace=_context.trace
            try:self.service.call('gateway','/_probe',{})
            except Exception:pass
            for s in NAMES:
                events=self.service.call(s,'/_metrics')['events']
                spans.extend(e for e in events if e['trace_id']==trace)
        values={}
        for s in NAMES:
            events=[e for e in spans if e['service']==s]
            if events:
                values[s]={m:float(np.mean([e[m] for e in events])) for m in ['latency_ms','cpu_pct','memory_pct','pool_pct','exclusive_ms']}
                values[s]['error_rate']=sum(e['status']>=400 for e in events)/len(events)
                values[s]['local_error_rate']=sum(e.get('local_failure',False) for e in events)/len(events)
                values[s]['observed']=True
            else:
                # Unreached downstream services are missing, not measured as healthy.
                values[s]={m:None for m in ['latency_ms','cpu_pct','memory_pct','pool_pct','exclusive_ms','error_rate','local_error_rate']}
                values[s]['observed']=False
        return values,spans
    def execute(self,fault,use_llm=False):
        try:
            self.clear();measurements=[];all_spans=[];definition=FAULTS[fault]
            started=time.perf_counter()
            for i in range(36):
                if i==8 and definition['service']:self.set_fault(definition['service'],definition['kind'])
                values,spans=self.sample();measurements.append({'window':i,'elapsed_seconds':round(time.perf_counter()-started,3),'services':values});all_spans.extend(spans)
                with self.lock:self.state.update(window=i+1,phase='baseline' if i<8 else 'fault' if definition['service'] else 'healthy control')
                time.sleep(.035)
            baseline={s:float(np.mean([w['services'][s]['exclusive_ms'] for w in measurements[:8] if w['services'][s]['observed']])) for s in NAMES}
            ranking=[]
            for s in NAMES:
                rows=[w['services'][s] for w in measurements[-6:] if w['services'][s]['observed']]
                if rows:
                    own=float(np.mean([v['exclusive_ms'] for v in rows]));errors=float(np.mean([v['local_error_rate'] for v in rows]))
                    ranking.append({'service':s,'exclusive_delta_ms':own-baseline[s],'local_error_rate':errors,'score':max(0,own-baseline[s])+1000*errors,'observed':True})
                else:ranking.append({'service':s,'exclusive_delta_ms':None,'local_error_rate':None,'score':-1,'observed':False})
            ranking.sort(key=lambda r:r['score'],reverse=True)
            detected=ranking[0]['score']>35;root=ranking[0]['service'] if detected else None
            # The legacy model requires full arrays. Make missingness explicit and skip transfer inference when downstream is unreached.
            missing=any(not w['services'][s]['observed'] for w in measurements for s in NAMES)
            legacy={'status':'not_evaluated','reason':'Some downstream services were not reached. Missing metrics are not fabricated.'}
            if not missing:
                observation={'services':NAMES,'dependencies':DEPENDENCIES,'telemetry':[{'window':w['window'],'services':{s:{m:w['services'][s][m] for m in ['latency_ms','error_rate','cpu_pct','memory_pct','pool_pct']} for s in NAMES}} for w in measurements],
                    'logs':[{'service':e['service'],'window':35,'message':e['message']} for e in all_spans[-30:] if e['message']], 'deployments':[],'window_seconds':None}
                result=self.investigator.run(observation,use_llm=use_llm)
                legacy={'status':'evaluated','result':result,'root':result['analysis']['ranking'][0]['service'],'detected':result['analysis']['detected'],
                        'interpretation':'Unvalidated transfer from synthetic training. CPU and memory definitions differ; do not use for automatic recovery.'}
            expected=definition['service']
            report={'source':'real HTTP service timings and SQL-backed shopping app','database':self.service.backend,
                'measured':{'detected':detected,'root':root,'ranking':ranking},'legacy_model':legacy,
                'evaluation':{'injected_service':expected,'trace_rule_correct':root==expected,
                    'legacy_correct':(legacy['root']==expected if legacy.get('detected') else expected is None) if legacy['status']=='evaluated' else None},
                'telemetry':measurements,'evidence':all_spans[-40:],
                'limitations':['Timeouts, throttling, declines and conflicts are injected handler responses, not a real external payment network or traffic-load benchmark.', 'Controlled faults in local service processes; not organic production incidents.',
                 'Latency is measured wall-clock time. CPU is process CPU during a request, not machine utilization.',
                 'Memory is process peak RSS divided by a declared 512 MiB reference budget, not a container limit.',
                 'Pool utilization is observed HTTP worker occupancy (8 slots), not a SQL connection pool.',
                 'Two probes per window; short test and fixed topology. No accuracy generalization claim.',
                 'Payment is a test authorization. No money moves. Healthy control does not exercise every user flow.']}
            with self.lock:
                self.approval=secrets.token_urlsafe(18) if expected else None
                self.state.update(status='awaiting_recovery' if expected else 'complete',report=report,approval_token=self.approval,
                    suggested_action={'service':root,'action':'clear controlled fault'} if root else None)
                self.save()
        except Exception as exc:
            self.clear()
            with self.lock:self.state.update(status='failed',error=type(exc).__name__);self.save()
    def recover(self,payload):
        with self.lock:
            if self.state['status']!='awaiting_recovery' or not self.approval or not secrets.compare_digest(str(payload.get('approval_token','')),self.approval):raise ValueError('Missing, stale, or consumed approval')
            if payload.get('approved') is not True:raise ValueError('Approval required')
            self.approval=None;self.state['approval_token']=None;self.state['status']='recovering'
            threading.Thread(target=self.verify_recovery,daemon=True).start();return {'status':'recovering'}
    def verify_recovery(self):
        try:
            # Explicit sandbox action clears injected controls, never restarts arbitrary host processes.
            self.clear();checks=[]
            for _ in range(6):checks.append(self.sample()[0]);time.sleep(.05)
            before=self.state['report']['telemetry'][:8]
            baseline=float(np.mean([w['services']['gateway']['latency_ms'] for w in before]))
            after=float(np.mean([w['gateway']['latency_ms'] for w in checks]));errors=float(np.mean([w['gateway']['error_rate'] for w in checks]))
            verified=errors==0 and after<max(40,baseline*3)
            with self.lock:
                self.state.update(status='complete',recovery={'verified':verified,'gateway_before_baseline_ms':baseline,'gateway_after_ms':after,'error_rate_after':errors,'samples':6,
                    'scope':'Cleared controlled faults in real running local services; measured fresh probe responses.'})
                self.save()
        except Exception as exc:
            with self.lock:self.state.update(status='failed',error=type(exc).__name__);self.save()
    def save(self):
        safe={k:v for k,v in self.state.items() if k!='approval_token'}
        (self.history/(self.state['id']+'.json')).write_text(json.dumps(safe,indent=2))
