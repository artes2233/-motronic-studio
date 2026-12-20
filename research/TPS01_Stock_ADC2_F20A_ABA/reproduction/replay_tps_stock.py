"""Private read-only model replay. No stock image or third-party binary distributed."""
import csv, hashlib, json, os, pathlib, resource, subprocess, sys, zipfile
from collections import Counter
P=pathlib.Path
BASE='a853bbc009441ececfaa60d29203856975aab851c87b483d0dcf7f4205e4b464'
ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
CORE='9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963'
BOARD='43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b'
PREFIX='agent_additive_correction/'
def sha(x): return hashlib.sha256(x).hexdigest()
def must(v, why):
    if not v: raise ValueError(why)
def replace_once(source, old, new):
    must(source.count(old)==1,'expected exactly one native insertion')
    return source.replace(old,new,1)
def read(p,pin,max_bytes): 
    must(p.is_file() and p.stat().st_size<=max_bytes,'missing or too large: '+p.name)
    b=p.read_bytes()
    must(sha(b)==pin,'incorrect version: '+p.name)
    return b
def worker_cpu_limit(): resource.setrlimit(resource.RLIMIT_CPU,(15,15))
def main():
    output, archive, rom, mask, core, board=map(lambda c:P(c).resolve(),sys.argv[1:])
    root=P(__file__).resolve().parent
    data=read(archive,BASE,10**7)
    read(rom,ROM,32768);read(mask,MASK,8192)
    c=read(core,CORE,200000)
    b=read(board,BOARD,10000)
    with zipfile.ZipFile(archive) as z:
        must(z.testzip() is None,'base CRC')
        manifest=dict((n,h) for h,n in (s.split(None,1) for s in z.read(PREFIX+'MANIFEST.sha256').decode().splitlines()))
        hold=z.read(PREFIX+'input_hold.csv')
        step=z.read(PREFIX+'input_step.csv')
        for name,contents in [('input_hold.csv',hold),('input_step.csv',step)]:
            must(any(h==sha(contents) and k.endswith('/'+name) for k,h in manifest.items()),'input manifest')
    must(b'\r' not in hold and hold.endswith(b'\n'),'canon tape lines')
    events=[l.split(';') for l in hold.decode('ascii').splitlines()]
    must(all(len(l)==4 and l[1] in {'BOARD','P23','HSI','ADC'} for l in events),'allowed virtual inputs only')
    must([l for l in events if l[1]=='ADC']==[['0','ADC',str(i),str((i+1)*111)] for i in range(8)],'base ADC inputs')
    def derived(ch, start, finish=None):
        rows=events+[['4000000','ADC',str(ch),str(start)]]
        if finish is not None:
            rows.append(['6000000','ADC',str(ch),str(finish)])
        rows.sort(key=lambda l:int(l[0]))
        must([l for l in rows if l[1]!='ADC' or l[2]!=str(ch)]==[l for l in events if l[1]!='ADC' or l[2]!=str(ch)],'unrelated event drift')
        return ('\n'.join(';'.join(l) for l in rows)+'\n').encode()
    must(derived(2,600)==step,'exact archived up-step basis')
    output.mkdir(mode=0o700,parents=False,exist_ok=False)
    # Hook only exact model reads/writes. Do not read extra hardware-mapped registers.
    c=replace_once(c,b'void (*observer)(u64,u16,u16,u8,bool)=nullptr;',
                 b'''void (*observer)(u64,u16,u16,u8,bool)=nullptr;
void (*tps_passive)(u64,u16,u16,unsigned,bool,unsigned)=nullptr;
static bool tps_byte_address(u16 a){return a==0x463f||a==0x00cb||a==0x4663||a==0x455d||a==0x4664||a==0x4006;}
''')
    c=replace_once(c,b'u8 any_r8(u16 a){',b'''u8 any_r8(u16 a){
if(tps_passive){
 if(tps_byte_address(a)||(a==0x00cd&&PPC==0x36a9)||(a==0x4107&&PPC==0xc199))tps_passive(cycles,PPC,a,mem[a],false,8);
 if(a==3&&wsr!=15&&PPC==0xdae4)tps_passive(cycles,PPC,a,adc_result>>8,false,8);
}''')
    c=replace_once(c,b'u16 any_r16(u16 a){a &= 0xfffe;',b'''u16 any_r16(u16 a){a &= 0xfffe;
if(tps_passive&&a==0x455a)tps_passive(cycles,PPC,a,unsigned(mem[a])+256u*unsigned(mem[a+1]),false,16);''')
    c=replace_once(c,b'void any_w8(u16 a,u8 v){',b'''void any_w8(u16 a,u8 v){
if(tps_passive&&tps_byte_address(a))tps_passive(cycles,PPC,a,v,true,8);''')
    c=replace_once(c,b'void any_w16(u16 a,u16 v){a &= 0xfffe;',b'''void any_w16(u16 a,u16 v){a &= 0xfffe;
if(tps_passive&&a==0x455a)tps_passive(cycles,PPC,a,v,true,16);''')
    (output/'core58.inc').write_bytes(c)
    (output/'board.inc').write_bytes(b)
    exe=output/'tps_stock_replay'
    env={'PATH':os.environ['PATH'],'LC_ALL':'C'}
    subprocess.run(['g++','-O2','-std=c++17','-fwrapv','-I'+str(output),str(root/'native_tps_probe.cpp'),'-o',str(exe)],env=env,check=True,timeout=45)
    sources={}
    for role, tape in [('control_A1',hold),('control_A2',hold),('adc2_B',derived(2,600,333)),('adc3_negative',derived(3,600,444)),('adc2_B_probe_off',derived(2,600,333))]:
        tap=output/(role+'.tape.csv');tap.write_bytes(tape)
        mode='plain' if role.endswith('_off') else 'observed'
        dst=output/role
        cmd=[str(exe),str(rom),str(mask),str(tap),str(dst),mode]
        cp=subprocess.run(cmd,env=env,capture_output=True,timeout=20,preexec_fn=worker_cpu_limit)
        must(cp.returncode==0 and not cp.stderr,(role,cp.stderr.decode(errors='replace')))
        (dst/'receipt.txt').write_bytes(cp.stdout)
        sources[role]={'tape_sha256':sha(tape),'native_outputs':{f.name:sha(f.read_bytes()) for f in sorted(dst.iterdir())},'mode':mode}
        print(role,cp.stdout.decode().strip())
    must(sources['control_A1']==sources['control_A2'],'fresh A/A determinism')
    must(sources['adc2_B']['native_outputs']['native_signature.csv']==sources['adc2_B_probe_off']['native_outputs']['native_signature.csv'],'instrumentation equivalence observed summary')
    must(sources['adc2_B']['tape_sha256']==sources['adc2_B_probe_off']['tape_sha256'],'probe on/off same tape')
    output_manifest={'schema':'motronic.tps01.passive_replay.v1','scope':'FRESH_VIRTUAL_STOCK_B25_NO_PHYSICAL_IO','rom_sha256':ROM,'mask_sha256':MASK,
       'baseline_tape_archive_sha256':BASE,'source_core_sha256':CORE,'source_board_sha256':BOARD,'worker_source_sha256':sha((root/'native_tps_probe.cpp').read_bytes()),
       'passive_core_sha256':sha(c),'worker_sha256':sha(exe.read_bytes()),'replay_source_sha256':sha(P(__file__).read_bytes()),'horizon_model_ticks':9600000,
       'counter_policy':'no reset/watchdog/HSI loss/UART outputs','runs':sources}
    (output/'replay_manifest.json').write_text(json.dumps(output_manifest,indent=2)+'\n')
if __name__=='__main__':main()

