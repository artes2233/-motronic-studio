from pathlib import Path
import subprocess,hashlib,concurrent.futures,json,sys
root=Path(__file__).resolve().parent
rt=root/'Motronic_Studio_2.0/runtime-win'
pins={'7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822','mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8','stand_zero.boot.csv':'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83'}
sha=lambda b:hashlib.sha256(b).hexdigest()
for k,v in pins.items():assert sha((rt/k).read_bytes())==v
rom=(rt/'7951.bin').read_bytes()
rpm=[0]*48+[160]*30+[270]*60+[800]*60
rpm+=sum(([x]*3 for x in range(900,2000,100)),[])
rpm+=[2000]*(350-len(rpm))
mode=sys.argv[1] if len(sys.argv)>1 else 'rich'
src=(root/f'tape-{mode}.txt').read_text().splitlines()
assert src[-1]=='0 0 0 0 0 0 0 0' and 250<len(src)<351
raw=src[:-1]+[src[-2]]*(351-len(src))
assert len(raw)==350
rpm=[int(l.split()[1])//1000 for l in raw]
inputs=lambda role: ''.join(f'{role} '+l.split(' ',1)[1]+'\n' for l in raw)+'0 0 0 0 0 0 0 0\n'
def launch(role):
 p=subprocess.run([str(root/('base' if role==1 else 'worker')),'stand_zero.boot.csv'],input=inputs(role),cwd=rt,text=True,capture_output=True,timeout=150)
 (root/f'{mode}-{role}.stdout').write_text(p.stdout);(root/f'{mode}-{role}.stderr').write_text(p.stderr)
 if p.returncode or p.stderr: raise ValueError((role,p.returncode,p.stderr))
 row={};done=[]
 for l in p.stdout.splitlines():
  tag,*x=l.split();a=tuple(map(int,x));slot=len(done)
  if tag=='H':
   if a[0]==27: assert tag not in row;row[tag]=a
  elif tag in ('J1','J2','L5','S'):
   assert tag not in row and a[0 if tag!='L5' else 1]==slot
   row[tag]=a
   if tag=='S':
    _,st,en,steps,speed,hits,*raw=a
    assert speed==rpm[slot]*1000 and (slot+1)*480000<=en<(slot+1)*480000+200 and st==(done[-1]["S"][2] if done else 0)
    assert row["J2"][:3]==row["J1"][:3]==a[:3]
    j=row["J2"];h=row.get("H");first=row.get("L5",(None,None,0))[2]
    if role>1: assert row["L5"][0]==role and bool(first)==bool(h)
    if h:
     assert 0xF11C<=h[4]<0xF1DC and st <= h[2] < en and (not first or st<=first<=h[2])
     assert h[5]==min(255,rom[h[4]-0x8000]+(8 if role==3 and 150<=slot<250 else 0))
    if j[3]: assert j[6]+32==j[5]<=j[4] and st<=j[4]<=en
    else: assert all(z==0 for z in j[4:12])
    assert all(0<=z<=255 for z in j[7:12])
    done.append(row);row={}
  elif tag=='OFF':
   assert a==(len(rpm),done[-1]['S'][2]) and not row
 return done
with concurrent.futures.ThreadPoolExecutor(3) as ex:
 a,b,c=ex.map(launch,[1,2,3])
assert len(a)==len(b)==len(c)==350
assert all({k:v for k,v in y.items() if k!='L5'}==x for x,y in zip(a,b))
vals=[]
for i,(x,y) in enumerate(zip(b,c)):
 hx,hy=x.get('H'),y.get('H');jx,jy=x['J2'],y['J2']
 if hx and hy and jx[3] and jy[3] and hx[3:5]==hy[3:5] and jx[6]>hx[2] and jy[6]>hy[2]:
  vals.append(dict(slot=i,address=hx[4],pc=hx[3],raw=[hx[5],hy[5]],word=[jx[10]+256*jx[11],jy[10]+256*jy[11]],frames=[jx[7:12],jy[7:12]],latch=[jx[6],jy[6]],read=[hx[2],hy[2]],ack=[jx[4],jy[4]]))
for k,v in pins.items():assert sha((rt/k).read_bytes())==v
out=dict(mode=mode,windows=350,stocks=3,control_equals_unmodified_worker=True,pins=pins,sha={k:sha((root/k).read_bytes()) for k in ['base','worker','f0fc_tape.py',*(f'{mode}-{k}.stdout' for k in [1,2,3])]},tape_sha=sha(inputs(1).encode()),phases={phase:dict(matched=len(w),differing_raw=sum(x['raw'][0]!=x['raw'][1] for x in w),differing_word=sum(x['word'][0]!=x['word'][1] for x in w),first=w[0] if w else None,last=w[-1] if w else None) for phase,lo,hi in [('A1',0,150),('B',150,250),('A2',250,350)] if (w:=[x for x in vals if lo<=x['slot']<hi]) or True})
(root/f'{mode}-evidence.json').write_text(json.dumps({'summary':out,'qualified':vals},indent=2))
print(json.dumps(out,indent=2))
