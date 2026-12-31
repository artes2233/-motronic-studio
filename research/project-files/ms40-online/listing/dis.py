import sys,struct
N0={0:'skip',1:'clr',2:'not',3:'neg',5:'dec',6:'ext',7:'inc',0x11:'clrb',0x12:'notb',0x13:'negb',0x15:'decb',0x16:'extb',0x17:'incb'}
SH={8:'shr',9:'shl',0xa:'shra',0xc:'shrl',0xd:'shll',0xe:'shral',0xf:'norml',0x18:'shrb',0x19:'shlb',0x1a:'shrab'}
G3={0x40:'and',0x44:'add',0x48:'sub',0x4c:'mulu',0x50:'andb',0x54:'addb',0x58:'subb',0x5c:'mulub'}
G2={0x60:'and',0x64:'add',0x68:'sub',0x6c:'mulu',0x70:'andb',0x74:'addb',0x78:'subb',0x7c:'mulub',0x80:'or',0x84:'xor',0x88:'cmp',0x8c:'divu',0x90:'orb',0x94:'xorb',0x98:'cmpb',0x9c:'divub',0xa0:'ld',0xa4:'addc',0xa8:'subc',0xac:'ldbze',0xb0:'ldb',0xb4:'addcb',0xb8:'subcb',0xbc:'ldbse'}
JC=['jnst','jnh','jgt','jnc','jnvt','jnv','jge','jne','jst','jh','jle','jc','jvt','jv','jlt','je']
ONE={0xf0:'ret',0xf2:'pushf',0xf3:'popf',0xf4:'pusha',0xf5:'popa',0xf7:'trap',0xf8:'clrc',0xf9:'setc',0xfa:'di',0xfb:'ei',0xfc:'clrvt',0xfd:'nop',0xff:'rst'}
W16={'and','add','sub','mulu','or','xor','cmp','divu','ld','addc','subc'}
def s8(x):return x-256 if x>127 else x
class I:pass
def ins(d,a):
    """returns I: a,n,m(nemonic),ops text,tgt,(kind) refs [(addr,'r'/'w',size)], imm"""
    i=I();i.a=a;i.tgt=None;i.kind='';i.refs=[];i.imm=None;i.idx=None;i.dst=None;i.signed=False
    p=a;o=d[p]
    b=lambda k:d[(p+k)&0xffff]
    w=lambda k:b(k)|b(k+1)<<8
    if o==0xfe and (d[a+1]&0xe0 in(0x40,0x60,0x80)) and (d[a+1]&0x0c)==0x0c:
        p+=1;o=d[p];i.signed=True
    pre=p-a
    def done(m,ops,n):i.m=m;i.ops=ops;i.n=n+pre;return i
    if o in N0:return done(N0[o],'%02x'%b(1),2)
    if o in SH:
        return done(SH[o],'%02x,%s'%(b(2),('#%d'%b(1)) if b(1)<16 else '%02x'%b(1)),3)
    if o in(4,0x14):return done('xch'+('b' if o>15 else ''),'%02x,%02x'%(b(2),b(1)),3)
    if o in(0xb,0x1b):
        m='xch'+('b' if o>15 else '')
        if b(1)&1:return done(m,'%02x,%04x[%02x]'%(b(4),w(2),b(1)&0xfe),5)
        return done(m,'%02x,%02x[%02x]'%(b(3),b(2),b(1)),4)
    if 0x20<=o<0x30:
        r=((o&7)<<8|b(1));r=r-2048 if r>1023 else r
        i.tgt=(p+2+r)&0xffff;i.kind='call' if o&8 else 'jmp'
        return done('scall' if o&8 else 'sjmp','%04x'%i.tgt,2)
    if 0x30<=o<0x40:
        i.tgt=(p+3+s8(b(2)))&0xffff;i.kind='jc'
        return done('jbs' if o&8 else 'jbc','%02x.%d,%04x'%(b(1),o&7,i.tgt),3)
    three=o&0xfc in G3; two=o&0xfc in G2
    if three or two or o in(0xc0,0xc2,0xc3,0xc4,0xc6,0xc7,0xc8,0xc9,0xca,0xcb,0xcc,0xce,0xcf):
        if three or two:m=(G3 if three else G2)[o&0xfc]
        else:m={0xc0:'st',0xc4:'stb',0xc8:'push',0xcc:'pop'}[o&0xfc]
        bw=m.endswith('b') and m not in('sub',) or m in('ldbze','ldbse')
        if m in('subb','addb','andb','orb','xorb','cmpb','mulub','divub','ldb','addcb','subcb','stb'):bw=True
        if m=='sub':bw=False
        md=o&3
        if md==0:src='%02x'%b(1);n=2;i.src=b(1)
        elif md==1:
            if bw:i.imm=b(1);src='#%02x'%b(1);n=2
            else:i.imm=w(1);src='#%04x'%w(1);n=3
        elif md==2:src='[%02x]%s'%(b(1)&0xfe,'+' if b(1)&1 else '');n=2;i.ind=b(1)&0xfe
        else:
            r=b(1)&0xfe
            if b(1)&1:off=w(2);n=4
            else:off=s8(b(2))&0xffff;n=3
            if r==0:src='(%04x)'%off;i.refs.append((off,'w' if m in('st','stb','pop') else 'r',1 if bw else 2))
            else:src='%04x[%02x]'%(off,r);i.idx=(off,r)
        if m in('push','pop'):return done(m,src,n)
        i.dst=b(n+1) if three else b(n)
        if three:ops='%02x,%02x,%s'%(b(n+1),b(n),src);n+=2
        elif m in('st','stb'):ops='%s,%02x'%(src,b(n));n+=1;
        else:ops='%02x,%s'%(b(n),src);n+=1
        return done(('s.' if i.signed else '')+m,ops,n)
    if o in(0xc1,0xcd):return done('bmov' if o==0xc1 else 'bmovi','%02x,%02x'%(b(2),b(1)),3)
    if o==0xc5:return done('cmpl','%02x,%02x'%(b(2),b(1)),3)
    if 0xd0<=o<0xe0:
        i.tgt=(p+2+s8(b(1)))&0xffff;i.kind='jc';return done(JC[o&15],'%04x'%i.tgt,2)
    if o in(0xe0,0xe1):
        i.tgt=(p+3+s8(b(2)))&0xffff;i.kind='jc';return done('djnz' if o==0xe0 else 'djnzw','%02x,%04x'%(b(1),i.tgt),3)
    if o==0xe2:i.kind='stop';return done('tijmp','%02x,[%02x],#%02x'%(b(3),b(1),b(2)),4)
    if o==0xe3:i.kind='stop';return done('br','[%02x]'%b(1),2)
    if o in(0xe7,0xef):
        i.tgt=(p+3+w(1))&0xffff;i.kind='jmp' if o==0xe7 else 'call';return done('ljmp' if o==0xe7 else 'lcall','%04x'%i.tgt,3)
    if o==0xf6:return done('idlpd','#%02x'%b(1),2)
    if o in ONE:
        if o in(0xf0,0xff):i.kind='stop'
        return done(ONE[o],'',1)
    i.kind='bad';return done('db','%02x'%o,1)
