import json,re
import os
m=open(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))+'/404_серая_исходная.bin','rb').read();w=lambda a:m[a]|m[a+1]<<8
D=[w(0xEC5C+i) for i in range(0,0x104,2)]
def parse(a):
    ax,n=m[a],m[a+1];
    st=m[a+2:a+2+n];bp=[0]*n;v=256
    for i in range(n-1,-1,-1):v-=st[i];bp[i]=v
    return ax,n,bp,a+2+n
T=[]
for i in range(1,130):
    a=D[i];nxt=D[i+1] if i<129 else 0xEC5C;size=nxt-a
    ax,nx,bx,p=parse(a);t=None
    if p+nx==nxt or (nx<33 and p+nx<nxt and nxt-p-nx<3):t=('1D',nx,p)
    else:
        ay,ny,by,q=parse(p)
        if ny and nx*ny+q in range(nxt-3,nxt+1):t=('2D',nx,q)
    T.append(dict(idx=i*2,addr=a,size=size,type=t and t[0],data=t and t[2],x=dict(cell=ax,bp=bx),y=dict(cell=ay,bp=by) if t and t[0]=='2D' else None))
if __name__=='__main__':
    for t in T:print('%04X %04X %4d %s %02X:%d %s'%(t['idx'],t['addr'],t['size'],t['type'],t['x']['cell'],len(t['x']['bp']),'%02X:%d'%(t['y']['cell'],len(t['y']['bp'])) if t['y'] else ''),end=' | ')
    print(sum(t['size'] for t in T))
