#!/usr/bin/env python3
"""Read-only verification on pinned input and observation logs; no hardware, no execution."""
import csv, json, hashlib, zipfile, io, pathlib, sys
HERE=pathlib.Path(__file__).resolve().parent
PIN='500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30'
ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
def sha(b):return hashlib.sha256(b).hexdigest()
def check(condition,msg):
 if not condition:raise ValueError(msg)
def rows(b):return list(csv.DictReader(io.StringIO(b.decode()),delimiter=';'))
def num(r,k):return int(r[k])
def analyze(archive, evidence=HERE):
 archive=pathlib.Path(archive); evidence=pathlib.Path(evidence)
 check(sha(archive.read_bytes())==PIN,'wrong source ZIP SHA')
 report={'schema':'motronic.p04.4490-witness.v1','task':'MVP-ALG-02B','scope':'original B25 Linux VM; actual byte-access callbacks and passive pre/post registers; no physical units','source_sha256':PIN,'rom_sha256':ROM,'mask_sha256':MASK,'runs':{}}
 with zipfile.ZipFile(archive) as z:
  check(z.testzip() is None,'CRC'); hashes=json.loads((evidence/'replay_hashes.json').read_text());
  for run in ('base','aba'):
   for f,h in hashes[run].items():check(sha(z.read(run+'/'+f))==h,'replay source mismatch '+run+'/'+f)
   o=rows((evidence/run/'operands.csv').read_bytes()); a=rows((evidence/run/'accesses.csv').read_bytes()); f=rows(z.read(run+'/exchange.csv')); acc={}
   for x in a:acc.setdefault((x['tick'],x['pc'],x['write']),[]).append((int(x['addr'],16),int(x['byte'])))
   def word(r,addr,wr):
    v=acc[(r['tick'],r['pc'],str(wr))]; lo=[b for p,b in v if p==addr];hi=[b for p,b in v if p==addr+1];check(len(lo)==len(hi)==1,'word byte witnesses');return lo[0]+256*hi[0]
   segments=[]; cur=None
   for x in o:
    if x['pc']=='e2ed':cur=[]
    if cur is not None:cur.append(x)
    if x['pc']=='e4d5' and cur is not None:segments.append(cur);cur=None
   check(len(segments)==13,'expected complete tail invocations')
   witnesses=[]
   for seg in segments:
    def at(pc):
     l=[x for x in seg if x['pc']==pc];check(len(l)==1,'missing/ambiguous '+pc);return l[0]
    rd,gate,mul,shr,st=map(at,['e2ed','e349','e40b','e418','e4d5']); state=word(rd,0x4490,0);check(state==num(rd,'post_3a')==num(gate,'pre_3a'),'4490→R3A'); raw=num(gate,'pre_42');check(raw==4445,'expected base operand')
    if state:
     check(gate['next_pc']=='e34b','nonzero branch');dec=at('e363'); store=at('e379'); factor=at('e380');m=at('e384'); shift=at('e395');check(word(store,0x4490,1)==num(dec,'post_3a')==state-256,'counter decrement'); check(num(factor,'post_3a')==128+(state&255),'factor');check(num(m,'post_40')+65536*num(m,'post_42')==raw*(128+(state&255)),'32-bit product'); effective=raw*(128+(state&255))//128; check(num(shift,'post_42')==effective,'E395 high word')
    else:
     check(gate['next_pc']=='e398' and not any(x['pc']=='e395' for x in seg),'zero bypass');effective=raw
    coef=word(mul,0x44e2,0);check(coef==38996 and num(mul,'pre_42')==effective,'E40B operands');prod=effective*coef;check(num(mul,'post_38')+65536*num(mul,'post_3a')==prod,'E40B product');check((num(shr,'pre_3c')&255)==15,'shift count');output=prod>>15;check(output==num(shr,'post_38')==num(st,'pre_42')==num(st,'post_44d8')==word(st,0x44d8,1),'output arithmetic');check(word(at('e49f'),0x411a,0)==0 and word(at('e4bc'),0x455a,0)==0,'late operands');
    nextst=next((int(x['tick']) for x in a if x['addr']=='44d8' and x['write']=='1' and int(x['tick'])>int(st['tick'])),2**63)
    frames=[x for x in f if x['length']=='5' and int(st['tick'])<=int(x['ack_cycle'])<nextst];check(len(frames)==1,'same-run frame window');frame=frames[0];check(int.from_bytes(bytes.fromhex(frame['data_hex'])[-2:],'little')==output==int(frame['ram44d8']),'frame word');
    witnesses.append({'read_tick':int(rd['tick']),'read_pc':'E2ED','state_4490':state,'branch_pc':'E349','branch_next':gate['next_pc'].upper(),'r42_before':raw,'r42_after':effective,'mult_tick':int(mul['tick']),'coefficient_44e2':coef,'store_tick':int(st['tick']),'store_pc':'E4D5','word_44d8':output,'ack_tick':int(frame['ack_cycle']),'frame_hex':frame['data_hex']})
   states=[]; mem={}
   for x in a:
    if x['write']=='1' and x['addr'] in ('4490','4491'):
     mem[x['addr']]=int(x['byte'])
     if x['addr']=='4491' and '4490' in mem:states.append({'tick':int(x['tick']),'pc':x['pc'],'lo':mem['4490'],'hi':mem['4491']})
   report['runs'][run]={'witnesses':witnesses,'history_4490':states,'original_member_sha256':hashes[run],'scope_note':'not cross-run tick aligned; each ACK is after its own store before next observed write'}
 check(report['runs']['base']['witnesses'][-1]['word_44d8']==5289 and report['runs']['aba']['witnesses'][-1]['word_44d8']==5619,'final words');report['delta_raw']=330
 return report
if __name__=='__main__':
 if len(sys.argv)!=2:raise SystemExit('usage: verify.py ORIGINAL_MVP_ABA.zip')
 print(json.dumps(analyze(sys.argv[1]),indent=2))
