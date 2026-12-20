from pathlib import Path
import hashlib, subprocess, shutil, sys
p=Path(__file__).resolve().parent
rom=Path(sys.argv[1]) if len(sys.argv)>1 else Path('/mnt/data/files/M50B25_KAT_AT_0261200405_1427750_E34.bin')
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
for f,h in [(rom,'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'),(p/'mask.bin','5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'),(p/'tape.csv','86f955220e8755488cc237c6e5392763c8af954d198df59e19954870ff4fa93a'),(p/'src/mux_live.cpp','390c2715a630bbf40cd70282bfe8cfc6a685992e1b476501115f57e300dcfb30'),(p/'src/core58.inc','9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963'),(p/'src/board.inc','43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b')]:
 assert sha(f)==h,(f,sha(f))
obs=p/'observed';shutil.copytree(p/'src',obs)
def patch(f,old,new):
 s=f.read_text();assert s.count(old)==1;f.write_text(s.replace(old,new))
patch(obs/'core58.inc','if(ram_observer && PPC==0x2d5a)ram_observer(cycles,PPC,a,mem[a],false);','if(ram_observer && (PPC==0x2d5a||a==0x463e))ram_observer(cycles,PPC,a,mem[a],false);')
patch(obs/'mux_live.cpp','static void write_record(u64 t,u16 p,u16 a,u8 v,bool wr){', '''static ofstream access_out;
static void access_record(u64 t,u16 p,u16 a,u8 v,bool wr){if(a==0x463e)access_out<<dec<<t<<';'<<hex<<p<<dec<<';'<<(wr?"W":"R")<<';'<<unsigned(v)<<'\\n';}
static void write_record(u64 t,u16 p,u16 a,u8 v,bool wr){''')
patch(obs/'mux_live.cpp','c.device_reset();c.mux_enabled=true;c.uart_factor=16;c.echo=false;', '''c.device_reset();c.mux_enabled=true;c.uart_factor=16;c.echo=false;
 access_out.open(dir/"access463e.csv");if(!access_out)throw runtime_error("access trace open");access_out<<"cycle;pc;op;raw8\\n";c.ram_observer=access_record;''')
for d in [p/'src',obs]:subprocess.run(['g++','-O2','-std=c++17','-fwrapv',str(d/'mux_live.cpp'),'-o',str(d/'vm')],check=True)
for name,d,raw in [('control_plain',p/'src',444),('control',obs,444),('pulse',obs,600),('pulse_plain',p/'src',600)]:
 out=p/name;out.mkdir();cmds=f'RUN 1 17000000\nSTEP 2 18000000 3 {raw}\nSTEP 3 27000000 3 444\nRUN 4 36000000\nFINISH 5\n';(out/'requests.log').write_text(cmds)
 r=subprocess.run([str(d/'vm'),str(rom),str(p/'mask.bin'),str(p/'tape.csv'),str(out),'36000000'],input=cmds,text=True,capture_output=True,timeout=45);(out/'receipts.jsonl').write_text(r.stdout);(out/'worker.log').write_text(r.stderr);assert r.returncode==0,(name,r.stderr,r.stdout[-1000:]);print(name,(out/'summary.txt').read_text().strip(),flush=True)
