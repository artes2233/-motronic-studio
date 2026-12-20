#!/usr/bin/env python3
"""Structural regression gate for the three exact archived B25 36M fixtures only.
No ECU, no VM execution, no generic completeness or provenance guarantee.
"""
import argparse,csv,hashlib,io,json,re,sys
from pathlib import Path
MAX=16*1024*1024
PROFILES={
'base':('86f955220e8755488cc237c6e5392763c8af954d198df59e19954870ff4fa93a',445,7672,8336),
'adc':('df8212582a5979008d5b6d8ff0940a52f97adabdd11a8e430b6d44811db79531',445,7672,8336),
'rpm':('d48631793fb4111c6bf934f517bcaf10d68f1a8cd2c08b2a0437e808f3c43bcd',711,6160,9822)}
PATTERN=[(14,6),(10,6),(11,6),(15,0),(15,1),(10,1),(11,1),(13,1),(10,1),(15,6)]
HEADER=['cycle','pc','command','selector','raw10']
EXCHANGE=['ack_cycle','length','data_hex','command_hex','low3','word_le_raw','ram44d8','ram4649','ram457c','ram4006']
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):
 with p.open('rb') as f:b=f.read(MAX+1)
 if len(b)>MAX:raise ValueError('size limit')
 return b
def records(b,header):
 r=csv.reader(io.StringIO(b.decode('ascii'),newline=''),delimiter=';')
 if next(r,None)!=header:raise ValueError('header mismatch')
 for i,row in enumerate(r,2):
  if len(row)!=len(header):raise ValueError(f'line {i}: field count')
  yield i,row
def integer(s,lo,hi):
 if not re.fullmatch(r'-?[0-9]+',s):raise ValueError('invalid integer')
 x=int(s)
 if not lo<=x<=hi:raise ValueError('range')
 return x

def audit(profile,tape,adc,exchange):
 pin,expected_db,lo,hi=PROFILES[profile]
 if sha(tape)!=pin:raise ValueError('unqualified scenario SHA; exact fixtures only')
 errors=[]; counts={p:0 for p in ('da4e','dabe','db12')}; prev=-1; primary=None; last_primary=None; selector=-1; pair_delays={}; min_gap=None;max_gap=None; prev_pc=None; rows=0
 def check(ok,reason,line=None,tick=None):
  if not ok:errors.append(dict(reason=reason,line=line,tick=tick))
 for line,row in records(adc,HEADER):
  t=integer(row[0],0,36000016);pc=row[1].lower();cmd=integer(row[2],0,15);sel=integer(row[3],-1,7);integer(row[4],0,1023);rows+=1
  check(t>prev,'strict ADC tick order',line,t);prev=t
  if pc not in counts:check(False,'unexpected PC',line,t);continue
  idx=counts[pc];counts[pc]+=1
  if pc=='da4e':
   check(primary is None,'missing secondary before next primary',line,t)
   check(cmd==8,'DA4E command',line,t);check(sel==selector,'carried selector',line,t)
   if last_primary is not None:
    gap=t-last_primary;min_gap=gap if min_gap is None else min(min_gap,gap);max_gap=gap if max_gap is None else max(max_gap,gap);check(lo<=gap<=hi,'primary interval outside archived envelope',line,t)
   last_primary=t;primary=t
  elif pc=='dabe':
   check(primary is not None and prev_pc=='da4e','missing/improper primary',line,t)
   if primary is not None:
    d=t-primary;pair_delays[d]=pair_delays.get(d,0)+1;check(d in (336,340),'primary-secondary interval',line,t)
   expected=(PATTERN[idx%10][0],-1) if idx<3 else PATTERN[idx%10]
   check((cmd,sel)==expected,'secondary command/selector phase',line,t);selector=sel;primary=None
  else:
   check(cmd==12,'DB12 command',line,t);check(sel==selector,'carried selector',line,t);check(prev_pc=='dabe','DB12 predecessor',line,t)
  prev_pc=pc
 check(primary is None,'unclosed primary at end');check(counts['da4e']==4495 and counts['dabe']==4495,'primary/secondary expected count');check(counts['db12']==expected_db,'DB12 expected count')
 frames=0; last=-1
 for line,row in records(exchange,EXCHANGE):
  t=integer(row[0],0,36000016);n=integer(row[1],1,255)
  check(t>last,'exchange order',line,t);last=t
  if not re.fullmatch(r'[0-9a-fA-F]+',row[2]) or len(row[2])!=n*2:raise ValueError('exchange payload length')
  if n==5:frames+=1
 check(frames==expected_db and frames==counts['db12'],'five-byte frame count vs DB12 (aggregate only)')
 return {'schema':'p02-adc-cadence-gate02','profile':profile,'scenario_sha256':sha(tape),'adc_sha256':sha(adc),'exchange_sha256':sha(exchange),'rows':rows,'counts':counts,'pair_delay_counts':pair_delays,'primary_interval_min':min_gap,'primary_interval_max':max_gap,'five_byte_frames':frames,'errors':errors,'status':'DEVIATION' if errors else 'STRUCTURE_CONSISTENT','limits':['exact three archived scenarios only','observed envelope and counts, not universal firmware invariant','no raw-to-tape check (use ADC-GATE-01 separately)','aggregate count is not per-frame ADC causality','cannot prove completeness, authenticity or physical timing']}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('profile',choices=PROFILES);p.add_argument('scenario',type=Path);p.add_argument('adc',type=Path);p.add_argument('exchange',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
 try:
  r=audit(a.profile,read(a.scenario),read(a.adc),read(a.exchange))
  with a.out.open('x',encoding='utf-8') as f:json.dump(r,f,indent=2);f.write('\n')
  print(r['status'],len(r['errors']));return int(bool(r['errors']))
 except (ValueError,OSError,UnicodeError) as e:print('REJECT',e,file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
