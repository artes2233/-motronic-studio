"""Reconcile existing map/signal evidence for stock Alpha 5 vs Zero Cal; no emulator I/O."""
from hashlib import sha256
from pathlib import Path
from collections import Counter
from zipfile import ZipFile
import csv, io, json, subprocess, sys

ALPHA='1db4908ab618fd02f691ffbe686680af4b775f99e399fc330ebfaaa590e58184'
STOCK='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
ZERO='f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb'
STUDY='5c2576a85ba255d64bd586fe60f59534ad91bddd'
A5='79140ad4522fe5c5e99916586c41f265a00b00b8'
D='research/Zero_Cal_14400_RAM99'
PROOFS={
 'zero14400_99_ram.jsonl':'3b12fb90299a80bfb48584876dc073d9068a972e4ad86fb3062b5b556f7260d8',
 'two_cold_shams.jsonl':'17027cd58d7ade70ecd3d425a65035b090950e1b535e77b6ed68d186c1eb42ed',
 'five_early_shams.jsonl':'6592fe4ae03bb9fdc5a1e77a23fa03a61f8e8d9d6ae10c7312d94deaf783728b',
 'six_independent_shams.jsonl':'9a1ea63d48b5827a81db485fed077f225d664e0c78458c5e599300875a1c462d',
 'passive_conditions_result.json':'6f6c4d0c3fb3a9eb7229cee958c664aae15268ae1e9a1efe592df9b22e045add',
}
def h(x):return sha256(x).hexdigest()
def need(x,m):
    if not x:raise ValueError(m)
def scoped(firmware):
    need(firmware==ZERO,'existing runtime evidence belongs only to exact Zero Cal')
def static_before_edit(r):
    need(r['editable'] is False,'structure or static reference cannot authorize editing')
def audit(archive,zero,repo):
    need(h(archive.read_bytes())==ALPHA,'Alpha 5 archive')
    need(len(zero)==32768 and h(zero)==ZERO,'Zero Cal identity')
    with ZipFile(archive) as z:
        base='Motronic_Studio_2.0/'
        stock=z.read(base+'runtime-win/7951.bin')
        cat=json.loads(z.read(base+'data/catalog.json'))
        rows=cat['variants']['b25']['maps']
        sc=json.loads(z.read(base+'data/stock-scalars.json'))
        index=list(csv.DictReader(io.StringIO(z.read(base+'data/tracker/body-index.csv').decode('utf-8-sig'))))
    static_before_edit(cat)
    need(len(stock)==32768 and h(stock)==STOCK and cat['variants']['b25']['rom_sha256']==STOCK,'B25 identity')
    need(stock[0x6efc:0x7998]==zero[0x6efc:0x7998],'layout mismatch')
    need([r['index'] for r in rows]==list(range(1,100)),'map order/count')
    need([int(r['index']) for r in index]==list(range(1,100)),'tracker order/count')
    shapes={}; total=0
    for r,label in zip(rows,index):
        static_before_edit(r)
        i=r['index']; n,m=r['shape']; begin,end=[int(r[k],16) for k in ('body_cpu','end_cpu_exclusive')]
        a=r['offset']; width=r['width']; size=end-begin
        need(0xeefc<=begin<end<=0xf8ce and a==begin-32768 and width==1 and size==n*m,'map geometry')
        need(bytes(r['cells_raw'])==stock[a:a+size] and h(stock[a:a+size])==r['body_sha256'],'body identity')
        shapes[i]=(n,m,label['layout_conflict'] or None,begin,end); total+=size
    need(total==1565,'map bytes')
    refs=0; types=Counter(); cr=[]
    for r in sc['entries']:
        static_before_edit(r)
        a,w=r['cpu_address'],r['width_bytes']; sl=stock[a-32768:a-32768+w];types[w]+=1
        need(r['measurement_channel'] is False and r['physical_conversion'] is None and r['physical_unit'] is None
             and r['variants']['b25']['role_transfer_automatic'] is False,'invalid scalar metadata')
        need(sl.hex()==r['variants']['b25']['rom_bytes_hex'] and sl==zero[a-32768:a-32768+w],'scalar bytes')
        for q in r['static_reader_refs']:
            pc=int(q['cpu_pc'])-32768; data=bytes.fromhex(q['instruction_bytes_hex'])
            need(q['base_value']+q['displacement']==a and q['read_width_bytes']==w
                 and stock[pc:pc+len(data)]==zero[pc:pc+len(data)]==data,'static reader')
            refs+=1
        cr.append({'index':r['stable_index'],'cpu':f'{a:04X}','width':w,'kind':'STATIC_REFERENCE_ONLY','editable_proven':False})
    need(len(cr)==51 and refs==65 and types=={1:32,2:19},'scalar count')
    observed=set(); ab=set(); eff=set(); tried=set()
    for name,checksum in PROOFS.items():
        proof=subprocess.check_output(['git','-C',str(repo),'show',f'{STUDY}:{D}/{name}'])
        need(h(proof)==checksum,'source receipt SHA')
        if name.endswith('.json'):
            payload=json.loads(proof)
            need(payload['scope']=='PASSIVE_VIRTUAL_RAM_NO_EDITS_NO_SERIAL','passive scope')
            for r in payload['trials']:
                need(r['off'].startswith(f"OFF {r['n']} "),'missing clean OFF')
                observed.update(r['map_ids'])
            continue
        initial,*rs=map(json.loads,proof.splitlines()); scoped(initial['firmware_sha'])
        for r in rs:
            i=r['id']; _,_,_,a,b=shapes[i]; z=int(r['ram'],16)
            need(a<=(z-0x6600)&65535<b and r['no_serial'] and r['clean_off']
                 and r['patched_ram'] and r['restored_ram'] and r['rom_mask_unchanged_checks_pass'],'trial scope')
            tried.add(i)
            if r['map_windows_baseline']>0: observed.add(i)
            if r['exact_byte_read_B'] and r['exact_byte_read_A2']: ab.add(i)
            if r['sampled_change_at_or_after_observation'] is not None: eff.add(i)
    ids=set(shapes)
    need(tried==ids and len(observed)==83 and len(ab)==68 and len(eff)==10 and eff<=ab<=observed<=ids,'evidence coverage')
    maps=[]
    for i in sorted(ids):
        n,m,conflict,a,b=shapes[i]
        maps.append(dict(id=i,shape=[n,m],body_cpu=f'{a:04X}–{b-1:04X}',layout_conflict=conflict,
                         zero_passive=i in observed,virtual_ram_tested=i in tried,zero_changed_and_restored_byte_read=i in ab,
                         zero_sampled_digitally_different=i in eff,stock_runtime_proven_here=False,physical_effect_proven=False))
    return dict(stock=STOCK,zero=ZERO,studio_source=A5,source_study=STUDY,static_maps=99,static_scalar_references=51,
                reader_sites=65,scalar_editable_proven=0,obs=len(observed),matched_B_A2=len(ab),sampled_differences=len(eff),maps=maps,scalars=cr)
if __name__=='__main__':
    zipname,zeroname,repo=map(Path,sys.argv[1:])
    for callback in (lambda:scoped(STOCK),lambda:static_before_edit({'editable':True}),lambda:audit(zipname,bytes(32768),repo)):
        try: callback()
        except ValueError:pass
        else:raise SystemExit('a required negative test did not reject')
    print(json.dumps(audit(zipname,zeroname.read_bytes(),repo),ensure_ascii=False,indent=2))
