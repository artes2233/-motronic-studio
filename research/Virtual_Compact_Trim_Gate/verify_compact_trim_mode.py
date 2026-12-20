"""Read-only independent evidence check for stock/virtual-derivative compact A/B/C."""
from pathlib import Path
import contextlib,csv,hashlib,io,json,sys
from collections import Counter
P=Path(sys.argv[1])
D=Path('compact_fast_1745')
S=Path('verify_compact_fast_actual.py')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def H(s):return int(s,16)
def rows(d,p):return list(csv.DictReader((d/p).open(),delimiter=';'))

assert sha(S)=='8cb6ac5c92fd753296e7a7cc1a97e5f7cf9646c79008b64a118fd88170a9058a'
mf=json.loads((P/'manifest.json').read_text())
assert all(sha(path)==w for path,w in mf['pins'].items())
assert sha(P/'core58.inc')==mf['observer_only_core_sha256']=='394ae73888db9d7325a02b18765acbac98bdc82ea7c88775df506ca82fd0bd22'
assert sha(P/'runner.cpp')==mf['runner_sha256']=='5efd5ea763429d4a5f7a587ddb6f15f2e3021ceb521d82cbe5d66b482bc4dc0e'
stock=Path('stock25/b25/7951.bin').read_bytes()
img=(P/'DERIVATIVE_VM_ONLY_DO_NOT_FLASH.bin').read_bytes()
assert len(stock)==len(img)==32768
assert hashlib.sha256(img).hexdigest()==mf['derivative_sha256']=='38606baf394d888f4f10ffb4e5fa34331c0830227021fe9b836eca5393d0a641'
assert [(i+32768,x,y) for i,(x,y) in enumerate(zip(stock,img)) if x!=y]==[(0xEAF8,0x7C,0xFC),(0xF99D,0x78,0xF8)]
end=int.from_bytes(img[0x7DDE:0x7DE0],'big')-0x8002
assert end==0x799C
assert sum(img[0x6A00:end])&65535==int.from_bytes(img[end:end+2],'big')==0xcff8
assert sum(stock[0x6A00:end])&65535==0xcf78
assert sum(img[:0x6A00])&65535==int.from_bytes(img[0x7ffc:0x7ffe],'little')==0x8503

def native_transport(c,expect_c7_2):
    s=S.read_text()
    def sub(a,b):
        nonlocal s
        assert s.count(a)==1,a;s=s.replace(a,b)
    sub("D=Path(sys.argv[1])\nC=D/'compact';I=D/'idle'","D=Path('compact_fast_1745')\nC=CASE;I=LAB/'cal_no_rx'")
    sub("for line in l[1:])","for line in l[1:] if ';' in line)")
    sub("for p in (0x3048,0x26BC,0x282B,0x26D5,0x2730,0x8DF7):",
        "for p in (0x3048,0x26BC,0x282B,0x26D5,0x2730):")
    sub("assert not any(h(r['postC7'])&5 for r in n)","""assert not any(h(r['postC7'])&1 for r in n)
assert bool(X.get(0x8DF7,0))==EXPECT and not Y.get(0x8DF7,0)
assert any(h(r['postC7'])&4 for r in n)==EXPECT""")
    sub("status='PASS_NATURAL_STOCK_COMPACT_MOD_ONLY',actual_stock_steps=int(fp['steps'])",
        "status='PASS_MATCHED_COMPACT_TRANSPORT_ONLY',modeled_steps=int(fp['steps'])")
    sub("zero_C7_2_activation=True","expected_C7_2_activation=EXPECT")
    f=io.StringIO()
    with contextlib.redirect_stdout(f):
        exec(compile(s,str(S),'exec'),dict(CASE=c,LAB=P,EXPECT=expect_c7_2))
    return json.loads(f.getvalue())

ctrl=P/'stock'
active=P/'cal_enabled'
quiet=P/'cal_no_rx'
# Strict observer non-intrusion, independent observer-free accepted original control.
for name in ('serial.csv','wire_in.csv','uart.bin'):
    assert (ctrl/name).read_bytes()==(D/'compact'/name).read_bytes(),name
TA,TB=native_transport(ctrl,False),native_transport(active,True)
assert TA['native_ack_count']==TB['native_ack_count']==6
assert (ctrl/'uart.bin').read_bytes()==(active/'uart.bin').read_bytes()
assert (ctrl/'serial.csv').read_bytes()!=(active/'serial.csv').read_bytes()

