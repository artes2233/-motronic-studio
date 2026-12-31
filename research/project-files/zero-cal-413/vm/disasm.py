import sys,collections
# recursive 80C196KB disassembler
R={}
def s8(b): return b-256 if b>127 else b
NM={0x4:'AND',0x5:'ADD',0x6:'SUB',0x7:'MULU'}
def dec(m,pc):
    s=pc;fe=m[pc]==0xFE
    if fe: pc+=1
    op=m[pc];pc+=1;b=lambda:m[pc]
    def r(x):return f'R{x:02X}'
    def src(mode,byte):
        nonlocal pc
        if mode==0: x=m[pc];pc+=1;return r(x),None
        if mode==1:
            if byte: x=m[pc];pc+=1;return f'#{x:02X}',None
            x=m[pc]|m[pc+1]<<8;pc+=2;return f'#{x:04X}',None
        if mode==2:
            x=m[pc];pc+=1;return f'[{r(x&0xFE)}]'+('+' if x&1 else ''),None
        x=m[pc]
        if x&1: o=m[pc+1]|m[pc+2]<<8;pc+=3
        else: o=s8(m[pc+1])&0xffff;pc+=2
        x&=0xFE
        return (f'{o:04X}' if x==0 else f'{o:04X}[{r(x)}]'),(o if x==0 else None)
    res=lambda t,kind='n',tgt=None,mem=None:(t,pc-s,kind,tgt,mem)
    if 0x40<=op<0x60:
        n=['AND','ADD','SUB','MULU'][(op>>2)&3]+('B' if op&0x10 else '');
        if fe:n=n.replace('MULU','MUL')
        a,mm=src(op&3,op&0x10);y=m[pc];z=m[pc+1];pc+=2
        return res(f'{n} {r(z)},{r(y)},{a}',mem=('r',mm) if mm is not None else None)
    if 0x60<=op<0xC0:
        t={0x60:'AND',0x64:'ADD',0x68:'SUB',0x6C:'MULU',0x80:'OR',0x84:'XOR',0x88:'CMP',0x8C:'DIVU',0xA0:'LD',0xA4:'ADDC',0xA8:'SUBC',0xAC:'LDBZE'}
        g=op&0xEC; by=op&0x10; n=t[g]
        if op&0xFC==0xBC:n='LDBSE'
        elif g!=0xAC: n+='B' if by else ''
        if fe:n=n.replace('MULU','MUL').replace('DIVU','DIV')
        a,mm=src(op&3,by or g==0xAC);y=m[pc];pc+=1
        return res(f'{n} {r(y)},{a}',mem=('r',mm) if mm is not None else None)
    if op in(0xC0,0xC2,0xC3,0xC4,0xC6,0xC7):
        a,mm=src(op&3,0);y=m[pc];pc+=1
        return res(f"ST{'B' if op&4 else ''} {r(y)},{a}",mem=('w',mm) if mm is not None else None)
    if op in(0xC1,0xC5,0xCD):
        x,y=m[pc],m[pc+1];pc+=2;return res({0xC1:'BMOV',0xC5:'CMPL',0xCD:'BMOVI'}[op]+f' {r(y)},{r(x)}')
    if 0xC8<=op<=0xCB: a,mm=src(op&3,0);return res('PUSH '+a,mem=('r',mm) if mm is not None else None)
    if op in(0xCC,0xCE,0xCF): a,mm=src(op&3,0);return res('POP '+a,mem=('w',mm) if mm is not None else None)
    o1={1:'CLR',2:'NOT',3:'NEG',5:'DEC',6:'EXT',7:'INC',0x11:'CLRB',0x12:'NOTB',0x13:'NEGB',0x15:'DECB',0x16:'EXTB',0x17:'INCB'}
    if op in o1: y=m[pc];pc+=1;return res(f'{o1[op]} {r(y)}')
    if op==0: pc+=1;return res('SKIP')
    if op in(4,0xB,0x14,0x1B): x,y=m[pc],m[pc+1];pc+=2;return res(f"XCH{'B' if op&0x10 else ''} {r(x)},{r(y)}" )
    sh={8:'SHR',9:'SHL',0xA:'SHRA',0xC:'SHRL',0xD:'SHLL',0xE:'SHRAL',0x18:'SHRB',0x19:'SHLB',0x1A:'SHRAB',0xF:'NORML'}
    if op in sh:
        c,y=m[pc],m[pc+1];pc+=2;return res(f"{sh[op]} {r(y)},"+(f'#{c}' if c<16 and op!=0xF else r(c)))
    if 0x20<=op<0x30:
        o=((op&7)<<8)|m[pc];pc+=1
        if o&0x400:o-=0x800
        t=(pc+o)&0xffff;return res(('SJMP' if op<0x28 else 'SCALL')+f' {t:04X}','j' if op<0x28 else 'c',t)
    if 0x30<=op<0x40:
        x=m[pc];t=(pc+2+s8(m[pc+1]))&0xffff;pc+=2;return res(f"{'JBS' if op&8 else 'JBC'} {r(x)}.{op&7},{t:04X}",'b',t)
    if 0xD0<=op<0xE0:
        t=(pc+1+s8(m[pc]))&0xffff;pc+=1
        return res('JNST JNH JGT JNC JNVT JNV JGE JNE JST JH JLE JC JVT JV JLT JE'.split()[op&15]+f' {t:04X}','b',t)
    if op in(0xE0,0xE1): x=m[pc];t=(pc+2+s8(m[pc+1]))&0xffff;pc+=2;return res(f"DJNZ{'W' if op&1 else ''} {r(x)},{t:04X}",'b',t)
    if op==0xE3: x=m[pc];pc+=1;return res(f'BR [{r(x)}]','x')
    if op in(0xE7,0xEF): t=(pc+2+(m[pc]|m[pc+1]<<8))&0xffff;pc+=2;return res(('LJMP' if op==0xE7 else 'LCALL')+f' {t:04X}','j' if op==0xE7 else 'c',t)
    z={0xF0:'RET',0xF2:'PUSHF',0xF3:'POPF',0xF4:'PUSHA',0xF5:'POPA',0xF7:'TRAP',0xF8:'CLRC',0xF9:'SETC',0xFA:'DI',0xFB:'EI',0xFC:'CLRVT',0xFD:'NOP',0xFF:'RST'}
    if op==0xF6: pc+=1;return res(f'IDLPD #{m[pc-1]:02X}')
    if op in z: return res(z[op],'x' if op in(0xF0,0xFF) else 'n')
    return res(f'DB {op:02X}','bad')
def trace(m,seeds):
    ins={};xr=collections.defaultdict(set);st=list(seeds);bad=[]
    while st:
        pc=st.pop()
        while pc not in ins and 0x2000<=pc<0x10000:
            t=dec(m,pc)
            if t[2]=='bad': bad.append(pc);break
            ins[pc]=t
            if t[3] is not None: xr[t[3]].add(pc);st.append(t[3])
            if t[2] in('j','x'):break
            pc+=t[1]
    return ins,xr,bad
