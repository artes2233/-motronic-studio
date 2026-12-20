#!/usr/bin/env python3
"""One fixed accepted R3 scenario, unobserved and observed, under the original offline guard."""
import collections,csv,hashlib,io,json,pathlib,subprocess,sys,zipfile
from fractions import Fraction
from run_proof import MATRIX, FILES, sha, need
P=pathlib.Path
APP=P(__file__).resolve().parent
BASE='e207798d99fc1e13588d67573ec08ef3b211e23665013b5ba96fb96c45b8520d'
FULL={**{k:v for k,v in FILES.items() if k!='input_tape.csv'},
 'DME31.prg':'e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b',
 'dme31.py':'557fe875bbfe8514fabee9ee1e8a5ef42fac7e1dadd2359a0fdcfd0bc54407ef',
 'engine_dme31_bridge.py':'018cd09359277cfc18ad6c99873430b4a075f8bc04c14eed090e2c4e916d9aa7',
 'engine_physics.py':'4e99909f7adb90b305fbcc6de963439c8bc7df7b49d828e93d1b7d7c24299532',
 'normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60',
 'prg_named_scale.py':'1fc729333f9574716776f1aae0134eb4a135ca003c2e138654a8d8abbc494bd8',
 'stock_405_model_host.cpp':BASE}
FIELDS='call,ordinal,step,read_tick,pc,cpu_address,raw,row,col,row_pass,geo_num,geo_den,native_zero_outer_pass'.split(',')
SUMMARY='call,begin_tick,end_tick,cd,d2,q8,outer_num_q8,outer_den_q8,outer_product,read_count'.split(',')
CD=(20,25,33,43,55,63,74,84,94,103,113,125,135,144,150,160)
D2=(20,30,40,52,64,78,92,106,120,134,148,162)
CPP=r'''
   if(observer.observe_after(before,c,complete)){
     const auto& x=complete;
     std::cerr<<"F0FC_CALL,"<<x.id<<','<<x.begin_tick<<','<<x.end_tick<<','<<unsigned(x.cd)<<','<<unsigned(x.d2)
              <<','<<x.returned_q8<<','<<x.outer_num<<','<<x.outer_den<<','<<x.outer_product<<','<<unsigned(x.read_count)<<'\n';
     for(unsigned k=0;k<x.read_count;++k){
       const auto& v=x.reads[k];
       std::cerr<<"F0FC_CELL,"<<x.id<<','<<k<<','<<v.step<<','<<v.tick<<','<<v.pc<<','<<v.address
                <<','<<unsigned(v.raw)<<','<<unsigned(v.row)<<','<<unsigned(v.col)<<','<<unsigned(v.pass)<<','
                <<v.geometry_num<<','<<v.geometry_den<<','<<v.native_zero_outer_pass<<'\n';
     }
   }
'''
def swap(s,a,b): 
 need(s.count(a)==1,'UNIQUE_INTEGRATION_POINT')
 return s.replace(a,b,1)
def weights(axis,x):
 if x<=axis[0]:return {0:Fraction(1)}
 if x>=axis[-1]:return {len(axis)-1:Fraction(1)}
 i=next(i for i in range(len(axis)-1) if axis[i]<=x<axis[i+1])
 t=Fraction(x-axis[i],axis[i+1]-axis[i])
 return {i:1-t,i+1:t}
