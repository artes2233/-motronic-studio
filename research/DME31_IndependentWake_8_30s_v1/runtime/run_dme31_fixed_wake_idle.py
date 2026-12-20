#!/usr/bin/env python3
"""Fixed-time digital virtual L stimulus. Not an analog ADS implementation or real-vehicle driver."""
import json,statistics,subprocess,sys,tempfile,pathlib,re
from wake_probe import ROOT,build,tape,supervise,dump,sha,need,vm
TICKPER=1_600_000 # normalized legacy model ticks: public standard-style slow cell under this model convention
WAKE=[0]+[(16>>k)&1 for k in range(8)]+[1]
def make_edges(t,mode):
    f=WAKE.copy()
    if mode=='wrong_model_word':f[5]^=1
    if mode=='idle_control':return [(0,1)]
    # Every fixed level is applied for a whole cell in the virtual input timeline.
    # No state or PC feedback is available to this generator after launch.
    return [(0,1)]+[(t+i*TICKPER,lev) for i,lev in enumerate(f)]  # Keep ideal virtual idle high after stop.
def main(out,ref):
    vm.pins()
    out.mkdir(mode=0o700,exist_ok=False)
    cap=json.loads((ref/'result.json').read_bytes())
    need(cap['close_tick'] and cap['identity'] and cap['rows']==[{'raw10':840,'completed_tick':20135544,'data_hex':'0348'}], 'PRESERVED_BASELINE_EVIDENCE')
    rows=[tuple(map(int,v.split(',')[1:])) for v in (ref/'native.txt').read_text().splitlines() if v.startswith('POLL_BASELINE,')]
    need(len(rows)==230 and [r[1] for r in rows]==list(range(230)),'PASSIVE_BASELINE_TRACE')
    tempo=round(statistics.median(b[0]-a[0] for a,b in zip(rows,rows[1:])))
    need(76000<=tempo<=84000 and abs(20*tempo-TICKPER)<80000,'NOMINAL_MODEL_CLOCK_HAS_NO_EMPIRICAL_ANCHOR')
    center=rows[0][0]
    prepared=[('clock_A1',center-tempo//3,'documented_word'),
              ('clock_A2',center-tempo//3,'documented_word'),
              ('clock_shifted',center-2*tempo//3,'documented_word'),
              ('idle_without_wake',center-tempo//3,'idle_control'),
              ('wrong_virtual_word',center-tempo//3,'wrong_model_word')]
    out_csv={}
    with tempfile.TemporaryDirectory(prefix='stock-dme31-independent-clock-') as a:
        d=pathlib.Path(a);exe,h=build(d,'fixed_time')
        for role,start,mode in prepared:
            f=d/(role+'.csv')
            pulse=make_edges(start,mode)
            tape(f,pulse)
            z=supervise(exe,f,out/role)
            out_csv[role]={'predeclared_start':start,'driver_mode':mode,'result':z,'fixed_edges_sha256':sha(dump(pulse))}
            print(json.dumps({'role':role,'start':start,'mode':mode,**z}),flush=True)
    same=out_csv['clock_A1']['result']==out_csv['clock_A2']['result']
    good=lambda k: bool(out_csv[k]['result']['identity']) and out_csv[k]['result']['native_exit']==0 and out_csv[k]['result']['close_tick'] and len(out_csv[k]['result']['rows'])==1 and out_csv[k]['result']['rows'][0]['raw10']==840
    bad=lambda k: not out_csv[k]['result']['identity'] and not out_csv[k]['result']['rows'] and out_csv[k]['result']['close_tick'] is None
    ok=all(good(k) for k in ('clock_A1','clock_A2','clock_shifted')) and all(bad(k) for k in ('idle_without_wake','wrong_virtual_word')) and same
    rc={'status':'PASS_FIXED_TIME_INDEPENDENT_VIRTUAL_WAKE' if ok else 'FIRST_VIRTUAL_WAKE_GAP_PRESERVED',
        'physical_sessions':0,'physical_ADS_K_L':'UNPROVEN',
        'signal':'continuous predefined logical levels and explicit idle high on existing virtual input only',
        'sample_clock_legacy_ticks':tempo,'nominal_virtual_cell_ticks':TICKPER,
        'active_runtime_pc_or_ram_gate':False,'baseline_reference_was_pc_synchronized':True,
        'baseline_sha256':sha((ref/'result.json').read_bytes()),'wrapper_sha256':h,
        'stock_rom_sha256':vm.ROM,'stock_mask_sha256':vm.MASK,'prg_sha256':vm.PRG,'deterministic_two_controls':same,
        'runs':out_csv}
    (out/'receipt.json').write_bytes(dump(rc))
    print(json.dumps({'status':rc['status'],'sample_period':tempo,'receipt_sha256':sha((out/'receipt.json').read_bytes())}))
if __name__=='__main__':main(*map(pathlib.Path,sys.argv[1:]))
