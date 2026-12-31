from pathlib import Path;H=str(Path(__file__).resolve().parent)
m=open(H+'/img/S.bin','rb').read()
w=lambda a:m[a]|m[a+1]<<8
def parse(m=m,D=0xE67E,E=0xE7B2):
    w=lambda a:m[a]|m[a+1]<<8
    L=[]
    for i in range(D,E,2):
        p=w(i); L.append((i-D,p))
    return L
if __name__=='__main__':
    L=parse();ps=sorted(set(p for _,p in L))
    print(len(L),len(ps),hex(ps[0]),hex(ps[-1]))
    nxt={a:b for a,b in zip(ps,ps[1:]+[0xE67E])}
    for o,p in L:
        x=m[p];nx=m[p+1];y=m[p+2+nx] if p+2+nx<65536 else 0;ny=m[p+3+nx]
        s1=2+nx+nx;s2=2+nx+2+ny+nx*ny
        print(f'{o:02X}:{p:04X} sz{nxt[p]:4d}'.replace(f'{nxt[p]:4d}',f'{nxt[p]-p:4d}'),f'x{x:02X} n{nx}',('1D' if s1==nxt[p]-p else f'2D y{y:02X} n{ny}' if s2==nxt[p]-p else '?'))
