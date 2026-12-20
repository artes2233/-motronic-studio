#!/usr/bin/env python3
import csv,hashlib,zipfile,json,sys
from collections import Counter
from pathlib import Path
def sha(b):return hashlib.sha256(b).hexdigest()
def rows(b):return list(csv.DictReader(b.decode().splitlines(),delimiter=";"))
def pair(r,lo,hi):return int(r[lo])+(int(r[hi])<<16)
def oracle(s,raw,k,n):
 target=(raw&0xff00)|0x80
 dirs=Counter()
 for i in range(n):
  delta=target-(s>>16)
  if not delta:
   dirs["equal"]+=1
   return (s&0xffff0000)|0x8000,n-i,dirs
  dirs["rise" if delta>0 else "fall"]+=1
  s=(s+delta*k)&0xffffffff
 return s,0,dirs
def check(tracer,root,out):
 z=zipfile.ZipFile(tracer)
 assert sha(Path(tracer).read_bytes())=="fc5bdacafa112e125cfa985f4554761a1dc09e972438eb279ce96ee32d188d76"
 result={}; evidence=[]
 for v in ("B20","B25","CFAF"):
  d=root/("verified_"+v)
  raw=(d/"bcf7_context.csv").read_bytes(); r=rows(raw)
  maps=rows(z.read(f"raw/{v}/maps.csv"))
  pub=[x for x in maps if x["kind"]=="filter_store_4528"]
  names=["maps.csv","map_calls.csv","map_data_reads.csv","summary.txt","map_observer_stats.txt"]
  for n in names:assert (d/n).read_bytes()==z.read(f"raw/{v}/{n}"),(v,n)
  assert len(r)==5*len(pub)
  counts=Counter(); coeff=Counter(); partial=0; delta_high=Counter()
  for j in range(len(pub)):
   a,b,c,e,f=r[5*j:5*j+5]
   assert [x["pc"] for x in (a,b,c,e,f)]==["9375","bcf7","9378","937d","9382"]
   ticks=[int(x["tick"]) for x in (a,b,c,e,f)]
   assert ticks==sorted(set(ticks))
   assert int(b["return_word"])==0x9378 and int(a["sp"])==int(b["sp"])+2==int(c["sp"])
   s=pair(b,"R50","R52"); target=int(b["R54"]); k=int(b["R56"]); n=int(b["R57"])
   assert s==pair(a,"word4526","word4528")==pair(a,"R50","R52")
   assert n==int(a["byte4576"]) and int(a["R6A"])==int(b["R6A"])
   expected,remaining,directions=oracle(s,target,k,n)
   assert expected==pair(c,"R50","R52")==pair(f,"word4526","word4528")
   assert int(c["R57"])==remaining and int(c["R54"])==((target&0xff00)|0x80)
   assert pair(c,"word4526","word4528")==s
   assert int(e["word4526"])==(expected&65535) and int(e["word4528"])==(s>>16)
   assert int(f["word4528"])==int(pub[j]["consumer_before_or_after"])
   assert int(pub[j]["cycle"])==ticks[3]
   mixed=pair(e,"word4526","word4528"); partial+=mixed!=s and mixed!=expected
   counts.update(directions);counts["zero_n"]+=n==0;coeff[(int(b["R6A"]),k,n)]+=1
   evidence.append(dict(variant=v,run_id="BCF7_WARM_REPLAY_"+v,rom_sha256=ROMS[v],source_member=f"verified_{v}/bcf7_context.csv",source_sha256=sha(raw),row_entry=5*j+3,tick_entry=ticks[1],tick_before_low_store=ticks[2],tick_between_stores=ticks[3],tick_after_stores=ticks[4],raw_before=s,target_raw=target,target_quantized=(target&0xff00)|0x80,k=k,n=n,raw_between=mixed,raw_after=expected,scope="PRE_EXECUTED_PC_PASSIVE_REGISTER_RAM_SNAPSHOT"))
  result[v]={"calls":len(pub),"directions":dict(counts),"coefficient_and_count":{str(x):y for x,y in coeff.items()},"mixed_word_distinct_from_both":partial,"original_outputs_byte_identical":len(names)}
 with (out/"native_witnesses.csv").open("w",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(evidence[0]));w.writeheader();w.writerows(evidence)
 (out/"native_result.json").write_text(json.dumps(result,indent=2)+"\n")
 print(json.dumps(result,indent=2))
ROMS={"B20":"e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44","B25":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822","CFAF":"7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35"}
if __name__=="__main__":check(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]))
