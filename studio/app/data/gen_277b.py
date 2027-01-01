"""Build the reference-only 8592 map profile from a byte-verified 277 and existing 590b layout.
No firmware editing; no processor/authorization emulation.
Usage: python3 gen_277b.py 277check.BIN maps_m17.json m17_277b_block.json
names17.py is the existing name dictionary, supplied alongside this script.
"""
import hashlib, json, pathlib, sys
import names17 as N
PIN='31b3e1ecc69f2d3bf84f34e9c116440b125f85a58c51a738f91896edb1c408d6'
def word(b,a): return int.from_bytes(b[a:a+2],'big')
def build(b,source):
    assert len(b)==32768 and hashlib.sha256(b).hexdigest()==PIN,'Expected exact 277/8592 reference'
    assert (0xb51f+sum(b[:0x1f00])+sum(b[0x2000:]))&0xffff==word(b,0x1f00)
    base=0x4420
    ptr=[]
    while base+len(ptr)*2+1<len(b) and 0x4800<=word(b,base+2*len(ptr))<0x7000:
        ptr.append(word(b,base+2*len(ptr)))
    assert len(ptr)==170
    old_raw=bytes.fromhex(source['dir'][1])
    old_ptr=sorted(set(word(old_raw,i) for i in range(0,len(old_raw),2)))
    new_ptr=sorted(set(ptr))
    oi=[]
    for it in source['items']:
        if not it['ax'] or not all(isinstance(a,list) for a in it['ax']): continue
        h=min(a[0]-2 for a in it['ax'])
        if h in old_ptr:
            oi.append((h,it,it['at']+it['rows']*it['cols']-h))
    oi.sort(key=lambda i:i[0])
    n,m=len(oi),len(new_ptr)
    spans={a:z-a for a,z in zip(old_ptr,old_ptr[1:])}
    def ok(i,j):
        h,o,span=oi[i]; v=new_ptr[j]
        return j+1<m and h in spans and new_ptr[j+1]-v==spans[h] and spans[h]>=span and all(b[v+a[0]-2-h:v+a[0]-h]==bytes(a[1:3]) for a in o['ax'])
    valid=[[ok(i,j) for j in range(m)] for i in range(n)]
    dp=[[0]*(m+1) for _ in range(n+1)]
    for i in reversed(range(n)):
        for j in reversed(range(m)):
            dp[i][j]=max(dp[i+1][j],dp[i][j+1],1+dp[i+1][j+1] if valid[i][j] else 0)
    f=[[0]*(m+1) for _ in range(n+1)]
    for i in range(n):
        for j in range(m):
            f[i+1][j+1]=max(f[i][j+1],f[i+1][j],1+f[i][j] if valid[i][j] else 0)
    pairs=[]
    for i in range(n):
        if any(f[i][j]+dp[i+1][j]==dp[0][0] for j in range(m+1)): continue
        pos=[j for j in range(m) if valid[i][j] and f[i][j]+1+dp[i+1][j+1]==dp[0][0]]
        if len(pos)==1: pairs.append((i,pos[0]))
    assert dp[0][0]==140 and len(pairs)==133 and len(set(j for _,j in pairs))==133
    maps=[]; shape={}; ranges=[]
    for i,j in pairs:
        h,o,span=oi[i]; v=new_ptr[j]; shift=v-h; at=o['at']+shift
        group,main,ru,_,order=N.name(o['t'])
        # Semantic names and units are not qualified on 8592. Display raw.
        title=(ru or 'Назначение неизвестно')+' (аналогия, %04X)'%at
        ax=[]
        for a in o['ax']:
            pos=a[0]+shift; cnt=a[2]; shape[pos-2]=b[pos-2:pos].hex()
            ax.append(dict(var='N',t=N.VAR.get(a[3],a[3])+' (RAW)',k=1,b=0,dec=0,at=pos,raw=[0]*cnt,no='%02X'%a[1]))
        rows,cols=o['rows'],o['cols']
        if rows==1 and cols>1: rows,cols=cols,1
        assert at>=v and at+rows*cols<=new_ptr[j+1]
        ranges.append((at,at+rows*cols))
        maps.append(dict(id=100000+at,addr=at,rows=rows,cols=cols,bits=8,axes=ax,title=title,group=group,main=bool(main),proof='twin',scale=None,note='Совпали структура осей, размер и единственное оптимальное порядковое соответствие с 590/8596–8597. Название является гипотезой, единицы не проверены. Только просмотр.',std=o['t'],no=''))
    assert len(set(x['id'] for x in maps))==len(maps)
    assert all(z<=a2 for (_,z),(a2,_) in zip(sorted(ranges),sorted(ranges)[1:]))
    maps.sort(key=lambda x:(not x['main'],x['group'],x['addr']))
    start=min(shape); end=max(z for _,z in ranges)
    return dict(id='m17_277b',title='Motronic 1.7.2, 0 261 203 277, поздний 8592 (справочно)',engine='M43 B18',code='1267358592',size=len(b),base=0,start=start,end=end,
      sums=[dict(a=0,b=0x8000,at=0x1f00,hi=True,init=0xb51f,parts=[[0,0x1f00],[0x2000,0x8000]])],
      sign=[dict(at=base,hex=b[base:base+len(ptr)*2].hex())],same=[],shape=[dict(at=a,hex=h) for a,h in sorted(shape.items())],
      program=dict(sha=PIN,parts=[[0,len(b)]]),ref='Точная штатная копия 8592 (байтовая сверка)',refCode=False,referenceOnly=True,dir=0,
      proto=dict(kind='file',name='Bosch Motronic 1.7.2'),cells={},desc=0,maps=maps)
if __name__=='__main__':
    rom,layouts,out=map(pathlib.Path,sys.argv[1:4])
    src=next(x for x in json.loads(layouts.read_text())['layouts'] if x['id']=='m17_590b')
    v=build(rom.read_bytes(),src)
    out.write_text(json.dumps([v],ensure_ascii=False,separators=(',',':'))+'\n')
    print('PASS exact SHA and checksum; 170 directory entries; 133 unique matched map structures; no overlaps')
