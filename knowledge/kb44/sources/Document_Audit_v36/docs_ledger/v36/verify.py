from pathlib import Path
import collections, csv, gzip, json
d=Path(__file__).resolve().parent
root=d.parent.parent
roms={"b20":"stock25/b20/7951.bin","b25":"stock25/b25/7951.bin","cfaf":"temp_audit/7951.bin"}
entries=((14,0x4640),(10,0x463f),(11,0x463e),(0x6080,0x463c),(0x6180,0x463d),(10,0x463f),(11,0x463e),(13,0x4624),(10,0x463f),(0x6680,0x4644))
out={}
for name,path in roms.items():
 b=(root/path).read_bytes(); assert len(b)==32768
 u=lambda a,e="little":int.from_bytes(b[a:a+2],e)
 assert tuple((u(0x196+4*i),u(0x198+4*i)) for i in range(10))==entries
 assert b[0x5ae4:0x5ae7]==bytes.fromhex("c64403") and b[0x5a7a:0x5a83]==bytes.fromhex("c64400b10f44014634")
 counts=collections.Counter(); steps=0; domain=collections.defaultdict(set);wait=collections.defaultdict(set)
 with gzip.open(d/(name+".csv.gz"),"rt") as f:
  for r in csv.DictReader(f):
   fast,mux,seed,slot,ptr,cmd,sel,raw,packed,dst,val,nextptr,delta,n,ok=map(int,r.values())
   setting=(fast,mux,seed,slot);counts[setting]+=1
   t,p=entries[slot%10]
   assert ptr==0x8196+(slot%10)*4 and nextptr==0x8196+((slot+1)%10)*4
   assert cmd==(15 if t>=0x6000 else t) and dst==p and val==raw//4 and packed==raw*64+(cmd&7) and ok==1
   if t>=0x6000: assert sel==(t>>8)-0x60
   domain[(fast,mux,slot)].add(raw);wait[fast].add(delta)
   steps+=n
 assert len(counts)==81920 and set(counts.values())=={1}
 assert len(domain)==80 and all(v==set(range(1024)) for v in domain.values())
 end=u(0x7dde,"big")-0x8000-2
 assert end==0x799c
 direct={}
 for addr in (0x4624,0x463c,0x463d,0x463e,0x463f,0x4644):
  pattern=addr.to_bytes(2,"little")
  direct[f"{addr:04x}"]=[f"{i+0x8000:04x}" for i in range(0x6a00-1) if b[i:i+2]==pattern]
 out[name]={"cases":len(counts),"steps":steps,"adc_channels":sorted({(15 if c>=0x6000 else c)&7 for c,_ in entries}),"wait_between_commands":{k:sorted(v) for k,v in wait.items()},"instruction_or_data_literal_positions":direct,"stored_calibration_checksum":u(end,"big"),"calculated_calibration_checksum":sum(b[0x6a00:end])&0xffff,"stored_code_checksum":u(0x7ffc),"calculated_code_checksum":sum(b[:0x6a00])&0xffff}
report={"test_scope":"native secondary ADC ring DA4E..DAE7, two successive complete sweeps per seed from native start pointer; no full engine runtime on this pass","aggregate":{"cases":sum(r["cases"] for r in out.values()),"steps":sum(r["steps"] for r in out.values())},"ROMs":out}
(d/"report.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report,indent=2))
