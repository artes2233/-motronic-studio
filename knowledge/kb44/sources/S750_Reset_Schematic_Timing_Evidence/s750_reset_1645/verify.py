from pathlib import Path
from csv import DictReader
R=['b20','b25','cfaf']; pre={0x86dd:(0x86d3,0x86e5),0x329f:(0x329a,0x32a7),0x8e9a:(0x8e90,0x8ea2)}
for rom in R:
 p=Path('agent_s750_boundary')/rom
 with (p/'hso_commits.csv').open() as f:
  h={int(r['pc'],16): tuple(int(r[k],16 if k=='command_hex' else 10) for k in ('cycle','t1','compare','command_hex')) for r in DictReader(f,delimiter=';') if int(r['command_hex'],16)&15==1}
 with (p/'bus.csv').open() as f:
  b={int(r['pc_hex'],16): int(r['cycles']) for r in DictReader(f,delimiter=';') if int(r['pc_hex'],16) in [*pre,0x8ef2]}
 print(rom)
 for pc,(p0,p1) in pre.items():
  t=b[pc]
  e=[]
  for pp,c in zip((p0,p1),(0x01,0x21)):
   co,t1,cp,op=h[pp]; assert co//16%65536==t1 and op==c
   e.append(co//16*16+(cp-t1)%65536*16)
  assert e[0]>t and e[1]>e[0]
  print(hex(pc), 'RD',t,'compare',e[0],e[1],'diff',e[0]-t,e[1]-e[0],'TX after rel',b[0x8ef2]-e[1] if pc==0x8e9a else None)

