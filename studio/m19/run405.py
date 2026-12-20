#!/usr/bin/env python3
"""Run Bosch 405 B25 stock VM with a bounded synthetic crank/cam/ADC tape."""
import argparse,csv,hashlib,json,subprocess,sys
from pathlib import Path
SCHEMA='motronic405-bench-v1'
PINS={'rom':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
      'mask':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'}
CONFIG_KEYS={'schema','rpm_nominal','adc_raw10','phase_enabled','duration_model_cycles','steps'}
DEFAULT=dict(schema=SCHEMA,rpm_nominal=2000,adc_raw10=[111,222,333,444,555,666,777,888],
             phase_enabled=True,duration_model_cycles=36000000,steps=[])
def no_aliases(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError('duplicate JSON key '+k)
        d[k]=v
    return d
def i(x,lo,hi,label):
    if type(x) is not int or not lo<=x<=hi:raise ValueError(f'{label}: expected integer {lo}..{hi}')
    return x
def validate(x):
    if type(x) is not dict or set(x)!=CONFIG_KEYS or x.get('schema')!=SCHEMA:raise ValueError('invalid bench schema')
    rpm=i(x['rpm_nominal'],0,6500,'rpm_nominal')
    if rpm and rpm<500:raise ValueError('rpm_nominal must be zero or at least 500')
    end=i(x['duration_model_cycles'],2000000,80000000,'duration_model_cycles')
    adc=x['adc_raw10']
    if type(adc) is not list or len(adc)!=8:raise ValueError('adc_raw10: expected eight values')
    for k,v in enumerate(adc):i(v,0,1023,f'ADC{k}')
    if type(x['phase_enabled']) is not bool:raise ValueError('phase_enabled must be Boolean')
    steps=x['steps']
    if type(steps) is not list or len(steps)>32:raise ValueError('at most 32 ADC steps')
    seen=set()
    for step in steps:
        if type(step) is not dict or set(step)!={'cycle','adc_channel','raw10'}:raise ValueError('invalid ADC step keys')
        t=i(step['cycle'],1,end-1,'ADC cycle');k=i(step['adc_channel'],0,7,'ADC channel')
        i(step['raw10'],0,1023,'ADC step raw10')
        if (t,k) in seen:raise ValueError('two ADC steps on the same channel and cycle')
        seen.add((t,k))
    return x
def render(c):
    rpm=c['rpm_nominal'];end=c['duration_model_cycles']
    rows=[(0,'BOARD',0,32),(0,'P23',0,1)]
    rows.extend((0,'ADC',k,v) for k,v in enumerate(c['adc_raw10']))
    rows.extend((x['cycle'],'ADC',x['adc_channel'],x['raw10']) for x in c['steps'])
    if rpm:
        # Equivalent normalization: 8e6 model oscillator clocks/s, 120
        # half-edge positions/rev, T1 ticks /16. This is NOT a measured clock.
        def at(k):return 120000+(2*k*4_000_000+rpm)//(2*rpm)
        g=0
        while at(g*120+1)<end:
            for k in range(1,117):
                t=at(g*120+k)
                if t>=end:break
                rows.append((t,'HSI',1,k%2))
            if c['phase_enabled'] and g%2:
                t=at(g*120+3)
                if t<end:rows.append((t,'P23',0,0))
                if t+5000<end:rows.append((t+5000,'P23',0,1))
            g+=1
    rows.sort(key=lambda v:(v[0],{'BOARD':0,'P23':3,'ADC':1,'HSI':2}[v[1]],v[2]))
    # Initial P23 belongs before ADC for consistency with archived prefix;
    # all happen before the first stock instruction.
    rows[1:10]=sorted(rows[1:10],key=lambda v:0 if v[1]=='P23' else 1)
    return ''.join(';'.join(map(str,r))+'\n' for r in rows)
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def csvrows(path):
    with path.open() as f:yield from csv.DictReader(f,delimiter=';')
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config',type=Path)
    ap.add_argument('--out',type=Path)
    ap.add_argument('--emit-default',action='store_true')
    ap.add_argument('--events-only',action='store_true')
    for k in ('runner','rom','mask'):ap.add_argument('--'+k,type=Path)
    a=ap.parse_args()
    if a.emit_default:print(json.dumps(DEFAULT,indent=2));return 0
    c=validate(json.loads(a.config.read_text(),object_pairs_hook=no_aliases) if a.config else DEFAULT)
    if a.events_only:
        sys.stdout.write(render(c));return 0
    if not all(getattr(a,k) for k in ('runner','rom','mask','out')):ap.error('--runner --rom --mask --out required')
    files={k:digest(getattr(a,k)) for k in ('runner','rom','mask')}
    if any(files[k]!=v for k,v in PINS.items()):raise ValueError('wrong pinned B25 ROM or mask')
    tape=render(c)
    a.out.mkdir(exist_ok=False)
    (a.out/'scenario.csv').write_text(tape)
    (a.out/'config.json').write_text(json.dumps(c,indent=2)+'\n')
    code=2
    try:
        with (a.out/'native.log').open('w') as log:
            completed=subprocess.run([str(a.runner.resolve()),str(a.rom.resolve()),str(a.mask.resolve()),
                   str((a.out/'scenario.csv').resolve()),str(a.out.resolve()),str(c['duration_model_cycles'])],
                   stdout=log,stderr=subprocess.STDOUT,timeout=90,check=False)
            code=completed.returncode
    except subprocess.TimeoutExpired:code=124
    probe=a.out/'trace.csv';frames=a.out/'exchange.csv';report=a.out/'summary.txt'
    final=next(reversed(list(csvrows(probe))),{}) if probe.exists() else {}
    packets=[r for r in csvrows(frames) if r['length']=='5'] if frames.exists() else []
    wrap=dict(schema=SCHEMA,mode='offline_stock_B25_VM_no_UART_client',config=c,inputs_sha256=files,
            scenario_sha256=digest(a.out/'scenario.csv'),status='complete' if code==0 else 'incomplete',
            model_clock='oscillator_equivalent_ticks under conditional 8MHz normalization; not measured hardware',
            speed_input_unit='nominal synthetic rpm setting, not measured actual engine rpm',
            speed_output_unit='4472 raw digital word; not displayed as measured rpm',
            adc_input_unit='0..1023 synthetic external code; no volts, physical axis or AFR conversion',
            stock_map_unit='raw Q8.8 when indicated; no physical labels implied',
            board_output_unit='experimental model protocol bytes and raw word; not injector pulse duration',
            diagnostics='internal original ECU flags/tokens only; no run of K-line tester protocol',
            mux_enabled=False,native_exit_code=code,
            final_trace=final,modeled_five_byte_packets=len(packets),last_modeled_five_byte_packet=packets[-1] if packets else None,
            summary=report.read_text().strip() if report.exists() else None)
    (a.out/'run.json').write_text(json.dumps(wrap,indent=2)+'\n')
    print(wrap['summary'] or f'incomplete, see {a.out}/native.log')
    return code
if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,OSError) as e:print(str(e),file=sys.stderr);raise SystemExit(2)