def activate(d,k):
    trace=rows(d,'native.csv')
    log=rows(d,'trim.csv')
    summ=(d/'summary.txt').read_text().splitlines()
    meta=dict(x.split('=') for x in summ[1].split())
    assert H(meta['final_r68_hex'])==0xea00
    assert H(meta['selected_f8_byte_hex'])==(0x7c if k=='stock' else 0xfc)
    assert not H(meta['final_4004_hex'])&4
    def pc(a):return [r for r in trace if H(r['pc'])==a]
    assert not any(pc(p) for p in (0xb466,0xb63e,0xb732,0xb74f,0xb755,0xb75b))
    set_rows=pc(0x8df7)
    first_b9=pc(0x2261)
    assert bool(first_b9)==(k!='cal_no_rx')
    assert len(pc(0x8dec))==len(pc(0x8df1)) and pc(0x8dec)
    if k=='stock':
        assert not pc(0x8df4) and len(pc(0x8dfc))==len(pc(0x8df1))
    else:
        assert len(pc(0x8df4))==len(pc(0x8df1))==len(pc(0x8dfc))+len(set_rows)
        for r in pc(0x8df4):
            assert H(r['next'])==(0x8df7 if H(r['preB9'])&4 else 0x8dfc)
    assert bool(set_rows)==(k=='cal_enabled')
    for r in set_rows:
        assert H(r['postC7'])==H(r['preC7'])|4 and H(r['preB9'])&4
    if set_rows:
        assert int(first_b9[0]['cycle'])<int(set_rows[0]['cycle'])
        assert H(set_rows[0]['preC7'])&4==0
    consumers={0xA362:{0x4303},0x9B83:{0x4304},0xB7BA:{0x4305},0xD3BA:{0x4306},
               0xE634:set(range(0x4307,0x430F))}
    neutral=lambda a:0x1e if a==0x4303 else 0x80 if a<=0x4306 else 0
    named=[r for r in log if r['rw']=='R' and H(r['pc']) in consumers]
    assert bool(named)==(k=='cal_enabled')
    for r in named:
        a=H(r['address'])
        assert a in consumers[H(r['pc'])] and H(r['value'])==neutral(a)
        assert H(r['c7'])&4 and H(r['b9'])&4 and H(r['r68'])==0xea00
        assert int(r['cycle'])>=int(set_rows[0]['cycle'])
    # There is no transport-backed trim write in this test. Native resets may initialize these RAM fields.
    init=[0x2313,*range(0x231b,0x234e,5)]
    writes=[r for r in log if r['rw']=='W']
    assert len(writes)==12
    assert [(H(r['pc']),H(r['address']),H(r['value'])) for r in writes]==[
        (pc,a,neutral(a)) for pc,a in zip(init,range(0x4303,0x430f))]
    assert all(not H(r['c7'])&4 and not H(r['b9'])&4 for r in writes)
    return dict(case=k,selected_F8_hex=meta['selected_f8_byte_hex'],
      b9_natural_first_legacy=int(first_b9[0]['cycle']) if first_b9 else None,
      c7_true_first_legacy=int(set_rows[0]['cycle']) if set_rows else None,
      c7_set_pc_count=len(set_rows),c7_rising_edges=sum(not H(r['preC7'])&4 for r in set_rows),
      c7_clear_pc_count=len(pc(0x8dfc)),
      gating_calls=len(pc(0x8dec)),consumer_read_hist=Counter(r['pc']+':'+r['address'] for r in named),
      raw_neutral_consumer_read_count=len(named),read_address_count=len({r['address'] for r in named}),
      unclassified_read_count=sum(r['rw']=='R' for r in log)-len(named),
      native_neutral_initialization_write_count=len(writes),post_initialization_trim_write_count=0,
      runtime_checksum_branch_not_reached=True)
res=dict(status='PASS_VIRTUAL_DERIVATIVE_ONLY',test_runs=[activate(d,k) for d,k in
      ((ctrl,'stock'),(active,'cal_enabled'),(quiet,'cal_no_rx'))],
      matched_stock_transport=TA,virtual_derivative_transport=TB,
      checksum_formula_valid=True,active_transport_payload_bytes_identical=True,normal_stock_not_tuning=True,
      no_firmware_upload=True,no_physical=True)
print(json.dumps(res,indent=2))


