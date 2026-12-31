import sys
exec(open('/tmp/g/fast.py').read().split("e=Q(IM,b,echo)")[0])
import random
R=random.Random(b);first=0;mx=0;n=40;e=Q(IM,b,1);e('run 700')
def go(e):
    for i in range(1,9):
        e.send([0xA5]);e('run 60')
        if e.cmd([1],tries=1): return i
    return 99
c={}
for run in (0,1):
    if run:start(e)
    for _ in range(n):
        x=go(e);c[(run,x)]=c.get((run,x),0)+1;e.cmd([8]);e('run %.4f'%(400+R.random()*50))
print(k,b,'(engine, A5 needed): count',c,e('rst'))
