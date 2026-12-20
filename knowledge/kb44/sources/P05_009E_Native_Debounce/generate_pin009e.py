"""Generate a *single* B25 009E PIN0 experiment from verified 1554 source, never execute it here."""
import hashlib, pathlib, subprocess, sys

def check(p,want):
    got=hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
    assert got==want,(str(p), got, want)

BASE_SHA='55f7a14fe091a20c823567357c17aa9527918ec5eb1ef63b28a18a77491d35d9'
SCENE_SHA='b90a5dc1cd9d51ebc4bd0c405184242366ac2c598625d1b10601ac982d072d89'
CORE_SHA='9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963'
B25_SHA='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK_SHA='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
PHASES=[(31_000_000,'PIN',0,0x80),(44_000_000,'PIN',0,0xC0),(52_000_000,'PIN',0,0x80),(60_000_000,'PIN',0,0)]
INCL=['-Icoord47/candidate','-Icoord47/deps','-Icoord47']

def patch(m):
    assert hashlib.sha256(m.encode()).hexdigest()==BASE_SHA
    old='   step(c);\n   if(c.PPC==pc&&ro)'
    assert m.count(old)==1
    return m.replace(old,'''   const bool watch_pin=(pc==0xbff5||pc==0xbffa||pc==0xbfff||pc==0xc025||pc==0xc044||pc==0xc05c);
   auto pw=[&](u16 a){return unsigned(c.mem[a])+(unsigned(c.mem[u16(a+1)])<<8);};
   unsigned pin1c=0,pin20=0,hist2=0,hist1=0,raw9e=0,polarity=0;
   if(watch_pin){
    pin1c=pw(0x1c);pin20=pw(0x20);hist2=pw(0x4462);hist1=pw(0x4464);
    raw9e=pw(0x9e);polarity=pw(u16(pw(0x68)+0xfa));
   }
   step(c);
   if(watch_pin&&c.PPC==pc)
    cerr<<dec<<"PIN_PROOF,"<<before<<','<<hex<<pc<<','<<pin1c<<','<<pin20<<','<<hist2<<','<<hist1<<','<<raw9e<<','<<polarity
        <<','<<pw(0x1c)<<','<<pw(0x20)<<','<<pw(0x4462)<<','<<pw(0x4464)<<','<<pw(0x9e)<<"\\\\n";
   if(c.PPC==pc&&ro)'''.replace('<<"\\\\n";','<<"\\n";'))

def events(p):
    return [k for k in ((int(a),b,int(c),int(d)) for a,b,c,d in (l.split(';') for l in p.read_text(encoding='utf-8-sig').splitlines()))]
def scene(base):
    src=events(base)
    assert set(e[1] for e in src)=={'BOARD','P23','ADC','HSI'}
    return sorted(src+PHASES,key=lambda e:e[0])
def main():
    assert len(sys.argv)==3,'usage: generate_pin009e.py <1554-main.cpp> <new-directory|--syntax-only>'
    raw=pathlib.Path(sys.argv[1]).read_text()
    m=patch(raw)
    if sys.argv[2]=='--syntax-only':
        subprocess.run(['g++','-std=c++17','-fsyntax-only','-x','c++',*INCL,'-'],input=m.encode(),check=True)
        return
    base=pathlib.Path('coord51/scenario_final.csv')
    for p,sha in ((base,SCENE_SHA),('coord47/candidate/core58.inc',CORE_SHA),('stock25/b25/7951.bin',B25_SHA),('temp_audit/mask.bin',MASK_SHA)):
        check(p,sha)
    d=pathlib.Path(sys.argv[2]);d.mkdir()
    (d/'main.cpp').write_text(m);(d/'pin.csv').write_text(''.join(';'.join(map(str,q))+'\n' for q in scene(base)))
    print(d)
if __name__=='__main__': main()
