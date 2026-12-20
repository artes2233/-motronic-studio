#!/usr/bin/env python3
"""Rebuild proof with an unmodified stock virtual core and fixed sensor-only input."""
import csv,hashlib,io,json,pathlib,subprocess,sys,zipfile
P=pathlib.Path
M10='8b8112d3e0be1b17ee80d57a0ddc86fc024973d3736714bf8d5efeb5fd15eb93'
MATRIX='b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a'
FILES={
 '7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'core58.inc':'9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963',
 'board.inc':'43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b',
 'guard_offline.py':'32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3',
 'input_tape.csv':'123026ecaaa6bff96d43cfa69b79e006817145132af8cc5e9d472e149414004d',
}
APP=pathlib.Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
def need(x,why):
 if not x: raise ValueError(why)
def rows(b):
 return list(csv.DictReader(io.StringIO(b.decode('ascii')),delimiter=';'))
def proof(z,stream):
 calls={}; cells={}; end=[]
 for line in stream.decode('ascii').splitlines():
  kind,*args=line.split(','); v=list(map(int,args))
  if kind=='CALL': need(v[0] not in calls,'REUSED_CALL');calls[v[0]]=v
  elif kind=='CELL':cells.setdefault(v[0],[]).append(v)
  elif kind=='END':end.append(v)
  else:raise ValueError('OUTPUT_ROLE')
 need(len(end)==2 and end[0][0]==0 and end[1][0]==1 and end[0][1:7]==end[1][1:7] and
      end[1][7]==len(calls) and not end[1][8],'MATCHING_NONINTERFERENCE')
 need(len(calls)>1 and set(calls)==set(cells),'NATIVE_LOOKUP_SET')
 for i,c in calls.items():
  a=cells[i]
  need(len(a)==c[-1] and all(v[1]==j and c[3]<v[3]<c[4] and
       c[1]<v[2]<c[2] and 0xf11c<=v[5]<0xf1dc for j,v in enumerate(a)),'BOUND_ACTUAL_CELLS')
 direct=z.read('capture/native/native_access.csv')
 instr=z.read('capture/native/native_steps.csv')
 need(sha(direct)=='282598aacbfd7966d4032175bcf4e64fa345077895b112681277d5277c15cb50' and
      sha(instr)=='d531213d6de0c3b2a04dc9e1a6e30f4d3e0ed90244e46f8ba6775c4501403463',
      'DIRECT_ORACLE_PINS')
 src=rows(direct)
 body=[r for r in src if r['kind']=='R' and 0xf11c<=int(r['cpu_addr'],16)<0xf1dc]
 target=[c for c in calls.values() if c[3]==18311136]
 need(len(target)==1,'DIRECT_ORACLE_CALL')
 target=target[0]
 need(target[5:13]==[18311170,18311240,18311310,18313080,33,97,32933,18314140] and
      target[13:20]==[0,2560,0x369c,182,0,32933,33115], 'BOUND_NATIVE_AXES_AND_ZERO_PRODUCT')
 observed=cells[target[0]]
 def signature(v):return (v[2],v[3],v[4],v[5],v[6])
 want=[(int(r['step']),int(r['tick']),int(r['pc'],16),int(r['cpu_addr'],16),int(r['value_raw'])) for r in body]
 need([signature(v) for v in observed]==want and len(want)==6,'DIRECT_ACTUAL_READS_MATCH')
 st=rows(instr)
 need(any(r['pc']=='8014' and r['requested_pc']=='36c3' for r in st) and end[1][9]>0,
      'IRQ_SEEN_NOT_MISATTRIBUTED')
 need([(v[10],v[11],v[12]) for v in observed]==[(5,14,0),(9,14,0),(9,14,0),
             (0,1,1),(0,1,1),(0,1,1)],'GEOMETRY_SEPARATE_FROM_ACTUAL_TOUCH')
 fast_calls=sum(1 for a in cells.values() if any(v[4]==0x36f0 for v in a))
 return {'status':'PASS','calls':len(calls),'body_reads':sum(map(len,cells.values())),'fast_single_column_calls':fast_calls,
         'terminal_off_on':end,'direct_call':target,'direct_read_rows':[int(r['seq'])+1 for r in body],
         'matching_direct_reads':observed,'scope':'NO_MOCK_NO_CORE_PATCH_NO_PROTOCOL',
         'first_gap_if_not_armed':'UNSUPPORTED_PROFILE_NO_OUTPUT'}
def main():
 if len(sys.argv)!=4:raise SystemExit('run_proof.py R3-Matrix.zip M10-Witness.zip fresh-dir')
 matrix,source,root=map(lambda p:P(p).resolve(),sys.argv[1:])
 need(sha(matrix.read_bytes())==MATRIX and sha(source.read_bytes())==M10,'ARCHIVE_SHA')
 root.mkdir(mode=0o700,exist_ok=False)
 with zipfile.ZipFile(matrix) as m, zipfile.ZipFile(source) as z:
  for n,h in FILES.items():
   b=z.read(n) if n=='input_tape.csv' else m.read('tools/r3/'+n)
   need(sha(b)==h,'FILE_PIN '+n);(root/n).write_bytes(b);(root/n).chmod(0o400)
  guard=['/usr/bin/python3',str(root/'guard_offline.py')]
  compile=guard+['/usr/bin/g++','-O2','-std=c++17','-fwrapv','-I'+str(root),str(APP/'probe_test.cpp'),
                 '-o',str(root/'native_probe')]
  subprocess.run(compile,cwd=root,timeout=37,check=True)
  p=subprocess.run(guard+[str(root/'native_probe')],cwd=root,timeout=14,capture_output=True)
  (root/'native.csv').write_bytes(p.stdout);(root/'native.stderr').write_bytes(p.stderr)
  need(p.returncode==0,'NATIVE_FAILURE '+p.stderr.decode('ascii','replace'))
  obj=proof(z,p.stdout)
  need(all(sha((root/n).read_bytes())==h for n,h in FILES.items()),'FILES_UNCHANGED')
  obj.update({'input_sha256':FILES,'archive_sha256':{'R3':MATRIX,'M10':M10},'native_csv_sha256':sha(p.stdout),
      'source_sha256':{n:sha((APP/n).read_bytes()) for n in ('f0fc_probe.hpp','probe_test.cpp','run_proof.py')}})
  (root/'verified.json').write_text(json.dumps(obj,sort_keys=True,indent=2)+'\n',encoding='ascii')
  print(json.dumps(obj))
if __name__=='__main__':main()
