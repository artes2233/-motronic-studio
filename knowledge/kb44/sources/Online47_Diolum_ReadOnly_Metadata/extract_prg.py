import pathlib,struct,sys
def extract(path):
 q=pathlib.Path(path).read_bytes();b=q[:160]+bytes(x^247 for x in q[160:])
 j=struct.unpack_from('<I',q,0x88)[0]
 jobs={}
 for k in range(struct.unpack_from('<I',q,j)[0]):
  a=j+4+k*68;n=b[a:a+64].split(b'\0')[0].decode();pc=struct.unpack_from('<I',b,a+64)[0];jobs[n]=pc
 return b,jobs
names={**dict(enumerate('move clear comp subb adds mult divs and or xor not jump jtsr ret jc jae jz jnz jv jnv jmi jpl clrc setc asr lsl lsr asl nop eoj push pop scmp scat scut slen spaste serase xconnect xhangup xsetpar xawlen xsend xsendf xrequf xstopf xkeyb xstate xboot xreset xtype xvers ergb ergw ergd ergi ergr ergs a2flt fadd fsub fmul fdiv ergy enewset etag xreps gettmr settmr sett clrt jt jnt'.split())),0x50:'atsp',0x51:'swap',0x53:'srevrs',0x58:'pars',0x67:'a2fix',0x68:'fix2flt',0x79:'fix2hex',0x7b:'tabset',0x7c:'tabseek',0x7d:'tabget',0x82:'ergl',0x88:'setflt',0x8f:'strcmp',0x9a:'tabseeku',0x5a:'jg',0x5b:'jge',0x5c:'jl',0x5d:'jle',0x5e:'ja',0x5f:'jbe'}
def dcode(b,start,stop):
 pc=start
 while pc<stop:
  s=pc;op,m=b[pc:pc+2];pc+=2; out=[]
  for mode in (m>>4,m&15):
   if mode==0: out.append(None);continue
   if mode==8:
    n=int.from_bytes(b[pc:pc+2],'little');pc+=2
    out.append(b[pc:pc+n]);pc+=n;continue
   n=(0,1,1,1,1,1,2,4,0,3,2,4,5,4,4,3)[mode]
   data=b[pc:pc+n];pc+=n
   if mode<=4:out.append(f'r{data[0]:02x}:{mode}')
   elif mode<=7:out.append(int.from_bytes(data,'little'))
   else:out.append(f'i{mode:x}:'+data.hex())
  name=names.get(op,f'op{op:02x}')
  if op in tuple(range(0xb,0x16))+(0x41,0x47,0x48,0x5a,0x5b,0x5c,0x5d,0x5e,0x5f) and isinstance(out[0],int):
   out[0]=f'->{(out[0]+pc)&0xffffffff:06x}'
  yield (s,name,out,b[s:pc].hex())
  if op==0x1d:break
def pretty(ins):
 x,n,o,h=ins
 return f'{x:06x} {n:9} {o[0]!r:26} {o[1]!r:<35} {h}'

import hashlib,json
def txt(b,offset,n):
 return b[offset:offset+n].split(b'\0')[0].decode('ascii')
def extract_matrix(file):
 q=pathlib.Path(file).read_bytes()
 b,j=extract(file)
 table=struct.unpack_from('<I',q,0x84)[0]
 tno=struct.unpack_from('<I',b,table)[0]
 assert tno==7
 ent=table+4
 assert txt(b,ent,64)=='BETRIEBSWMATRIX'
 ptr,zero,cols,lines=struct.unpack_from('<IIII',b,ent+64)
 assert zero==0 and cols==8 and lines in (6,10)
 seq=[]
 for i in range(cols*(lines+1)):
  end=b.index(0,ptr)
  seq.append((ptr,b[ptr:end].decode('latin1')))
  ptr=end+1
 keys=[v for _,v in seq[:cols]]
 assert keys==['NAME','QUELLE','ZELLE','ORD','TYP','FAKT_A','FAKT_B','EINH']
 cells={}
 for p in range(cols,len(seq),cols):
  v={k:seq[p+n][1] for n,k in enumerate(keys)}
  v['file_offset']=seq[p][0];cells[v['NAME']]=v
 selected={}
 for name in ('INITIALISIERUNG','STATUS_MOTORDREHZAHL','STATUS_LAST','STATUS_LMM_VOLT'):
  if name not in j:continue
  ops=list(dcode(b,j[name],len(b)))
  data=[]
  for x,op,o,h in ops:
   interesting=op in ('xsetpar','xawlen','xreps','xsend','fix2flt','a2flt','fmul','fadd','ergr')
   interesting|=op=='move' and (isinstance(o[1],bytes) and o[1] in (bytes.fromhex('060001020000'),bytes.fromhex('060003020000'),bytes.fromhex('04000800')) or isinstance(o[1],str) and o[1].startswith('i9:1e0'))
   interesting|=op in ('comp','scmp') and (o[1] in (251,253,254,b'HL\0',b'LH\0',b'--\0',b'ADC\0',b'RAM\0',b'ROM\0',b'1\0'))
   if interesting:
    o=[v.hex() if isinstance(v,bytes) else v for v in o]
    data.append({'offset':x,'op':op,'operands':o,'bytes':h})
  selected[name]={'entry':j[name],'decoded':data}
 d=struct.unpack_from('<I',q,0x90)[0]
 desc=dict(line.split(':',1) for line in b[d+4:].decode('latin1').splitlines()[:5])
 return {'sha256':hashlib.sha256(q).hexdigest(),'matrix_offset':seq[0][0],'matrix':cells,'job_count':len(j),'jobs':j,'selected':selected,'description':desc}
def read_all(root):
 result={n:extract_matrix(pathlib.Path(root)/(n+'.prg')) for n in ('DME31','DME31_R')}
 v=r=result['DME31'];s=result['DME31_R']
 assert r['sha256']=='e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'
 assert s['sha256']=='08b6250ef200081d8f3d75f04516f09d4939d10e5610ab055b06d372f8ff386c'
 assert tuple(v['matrix']['LMM_V'][k] for k in ('QUELLE','ZELLE','ORD','TYP','FAKT_A','FAKT_B'))==('ADC','0x00','HL','1','0.003175','1.899')
 for z,key,cd,d2 in [(r,'DME31','0x00CD','0x00D2'),(s,'DME31_R','0x00CF','0x00D5')]:
  assert z['matrix']['Motordrehzahl']['ZELLE']==cd and z['matrix']['Motordrehzahl']['FAKT_A']=='40'
  assert z['matrix']['Lastsignal']['ZELLE']==d2 and z['matrix']['Lastsignal']['FAKT_A']=='0.05'
  assert not any('EINSPRITZ' in k or 'INJECTION' in k for k in z['jobs'])
 assert 'STATUS_LMM_VOLT' not in s['jobs']
 return result
if __name__=='__main__':print(json.dumps(read_all(sys.argv[1]),indent=2))
