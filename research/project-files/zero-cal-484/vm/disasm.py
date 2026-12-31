"""80C196KB recursive disassembler: dis.py image -> listing"""
import sys
M=None
ALU3={0x40:'and',0x44:'add',0x48:'sub',0x4c:'mulu',0x50:'andb',0x54:'addb',0x58:'subb',0x5c:'mulub'}
ALU2={0x60:'and',0x64:'add',0x68:'sub',0x6c:'mulu',0x70:'andb',0x74:'addb',0x78:'subb',0x7c:'mulub',0x80:'or',0x84:'xor',0x88:'cmp',0x8c:'divu',0x90:'orb',0x94:'xorb',0x98:'cmpb',0x9c:'divub',0xa0:'ld',0xa4:'addc',0xa8:'subc',0xac:'ldbze',0xb0:'ldb',0xb4:'addcb',0xb8:'subcb',0xbc:'ldbse'}
ONE={0x01:'clr',0x02:'not',0x03:'neg',0x05:'dec',0x06:'ext',0x07:'inc',0x11:'clrb',0x12:'notb',0x13:'negb',0x15:'decb',0x16:'extb',0x17:'incb'}
SH={0x08:'shr',0x09:'shl',0x0a:'shra',0x0c:'shrl',0x0d:'shll',0x0e:'shral',0x18:'shrb',0x19:'shlb',0x1a:'shrab',0x0f:'norml'}
JC=['jnst','jnh','jgt','jnc','jnvt','jnv','jge','jne','jst','jh','jle','jc','jvt','jv','jlt','je']
IMPL={0xf0:'ret',0xf2:'pushf',0xf3:'popf',0xf4:'pusha',0xf5:'popa',0xf6:'idlpd',0xf7:'trap',0xf8:'clrc',0xf9:'setc',0xfa:'di',0xfb:'ei',0xfc:'clrvt',0xfd:'nop',0xff:'rst'}
def w(a):return M[a&65535]|M[(a+1)&65535]<<8
s8=lambda b:b-256 if b>127 else b
def dec(p):
    """-> len, text, kind, target, (memrefs)"""
    q=p;fe=M[q]==0xfe
    if fe:q+=1
    op=M[q];q+=1
    R=lambda r:'r%02X'%r
    def src(mode,byte):
        nonlocal q
        if mode==0:r=M[q];q+=1;return R(r),('d',r)
        if mode==1:
            if byte:v=M[q];q+=1;return '#%02X'%v,('i',v)
            v=w(q);q+=2;return '#%04X'%v,('i',v)
        if mode==2:
            r=M[q];q+=1;return ('[%s]+' if r&1 else '[%s]')%R(r&254),('n',r)
        r=M[q];q+=1
        if r&1:v=w(q);q+=2
        else:v=s8(M[q])&65535;q+=1
        r&=254
        return ('%04X'%v if r==0 else '%04X[%s]'%(v,R(r))),('m' if r==0 else 'x',v,r)
    b=op&0xfc;md=op&3
    if 0x40<=op<0x60:
        n=ALU3[b];s,o=src(md,op>=0x50);a=M[q];d=M[q+1];q+=2;return q-p,('%s%s %s,%s,%s'%(n,'(s)' if fe else '',R(d),R(a),s)),None,None,(o,d,a,b)
    if 0x60<=op<0xc0:
        n=ALU2[b];byte=(op&0x10) or b==0xac
        s,o=src(md,byte);d=M[q];q+=1;return q-p,('%s%s %s,%s'%(n,'(s)' if fe else '',R(d),s)),None,None,(o,d,None,b)
    if op in(0xc0,0xc2,0xc3,0xc4,0xc6,0xc7):
        s,o=src(op&3,op&4);d=M[q];q+=1;return q-p,'%s %s,%s'%('stb' if op&4 else 'st',R(d),s),None,None,(o,d,None,op)
    if op in(0xc1,0xc5):a=M[q];c=M[q+1];q+=2;return q-p,('bmov' if op==0xc1 else 'cmpl')+' %s,%s'%(R(c),R(a)),None,None,None
    if op in(0xc8,0xc9,0xca,0xcb):s,o=src(op&3,0);return q-p,'push '+s,None,None,(o,None,None,op)
    if op in(0xcc,0xce,0xcf):s,o=src(op&3,0);return q-p,'pop '+s,None,None,(o,None,None,op)
    if op in ONE:r=M[q];return q+1-p,ONE[op]+' '+R(r),None,None,None
    if op in SH:
        c=M[q];r=M[q+1];q+=2;return q-p,'%s %s,%s'%(SH[op],R(r),('#%d'%c if c<16 and op!=0xf else R(c))),None,None,None
    if op in(4,0x14,0xb,0x1b):s,o=src(3 if op in(0xb,0x1b) else 0,0);r=M[q];q+=1;return q-p,'xch%s %s,%s'%('b' if op&16 else '',R(r),s),None,None,(o,r,None,op)
    if op==0:return 2,'skip',None,None,None
    if 0x20<=op<0x30:
        o=(op&7)<<8|M[q];q+=1
        if o&0x400:o-=0x800
        t=(q+o)&65535;return q-p,('scall' if op&8 else 'sjmp')+' %04X'%t,'call' if op&8 else 'jmp',t,None
    if 0x30<=op<0x40:
        r=M[q];o=s8(M[q+1]);q+=2;t=(q+o)&65535;return q-p,'%s r%02X.%d,%04X'%('jbs' if op&8 else 'jbc',r,op&7,t),'jc',t,None
    if 0xd0<=op<0xe0:o=s8(M[q]);q+=1;t=(q+o)&65535;return q-p,'%s %04X'%(JC[op&15],t),'jc',t,None
    if op in(0xe0,0xe1):r=M[q];o=s8(M[q+1]);q+=2;t=(q+o)&65535;return q-p,'djnz%s r%02X,%04X'%('w' if op&1 else '',r,t),'jc',t,None
    if op==0xe3:r=M[q];return q+1-p,'br [%s]'%R(r),'stop',None,None
    if op in(0xe7,0xef):t=(q+2+w(q))&65535;q+=2;return q-p,('ljmp' if op==0xe7 else 'lcall')+' %04X'%t,'jmp' if op==0xe7 else 'call',t,None
    if op in IMPL:return q-p,IMPL[op],'stop' if op in(0xf0,0xff) else None,None,None
    return 1,'db %02X'%op,'bad',None,None
