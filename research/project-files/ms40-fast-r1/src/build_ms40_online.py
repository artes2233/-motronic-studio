#!/usr/bin/env python3
"""Сборка опытной прошивки MS40.0 / MS40.1 с картами в ОЗУ (онлайн-правка по штатной диагностике KWP71).

  python3 build_ms40_online.py исходный.bin результат.bin [таблицы.json]
  python3 build_ms40_online.py --sums правленый_онлайн.bin результат.bin

Проверено только на виртуальном ЭБУ. Правит копию файла, исходник не меняет.
"""
import hashlib,json,struct,sys

W=lambda d,a:struct.unpack_from('<H',d,a)[0]
def PW(d,a,v):struct.pack_into('<H',d,a,v&0xffff)

VARIANTS={
 'MS40.0':dict(
   vec=bytes.fromhex('50284a2849624a2f'),prog=(0x2000,0xbbe2),
   dir=0xfbe0,cells=0x5c8,
   hook=0x2719,hook_old=0x293a,                 # lcall 293a в конце старта
   wr=0x9ffd+6,wr_old=bytes.fromhex('89980c6ad91b'),wr_in=0xa009,wr_store=0xa00d,wr_rej=0xa024,wr_hi=0x0c98,
   free=(0xbc00,0xc800),ram=(0x0e00,0x1fff),ram_first_free=0x0d72,
   # (начало, конец) кусков калибровки: константы, группы 0-7, затем группа 9
   chunks=lambda v:[(v[1],v[12]),(v[13],v[14]-2)]),
 'MS40.1':dict(
   vec=bytes.fromhex('92288c288e67c22d'),prog=(0x1c00,0xc528),
   dir=0xfc90,cells=0x5d8,
   hook=0x2726,hook_old=0x1c10,
   wr=0xa43d,wr_old=bytes.fromhex('89430c6ad91b'),wr_in=0xa443,wr_store=0xa447,wr_rej=0xa45e,wr_hi=0x0c43,
   free=(0xc7a0,0xcda0),ram=(0x0e00,0x1bff),ram_first_free=None,
   # константы и группы 0-5: остальное не помещается до 0x1BFF
   chunks=lambda v:[(v[1],v[10]-2)]),
}

def tables(d,v,cell):
    """Таблицы активного комплекта с осями. Структура взята из кода: перед таблицей лежат адреса осей."""
    T=[];G=[(l,W(d,l)) for l in v[4:14]]
    ptr=sorted(W(d,l+2+2*k) for l,n in G for k in range(n));lists=[l for l,n in G]+[v[14]-2]
    reg=[(l+2+2*n,min(W(d,l+2+2*k) for k in range(n))) for l,n in G]
    ax=lambda a:any(lo<=a<hi for lo,hi in reg)
    for g,(l,n) in enumerate(G):
        for k in range(n):
            p=W(d,l+2+2*k);a1,a2=W(d,p-4),W(d,p-2)
            if not ax(a2):raise SystemExit('таблица %04x: нет оси'%p)
            end=min([x for x in ptr if x>p]+[x+2 for x in lists if x>p])-2;sz=end-p
            tol=4 if k==n-1 else 3
            n2=d[a2];dim=None
            if ax(a1):
                for w in(2,1):
                    if d[a1] and 0<=sz-d[a1]*n2*w<=tol:dim=(d[a1],n2,w);break
            if dim is None:
                for w in(2,1):
                    if 0<=sz-n2*w<=tol:dim=(1,n2,w);break
            if dim is None:raise SystemExit('таблица %04x: размер не сошёлся'%p)
            T.append(dict(group=g,index=k,cell=cell,rom=p,axis1=a1 if dim[0]>1 else None,axis2=a2,rows=dim[0],cols=dim[1],width=dim[2]));cell+=2
    return T,cell

class Asm:
    def __init__(s,org):s.o=org;s.b=bytearray();s.l={};s.f=[]
    pc=property(lambda s:s.o+len(s.b))
    def L(s,n):s.l[n]=s.pc
    def x(s,*b):s.b+=bytes(b)
    def w(s,v):s.b+=struct.pack('<H',v&0xffff)
    def ldi(s,r,v):s.x(0xa1);s.w(v);s.x(r)
    def addi(s,r,v):s.x(0x65);s.w(v);s.x(r)
    def cmpi(s,r,v):s.x(0x89);s.w(v);s.x(r)
    def j(s,op,n):s.x(op,0);s.f.append((len(s.b)-1,n,8))
    def far(s,op,n):s.x(op,0,0);s.f.append((len(s.b)-2,n,16))
    def scall(s,n):s.far(0xef,n)
    def done(s):
        for p,n,k in s.f:
            t=n if isinstance(n,int) else s.l[n]
            if k==8:
                r=t-(s.o+p+1)
                assert -128<=r<=127,n
                s.b[p]=r&255
                if s.b[p-1]==0x20 and r<0:s.b[p-1]=0x27   # sjmp назад: старшие биты смещения в коде команды
            else:struct.pack_into('<H',s.b,p,(t-(s.o+p+2))&0xffff)
        return bytes(s.b)
