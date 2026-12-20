"""Derive the narrow F13A host-only read view from the pinned M10 observer source."""
from pathlib import Path
import argparse,hashlib,io,runpy,tempfile,zipfile
M10="8b8112d3e0be1b17ee80d57a0ddc86fc024973d3736714bf8d5efeb5fd15eb93"
DOT49="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
LOAD="6283db270e4d1bc3f7d6a470d23e8cfca16489ab9f8783248e656fbf8deaa63f"
TAPE="123026ecaaa6bff96d43cfa69b79e006817145132af8cc5e9d472e149414004d"
ARCHIVE_RECEIPT="d75b35865b898925dbbc7d7ae9caec501993a3edf0716d923e72cecf8d3efc96"
OLD_SOURCE_FILES={"prepare.py":"be6c2a6923698e5d7612f884f4d1a2d86023ae8cfcaec3786f7c05ed13de7c7f",
 "f0fc_readonly.cpp":"3dd8508ea61f7ccb2704e7b0d4e21116a36893bb7a5a44badd3d683896f095ce"}
PASSIVE_GENERATED={
 "board.inc":"43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b",
 "core58.inc":"703f82d10fcb77fc56b3751d5a586fb0334110b246b1bcef3a6ebba2bf35ec8f",
 "f0fc_readonly.cpp":OLD_SOURCE_FILES["f0fc_readonly.cpp"],"input_tape.csv":TAPE}
HERE=Path(__file__).resolve().parent
def sha(x):return hashlib.sha256(x).hexdigest()
def need(x,why):
    if not x:raise ValueError(why)
def pin(p,cap,h):
    with Path(p).open("rb") as f:b=f.read(cap+1)
    need(len(b)<=cap and sha(b)==h,"SOURCE_PIN:"+Path(p).name)
    return b
def old_source(m10,dot49):
    with tempfile.TemporaryDirectory(prefix="m10-stock-source-") as d:
        q=Path(d);p=q/"prior";p.mkdir()
        with zipfile.ZipFile(io.BytesIO(pin(m10,256*1024,M10))) as z:
            for k,h in OLD_SOURCE_FILES.items():
                b=z.read(k);need(sha(b)==h,"M10_PINNED_PREIMAGE:"+k)
                (p/k).write_bytes(b)
        old=runpy.run_path(str(p/"prepare.py"),run_name="m10_source_factory")
        b=q/"m10"
        hashes=old["source"](Path(dot49).resolve(),b)
        out={k:(b/k).read_bytes() for k in PASSIVE_GENERATED}
        need(hashes==PASSIVE_GENERATED and {k:sha(v) for k,v in out.items()}==PASSIVE_GENERATED,
             "REPRODUCED_M10_SOURCE_PREIMAGE")
        return out
def once(s,a,b):
    need(s.count(a)==1,"EXPECTED_SOURCE_ANCHOR:"+a)
    return s.replace(a,b,1)
