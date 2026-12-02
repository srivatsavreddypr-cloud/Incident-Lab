"""Local-only HTTP application. Recovery endpoints mutate the simulator, never the host."""
import json
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from .simulator import FAULTS, SERVICES, simulate, intervene
from .ml import Models
from .agent import Investigator
from .storage import AuditStore

STATIC=Path(__file__).with_name('static')

class Application:
    def __init__(self, artifact_dir='artifacts', model_path=None):
        self.models=Models.from_artifact(model_path) if model_path else Models()
        self.investigator=Investigator(self.models)
        self.artifact_dir=Path(artifact_dir)
        self.audit=AuditStore(self.artifact_dir/'audit.sqlite')
        self.incidents={}
        self.lock=threading.RLock()
        self.token=secrets.token_urlsafe(24)
    def create(self, payload):
        fault=payload.get('fault','pool_exhaustion')
        seed=int(payload.get('seed',42)); severity=float(payload.get('severity',1))
        episode=simulate(seed,fault,severity=severity)
        iid=secrets.token_hex(6)
        with self.lock:
            if len(self.incidents)>=100:
                del self.incidents[next(iter(self.incidents))]
            self.incidents[iid]={'episode':episode,'investigation':None,'plan_token':None}
            self.audit.append(iid,'injected',{'scenario':fault,'seed':seed,'severity':severity})
        return {'id':iid,'observation':episode.observation,'scenario':FAULTS[fault]['label']}
    def investigate(self,payload):
        iid=payload['id']
        with self.lock:
            state=self.incidents[iid]
            result=self.investigator.run(state['episode'].observation,bool(payload.get('use_llm',False)))
            token=secrets.token_urlsafe(18) if result['plan'] else None
            state.update(investigation=result,plan_token=token)
            self.audit.append(iid,'investigated',{'plan':result['plan'],'generation':result['generation'], 'report':result['report']})
            return dict(result,plan_token=token)
    def approve(self,payload):
        iid=payload['id']
        with self.lock:
            state=self.incidents[iid]
            expected=state['plan_token']
            if not expected or not secrets.compare_digest(str(payload.get('plan_token','')),expected):
                raise ValueError('Plan is absent, stale, or already executed. Investigate again.')
            if payload.get('approved') is not True:
                raise ValueError('Explicit approval is required')
            plan=state['investigation']['plan']
            state['plan_token']=None
            after,matched=intervene(state['episode'],plan['service'],plan['action'])
            checked=self.models.investigate(after.observation)
            state['episode']=after
            result={'recovered':bool(matched and not checked['detected']), 'post_analysis':checked,
                    'observation':after.observation,'executed_plan':plan,
                    'scope':'Counterfactual simulator intervention; no real service was changed.'}
            self.audit.append(iid,'recovery_approved',result)
            return result


def serve(host='127.0.0.1',port=8765,artifact_dir='artifacts',model_path=None):
    if host not in {'127.0.0.1','localhost'}:
        raise ValueError('This development server binds to loopback only')
    app=Application(artifact_dir,model_path)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,format,*args):
            pass
        def send(self,status,data,kind='application/json'):
            raw=json.dumps(data).encode() if kind=='application/json' else data
            self.send_response(status)
            self.send_header('Content-Type',kind)
            self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers(); self.wfile.write(raw)
        def valid_host(self):
            return self.headers.get('Host') in {f'localhost:{port}',f'127.0.0.1:{port}'}
        def do_GET(self):
            if not self.valid_host(): return self.send(403,{'error':'Invalid host'})
            path=urlparse(self.path).path
            if path=='/api/config':
                return self.send(200,{'csrf_token':app.token,'scenarios':FAULTS,'services':SERVICES,
                    'llm_configured':bool(os.getenv('INCIDENT_LLM_URL') and os.getenv('INCIDENT_LLM_MODEL'))})
            if path=='/api/model-comparison':
                from ml.constant.training_pipeline import ROOT
                target=ROOT/'reports'/'model_comparison.json'
                return self.send(200,json.loads(target.read_text()) if target.exists() else {'pending':True})
            if path=='/api/audit': return self.send(200,app.audit.list())
            if path=='/api/benchmark':
                target=app.artifact_dir/'benchmark.json'
                return self.send(200,json.loads(target.read_text()) if target.exists() else {'pending':True})
            files={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}
            if path not in files: return self.send(404,{'error':'Not found'})
            kind={'/':'text/html; charset=utf-8','/app.js':'text/javascript; charset=utf-8','/style.css':'text/css; charset=utf-8'}[path]
            self.send(200,(STATIC/files[path]).read_bytes(),kind)
        def do_POST(self):
            if not self.valid_host(): return self.send(403,{'error':'Invalid host'})
            origin=self.headers.get('Origin')
            if origin and origin not in {f'http://localhost:{port}',f'http://127.0.0.1:{port}'}:
                return self.send(403,{'error':'Invalid origin'})
            if not secrets.compare_digest(self.headers.get('X-CSRF-Token',''),app.token):
                return self.send(403,{'error':'Invalid request token'})
            try:
                n=int(self.headers.get('Content-Length','0'))
                if n<1 or n>16384: raise ValueError('Invalid request size')
                payload=json.loads(self.rfile.read(n))
                if not isinstance(payload,dict): raise ValueError('Expected JSON object')
                route={'/api/incidents':app.create,'/api/investigate':app.investigate,'/api/approve':app.approve}.get(self.path)
                if not route: return self.send(404,{'error':'Not found'})
                return self.send(200,route(payload))
            except (ValueError,KeyError,TypeError,OverflowError) as exc:
                return self.send(400,{'error':str(exc) if isinstance(exc,ValueError) else 'Invalid request or expired incident'})
            except Exception:
                return self.send(500,{'error':'Internal error; inspect the local server'})
    httpd=ThreadingHTTPServer((host,port),Handler)
    print(f'Incident Lab ready: http://{host}:{port}',flush=True)
    httpd.serve_forever()
