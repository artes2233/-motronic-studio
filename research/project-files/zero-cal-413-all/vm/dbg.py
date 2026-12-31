import sys
src=open('/tmp/g/fast.py').read().split("e=Q(IM,b,echo)")[0]
exec(src)
e=Q(IM,b,echo);e('run 500');e.enter();e.mode(2);last=None;bad=n=0;L={}
o=e.cmd
for i in range(1000):
    r0=e.retries;x=e.cmd([6]) if i%2 else e.cmd([2,i&255,0xC1,20])
    if e.retries>r0: bad+=1;L[last]=L.get(last,0)+1
    d=bytes([ (6 if i%2 else 2)|128])+x;last=reduce(lambda a,b:a^b,d,len(d))
print(k,b,echo,'retries',bad,{'%02x'%k:v for k,v in L.items()},e('lat'))