JH,JNH,JC,JNC,JE,JNE=0xd9,0xd1,0xdb,0xd3,0xdf,0xd7

def sums(d,name,c,v):
    """Пересчитать сумму программы и суммы калибровок, вернуть список исправленных"""
    lo,hi=c['prog'];PW(d,hi,sum(d[lo:hi]));cal=[]
    if name=='MS40.0':
        for q in(0xfc00,0xfbe0):
            e=W(d,q+28)-2;s=sum(d[W(d,q):e])&0xffff
            if s!=W(d,e):cal.append('%04x: %04x -> %04x'%(e,W(d,e),s));PW(d,e,s)
    else:
        for p in v[:14]:
            e=W(d,p-2);s=sum(d[p-2:e])&0xffff
            if s!=W(d,e):cal.append('%04x: %04x -> %04x'%(e,W(d,e),s));PW(d,e,s)
    return cal

def resum(src):
    """Готовый онлайн-файл после правки в TunerPro: только суммы"""
    d=bytearray(src)
    for name,c in VARIANTS.items():
        if src[0x2000:0x2008]==c['vec'] and src[c['free'][0]:c['free'][0]+8]==b'MS40-ON1':
            r=sums(d,name,c,[W(d,c['dir']+2*i) for i in range(16)]);return bytes(d),r
    raise SystemExit('это не онлайн-файл MS40')

