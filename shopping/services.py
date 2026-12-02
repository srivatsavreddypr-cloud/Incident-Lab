"""Five loopback HTTP services. Measurements are collected from real request execution."""
import hashlib,json,os,resource,secrets,threading,time,urllib.request,urllib.error
from collections import deque
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from shopping.database.store import Store,StoreError

NAMES=['gateway','checkout','inventory','payment','database']
STATIC=Path(__file__).parent/'static'
_context=threading.local()
class ServiceError(Exception):
    def __init__(self,message,status=503):
        super().__init__(message);self.status=status

class Service:
    def __init__(self,name,base,secret,runtime,backend,mysql):
        self.name=name;self.base=base;self.secret=secret
        self.events=deque(maxlen=12000);self.lock=threading.RLock();self.sequence=0
        self.fault={'kind':'none','until':0};self.active=0;self.pool=threading.BoundedSemaphore(8)
        self.store=Store(runtime,backend,mysql) if name=='database' else None
        self.fault_requests=0;self.csrf=secrets.token_urlsafe(24);self.lab=None;self.backend=backend
    def call(self,service,path,payload=None):
        start=time.perf_counter()
        headers={'Content-Type':'application/json','X-Internal-Key':self.secret,'X-Trace-ID':getattr(_context,'trace',secrets.token_hex(8))}
        request=urllib.request.Request(f'http://127.0.0.1:{self.base+NAMES.index(service)}{path}',data=json.dumps(payload).encode() if payload is not None else None,headers=headers)
        try:
            with urllib.request.urlopen(request,timeout=5) as res:return json.load(res)
        except urllib.error.HTTPError as exc:
            try:message=json.load(exc).get('error','Dependency unavailable')
            except Exception:message='Dependency unavailable'
            if exc.code==400:raise StoreError(message)
            raise ServiceError(message,exc.code)
        except (urllib.error.URLError,TimeoutError):raise ServiceError(f'{service}: request deadline exceeded')
        finally:_context.child_ms=getattr(_context,'child_ms',0)+(time.perf_counter()-start)*1000
    def db(self,action,payload=None):return self.call('database','/operation',{**(payload or {}),'action':action})
    def run_route(self,path,payload):
        if self.name=='database':return self.store.handle(payload['action'],payload)
        if self.name=='inventory':
            if path=='/probe':return self.db('probe')
            return self.db('get_cart',payload)
        if self.name=='payment':
            self.db('health');return {'authorized':True,'mode':'demo','money_moved':False}
        if self.name=='checkout':
            if path=='/probe':self.call('inventory','/probe',{});self.call('payment','/authorize',{});return {'ok':True}
            if path=='/quote':return self.call('inventory','/quote',payload)
            if path=='/place':
                # Idempotency and stock changes are enforced atomically by the database service.
                self.call('payment','/authorize',{});return self.db('checkout',payload)
        if self.name=='gateway' and path=='/_probe':return self.call('checkout','/probe',{})
        raise StoreError('Unknown service operation')
    def observe(self,path,status,start,cpu_start,local_message):
        elapsed=(time.perf_counter()-start)*1000
        child=getattr(_context,'child_ms',0)
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if os.uname().sysname!='Darwin':rss*=1024
        with self.lock:
            self.sequence+=1
            self.events.append({'seq':self.sequence,'time':time.time(),'service':self.name,'route':path,'status':status,
                'trace_id':_context.trace,'latency_ms':elapsed,'exclusive_ms':max(0,elapsed-child),
                'cpu_pct':min(100,100*(time.process_time()-cpu_start)/max(elapsed/1000,.000001)),
                'memory_pct':min(100,100*rss/(512*1024*1024)), 'pool_pct':100*self.active/8,
                'local_failure':status>=400 and bool(local_message),
                'message':local_message or ('dependency request failed' if status>=500 else '')})
    def make_server(self):
        service=self;port=self.base+NAMES.index(self.name)
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def send(self,status,data,content_type='application/json',cookie=None):
                raw=json.dumps(data).encode() if content_type=='application/json' else data
                self.send_response(status);self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(raw)))
                self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
                self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
                if cookie:self.send_header('Set-Cookie',cookie)
                self.end_headers();self.wfile.write(raw)
            def internal(self):return secrets.compare_digest(self.headers.get('X-Internal-Key',''),service.secret)
            def do_GET(self):self.handle_request()
            def do_POST(self):self.handle_request()
            def handle_request(self):
                path=urlparse(self.path).path;payload={};cookie=None
                if self.headers.get('Host') not in {f'localhost:{port}',f'127.0.0.1:{port}'}:return self.send(403,{'error':'Invalid host'})
                if service.name!='gateway' and not self.internal():return self.send(403,{'error':'Internal service'})
                try:
                    if self.command=='POST':
                        length=int(self.headers.get('Content-Length','0'))
                        if not 0<length<=20000:raise StoreError('Invalid request size')
                        payload=json.loads(self.rfile.read(length))
                        if not isinstance(payload,dict):raise StoreError('Expected object')
                    if path in {'/_metrics','/_fault','/_probe'} and not self.internal():return self.send(403,{'error':'Internal operation'})
                    if path=='/_metrics':
                        with service.lock:return self.send(200,{'events':list(service.events),'last_seq':service.sequence})
                    if path=='/_fault':
                        if self.command!='POST':return self.send(405,{'error':'POST required'})
                        if payload.get('kind') not in {'none','delay','failure','timeout','intermittent','throttle','decline','conflict','bad_response'}:raise StoreError('Unknown fault')
                        with service.lock:
                            service.fault={'kind':payload['kind'],'until':time.time()+90};service.fault_requests=0
                        return self.send(200,{'ok':True})
                    if service.name=='gateway' and self.command=='GET':
                        files={'/':'index.html','/ops':'ops.html','/app.js':'app.js','/style.css':'style.css','/ops.js':'ops.js'}
                        if path in files:
                            kind='text/html' if files[path].endswith('html') else 'text/css' if files[path].endswith('css') else 'text/javascript'
                            return self.send(200,(STATIC/files[path]).read_bytes(),kind+'; charset=utf-8')
                        if path=='/api/config':return self.send(200,{'csrf':service.csrf,'backend':service.backend,'payment_mode':'demo','services':{n:service.base+i for i,n in enumerate(NAMES)}})
                    if service.name=='gateway' and self.command=='POST' and not self.internal():
                        origin=self.headers.get('Origin')
                        if origin and origin not in {f'http://127.0.0.1:{port}',f'http://localhost:{port}'}:return self.send(403,{'error':'Invalid origin'})
                        if not secrets.compare_digest(self.headers.get('X-CSRF-Token',''),service.csrf):return self.send(403,{'error':'Invalid request token'})
                    if service.name=='gateway' and path.startswith('/api/lab/'):
                        with service.lock:
                            if service.lab is None:
                                from shopping.experiments import Lab
                                service.lab=Lab(service)
                        if path=='/api/lab/state' and self.command=='GET':return self.send(200,service.lab.snapshot())
                        if path=='/api/lab/start' and self.command=='POST':return self.send(200,service.lab.start(payload))
                        if path=='/api/lab/recover' and self.command=='POST':return self.send(200,service.lab.recover(payload))
                        return self.send(404,{'error':'Unknown experiment endpoint'})
                except (ValueError,KeyError,TypeError) as exc:return self.send(400,{'error':str(exc)})
                # Measure actual execution, including network waits and fault-induced failures.
                _context.trace=self.headers.get('X-Trace-ID',secrets.token_hex(8));_context.child_ms=0
                start=time.perf_counter();cpu=time.process_time();status=200;message=''
                service.pool.acquire()
                with service.lock:service.active+=1
                try:
                    with service.lock:
                        fault=dict(service.fault);service.fault_requests+=1;fault_request=service.fault_requests
                    if time.time()<fault['until']:
                        kind=fault['kind']
                        if kind=='delay':
                            time.sleep(.12);message='request processing exceeded latency budget'
                        elif kind=='timeout':
                            time.sleep(.35);message='request deadline exceeded';raise ServiceError(message,504)
                        elif kind=='intermittent' and fault_request%2==0:
                            message='transient service failure';raise ServiceError(message,503)
                        elif kind in {'failure','throttle','decline','conflict','bad_response'}:
                            code,text={'failure':(503,'Service temporarily unavailable'),
                                'throttle':(429,'Request rate limit reached. Try again shortly.'),
                                'decline':(402,'Demo payment declined. No order was placed.'),
                                'conflict':(409,'Checkout stock conflict. Refresh your cart before retrying.'),
                                'bad_response':(502,'Dependency response could not be validated.')}[kind]
                            message=text;raise ServiceError(text,code)
                    if service.name!='gateway' or path=='/_probe':result=service.run_route(path,payload)
                    else:
                        cookies=SimpleCookie(self.headers.get('Cookie',''));token=cookies['shop_session'].value if 'shop_session' in cookies else ''
                        if path in {'/api/login','/api/register'} and self.command=='POST':
                            result=service.db(path.removeprefix('/api/'),payload);token=result.pop('token')
                            cookie=f'shop_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=86400'
                        elif path=='/api/catalog' and self.command=='GET':result=service.db('catalog')
                        elif path=='/api/session' and self.command=='GET':result={'user':service.db('session',{'token':token})}
                        else:
                            user=service.db('session',{'token':token})
                            if not user:status=401;raise StoreError('Sign in to continue.')
                            data={**payload,'user_id':user['id']}
                            if path=='/api/logout' and self.command=='POST':
                                result=service.db('logout',{'token':token});cookie='shop_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0'
                            elif path=='/api/cart':
                                result=service.call('checkout','/quote',data) if self.command=='GET' else service.db('cart',data)
                            elif path=='/api/checkout' and self.command=='POST':result=service.call('checkout','/place',data)
                            elif path=='/api/orders/cancel' and self.command=='POST':result=service.db('cancel_order',data)
                            elif path=='/api/orders' and self.command=='GET':result=service.db('orders',data)
                            else:status=404;raise StoreError('Not found')
                except ServiceError as exc:
                    status=exc.status;result={'error':str(exc)}
                except StoreError as exc:
                    if status==200:status=400
                    result={'error':str(exc)}
                except Exception:
                    status=503;result={'error':'A service is unavailable. Your cart is saved. Try again after recovery.'}
                finally:
                    service.observe(path,status,start,cpu,message)
                    with service.lock:service.active-=1
                    service.pool.release()
                self.send(status,result,cookie=cookie)
        return ThreadingHTTPServer(('127.0.0.1',port),Handler)

def run_service(name,base,secret,runtime,backend,mysql):
    server=Service(name,base,secret,runtime,backend,mysql).make_server()
    server.serve_forever()
