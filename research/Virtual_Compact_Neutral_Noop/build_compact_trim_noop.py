"""Emit a fixed virtual no-op test, not a general memory editor or hardware client."""
from pathlib import Path
import hashlib,json,subprocess,sys
P=Path('compact_trim_mode_1754')
C=P/'core58.inc'
R=P/'runner.cpp'
DER=P/'DERIVATIVE_VM_ONLY_DO_NOT_FLASH.bin'
MASK=Path('temp_audit/mask.bin')
SC=Path('compact_fast_1745/scenario.csv')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
pins={C:'394ae73888db9d7325a02b18765acbac98bdc82ea7c88775df506ca82fd0bd22',
 R:'5efd5ea763429d4a5f7a587ddb6f15f2e3021ceb521d82cbe5d66b482bc4dc0e',
 DER:'38606baf394d888f4f10ffb4e5fa34331c0830227021fe9b836eca5393d0a641',
 MASK:'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 SC:'343538fe8ca494390941bdf3cbb60a04b8ae86413467fb16e1028e5585e60ce4'}
assert all(sha(p)==v for p,v in pins.items())
txt=R.read_text()
def sub(a,b):
 global txt
 assert txt.count(a)==1,(a,txt.count(a));txt=txt.replace(a,b)
sub('static bool unexpected_trim=false;',r'''static bool unexpected_trim=false,enabled_noop=false;
static unsigned post_init_writes=0;''')
sub(' if(v!=neutral && ((wr&&(c.mem[0xb9]&4))||(!wr&&named_consumer)))unexpected_trim=true;',
r''' if(wr&&(c.mem[0xb9]&4)){
  ++post_init_writes;
  if(!enabled_noop||pc!=0x2730||a!=0x4304||v!=0x80||post_init_writes!=1)unexpected_trim=true;
 }
 if(!wr&&named_consumer&&v!=neutral)unexpected_trim=true;''')
sub(' auto mode=string(argv[5]); if(mode!="compact"&&mode!="idle")return 3;',
r''' auto mode=string(argv[5]);if(mode!="control"&&mode!="neutral_noop")return 3;
 enabled_noop=mode=="neutral_noop";''')
sub('  if(a.gcount()!=0x8000||b.gcount()!=0x2000)return 4;',r'''  if(a.gcount()!=0x8000||b.gcount()!=0x2000)return 4;
  if(c.mem[0xeaf8]!=0xfc||c.mem[0xf99c]!=0xcf||c.mem[0xf99d]!=0xf8)return 5;
  unsigned sum=0;for(unsigned i=0xea00;i<0xf99c;i++)sum=(sum+c.mem[i])&65535;
  if(sum!=0xcff8)return 6;''')
sub('status\\n";','status;r1e_pre;r21_pre;internal_e2_pre\\n";')
sub(' // A single known compact receive envelope. CMD01 sets one volatile read pointer\n // to the same original default value. No calibration-write or actuator command.\n const vector<u8> request{6,1,1,1,0x44,0x72,3};',
r''' // Both cases configure the same single diagnostic read descriptor: slot0 -> 4304.
 // Treatment only sends one exact no-op byte that equals the neutral value already present.
 // Deliberately no arbitrary-address, arbitrary-value, retry, or physical transport API.
 const vector<u8> request{6,1,1,1,0x43,0x04,3};
 const vector<u8> noop{8,3,2,0x53,1,0,2,0x80,3};''')
sub(' unsigned n=0;size_t seen=0;unsigned ack=0;unsigned bursts=0;string status="time_limit";\n if(mode=="compact")tester.schedule(6600000,request[0]);',
r''' unsigned n=0;size_t seen=0;unsigned ack=0,noop_ack=0,bcount=0,bursts=0;string status="time_limit";
 bool noop_issued=false;
 tester.schedule(6600000,request[0]);''')
sub('   case 0x2602:case 0x26bc:case 0x282b:',r'''   case 0x2602:case 0x26bc:case 0x26c3:case 0x26d5:case 0x26f4:
   case 0x271b:case 0x2725:case 0x2730:case 0x2bc7:case 0x2bca:case 0x2bcd:case 0x282b:''')
sub('   auto r=c.resets;\n   step(c);',r'''   unsigned r1e=w(c,0x1e),r21=c.mem[0x21],rE2=c.mem[0xe2];
   if(p==0x2730 && (!enabled_noop||!noop_issued||post_init_writes||r1e!=0x4304||r21!=0x80
      ||!(b6&1)||(b7&1)||!(b7&4)||!(b9&4)))throw runtime_error("guard: prohibited write state");
   if(p==0x282b||p==0x2751||p==0x2779||p==0x278d||p==0x27d8||p==0x27f1||p==0x280a)
      throw runtime_error("guard: alternate store path");
   auto r=c.resets;
   step(c);''')
sub("<<';'<<unsigned(c.adcmd)<<';'<<unsigned(c.mem[0x4673])<<';'<<w(c,0x4508)<<';'<<stk<<';'<<unsigned(c.status)<<'\\n';",
r"""<<';'<<unsigned(c.adcmd)<<';'<<unsigned(c.mem[0x4673])<<';'<<w(c,0x4508)<<';'<<stk<<';'<<unsigned(c.status)
       <<';'<<r1e<<';'<<r21<<';'<<rE2<<'\n';""")
sub(r'''    if(mode=="compact"&&ack<request.size()-1){
     if(value!=u8(~request[ack]))throw runtime_error("unexpected complement");
     ++ack;tester.schedule(3*c.cycles+45600,request[ack]);
    }''',r'''    if(ack<request.size()-1){
     if(value!=u8(~request[ack]))throw runtime_error("guard: unexpected read-descriptor complement");
     ++ack;tester.schedule(3*c.cycles+45600,request[ack]);
    }else if(noop_issued&&noop_ack<noop.size()-1){
     if(value!=u8(~noop[noop_ack]))throw runtime_error("guard: unexpected no-op complement");
     ++noop_ack;tester.schedule(3*c.cycles+45600,noop[noop_ack]);
    }else{
     if(bcount%8==0 && value!=0x80)throw runtime_error("guard: no neutral readback");
     ++bcount;
     // Causality of sending is only after the second externally received full 8-byte group.
     if(enabled_noop && !noop_issued && bcount==16){
       noop_issued=true;tester.schedule(3*c.cycles+45600,noop[0]);
     }
    }''')
sub(r'''   if(bursts>=4&&c.output.size()>=6+4*8 && !(c.mem[0xc7]&32)){
     status="four_complete";break;
   }''',r'''   if(bursts>=4&&bcount>=32 && !(c.mem[0xc7]&32)){
     if(enabled_noop&&(post_init_writes!=1||noop_ack!=8||tester.i!=16))
        throw runtime_error("guard: no-op not complete");
     if(!enabled_noop&&post_init_writes)throw runtime_error("guard: control wrote");
     status="four_complete";break;
   }''')
sub('<<" hsi_lost="<<c.capture_drops<<" uart_bytes="<<c.output.size()<<" final_C6_hex="',
 r'''<<" hsi_lost="<<c.capture_drops<<" uart_bytes="<<c.output.size()<<" noop_ack="<<noop_ack
        <<" readback_data_bytes="<<bcount<<" post_init_trim_writes="<<post_init_writes<<" final_C6_hex="''')
manifest=dict(mode='private_derivative_noop_not_tuning',pins={str(p):v for p,v in pins.items()},
    source_sha=hashlib.sha256(txt.encode()).hexdigest(),test_slots=[dict(addr='4304',value='80',maximum_writes=1)],
    does_not_publish_or_change_firmware=True,hardware=False)
print(json.dumps(manifest,indent=2))
if sys.argv[1]=='syntax':
 subprocess.run(['g++','-std=c++17','-fwrapv','-I'+str(P),'-Ip05_tau/package/src','-fsyntax-only','-x','c++','-'],
 input=txt.encode(),check=True)
elif sys.argv[1]=='build':
 out=Path(sys.argv[2]);out.mkdir()
 (out/'runner.cpp').write_text(txt)
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
else:raise ValueError(sys.argv[1])


