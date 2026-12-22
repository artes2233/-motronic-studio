"""Explicitly synthetic journals. Calls the user-facing verifier CLI, never any VM."""
import hashlib, json, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
RUN='0'*32; P=320000; addr=0xEF0D
def mk(mode):
    out=[]; now=0; rh=hashlib.sha256(bytes(32768)).hexdigest()
    def rec(op,*args,r=RUN):
        nonlocal now
        out.append('\t'.join(map(str,(len(out),r,77,now,op,*args))));now+=1
    rec('OPEN','SYNTHETIC','Win32NT','isolated',rh,'0'*64,'1'*64)
    n=1501 if mode!='exact60' else 1500; hits=0
    for i in range(n+2):
        rv=1 if i==n else 2 if i==n+1 else 0
        pct=15 if i==n else 0; start=i*P; end=start+P
        if rv: rec('INPUT',rv,pct,start)
        hi=rv>0 and not(mode=='no_press_hit' and i==n)
        if hi: hits+=1
        t=start+50
        if mode=='wrong_tick' and i==n: t=start-1
        k=2 if mode=='wrong_map' and i==n else 1
        h=f'H {k} 1 {t} 16000 {addr} {0 if mode!="wrong_rom_byte" else 1}'
        count=int(hi)
        rawpct=0 if mode=='unchanged_stimulus' else pct*4
        inp=f'1 830000 300 {rawpct} 20 40 50 60'
        end0=end+10 if mode=='gap' and i==300 else end
        ack=f'S {i} {start} {end0} {(i+1)*22000} 830000 {count} 0 0 0 0 0 0 0 0'
        if mode=='mismatched_rpm' and i==n: ack=ack.replace('830000','830001')
        rec('SLOT',rv if mode!='wrong_revision' or i!=n else 0,pct,inp,ack,'HITS',*([h] if hi else []),r='a'*32 if mode=='foreign' and i==n else RUN)
        if rv:
            if mode=='late_render' and i==n: now+=850
            u=t-1 if mode=='history_hit' and i==n else t
            rec('VIEW',i,u,1,addr,0,hits,1,1,0,1)
    if mode!='missing_off':
        rec('OFF',f'OFF {n+2} {(n+2)*P}')
        rec('VIEW','-','-','-','-','-',0 if mode=='history_lost' else hits,0,1 if mode=='stale_row' else 0,1,0 if mode=='history_unlabelled' else 1)
    return '\n'.join(out)+'\n'
class Tests(unittest.TestCase):
    def test_entrypoint(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);rom=base/'fixture.rom';rom.write_bytes(bytes(32768));j=base/'s.tsv'
            for mode in ('good','foreign','history_hit','wrong_tick','wrong_map','wrong_rom_byte','wrong_revision','unchanged_stimulus','late_render','gap','missing_off','stale_row','history_lost','history_unlabelled','no_press_hit','mismatched_rpm','exact60','native_without_pins'):
                with self.subTest(mode=mode):
                    j.write_text(mk(mode))
                    args=[sys.executable,str(ROOT/'verify_map_receipt.py'),str(j),'--rom',str(rom)]+([] if mode=='native_without_pins' else ['--fixture'])
                    p=subprocess.run(args,text=True,capture_output=True)
                    if mode=='good':
                        self.assertEqual(p.returncode,0,p.stderr);r=json.loads(p.stdout);self.assertEqual(r['status'],'FIXTURE_ONLY');self.assertEqual(r['slots'],1503);self.assertEqual(len(r['transitions']),2)
                    else: self.assertEqual(p.returncode,2,p.stdout+p.stderr)
                    print(mode+': '+(p.stdout.strip() or p.stderr.strip()))
if __name__=='__main__':unittest.main()