def build(m10,dot49,dst):
    data=old_source(m10,dot49)
    s=once(data["core58.inc"].decode(),
        "void (*f0fc_observer)(u64,u16,u16,u16,u8,u8,bool)=nullptr;",
        """void (*f0fc_observer)(u64,u16,u16,u16,u8,u8,bool)=nullptr;
bool f13a_fixed_data_view=false;
void (*f13a_view_witness)(u64,u16,u16,u16,u8,u8)=nullptr;""")
    s=once(s,"if(f0fc_observer)f0fc_observer(cycles,PPC,requested,a,raw,raw,false);\nreturn raw;",
        """const u8 read_value=f13a_fixed_data_view&&a==0xf13a?130:raw;
if(f0fc_observer)f0fc_observer(cycles,PPC,requested,a,read_value,read_value,false);
if(f13a_fixed_data_view&&a==0xf13a){
 if(!f13a_view_witness)throw std::runtime_error("fixed witness hook absent");
 f13a_view_witness(cycles,PPC,requested,a,raw,read_value);
}
return read_value;""")
    a=data["f0fc_readonly.cpp"].decode()
    a=once(a,"static u32 q_candidate=0,d3_candidate=0;","static u32 q_candidate=0,d3_candidate=0;\n#include \"f13a_recipe.inc\"")
    a=once(a," if(active){\n  // Rows for memory access only,",""" if(post_active){
  next_reads->line()<<dec<<next_reads->rows<<';'<<tick<<';'<<stepnum<<';'<<NEXT_CALL<<';'<<(wr?'W':'R')
      <<';'<<hex<<pc<<';'<<requested<<';'<<addr<<dec<<';'<<unsigned(old)<<';'<<unsigned(raw)<<'\\n';
 }
 if(active){
  // Rows for memory access only,""")
    a=once(a," if(active)mark(c,t,n,pc,before);",''' if(c.PPC==0x9a40&&pc==0x9a40&&c.PC==0x9a44&&completed_window&&
    !post_active&&!post_done&&sourcecall==TARGET_CALL&&!lookup_pending)post_active=true;
 if(post_active){
   auto& f=next_steps->line();
   f<<dec<<next_steps->rows<<';'<<NEXT_CALL<<';'<<t<<';'<<c.cycles<<';'<<n<<';'<<hex<<pc<<';'<<c.PPC<<';'<<c.PC;
   fields(f,before);fields(f,snapshot(c));f<<'\\n';
 }
 if(active)mark(c,t,n,pc,before);''')
    a=once(a,"descriptor==0x8228&&before.r48==q_candidate&&",
        "descriptor==0x8228&&before.r48==(treatment?VIEW_Q:q_candidate)&&")
    a=once(a,"     mul_step=n;\n   }\n   lookup_pending=false;",
        """     expect(tracked==TARGET_CALL&&q_candidate==BASE_Q&&
           (!treatment||(!c.f13a_fixed_data_view&&restored&&view_reads==2)),"fixed target audit mode");
     mul_step=n;
   }
   if(post_active&&sourcecall==NEXT_CALL){
     expect(!post_mul_step&&!c.f13a_fixed_data_view,"expected first stock call after view");
     post_mul_step=n;
   }
   lookup_pending=false;""")
    a=once(a," if(active&&!mul_step)expect(n-open_step<12000,\"bounded candidate call did not end\");",
           """ if(post_active&&post_mul_step&&n>=post_mul_step+NEXT_TAIL){post_active=false;post_done=true;}
 if(active&&!mul_step)expect(n-open_step<12000,"bounded candidate call did not end");""")
    a=once(a,' expect(argc==5,"ROM MASK EXACT_SENSOR_PREFIX OUT_NEW_DIRECTORY");',
        ''' expect(argc==6,"ROM MASK EXACT_SENSOR_PREFIX OUT_NEW_DIRECTORY stock|f13a_fixed_view");
 const string mode=argv[5];
 expect(mode=="stock"||mode=="f13a_fixed_view","unsupported fixed mode");
 treatment=mode=="f13a_fixed_view";''')
    a=once(a," accessfile=&access;phasefile=&ph;callfile=&calls;axisfile=&axis;",
        ''' File events(dir/"view_events.csv","call_id;event;tick;step;pc;cpu_addr;stock_raw;before_effective;after_effective;effective_view_cells;guest_rom_diff;guest_mask_diff",2);
 File view(dir/"view_reads.csv","sequence;source_access_seq;tick;step;call_id;pc;requested_addr;cpu_addr;stock_raw;effective_raw",2);
 File post_mem(dir/"next_call_access.csv",access_head,3500);
 File post_pc(dir/"next_call_steps.csv",phase_head,2000);
 view_log=&events;view_read_log=&view;next_reads=&post_mem;next_steps=&post_pc;
 accessfile=&access;phasefile=&ph;callfile=&calls;axisfile=&axis;''')
    a=once(a,"c.f0fc_observer=native_byte;","c.f0fc_observer=native_byte;c.f13a_view_witness=fixed_observed;")
    a=once(a,"   stepnum=n;\n   const bool inspect_needed=active||","   stepnum=n;\n   before_fixed(c,rom,mask,n);\n   const bool inspect_needed=active||post_active||")
    a=once(a,"   step(c);\n   if(inspect_needed)","   step(c);\n   after_fixed(c,rom,mask,n,pc);\n   if(inspect_needed)")
    a=once(a," access.close();ph.close();calls.close();axis.close();inadc.close();",
        ''' expect(completed_window&&post_done&&post_mul_step&&!c.f13a_fixed_data_view,"bounded later route not complete");
 expect(treatment?(applied&&restored&&view_reads==2):(!applied&&!restored&&!view_reads),"fixed view result gate");
 access.close();ph.close();calls.close();axis.close();inadc.close();
 events.close();view.close();post_mem.close();post_pc.close();''')
    a=once(a,'  <<" internal_uart_bytes="<<c.output.size()<<\'\\n\';',
          '''  <<" internal_uart_bytes="<<c.output.size()<<" mode="<<mode<<" view_reads="<<view_reads
  <<" view_events="<<events.rows<<" next_call="<<NEXT_CALL<<" next_product_step="<<post_mul_step
  <<" next_access_rows="<<post_mem.rows<<" next_steps="<<post_pc.rows<<'\\n';''')
    data["core58.inc"]=s.encode();data["f0fc_readonly.cpp"]=a.encode()
    data["f13a_recipe.inc"]=(HERE/"f13a_recipe.inc").read_bytes()
    dst.mkdir(exist_ok=False)
    for k,b in data.items():
        with (dst/k).open("xb") as f:f.write(b)
    return {k:sha(b) for k,b in sorted(data.items())}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("m10","dot49","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    for k,h in build(a.m10,a.dot49,a.out).items():print(h,k)
