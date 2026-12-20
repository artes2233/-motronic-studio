"""Single new cap127 B25 run under exact tau source, offline / read-only ECU protocol."""
import hashlib,json,os,pathlib,subprocess,sys,zipfile
H=pathlib.Path('p05_tau/package/src')
ZIP=pathlib.Path('Motronic_405_P05_BH_UART_Exact_Tau_Codex.zip')
CAP=pathlib.Path('cap127_NEW/main.cpp')
BASE=pathlib.Path('cap127_NEW/low.csv')
WAKE=pathlib.Path('p05_tau/package/passive.csv')
ROM='stock25/b25/7951.bin';MASK='temp_audit/mask.bin'
PINS={str(ZIP):'b6b7bc506bdf5d8404d2af31d0dd161e6d9e75557f27667f23200bdb5588ad80',
 str(CAP):'1777128d22b0550168b16bc2228e6d6b54770206917eab76e5713c4d882eec6a',
 str(BASE):'5dd396f3382296469b900e8b79bf7897969d8dd981d3fcbce5a69e5d24be763e',
 str(WAKE):'c62d9de6a4c527282920ba4e013657c1f208314df242b880e7c1d05095653e86',
 ROM:'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 MASK:'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'}
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def sub(s,a,b):
 assert s.count(a)==1,(a,s.count(a))
 return s.replace(a,b)
def rows(p):
 return [tuple((int(a),b,int(c),int(d))) for a,b,c,d in (l.split(';') for l in pathlib.Path(p).read_text().splitlines())]
def scenario():
 a,b=rows(WAKE),rows(BASE);T=21_600_000
 alignment=lambda r:[q for q in r if T-720_000<=q[0]<T+720_000 and q[1] in ('HSI','P23','BOARD')]
 assert alignment(a)==alignment(b) and alignment(a)
 e=[q for q in a if q[0]<T]+[q for q in b if q[0]>=T]
 assert all(q[1] in ('BOARD','P23','ADC','HSI','BUS') and (q[1]!='BUS' or q[0]<T and q[2]==0x6040 and q[3] in (0,1,256)) for q in e)
 return e
def source():
 z=zipfile.ZipFile(ZIP);assert z.testzip() is None
 for n in z.namelist():
  if n.startswith('src/'):
   assert (H/pathlib.Path(n).name).read_bytes()==z.read(n),n
 m=z.read('src/main.cpp').decode()
 x=CAP.read_text()
 a=x.index('struct ExternalClient{');b=x.index('// Ideal receiver:',a)
 l=m.index('struct ExternalClient{');r=m.index('// Ideal receiver:',l)
 m=m[:l]+x[a:b]+m[r:]
 m=sub(m,' size_t ev=0;u64 edge=period;',r''' u64 wave_release=0,wave_start=0;
 int logged_cell=-2;
 ofstream wave(dir/"wake_external.csv");
 wave<<"cycle;cell;level\n";
 size_t ev=0;u64 edge=period;''')
 m=sub(m,'   irx.advance(dev);',r'''   // Fixed time-indexed external input. No PC/address/RAM qualifies the pin waveform.
   if(wave_release){
    int cell=-1;
    if(wave_start&&dev.cycles>=wave_start)cell=std::min<u64>(10,(dev.cycles-wave_start)/1600000);
    unsigned val=cell<0||cell>=9?1:cell==0?0:(0x10>>(cell-1))&1;
    dev.input_bus[0x40]=1+val;
    if(cell!=logged_cell){wave<<dec<<dev.cycles<<';'<<cell<<';'<<val<<'\n';logged_cell=cell;}
   }
   irx.advance(dev);''')
 a=m.index('  unsigned samples=0;');b=m.index('\n try{',a)
 a0=x.index('  unsigned samples=0,');b0=x.index('\n try{',a0)
 m=m[:a]+x[a0:b0]+m[b:]
 a=m.index('   if(pc==0x2d5a||pc==0x2c5a||pc==0x2cb4)')
 b=m.index('   bool probe=false',a)
 m=m[:a]+r'''   if(client.phase==ExternalClient::CLOSING&&!closing_seen){
    closing_seen=c.cycles;event("cmd06_ETX_queued",closing_seen,pc,c.mem[0xc7],0x06);
   }
   if(closing_seen&&!closed&&c.cycles-closing_seen>2000000)
    throw runtime_error("native CMD06 close not observed");
   if(generation==1&&closed&&c.cycles>=closed+ARM_DELAY&&
      !c.busy&&irx.next==irx.q.size()&&irx.pos==0&&3*c.cycles>=last_frame+3*ARM_DELAY){
    assert(!(c.mem[0xc7]&1));
    auto send=client.send;auto target=client.snap_log;auto gap=client.gap;auto aid=client.after_id;auto ninth=client.ninth;
    client=ExternalClient{};client.send=send;client.snap_log=target;client.gap=gap;client.after_id=aid;client.ninth=ninth;
    client.setup(2);generation=2;wave_start=c.cycles+800000;
    event("new_epoch_armed",c.cycles,pc,c.mem[0xc7],c.mem[0x4676]);
   }
   bool read_pc=(pc==0x2c5a||pc==0x2cb4);
   unsigned ptr=c.mem[0x1e]+256*c.mem[0x1f],memread=read_pc?c.mem[ptr]:0;
   u64 before=c.cycles;u8 before_c7=c.mem[0xc7],before_cmd=c.mem[0x4676];
''' +m[b:]
 m=sub(m,'   step(c);\n   if(!had_ti',r'''   step(c);
   if(c.PPC==pc){
    if(read_pc)cerr<<dec<<"READ_WITNESS,"<<before<<','<<generation<<','<<hex<<pc<<','<<unsigned(before_cmd)<<','<<ptr<<','<<memread<<'\n';
    if(pc==0x3048)event("native_wake",before,pc,before_c7,before_cmd);
    if(pc==0x2fa1)event("native_gate_reject",before,pc,before_c7,before_cmd);
    if(pc==0x2fae && generation==2)
     cerr<<dec<<"WAKE_PIN_OBS,"<<before<<','<<unsigned(c.mem[0x21])<<'\n';
    if(closing_seen&&generation==1&&(pc==0x26a6||pc==0x26ad||pc==0x22a9||pc==0x22bd||pc==0x26b0)){
     if(pc==0x26ad)close_handler=true;
     if(pc==0x26b0&&close_handler&&!closed){
      closed=before;wave_release=c.cycles;event("native_closed",before,pc,before_c7,before_cmd);
     }else event("native_close_path",before,pc,before_c7,before_cmd);
    }
   }
   if(!had_ti''')
 a=m.index('    if(generation<3&&client.phase');b=m.index('    client.input(frame.start+25000,decoded);',a)
 m=m[:a]+m[b:]
 return m
def main():
 assert all(sha(p)==v for p,v in PINS.items()), {p:sha(p) for p in PINS}
 new=source();sc=scenario()
 cc=['g++','-O2','-std=c++17','-fwrapv','-I'+str(H)]
 if sys.argv[1]=='syntax':
  subprocess.run([*cc,'-fsyntax-only','-x','c++','-'],input=new.encode(),check=True);print(hashlib.sha256(new.encode()).hexdigest());return
 assert sys.argv[1]=='run';d=pathlib.Path(sys.argv[2]);d.mkdir()
 (d/'main.cpp').write_text(new);(d/'scenario.csv').write_text(''.join(';'.join(map(str,q))+'\n' for q in sc))
 (d/'inputs.json').write_text(json.dumps(dict(originals=PINS,main=sha(d/'main.cpp'),scenario=sha(d/'scenario.csv')),indent=2)+'\n')
 subprocess.run([*cc,str(d/'main.cpp'),'-o',str(d/'vm')],check=True)
 with (d/'native.stdout').open('w') as out,(d/'native.log').open('w') as err:
  r=subprocess.run([str((d/'vm').resolve()),ROM,MASK,str(d/'scenario.csv'),str(d/'native'),'20000000','0','0','43'],stdout=out,stderr=err,env={'PATH':os.environ['PATH']})
 print('rc',r.returncode);print((d/'native/summary.txt').read_text())
 assert r.returncode==0 and 'status=client_done' in (d/'native/summary.txt').read_text()
if __name__=='__main__':main()

