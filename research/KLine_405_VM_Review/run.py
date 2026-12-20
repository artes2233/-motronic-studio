from pathlib import Path
import sys,subprocess as sp,hashlib,tempfile,shutil
root,lock,zero,orig=[Path(x).resolve() for x in sys.argv[1:]]
def pin(p,h):
 if hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError(p)
core=root/'native-source'
assets=root/'runtime-win'
mask=assets/'mask.bin'
boot=assets/'stand_zero.boot.csv'
pin(mask,'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8')
pin(boot,'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83')
pin(core/'core58.inc','9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963')
pin(core/'board.inc','43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b')
pin(lock,'58270a3b2c96ad30273942898822e27b92b6e960fe900eeea03eed77b43d0d23')
pin(orig,"fab4965ede3be8028f94838d48d96c44d546641b4fd0d97e0a05609f36f33a38")
pin(zero,'f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb')
Path('traces').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
 t=Path(tmp)
 for name in ['board.inc','core58.inc','f0fc_probe.hpp','studio_m50_cycle_host.cpp']:shutil.copy(core/name,t/name)
 p=t/'core58.inc'
 s=p.read_text().replace('ram_observer && PPC==0x2d5a','ram_observer').replace('unsigned uart_factor=16;', 'bool split=false, ready=false;unsigned uart_factor=16;').replace('if(busy&&!ti_raised&&cycles>=ti_at)','if(!split&&busy&&!ti_raised&&cycles>=ti_at)').replace('busy=false;output.push_back(tx);','busy=false;if(split)ready=true;output.push_back(tx);')
 s=s.replace("return a==0?0:mem[a];} u16 any_r16", "if(a==0xf22c&&ram_observer)ram_observer(cycles,PPC,a,mem[a],false);return a==0?0:mem[a];} u16 any_r16")
 p.write_text(s)
 for mode in ['stock','lab']:
  exe=t/mode
  sp.run(['g++','-O2','-std=c++17','-I',core if mode=='stock' else t,'-DLAB' if mode=='lab' else '-DORIGINAL','bench.cpp','-o',exe],check=True)
  for profile,path in [('LOCKED',lock),('ZERO',zero),('P951',orig),('P951match',orig)]:
   if profile=='P951match' and mode=='stock':continue
   for kind in (['echo','noecho'] if mode=='stock' else ['isolated']):
    for gap in ([8000,14000,24000] if mode=='stock' else [14000]):
     f=Path('traces')/f'{profile}_{kind}_{gap}.txt'
     with f.open('w') as out:sp.run([exe,path,mask,boot,kind,profile,str(gap)],stdout=out,check=True)
     print(f,f.read_text().splitlines()[-1],flush=True)
