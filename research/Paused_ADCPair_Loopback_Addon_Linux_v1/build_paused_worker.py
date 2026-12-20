"""Generate the strictly bounded paused ADC observer from exact accepted sources."""
from pathlib import Path
import argparse,hashlib,zipfile

PINS={
 "bench_bounded.cpp":"d29d9f70bcf40afc8f8177a101070ee142f3c3e56192573996c998c83a3272bc",
 "board.inc":"43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b",
 "bounded.inc":"2b2fb482575a224245f36ca0e64dece6e33f7c6baea024ecff8b2454bc010ac6",
 "core58.inc":"250272f0a31635f54887f01fc603cd69d5834e2417ac9e29ae9c46e6b820d1ea"}
ARCHIVE="d7cf0dedc7c46b2bf832a9c3d00357f8b2d5370cc1987437fe080292f36d3539"
ROOT=Path(__file__).resolve().parent
def sha(x):return hashlib.sha256(x).hexdigest()
def need(x,e):
    if not x:raise ValueError(e)
def edit(s,a,b):
    need(s.count(a)==1,"PAUSE_PATCH_ANCHOR:"+repr(a[:65]))
    return s.replace(a,b,1)

def generate(s):
    s=edit(s,'#include <functional>', '#include <functional>\n#include <unistd.h>')
    start=s.index('static unsigned number(');stop=s.index('#include "bounded.inc"',start)
    s=s[:start]+(ROOT/'strict_tape.inc').read_text()+'\n'+s[stop:]
    s=edit(s,'static u64 life_seq=0;','static u64 life_seq=0;\nstatic void track_sample(char,u16,u16);')
    mark=" out<<dec<<++life_seq<<';'<<t<<';'<<hex<<p<<dec<<';'<<code<<';'<<hex<<a<<dec<<';'<<v<<';'<<aux<<'\\n';"
    s=edit(s,mark,mark+"\n track_sample(code,a,v);")
    s=edit(s,'static void adc_record(u64','''static bool changed[2]{false,false};
static bool seen_pair[2]{false,false};
static unsigned target_raw[2]{0,0};
static void track_sample(char code,u16 a,u16 v){
 if(code!='S')return;
 for(unsigned j=0;j<2;++j)if((a&7)==j*2&&changed[j]&&v==target_raw[j])seen_pair[j]=true;
}
static void adc_record(u64''')
    a=s.index(' auto rom=readfile(');b=s.index(' mcs96_device c;',a)
    s=s[:a]+''' auto rom=readfile(argv[1]);auto mask=readfile(argv[2]);auto events=scenario(argv[3]);
 fs::path dir=argv[4];auto stop=decimal(argv[5],LAB_HORIZON);
 if(rom.size()!=32768||mask.size()!=8192||!fs::is_directory(dir)||stop!=LAB_HORIZON)
  throw runtime_error("wrong paused model profile");
'''+s[b:]
    start=s.index(' size_t ev=0;function<void(');stop=s.index(' c.inject=[]',start)
    s=s[:start]+''' bounded::File inputs(dir/"live_inputs.csv"),boundaries(dir/"live_boundaries.csv"),resume(dir/"live_resume.csv");
 inputs<<"event;revision;queued_tick;target_tick;actual_tick;channel;old_raw10;new_raw10;native_seq;pc_hex\\n";
 boundaries<<"status;revision;pid;cycle;steps;pc_hex;native_seq;pending;applied_pairs;raw0;raw2;sample_seen;fingerprint\\n";
 resume<<"revision;from_step;from_cycle;from_pc_hex;from_native_seq;first_done_step;first_done_cycle;executed_pc_hex;next_pc_hex;first_done_native_seq\\n";
 struct Pair{unsigned rev=0,target=0,old0=0,old2=0,new0=0,new2=0;u64 queued=0;};
 Pair pending;unsigned applied=0,queued=0,expected_resume=0;
 size_t ev=0;function<void(mcs96_device&)> feed=[&](mcs96_device& d){
  while(true){
   bool a=ev<events.size()&&events[ev].t<=d.cycles;
   bool b=pending.rev&&pending.target<=d.cycles;
   if(!a&&!b)break;
   if(b&&(!a||pending.target<events[ev].t)){
    const auto p=pending;
    if(d.analog[0]!=p.old0||d.analog[2]!=p.old2)throw runtime_error("paired expected-old mismatch");
    d.analog[0]=p.new0;d.analog[2]=p.new2;
    target_raw[0]=p.new0;target_raw[1]=p.new2;changed[0]=changed[1]=true;seen_pair[0]=seen_pair[1]=false;
    for(unsigned j=0;j<2;++j){
     unsigned ch=j*2,v=j?p.new2:p.new0,old=j?p.old2:p.old0;
     life_record(d.cycles,d.PPC,"apply",ch,v,int(p.target));
     inputs<<"APPLIED;"<<dec<<p.rev<<';'<<p.queued<<';'<<p.target<<';'<<d.cycles<<';'<<ch<<';'<<old<<';'<<v<<';'<<life_seq<<';'<<hex<<d.PPC<<'\\n';
    }
    pending={};++applied;
   }else{
    const auto& e=events[ev++];apply_event(d,e);
    if(e.kind=="ADC")life_record(d.cycles,d.PPC,"apply",e.id,e.v,int(e.t));
   }
  }
 };
'''+s[stop:]
    s=edit(s,' while(c.cycles<stop&&n<14000000){',
      ' auto advance=[&](unsigned target,unsigned revision){\n expected_resume=revision;\n while(c.cycles<target&&n<500000){')
    at="  step(c);++n;"
    s=edit(s,at,'''  const u64 before_seq=life_seq;const unsigned before_step=n;
  step(c);++n;
  if(expected_resume){
   resume<<dec<<expected_resume<<';'<<before_step<<';'<<t<<';'<<hex<<p<<dec<<';'<<before_seq
         <<';'<<n<<';'<<c.cycles<<';'<<hex<<c.PPC<<';'<<c.PC<<dec<<';'<<life_seq<<'\\n';
   expected_resume=0;
  }''')
    start=s.index(' row();\n if(!equal(rom.begin()');end=s.index('}catch(exception',start)
    s=s[:start]+(ROOT/'pause_commands.inc').read_text()+'\n'+s[end:]
    return s

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("archive",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();need(sha(a.archive.read_bytes())==ARCHIVE,"PAUSE_SOURCE_ARCHIVE")
    with zipfile.ZipFile(a.archive) as z:src={n:z.read("observer_src/"+n) for n in PINS}
    need(all(sha(v)==PINS[n] for n,v in src.items()),"PAUSE_SOURCE_MEMBER")
    a.out.mkdir(exist_ok=False)
    for n,b in src.items():
        if n=="bench_bounded.cpp":
            (a.out/"paused_worker.cpp").write_text(generate(b.decode()));continue
        (a.out/n).write_bytes(b)
if __name__=="__main__":main()

