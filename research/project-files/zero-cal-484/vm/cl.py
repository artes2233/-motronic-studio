from vm import VM
from functools import reduce
class Ecu(VM):
    def __init__(s,img,baud=10400,echo=1):
        super().__init__(img);s.us=1e6/baud*10;s.echo=echo;s('echo %d'%echo);s.retries=0
    def send(s,b): s(f'rxb {s.us/10:.2f} n {bytes(b).hex()}')
    def tx(s): return bytes(int(e.split(':')[1],16) for e in s('tx').split())
    def enter(s,n=6):
        for i in range(n):
            s.send([0xA5]);s('run 60')
            r=s.cmd([1],tries=1)
            if r: return r
    def cmd(s,p,tries=6,wait=400):
        p=bytes(p);f=bytes([0x3C,len(p)])+p+bytes([(sum(p)+len(p))&255,reduce(lambda a,b:a^b,p,len(p))])
        for t in range(tries):
            if t: s.retries+=1
            s.tx();s.send(f);buf=b''
            for _ in range(int((wait+len(f)*s.us/1000)/5)):
                s('run 5');buf+=s.tx()
                i=buf.find(b'\xc3')
                if i>=0 and len(buf)>=i+2 and len(buf)>=i+4+buf[i+1]:
                    q=buf[i+2:i+2+buf[i+1]];n=buf[i+1]
                    if q[0]==p[0]|128 and buf[i+2+n]==(sum(q)+n)&255 and buf[i+3+n]==reduce(lambda a,b:a^b,q,n):
                        s('run 3');return q[1:]
            s('run 30')
    def rd(s,a,n): 
        r=s.cmd([2,a&255,a>>8,n]);return r if r is not None and len(r)==n else None
    def ok(s,p): return s.cmd(p)==b'\0'
    def wr(s,a,d): return all(s.ok([3,(a+i)&255,(a+i)>>8]+list(d[i:i+24])) for i in range(0,len(d),24))
    def copy(s,dst,src,n): return s.ok([4,dst&255,dst>>8,src&255,src>>8,n&255,n>>8])
    def ptr(s,i,v): return s.ok([5,i&255,i>>8,v&255,v>>8])
    def mode(s,m): return s.ok([7,m])
