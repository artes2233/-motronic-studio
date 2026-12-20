# Run 240 fixed read transactions per case with 30 seconds of simulated traffic.
import sys,subprocess,csv
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
d=Path(sys.argv[1]);u=d/'runtime-win'
def test(x):
 r,e,path=x
 name=r+'_'+str(e)+'_14_7_long_240'
 return [r,e,14,7,'long',240]+subprocess.check_output(['./test',path,u/'mask.bin',u/'stand_zero.boot.csv',str(e),'14','6','7','read','240000000','traces/'+name+'.csv','240'],text=True).strip().split(',')
with ThreadPoolExecutor(3) as pool,open('long.csv','w') as f:
 f.write(open('results.csv').readline())
 csv.writer(f).writerows(pool.map(test,[(r,e,p) for r,p in [('LOCKED',next(d.glob('*LOCKED.bin'))),('ZERO',next(d.glob('*ZERO_CAL.bin'))),('P951',sys.argv[2])] for e in [0,1]]))