def flow(d,entries,tables=()):
    code={};fn=set();work=list(entries);bad=[]
    fn|=set(entries)
    while work:
        a=work.pop()
        while a not in code:
            i=ins(d,a)
            if i.kind=='bad' or i.m=='rst':bad.append(a);
            code[a]=i
            if i.kind=='bad':break
            if i.tgt is not None:
                work.append(i.tgt)
                if i.kind=='call':fn.add(i.tgt)
            if i.kind in('stop','jmp'):break
            a=(a+i.n)&0xffff
    return code,fn,bad
if __name__=='__main__':
    d=open(sys.argv[1],'rb').read()
    v=[struct.unpack_from('<H',d,x)[0] for x in list(range(0x2000,0x2010,2))+list(range(0x2030,0x2040,2))]
    ent=[0x2080]+[x for x in v if x!=0xffff]+[int(x,16) for x in sys.argv[3:]]
    code,fn,bad=flow(d,ent)
    cov=sum(i.n for i in code.values())
    brs=[(hex(i.a),i.m,i.ops) for i in code.values() if i.m in('br','tijmp')]
    print('vec',[hex(x) for x in v]);print('ins',len(code),'bytes',cov,'fn',len(fn),'bad',[hex(x) for x in bad][:20]);print('br',brs)
    with open(sys.argv[2],'w') as f:
        last=None
        for a in sorted(code):
            i=code[a]
            if last is not None and a!=last:f.write('---- %04x..%04x %d\n'%(last,a-1,a-last))
            if a in fn:f.write('\nF_%04x:\n'%a)
            f.write('%04x: %-15s %-6s %s\n'%(a,d[a:a+i.n].hex(),i.m,i.ops));last=a+i.n
