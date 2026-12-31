import sys,struct
from dis import *
def analyse(fn):
    d=open(fn,'rb').read();W=lambda a:d[a]|d[a+1]<<8
    ent=[0x2080]+[W(x) for x in list(range(0x2000,0x2010,2))+list(range(0x2030,0x2040,2)) if W(x)!=0xffff]
    tabs={}
    lo=0x1c00 if d[0x1c00]!=0xff else 0x2080
    hi=0xc800
    while 1:
        code,fns,bad=flow(d,ent)
        new=set();S=sorted(code)
        for k,a in enumerate(S):
            i=code[a]
            if i.m=='br':
                r=d[a+1]
                # search back for loads of r
                for q in S[max(0,k-5):k]:
                    j=code[q]
                    if j.m=='ld' and j.dst==r and j.idx and j.idx[0]>0x1000:
                        t=j.idx[0];tt=[];x=t
                        starts=[]
                        while True:
                            v=W(x)
                            if not(lo<=v<hi):break
                            if x in code or (starts and x>=min([s for s in starts if s>t] or [99999])):break
                            tt.append(v);starts.append(v);x+=2
                        tabs[t]=(a,tt);new|=set(tt)
            if i.m=='ld' and i.imm and i.imm!=0xffff and lo<=i.imm<hi:
                for q in S[k+1:k+3]:
                    j=code[q]
                    if j.m=='st' and j.idx and i.dst==0x24 and d[q+j.n-1]==0x24:new.add(i.imm)
                    if j.m=='push' and getattr(j,'src',None)==i.dst:new.add(i.imm)
                    if j.m in('st','stb') and j.idx: IND.add((hex(a),hex(i.imm),j.ops))
            if i.m=='push' and i.imm:new.add(i.imm)
            if i.m=='ld' and i.imm and i.dst in SP and lo<=i.imm<hi:new.add(i.imm)
        new-=set(ent)
        if not new:break
        ent+=sorted(new)
    return d,code,fns,bad,tabs,ent
IND=set()
SP={0x90,0x74,0xba}
def dump(d,code,fn,out,ent):
    f=open(out,'w');last=None
    for a in sorted(code):
        i=code[a]
        if last is not None and a!=last:f.write('---- %04x..%04x %d  %s\n'%(last,a-1,a-last,d[last:min(a,last+32)].hex()))
        if a in fn:f.write('\nF_%04x:%s\n'%(a,' (T)' if a in ent else ''))
        f.write('%04x: %-15s %-6s %s\n'%(a,d[a:a+i.n].hex(),i.m,i.ops));last=a+i.n
if __name__=='__main__':
    for m in sys.argv[1:]:
        IND.clear()
        d,code,fn,bad,tabs,ent=analyse(m+'.bin');dump(d,code,fn,m+'.lst',ent)
        print('==',m,'ins',len(code),'bytes',sum(i.n for i in code.values()),'fn',len(fn),'bad',[hex(b) for b in bad])
        for t,(a,tt) in sorted(tabs.items()):print('  tab %04x from %04x n=%d'%(t,a,len(tt)),[hex(x) for x in tt][:20])
        print('other ld#code->st',sorted(IND)[:30])
        print('unhandled br',[hex(a) for a in code if code[a].m in('br','tijmp') and a not in[t[0] for t in tabs.values()]])
