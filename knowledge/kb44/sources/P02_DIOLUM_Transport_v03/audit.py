import sys, zipfile, hashlib, struct, csv, pathlib
p=pathlib.Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
archive=pathlib.Path(sys.argv[1]).read_bytes()
assert sha(archive)=='ccbd7ff229fdb447f364d2f624f28117e210bfdd8978ed367642736dcc67de9f'
# Independent static parser; operand widths cross-checked against EdiabasNet.GetOpArg.
widths=[0,1,1,1,1,1,2,4,None,3,2,4,5,4,4,3]
labels={0:'move',1:'clear',2:'comp',3:'subb',4:'adds',0x10:'jz',0x11:'jnz',0x1d:'eoj',0x1e:'push',0x1f:'pop',0x26:'xconnect',0x27:'xhangup',0x28:'xsetpar',0x29:'xawlen',0x2a:'xsend',0x2b:'xsendf',0x2c:'xrequf',0x2d:'xstopf',0x2e:'xkeyb',0x2f:'xstate',0x37:'ergi',0x38:'ergr',0x39:'ergs',0x42:'xreps',0x47:'jt',0x48:'jnt',0x50:'atsp',0x68:'fix2flt',0x3d:'fmul',0x3b:'fadd',0x7b:'tabset',0x7c:'tabseek',0x7d:'tabget'}
branches=set(range(0xb,0xd))|set(range(0xe,0x16))|{0x41,0x47,0x48,*range(0x5a,0x60)}
u32=lambda b,o:struct.unpack_from('<I',b,o)[0]
def dis(d,a,e):
 rows=[]
 while a<e:
  start=a;op,m=d[a:a+2];a+=2; args=[]
  assert op<=0xb7, (hex(start),op)
  for mode in [m>>4,m&15]:
   n=widths[mode]
   if n is None: n=struct.unpack_from('<H',d,a)[0];a+=2
   args.append(d[a:a+n]);a+=n
  assert a<=e,(hex(start),hex(a),hex(e))
  target=None
  if op in branches and m>>4==7: target=(a+int.from_bytes(args[0],'little',signed=True))&0xffffffff
  rows.append((start,op,m,args,target,d[start:a]))
  if len(rows)>1 and rows[-1][1:3]==(0x1d,0) and rows[-2][1:3]==(0x1d,0):
   if a!=e: print('trailing bytes after double EOJ',hex(a),hex(e));e=a;break
 assert a==e
 return rows
with zipfile.ZipFile(sys.argv[1]) as z, (p/'jobs.csv').open('w') as jf,(p/'disassembly.csv').open('w') as df,(p/'transport.csv').open('w') as tf:
 jw=csv.writer(jf);dw=csv.writer(df);tw=csv.writer(tf)
 jw.writerow(['variant','job','offset','end','read_only_decoded']);dw.writerow(['variant','job','offset','opcode','mnemonic','mode','arg0_hex','arg1_hex','branch_target','decoded_bytes']);tw.writerow(['variant','job','offset','mnemonic','arg0','arg1','decoded_bytes'])
 inits=[]
 for name,expected in [('DME31.prg','e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'),('DME31_R.prg','08b6250ef200081d8f3d75f04516f09d4939d10e5610ab055b06d372f8ff386c')]:
  b=z.read(name);assert sha(b)==expected;d=b[:160]+bytes(x^247 for x in b[160:]);assert b[:16]==b'@EDIABAS OBJECT\0'
  j=u32(b,0x88);n=u32(b,j);jobs=sorted((u32(d,j+4+i*68+64),d[j+4+i*68:j+4+i*68+64].split(b'\0')[0].decode('ascii')) for i in range(n));print(name,sha(b),'jobs',n)
  total=0; checks=0
  for i,(a,job) in enumerate(jobs):
   e=jobs[i+1][0] if i+1<len(jobs) else u32(b,0x7c)
   sel=job.startswith('STATUS_') or job in {'INITIALISIERUNG','RAM_LESEN','ROM_LESEN','ADC_LESEN','IDENT','INFO','DIAGNOSE_ENDE'}
   jw.writerow([name,job,hex(a),hex(e),sel])
   if not sel:continue
   rows=dis(d,a,e);starts={r[0] for r in rows};total+=len(rows)
   for off,op,m,args,t,raw in rows:
    if t is not None:
     assert t in starts or t==e,(name,job,hex(off),hex(t));checks+=1
    row=[name,job,f'{off:05X}',f'{op:02X}',labels.get(op,f'op_{op:02x}'),f'{m:02X}',*[x.hex(' ') for x in args],f'{t:05X}' if t is not None else '',raw.hex(' ')];dw.writerow(row)
    if op in range(0x26,0x34):tw.writerow([name,job,f'{off:05X}',labels.get(op,f'op_{op:02x}'),*[x.hex(' ') for x in args],raw.hex(' ')])
   if job=='INITIALISIERUNG':
    inits.append(d[a:e]);r=[r for r in rows if r[1]==0x28];assert len(r)==1 and r[0][2]==0x80;v=struct.unpack('<9H',r[0][3][0]);assert v==(2,0,16,0,0,2000,20,100,0);print('xsetpar',hex(r[0][0]),v,'init sha',sha(d[a:e]))
  print('decoded instructions',total,'branch targets checked',checks)
 assert inits[0]==inits[1];print('identical initialization PASS')
