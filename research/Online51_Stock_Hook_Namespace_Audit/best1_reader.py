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
  if pc>=stop:break
def pretty(ins):
 x,n,o,h=ins
 return f'{x:06x} {n:9} {o[0]!r:26} {o[1]!r:<35} {h}'
