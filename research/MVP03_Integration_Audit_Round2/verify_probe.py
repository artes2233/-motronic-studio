#!/usr/bin/env python3
"""Independently cross-check architect's existing native probe; do not launch one."""
import argparse, collections, csv, hashlib, json
from pathlib import Path
from subprocess import run

def need(ok,label):
    if not ok:
        raise ValueError(label)

def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def csvrows(p, sep=";"):
    with p.open() as f:
        return list(csv.DictReader(f,delimiter=sep))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    p.add_argument('--core-js',required=True,type=Path)
    a=p.parse_args()
    d=a.directory
    s,t,nd=d/'probe_scenario.json',d/'probe_tape.csv',d/'probe_native'
    need(sha(a.core_js)=="f726a9ce46fd8f533d703995b2d656a889aed411483a53119ea2d0f755aa5b77",'core')
    re_tape=run(['node','-e',"const fs=require('node:fs');process.stdout.write(require(process.argv[1]).tape(JSON.parse(fs.readFileSync(process.argv[2]))));",str(a.core_js.resolve()),str(s)],capture_output=True,check=True).stdout
    need(re_tape==t.read_bytes(),'input tape derivation')
    planned=json.loads(s.read_bytes())
    stats={k:v for x in (nd/'summary.txt').read_text().split() for k,v in [x.split('=',1)]}
    n=len(re_tape.splitlines())
    need(stats['events']==f'{n}/{n}' and stats['status']=='complete' and stats['ROM_check']=='PASS','worker receipt status')
    trace=csvrows(nd/'trace.csv')
    end,steps=int(trace[-1]['cycles']),int(trace[-1]['step'])
    need(end==int(stats['model_cycles']) and steps==int(stats['steps']) and
         0<=end-planned['duration_model_cycles']<=128 and all(stats[k]=='0' for k in
         ['resets','watchdog','HSI_lost','HSO_overwrite','overruns','collisions']),'worker terminal')
    keys=['adc_lifecycle.csv','adc_ram_access.csv','adc_result_reads.csv']
    life,ram,adc=raw=[csvrows(nd/k) for k in keys]
    union=sorted([r for group in raw for r in group], key=lambda r:int(r['seq']))
    need([int(r['seq']) for r in union]==list(range(1,len(union)+1))
         and all(int(b['cycle'])>=int(a['cycle']) for a,b in zip(union,union[1:])), 'contiguous observer order')
    same=[]
    for a,b in zip(ram,ram[1:]):
        if a['cycle']==b['cycle'] and a['pc']==b['pc'] and int(b['seq'])==int(a['seq'])+1 and \
            (a['kind'],b['kind'],a['address_hex'],b['address_hex'])==('w','w','457c','457d'):
            same.append((int(a['cycle']),int(a['value'])+256*int(b['value']),int(a['seq'])))
    steps_applied=[]
    for q in planned['steps']:
        target=q['cycle']; expect=q['raw10']; channel=q['adc_channel']
        aa, = (x for x in life if x['kind']=='A' and int(x['aux'])==target and int(x['address_hex'],16)==channel)
        sample=next(x for x in life if x['kind']=='S' and (int(x['address_hex'],16)&7)==channel and int(x['seq'])>int(aa['seq']))
        need(int(aa['cycle'])>=target and int(aa['value'])==expect==int(sample['value']),'distinct planned raw consumed')
        w=next(pair for pair in same if pair[0]>int(sample['cycle']))
        steps_applied.append({'target':target,'apply':int(aa['cycle']),'applied_seq':int(aa['seq']),
                              'sample':int(sample['cycle']),'sample_seq':int(sample['seq']),'aux':int(sample['aux']),
                              'channel':int(sample['address_hex'],16)&7,'value_raw':expect,
                              'next_observed_457C_pair':list(w),'unique_lineage':False})
    files=[s,t,*[nd/k for k in keys+['trace.csv','summary.txt']]]
    print(json.dumps({'scope':'EXISTING_NEW_NATIVE_CLI_PROBE_READ_ONLY_NOT_NEW_UI',
        'input_count':n,'observer_count':len(union),'stream_counts':dict(zip(keys,map(len,raw))),
        'observer_kinds':dict(collections.Counter(r['kind'] for r in union)),'trace_rows':len(trace),
        'terminal_tick':end,'overshoot':end-planned['duration_model_cycles'],'worker_steps':steps,
        'steps':steps_applied,'sha256':{str(f.relative_to(d)):sha(f) for f in files}},sort_keys=True,indent=2))
if __name__=='__main__': main()
