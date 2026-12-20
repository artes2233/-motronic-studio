import csv,subprocess,sys,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
d,p951=[Path(x).resolve() for x in sys.argv[1:]]
roms={'LOCKED':d/'951_Full_Online_B25_RAMFIX4_PURE_RAM_LOCKED.bin','ZERO':d/'7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL.bin','P951':p951}
u=d/'runtime-win'
def check(p,h):
 if hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError(p)
for p,h in zip(roms.values(),['58270a3b2c96ad30273942898822e27b92b6e960fe900eeea03eed77b43d0d23','f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb','fab4965ede3be8028f94838d48d96c44d546641b4fd0d97e0a05609f36f33a38']):check(p,h)
check(d/'native-source/core58.inc','9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963')
check(d/'native-source/board.inc','43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b')
check(d/'native-source/studio_m50_cycle_host.cpp','e03f73fb2480e7ebdd3dc65b308fc937fd8a098724629458790d5216fe6f02df')
check(u/'mask.bin','5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8')
check(u/'stand_zero.boot.csv','416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83')
subprocess.run(['bash','build.sh',d],check=True)
Path('traces').mkdir(exist_ok=True)
def execute(case):
 rom,e,w,plan,seconds=case
 name='_'.join(map(str,case))
 trace=Path('traces')/(name+'.csv')
 row=subprocess.check_output(['./test',rom,roms[rom],mask,boot,str(e),str(w),plan,str(seconds),trace],text=True)
 print(name,row.strip(),flush=True)
 return list(case)+row.strip().split(',')
mask=u/'mask.bin';boot=u/'stand_zero.boot.csv'
matrix=[(r,e,w,p,seconds) for r in roms for e in (0,1) for w,p,seconds in ([(w,plan,6) for w in (0,1,2,4) for plan in (['idle'] if w==0 else ['read','idle'])]+[(4,'aba',6),(4,'loss',6),(4,'read',30)])]
with ThreadPoolExecutor(3) as pool,open('results.csv','w') as f:
 writer=csv.writer(f)
 writer.writerow('rom echo every plan seconds frames hz windows commands reads phase failed cancelled overruns overlap timeouts end_cell pending'.split())
 for row in pool.map(execute,matrix):writer.writerow(row);f.flush()
