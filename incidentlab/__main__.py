import argparse
import json
from .server import serve
from .benchmark import run_benchmark

def main():
    parser=argparse.ArgumentParser(description='Incident Lab — synthetic ML + GenAI investigation sandbox')
    commands=parser.add_subparsers(dest='command',required=True)
    server=commands.add_parser('serve'); server.add_argument('--port',type=int,default=8765)
    server.add_argument('--artifacts',default='artifacts')
    server.add_argument('--model',help='Trusted local model bundle produced by python -m ml.train')
    bench=commands.add_parser('benchmark'); bench.add_argument('--episodes',type=int,default=140)
    bench.add_argument('--output',default='artifacts/benchmark.json')
    args=parser.parse_args()
    if args.command=='serve': serve(port=args.port,artifact_dir=args.artifacts,model_path=args.model)
    else:
        if args.episodes<14 or args.episodes>10000: parser.error('episodes must be between 14 and 10000')
        result=run_benchmark(args.episodes,args.output)
        print(json.dumps({k:v for k,v in result.items() if k not in {'episodes_detail','training'}},indent=2))
if __name__=='__main__': main()
