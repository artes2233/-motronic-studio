"""Offline fixed-frame midpoint sampling grid; not an ECU rerun or electrical tolerance."""
import csv, json, hashlib, sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1]); out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
def rows(name):
 with (root/name).open() as f:return list(csv.DictReader(f,delimiter=';'))
w=rows('wire.csv'); tx=[int(r['data'],16) for r in rows('client.csv') if r['event']=='TX']; assert len(w)==29 and len(tx)==26
periods=np.arange(2350,2701,dtype=np.int64); phases=np.arange(-200,201,10,dtype=np.int64)
P,F=np.meshgrid(periods,phases,indexing='ij');shape=P.shape
# Twice tau: exact midpoint arithmetic, no rounding of odd periods.
# Independent per-frame phase offset; fixed archived cut deadlines.
def ecu_to_tester(idle):
 failures=np.zeros(shape,dtype=np.int16)
 for r in w:
  d=int(r['sent']);cut=int(r['cut'])-int(r['start']);bad=np.zeros(shape,dtype=bool)
  for i,expected in enumerate([0]+[(d>>j)&1 for j in range(8)]+[1]):
   t=(2*i+1)*P+2*F;j=t//5120
   v=np.where(t<0,1,np.where(t>=2*cut,idle,np.where(j==0,0,np.where(j>=9,1,(d>>np.clip(j-1,0,7))&1))))
   bad|=v!=expected
  failures+=bad
 return failures
def tester_to_ecu():
 failures=np.zeros(shape,dtype=np.int16)
 for d in tx:
  bad=np.zeros(shape,dtype=bool)
  for i,expected in enumerate([0]+[(d>>j)&1 for j in range(8)]+[0,1]):
   t=(2*i+1)*2560+2*F;j=t//(2*P)
   v=np.where(t<0,1,np.where(j==0,0,np.where(j>=10,1,np.where(j==9,0,(d>>np.clip(j-1,0,7))&1))))
   bad|=v!=expected
  failures+=bad
 return failures
A=ecu_to_tester(1);B=tester_to_ecu();L=ecu_to_tester(0);ok=(A==0)&(B==0)
i=int(np.where(periods==2500)[0][0]);j=int(np.where(phases==0)[0][0]);assert ok[i,j] and L[i,j]>0
with (out/'grid.csv').open('w') as f:
 wr=csv.writer(f);wr.writerow(['tester_bit_tau','phase_tau','ecu_to_tester_bad_frames_idle_high','tester_to_ecu_bad_frames','ecu_to_tester_bad_frames_idle_low','both_pass'])
 for ii,p in enumerate(periods):
  for jj,q in enumerate(phases):wr.writerow([int(p),int(q),int(A[ii,jj]),int(B[ii,jj]),int(L[ii,jj]),int(ok[ii,jj])])
def span(mask):
 vals=periods[mask];return [int(vals[0]),int(vals[-1])] if len(vals) else None
r={'scope':'fixed archived 29+26 isolated ideal frames; actual transaction timing, drift, line noise, re-wake and physical tolerance not tested; integer tester bit period and independent bounded receiver phase; idle low/high explicit','input_sha256':{n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in ['wire.csv','client.csv']},'grid_points':int(ok.size),'both_pass':int(ok.sum()),'both_fail_or_one_fail':int((~ok).sum()),'nominal_2500_phase0':[int(A[i,j]),int(B[i,j]),int(L[i,j])],'phase0_both_pass_period_tau':span(ok[:,j]),'all_sampled_phases_pass_period_tau':span(ok.all(axis=1)),'nominal_2500_all_sampled_phases_pass':bool(ok[i].all()),'phase_grid_tau':[int(phases[0]),int(phases[-1]),10]}
# Validate contiguous bands to avoid reporting ranges with holes.
for m in [ok[:,j],ok.all(axis=1)]:
 ix=np.flatnonzero(m);assert len(ix) and np.all(np.diff(ix)==1)
(out/'tolerance.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