def trace(img,extra=()):
    global M
    M=img;seen={};xr={}
    st=[0x2080]+[w(a) for a in list(range(0x2000,0x2014,2))+list(range(0x2030,0x2040,2))]+list(extra)
    st=[s for s in st if 0x2080<=s<0xfffe]
    while st:
        p=st.pop()
        while 0x2000<=p<0xffff and p not in seen:
            n,t,k,tg,o=dec(p);seen[p]=(n,t,k,tg,o)
            if tg is not None:xr.setdefault(tg,[]).append(p);st.append(tg)
            if k in('stop','jmp','bad'):break
            p+=n
    return seen,xr
def dump(img,f,extra=()):
    s,x=trace(img,extra);e=None
    with open(f,'w') as h:
        for p in sorted(s):
            if e is not None and p!=e:h.write('   ---- %04X..%04X %d\n'%(e,p-1,p-e))
            n,t,k,tg,o=s[p]
            h.write('%04X: %-12s %-34s%s\n'%(p,img[p:p+n].hex(),t,(' ; <- '+' '.join('%04X'%i for i in x[p][:8])) if p in x else ''));e=p+n
    return s,x
if __name__=='__main__':
    img=open(sys.argv[1],'rb').read();s,x=dump(img,sys.argv[2],[int(a,16) for a in sys.argv[3:]])
    print('instr',len(s),'bytes',sum(v[0] for v in s.values()),'bad',[('%04X'%p) for p in s if s[p][2]=='bad'][:20],'br',[('%04X'%p) for p in s if s[p][1].startswith('br')])
