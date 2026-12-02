import argparse,json,multiprocessing,secrets,time,urllib.request
from pathlib import Path
from shopping.services import NAMES,run_service

def main():
    parser=argparse.ArgumentParser(description='Start the local shopping app and five real HTTP services')
    parser.add_argument('--port',type=int,default=8900)
    parser.add_argument('--database',choices=['sqlite','mysql'],default='sqlite')
    parser.add_argument('--runtime',default='shopping/runtime')
    args=parser.parse_args();config=None
    if args.database=='mysql':
        path=Path(__file__).parent/'.local/mysql.json'
        if not path.exists():parser.error('Run python -m shopping.setup_mysql first, or choose --database sqlite.')
        config=json.loads(path.read_text())
    if not 1024<=args.port<=65530:parser.error('Choose a base port from 1024 to 65530')
    secret=secrets.token_urlsafe(32);processes=[]
    try:
        # Database first; verify readiness before accepting store traffic.
        for name in reversed(NAMES):
            p=multiprocessing.Process(target=run_service,args=(name,args.port,secret,args.runtime,args.database,config),daemon=True)
            p.start();processes.append(p)
            deadline=time.monotonic()+15
            while time.monotonic()<deadline:
                if not p.is_alive():raise RuntimeError(f'{name} could not start (port occupied or database configuration failed).')
                try:
                    req=urllib.request.Request(f'http://127.0.0.1:{args.port+NAMES.index(name)}/_metrics',headers={'X-Internal-Key':secret})
                    with urllib.request.urlopen(req,timeout=.5) as res:
                        if res.status==200:break
                except Exception:time.sleep(.1)
            else:raise RuntimeError(f'{name} startup timed out')
        print(f'Store: http://127.0.0.1:{args.port}\nLive Incident Lab: http://127.0.0.1:{args.port}/ops\nDatabase: {args.database}; payment: DEMO (no charges). Press Ctrl+C to stop all five services.',flush=True)
        while all(p.is_alive() for p in processes):time.sleep(.5)
    except KeyboardInterrupt:pass
    finally:
        for p in processes:
            if p.is_alive():p.terminate()
        for p in processes:p.join(timeout=3)
if __name__=='__main__':main()
