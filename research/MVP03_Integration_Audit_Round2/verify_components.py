#!/usr/bin/env python3
"""Independent integration contract over the releases; no VM launches or file writes."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

SHA = lambda b: hashlib.sha256(b).hexdigest()
B25 = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
EXAMPLE = "9c739bd9d749f22b8b0ca55bcb4f2828f86bcc4557fb9ad99ea7047afc7fbd4e"
CATALOG = "15c46538f3a0f9ddac892ad341e17bf49ec5a4355d49c46788faaa8ea9e76e41"
DEMO = "97f382a0bb3c604c459a0d96a597565db93eb4b03f1bfb8ce5d7da9dfdd19715"

def need(ok, reason):
    if not ok:
        raise AssertionError(reason)

def fail(call, contains=None):
    try:
        call()
    except (ValueError, TypeError) as exc:
        need(contains is None or contains in str(exc), str(exc))
        return str(exc)
    raise AssertionError("unexpected acceptance")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('inputs','b25','b20','cfaf'):
        p.add_argument('--'+k, required=True, type=Path)
    a = p.parse_args()
    sys.path[:0]=[str(a.inputs / d) for d in ('raw','catalog')]
    from calibration_workspace import Workspace
    from check_b25_readonly import open_b25
    from read_only import select
    core = (a.inputs / 'catalog/catalog.json').read_bytes()
    ex = (a.inputs / 'raw/b25_readonly_example.json').read_bytes()
    need(SHA(core)==CATALOG and SHA(ex)==EXAMPLE and (a.inputs/'catalog/b25_readonly_example.json').read_bytes()==ex,"input pin")
    rom = {p:getattr(a,p).read_bytes() for p in ('b25','b20','cfaf')}
    need(SHA(rom['b25'])==B25,'B25 pin')
    cat = json.loads(core)
    counts = {}
    for model, blob in rom.items():
        view = select(blob)
        needs = cat['variants'][model]
        need(view['rom_sha256']==needs['rom_sha256']==SHA(blob),model+' profile')
        need(len(view['maps'])==99,model+' catalog count')
        raw_count = 0
        for spec in view['maps']:
            off=spec['offset']
            vals=bytes(spec['cells_raw']); raw_count+=len(vals)
            need(spec['editable'] is False and spec['label'] is None and spec['unit'] is None
                 and spec['id']==f"{SHA(blob)}:{spec['index']}"
                 and spec['raw_type']=='uint8' and spec['layout']=='row-major'
                 and off==int(spec['body_cpu'],16)-0x8000
                 and spec['end_cpu_exclusive']==f'{off+len(vals)+0x8000:04X}'
                 and SHA(vals)==spec['body_sha256'] and vals==blob[off:off+len(vals)],model+' detached bytes')
            need(isinstance(spec['cells_raw'],tuple), 'frozen cells')
            try:
                spec['editable'] = True
            except TypeError:
                pass
            else:
                raise AssertionError("structural object editable")
        counts[model]={'maps':len(view['maps']),'cells_byte_equal':raw_count,'editable':0}
        if model!='b25':
            fail(lambda: open_b25(blob),"wrong base SHA-256")
    need(len({SHA(x[0x78ce:0x7998]) for x in rom.values()})==1,'same pointer directory counterexample')
    wrong = bytearray(rom['b25'])
    wrong[0] ^= 1
    fail(lambda: select(bytes(wrong)), 'No single')
    fail(lambda: open_b25(bytes(wrong)),'wrong base SHA-256')
    b25=open_b25(rom['b25'])
    b25_view=b25.snapshot()
    f20a=select(rom['b25'])['maps'][32]
    need(f20a['header_cpu']=='F20A' and f20a['shape']==(6,7), 'F20A')
    need(tuple(b25.read('F20A',[i,j]) for i in range(6) for j in range(7))==f20a['cells_raw'], 'F20A SDK == structural API')
    delta=[dict(map_id='F20A',index=[0,0],raw=b25.read('F20A',[0,0])^1)]
    for op in (b25.preview,b25.stage):
        fail(lambda: op(delta,token=b25_view['token']), 'read-only catalogue')
    need(b25.snapshot()==b25_view,'readonly unchanged')
    fail(lambda: Workspace(rom['b25'], core, trusted_catalog_sha256=CATALOG),'expected exactly')
    untrusted = json.loads(ex)
    untrusted["read_only"]=False
    untrusted = json.dumps(untrusted).encode()
    fail(lambda: Workspace(rom['b25'], untrusted, trusted_catalog_sha256=EXAMPLE),'untrusted catalogue hash')
    demo=(a.inputs/'raw/synthetic_catalog.json').read_bytes()
    buf=bytes(range(32))
    fail(lambda: Workspace(buf,demo,trusted_catalog_sha256=DEMO),'synthetic data not enabled')
    w=Workspace(buf,demo,trusted_catalog_sha256=DEMO,allow_synthetic=True)
    start=w.snapshot()
    valid=[dict(map_id='demo_matrix',index=[1,2],raw=255),dict(map_id='demo_curve',index=[0],raw=-300)]
    fail(lambda: w.stage(valid+[dict(map_id='F20A',index=[0,0],raw=0)],token=start['token']), 'unknown map')
    need(w.snapshot()==start,'atomic synthetic + F20A mix')
    staged=w.stage(valid,token=start['token'])
    expected=[(9,'09','ff'),(10,'0a0b','fed4')]
    need([(d['offset'],d['old_hex'],d['new_hex']) for d in staged['changes']]==expected, 'demo delta')
    manifest=w.manifest(token=staged['token'])
    fail(lambda: b25.restore(manifest,token=b25_view['token']),'read-only catalogue')
    need(w.read('demo_matrix',[1,2],original=True)==9 and w.rollback(token=staged['token'])['changes']==[] and b25.snapshot()==b25_view,'isolated rollback')
    # Risk demonstration using NON-FIRMWARE bytes only: the low-level API trusts its caller.
    fake=json.loads(demo);fake['synthetic']=False
    for m in fake['maps']:m['evidence']['level']='verified'
    fake=json.dumps(fake).encode()
    trust_test=Workspace(buf,fake,trusted_catalog_sha256=SHA(fake)).snapshot()
    need(trust_test['read_only'] is False and trust_test['synthetic'] is False, 'caller must not self-authorize')
    print(json.dumps({'scope':'HOST_COMPONENT_CROSSCHECK','maps':counts,'same_directory_different_rom_rejected_as_b25':2,
      'f20a_cells_equal_across_apis':42,'f20a_blocked':['preview','stage','restore'],
      'structural_schema_not_stageable':True,'synthetic_only_demo_diff':expected,
      'caller_computed_sha_is_not_authority_demonstrated_on_non_rom_bytes':True},sort_keys=True,indent=2))

if __name__=='__main__': main()
