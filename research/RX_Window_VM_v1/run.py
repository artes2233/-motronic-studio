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
 rom,e,w,g,plan,n=case
 name='_'.join(map(str,case))
 trace=Path('traces')/(name+'.csv')
 row=subprocess.check_output(['./test',roms[rom],u/'mask.bin',u/'stand_zero.boot.csv',str(e),str(w),'6',str(g),plan,'32000000',trace,str(n)],text=True)
 print(name,row.strip(),flush=True)
 return list(case)+row.strip().split(',')
matrix=[(r,e,w,g,p,n) for r in roms for e in (0,1) for w,g,p,n in [(0,7,'idle',0),(14,7,'idle',0),(0,7,'read',24),(14,7,'read',24),(14,7,'fault',24),(14,2,'read',24)]]
with ThreadPoolExecutor(3) as pool,open('results.csv','w') as f:
 csv.writer(f).writerow('rom echo win_ms gap_ms plan limit frames hz windows attempts received missed wrong unexpected invalid overruns overlap timeouts recovered max_ticks parsed guest_reads expecting'.split())
 csv.writer(f).writerows(pool.map(execute,matrix))
