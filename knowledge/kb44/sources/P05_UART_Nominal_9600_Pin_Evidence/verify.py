import csv,json,statistics
from pathlib import Path as P
from collections import Counter
def csvload(f):
 with f.open() as s:return list(csv.DictReader(s,delimiter=';'))
def h(r,k):return int(r[k],16)
def n(r,k):return int(r[k])
res={}
for name,rfile in [('b20','../stock25/b20/7951.bin'),('b25','../stock25/b25/7951.bin'),('cfaf','../temp_audit/7951.bin')]:
 d=P('run-'+name)
 rom=P(rfile).read_bytes()
 assert rom[0x90:0x9c].hex()=='3210008100801b13801b1311'
 assert rom[0x641:0x644].hex()=='b17416'
 assert rom[0x5ea0:0x5ea3].hex()=='b1f416'
 s=(d/'summary.txt').read_text()
 assert all(x in s for x in ('status=client_done','software_resets=0','wd=0','overruns=0','collisions=0','ROM_check=PASS'))
 p=csvload(d/'paths.csv'); wr=csvload(d/'uart_pins.csv')
 tx=[q for q in wr if h(q,'reg')==7]
 assert len(tx)==305
 assert [(h(q,'value'),q['pc']) for q in tx[:3]]==[(0x55,'23e8'),(0,'23e8'),(0x81,'23e8')]
 assert all((h(q,'spcon_before'),h(q,'ioc1'),h(q,'baud_before'),h(q,'wsr'),q['pc'])==(0x11,0xf4,0x8013,0,'23e8') for q in tx)
 staged=[q for q in p if h(q,'spcon_after')==0x11 and q['exec']=='23da']
 assert len(staged)==len(tx)
 rx=[q for q in p if n(q,'rxd_pending') and q['pc'] in ('2439','24af','2511','2910')]
 assert len(rx)==302 and all(h(q,'spcon')==0x1b and h(q,'ioc1')==0xf4 and not h(q,'rx9') for q in rx)
 iocos=[q for q in p if h(q,'ioc1')!=h(q,'ioc1_after')]
 assert [(q['exec'],h(q,'ioc1_after')) for q in iocos]==[('8641',0x74),('dea0',0xf4)]
 polls=[n(q,'cycle') for q in p if q['pc']=='2fae' and q['exec']=='2fae' and 2000000<n(q,'cycle')<14000000]
 g=statistics.median(b-a for a,b in zip(polls,polls[1:]))
 assert abs(g-80000)<500
 delta=[3200-(n(x,'deadline')-n(x,'cycle')) for x in wr if x['pc']=='2eec' and n(x,'busy_before')]
 assert delta and all(2880<=x<=3200 for x in delta)
 old=P('../agent_rpm_scale')/d
 names=[f for f in old.iterdir() if f.is_file()]
 for f in names:assert f.read_bytes()==(d/f.name).read_bytes(),f.name
 res[name]=dict(tx_character_count=len(tx),rx_character_count=len(rx),rx9_values=[0],busy_switch=len(delta),busy_switch_elapsed_VM_cycles=[min(delta),max(delta)],median_wake_poll_delta_VM_cycles=g,baseline_outputs=len(names),first=[{'t':n(q,'cycle'),'value_hex':f'{h(q,"value"):02x}'} for q in tx[:3]],ioc1_writer_trace=iocos,summary=s.splitlines()[0])
d=P('run-b25-rb8-high')
hi=csvload(d/'paths.csv')
hi=[q for q in hi if n(q,'rxd_pending') and q['pc'] in ('2439','24af','2511','2910')]
assert len(hi)==302 and all(h(q,'rx9')==1 for q in hi)
for f in ('snapshot_read.csv','wire.csv','uart.bin','summary.txt'):
 assert (d/f).read_bytes()==(P('run-b25')/f).read_bytes()
res['B25_RB8_high']={'same_primary_frames_and_wire':True,'rx_mode3_bytes':len(hi)}
res['baud_cases']=[
 {'family':'8096BH','xtal_hz':12000000,'t1_period_us':2.,'uart_async_divisor':64,'register':0x8013,'intel_nominal':9600,'exact_baud':9375.,'bit_us':106.66666666666667},
 {'family':'80C196KB','xtal_hz':8000000,'t1_period_us':2.,'uart_async_divisor':16,'register':0x8013,'exact_baud':25000.,'bit_us':40.},
 {'family':'80C196KB','xtal_hz':12000000,'t1_period_us':16/12,'uart_async_divisor':16,'register':0x8013,'exact_baud':37500.,'bit_us':26.66666666666667}]
assert all(x['xtal_hz']/(x['uart_async_divisor']*(1+(x['register']&0x7fff)))==x['exact_baud'] for x in res['baud_cases'])
P('report.json').write_text(json.dumps(res,indent=2)+'\n')
for k,q in res.items():
 if k in ('b20','b25','cfaf'):print(k,q['tx_character_count'],q['rx_character_count'],q['busy_switch_elapsed_VM_cycles'],q['median_wake_poll_delta_VM_cycles'],q['baseline_outputs'])