def build(src):
    if len(src)!=65536:raise SystemExit('нужен файл 64 КБ')
    for name,c in VARIANTS.items():
        if src[0x2000:0x2008]==c['vec']:break
    else:raise SystemExit('эта версия программы MS40 не поддержана')
    d=bytearray(src);lo,hi=c['prog'];rep={'variant':name}
    if sum(d[lo:hi])&0xffff!=W(d,hi):raise SystemExit('сумма программы не сошлась, файл повреждён или изменён')
    if d[c['hook']]!=0xef or (c['hook']+3+W(d,c['hook']+1))&0xffff!=c['hook_old']:raise SystemExit('точка старта другая')
    if d[c['wr']:c['wr']+6]!=c['wr_old']:raise SystemExit('обработчик записи другой')
    v=[W(d,c['dir']+2*i) for i in range(16)]
    if name=='MS40.0' and W(d,c['dir']-0x20)!=0xffff:raise SystemExit('найден третий комплект калибровок')
    T,cend=tables(d,v,c['cells'])
    ram=c['ram'][0];CH=[]
    for a,b in c['chunks'](v):
        b+=b&1;CH.append((a,b,ram));ram+=b-a
    if ram-1>c['ram'][1]:raise SystemExit('карты не помещаются в ОЗУ')
    def mv(a):
        for s,e,r in CH:
            if s<=a<e:return r+a-s
        return None
    fix={}
    for t in T:
        t['ram']=mv(t['rom'])
        if t['ram'] is None:continue
        for off,k in((4,'axis1'),(2,'axis2')):
            if t[k] and mv(t[k]):fix[t['ram']-off]=mv(t[k])
        for k in('axis1','axis2'):t[k+'_ram']=mv(t[k]) if t[k] else None
    n84,n86=mv(v[2]),mv(v[1]);free=c['free']
    if any(x!=0xff for x in d[free[0]:free[1]]):raise SystemExit('место под код занято')
    A=Asm(free[0]);A.b+=b'MS40-ON1';P=0x68
    # --- старт
    A.L('start')
    A.cmpi(0x84,v[2]);A.j(JE,'s0');A.far(0xe7,'exit');A.L('s0')
    A.ldi(0x70,c['ram'][0])                       # проба: есть ли память и не зеркало ли она
    A.L('p1');A.x(0xfa);A.x(0xa2,0x70,0x6c);A.ldi(0x74,0x1000)
    A.L('p2');A.x(0xa0,0x70,0x72);A.x(0x84,0x74,0x72);A.cmpi(0x72,0x0200);A.j(JNC,'p3')
    A.x(0xa2,0x72,0x68);A.x(0xa0,0x68,0x6a);A.x(0x02,0x6a)
    A.x(0xc2,0x70,0x6a);A.x(0x8a,0x70,0x6a);A.j(JNE,'pf')
    A.x(0x8a,0x72,0x68);A.j(JNE,'pf')
    A.L('p3');A.x(0x08,1,0x74);A.cmpi(0x74,0x0100);A.j(JH,'p2')
    A.x(0xc2,0x70,0x6c);A.x(0xfb)
    A.addi(0x70,0x0100);A.cmpi(0x70,ram);A.j(JNC,'p1');A.j(0x20,'copy')
    A.L('pf');A.x(0xc2,0x70,0x6c);A.x(0xfb);A.far(0xe7,'exit')
    A.L('copy')
    for a,b,r in CH:
        A.ldi(0x68,a);A.ldi(0x6a,r);A.ldi(0x6c,r+b-a);A.scall('mov')
    for a,b,r in CH:
        A.ldi(0x68,a);A.ldi(0x6a,r);A.ldi(0x6c,r+b-a);A.scall('chk');A.j(JNE,'exit')
    A.ldi(0x74,0);tabpos=len(A.b)-3               # адрес списка осей впишем ниже
    A.L('f1');A.x(0xa2,0x75,0x72);A.x(0x88,0x00,0x72);A.j(JE,'f2')
    A.x(0xa2,0x75,0x70);A.x(0xc2,0x72,0x70);A.j(0x20,'f1')
    A.L('f2');A.ldi(0x74,c['cells'])
    A.L('g1');A.x(0xa2,0x74,0x72)
    for i,(a,b,r) in enumerate(CH):
        A.cmpi(0x72,a);A.j(JNC,'n%d'%i);A.cmpi(0x72,b);A.j(JC,'n%d'%i)
        A.addi(0x72,r-a);A.j(0x20,'g2');A.L('n%d'%i)
    A.L('g2');A.x(0xc2,0x75,0x72);A.cmpi(0x74,cend);A.j(JNC,'g1')
    A.ldi(0x86,n86);A.ldi(0x84,n84)               # 84 последним: это признак «карты в ОЗУ»
    A.L('exit');A.far(0xe7,c['hook_old'])
    A.L('mov');A.x(0xa2,0x69,0x6e);A.x(0xc2,0x6b,0x6e);A.x(0x88,0x6c,0x6a);A.j(JNC,'mov');A.x(0xf0)
    A.L('chk');A.x(0xa2,0x69,0x6e);A.x(0x8a,0x6b,0x6e);A.j(JNE,'c1');A.x(0x88,0x6c,0x6a);A.j(JNC,'chk')
    A.x(0x88,0x00,0x00);A.L('c1');A.x(0xf0)
    # --- штатная запись в ОЗУ: старое окно плюс карты
    A.L('write');A.cmpi(0x6a,c['wr_hi']);A.j(JH,'w1');A.far(0xe7,c['wr_in'])
    A.L('w1');A.cmpi(0x84,n84);A.j(JNE,'w2');A.cmpi(0x6a,c['ram'][0]);A.j(JNC,'w2');A.cmpi(0x6a,ram-1);A.j(JH,'w2')
    A.ldi(0x72,ram-1);A.far(0xe7,c['wr_store'])
    A.L('w2');A.far(0xe7,c['wr_rej'])
    if len(A.b)&1:A.x(0xff)
    rep['fix_at']=A.pc;struct.pack_into('<H',A.b,tabpos,A.pc)
    for k in sorted(fix):A.w(k);A.w(fix[k])
    A.w(0);code=A.done()
    if free[0]+len(code)>free[1]:raise SystemExit('код не помещается')
    d[free[0]:free[0]+len(code)]=code
    PW(d,c['hook']+1,A.l['start']-(c['hook']+3))
    d[c['wr']:c['wr']+6]=b'\xe7'+struct.pack('<H',(A.l['write']-(c['wr']+3))&0xffff)+b'\xfd\xfd\xfd'
    cal=sums(d,name,c,v)
    rep.update(v=v,CH=CH,cend=cend,code_end=free[0]+len(code),code='%04x-%04x'%(free[0],free[0]+len(code)-1),start='%04x'%A.l['start'],write='%04x'%A.l['write'],
      ram='%04x-%04x'%(c['ram'][0],ram-1),chunks=[['%04x-%04x'%(a,b-1),'%04x'%r] for a,b,r in CH],
      const_84=['%04x'%v[2],'%04x'%n84],const_86=['%04x'%v[1],'%04x'%n86],cal_sums_fixed=cal,
      sum_cells=['%04x'%x for x in([hi]+([W(d,q+28)-2 for q in(0xfc00,0xfbe0)] if name=='MS40.0' else [W(d,p-2) for p in v[:14]]))],chk_rom=free[0],
      online=sum(1 for t in T if t['ram']),total=len(T),tables=T)
    return bytes(d),rep

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--sums':
        o,r=resum(open(sys.argv[2],'rb').read());open(sys.argv[3],'wb').write(o);print('исправлены суммы калибровок:',r or 'не потребовалось');sys.exit()
    if len(sys.argv) not in(3,4):raise SystemExit(__doc__)
    s=open(sys.argv[1],'rb').read();o,r=build(s)
    open(sys.argv[2],'wb').write(o)
    if len(sys.argv)==4:json.dump({q:w for q,w in r.items() if q not in('v','CH','cend','code_end','fix_at')},open(sys.argv[3],'w',encoding='utf-8'),ensure_ascii=False,indent=1)
    T=r.pop('tables');[r.pop(q) for q in('v','CH','cend','code_end','fix_at')]
    print(json.dumps(r,ensure_ascii=False,indent=1));print('изменено байт:',sum(a!=b for a,b in zip(s,o)),'SHA-256',hashlib.sha256(o).hexdigest())
