"""Run the isolated Studio API and its consumer in one command. JSONL on stdout."""
import argparse,json,sys,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from serve import API, Server
from studio_client import LocalStudio

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--load',type=int,default=25,help='Virtual brake, integer 0..100')
    p.add_argument('--air',type=int,default=-10,help='Ambient model temperature, integer -30..50 C')
    args=p.parse_args()
    if not (0<=args.load<=100 and -30<=args.air<=50):
        p.error('MODEL_INPUT_RANGE_OR_FIELD')
    def report(x):
        print(json.dumps(x,separators=(',',':')),flush=True)
    with Server(('127.0.0.1',0),API) as server:
        th=threading.Thread(target=server.serve_forever,args=(.05,),daemon=True)
        th.start()
        app=LocalStudio({'origin':server.origin,'key':server.key})
        try:
            report(app.open_model())
            for field,value,initial in [('load_pct',args.load,0),('air_c',args.air,20)]:
                if value!=initial:
                    ack,sample=app.change(field,value)
                    report(ack)
                    report(sample)
        finally:
            try:
                if app.run:
                    report(app.close())
            finally:
                server.shutdown()
                th.join()
if __name__=='__main__':
    main()