def validate(a_path,b_path,root):
 checked={}
 for n in ('fixed_boot_input.csv','plant_inputs.csv','diagnostic.csv','native_wire.csv','run.json'):
  x=(a_path/n).read_bytes(); y=(b_path/n).read_bytes()
  need(x==y,'OBSERVER_CHANGED_BASE_OUTPUT '+n)
  checked[n]=sha(x)
 a=(a_path/'native.log').read_bytes();b=(b_path/'native.log').read_bytes()
 filtered=b''.join(l for l in b.splitlines(keepends=True) if not l.startswith((b'F0FC_CALL,',b'F0FC_CELL,')))
 need(a==filtered,'OBSERVER_CHANGED_NATIVE_LOG')
 checked['native.log_without_sidecar']=sha(a)
 cs={};cells=collections.defaultdict(list);rom=(root/'src'/'7951.bin').read_bytes()
 for l in b.decode('ascii').splitlines():
  if l.startswith(('F0FC_CALL,','F0FC_CELL,')):
   tag,*v=l.split(',')
   w=dict(zip(SUMMARY if tag=='F0FC_CALL' else FIELDS,map(int,v),strict=True))
   if tag=='F0FC_CALL':
    need(w['call'] not in cs,'CALL_UNIQUE');cs[w['call']]=w
   else: cells[w['call']].append(w)
 need(cs and set(cs)==set(cells),'COMPLETED_R3_NATIVE_CALLS')
 for k,c in cs.items():
  reads=cells[k]; need(len(reads)==c['read_count'],'CALL_COMPLETE')
  q=weights(CD,c['cd']);t=weights(D2,c['d2'])
  for i,row in enumerate(reads):
   addr=row['cpu_address'];g=q.get(row['row'],0)*t.get(row['col'],0)
   need(isinstance(g,(int,Fraction)) and g==Fraction(row['geo_num'],row['geo_den']) and
        0xf11c<=addr<0xf1dc and row['raw']==rom[addr-0x8000] and
        row['ordinal']==i and c['begin_tick']<row['read_tick']<c['end_tick'] and
        row['native_zero_outer_pass']==(row['row_pass']==1 and c['outer_num_q8']==c['outer_product']==0),
        'R3_NATIVE_POINT_AND_INDEPENDENT_GEOMETRY')
   need((addr-0xf11c)//12==row['row'] and (addr-0xf11c)%12==row['col'],'F0FC_ABSOLUTE_CELL')
 groups={}
 for label,fn in [('nonzero_outer',lambda x:x['outer_num_q8']!=0),
                  ('zero_outer',lambda x:x['outer_num_q8']==0)]:
  cohort=[x for x in cs.values() if fn(x)]
  need(cohort,'R3_SCOPE_NEEDS_'+label)
  ex=next((x for x in cohort if label=='nonzero_outer' and len({r['row'] for r in cells[x['call']]
      if r['geo_num']>0})==2),cohort[0])
  groups[label]={'count':len(cohort),'call':ex,'reads':cells[ex['call']]}
 for name,cols,series in [('r3_calls.csv',SUMMARY,cs.values()),('r3_cells.csv',FIELDS,
                                             (r for k in cs for r in cells[k]))]:
  with (root/name).open('w',newline='',encoding='ascii') as fh:
   w=csv.DictWriter(fh,fieldnames=cols,lineterminator='\n');w.writeheader();w.writerows(series)
 ra=json.loads((a_path/'run.json').read_text())
 need(ra['native_end'].endswith(',ROM_UNCHANGED,MASK_UNCHANGED') and len(ra['dme31_status_observations'])==64,
      'UNCHANGED_EIGHT_JOBS')
 return {'result':'PASS','stock_virtual_R3_only':True,'scenario':'bench_load_targets','statuses_per_case':64,
         'native_close_tick_both':ra['native_close_tick'],'full_stock_outputs_equal_sha256':checked,
         'calls':len(cs),'body_reads':sum(map(len,cells.values())),'examples':groups,
         'zero_geometry_read_rows':sum(r['geo_num']==0 for rr in cells.values() for r in rr),
         'passive_native_sources':{'rom':FULL['7951.bin'],'mask':FULL['mask.bin'],'base_host':BASE,
                                  'core':FULL['core58.inc'],'board':FULL['board.inc'],'guard':FULL['guard_offline.py']}}
def run(root):
 src=root/'src'
 sys.path.insert(0,str(src))
 import engine_dme31_bridge as bridge
 bridge.install_probe(); scales=bridge.pins()
 s=(src/'stock_405_model_host.cpp').read_text(encoding='ascii')
 s=swap(s,'#include "core58.inc"','#include "core58.inc"\n#include "f0fc_probe.hpp"')
 # The guarded caller has just hashed all locked sources and actually loaded bytes.
 s=swap(s,' c.device_reset();c.echo=',
 ''' motronic405_f0fc::Probe observer(c,{motronic405_f0fc::rom_sha,motronic405_f0fc::mask_sha,
 motronic405_f0fc::core_sha,motronic405_f0fc::board_sha});
 if(!observer.armed())return 11;
 c.device_reset();c.echo=''')
 s=swap(s,'  step(c);','  auto before=observer.observe_before(c,i);\n  step(c);\n'
        '  motronic405_f0fc::Call complete;\n'+CPP)
 (src/'observed_copy.cpp').write_text(s,encoding='ascii')
 for n,f in [('A','stock_405_model_host.cpp'),('B','observed_copy.cpp')]:
  exe=root/('worker_'+n)
  subprocess.run(['/usr/bin/g++','-O2','-std=c++17','-fwrapv','-I'+str(APP),str(src/f),'-o',str(exe)],
                 cwd=src,env=bridge.ENV,check=True,timeout=37)
  z=bridge.capture(root,n,exe,scales,'bench_load_targets',True,False,64)
  need(z['status']=='PASS','NATIVE_R3 '+str(z['failure']))
  print(n,z['native_close_tick'],flush=True)
 result=validate(root/'A',root/'B',root)
 result['input_sha256']=FULL
 result['observed_copy_sha256']=sha((src/'observed_copy.cpp').read_bytes())
 result['proof_source_sha256']={n:sha((APP/n).read_bytes()) for n in ('f0fc_probe.hpp','run_r3_holdout.py')}
 need(all(sha((src/n).read_bytes())==h for n,h in FULL.items()),'SOURCE_UNCHANGED')
 (root/'r3_verified.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n',encoding='ascii')
 print(json.dumps(result),flush=True)
def main():
 if len(sys.argv)==3 and sys.argv[1]=='--guarded':
  run(P(sys.argv[2]).resolve());return
 if len(sys.argv)!=3:raise SystemExit('run_r3_holdout.py matrix.zip fresh-directory')
 matrix,root=map(lambda x:P(x).resolve(),sys.argv[1:])
 need(sha(matrix.read_bytes())==MATRIX,'EXACT_R3_ARCHIVE')
 root.mkdir(mode=0o700,exist_ok=False)
 src=root/'src';src.mkdir(mode=0o700)
 with zipfile.ZipFile(matrix) as z:
  for name,h in FULL.items():
   b=z.read('tools/r3/'+name);need(sha(b)==h,'PIN '+name)
   (src/name).write_bytes(b);(src/name).chmod(0o400)
 subprocess.run(['/usr/bin/python3',str(src/'guard_offline.py'),'/usr/bin/python3',
                 str(APP/'run_r3_holdout.py'),'--guarded',str(root)],cwd=root,timeout=130,check=True)
if __name__=='__main__':main()
