from pathlib import Path
from hashlib import sha256
import csv,json
p=Path(__file__).resolve().parent
d=p/'adc6'
def signed(x):return (int(x)+32768)%65536-32768
oplist=[0xc689,0xc69d,0xc6a5,0xc6b4,0xc6c9,0xc6e0,0xc6e5,0xc6f0,0xc6f5,0xc784,0xc78b,0xc790,0xc7c9,0xc7ce,0xc7d3,0xc80e,0xc811,0xc817,0xc819,0xc81b,0xc822,0xc85d,0xc860,0xc899,0xc8a6,0xc8ab,0xc8b0,0xc8b5,0xc8ba,0xc968,0xcbca,0xcbee,0xcbf3,0xcc2e,0xcc33,0xcc38,0xcd5e,0xe40b]
codes={}
for rom in ('stock25/b20/7951.bin','stock25/b25/7951.bin','temp_audit/7951.bin'):
 b=(p.parent/rom).read_bytes()
 codes[rom]={f'{a:04X}':b[a-32768:a-32768+5].hex() for a in oplist}
 codes[rom]['cal_EBE7']=b[0xebe7-32768];codes[rom]['cal_EBE9']=b[0xebe9-32768];codes[rom]['cal_EBEB']=b[0xebeb-32768];codes[rom]['cal_EBEF']=b[0xebef-32768]
assert [codes['stock25/b20/7951.bin'][x] for x in ('cal_EBE7','cal_EBE9','cal_EBEB','cal_EBEF')]==[241,255,255,4]
cov={r['pc_hex']:int(r['executions']) for r in csv.DictReader((d/'coverage.csv').open(),delimiter=';')}
seq=['c80e','c811','c817','c819','c81b','c822','c85d','c860','c899','c8a6','c8ab','c8b0','c8b5','c8ba']
assert [cov[x] for x in seq]==[1,256,256,255,255,1,1,1,1,1,1,1,1,1]
phase=[];reset=None;cons=None;first=None;zero_life=0
for r in csv.DictReader((d/'lifecycle.csv').open(),delimiter=';'):
 t=int(r['cycle'])
 if 1220400000<=t<=1220750000:phase.append(r)
 if r['pc']=='c8b0':
  assert not reset and int(r['adc6'])==250 and signed(r['w4114_before'])==-4864 and signed(r['w4114_after'])==0
  assert signed(r['w4112_before'])==signed(r['w4112_after'])==-8704
  reset=r
 elif reset:
  assert signed(r['w4114_after'])==0
  if r['pc']=='e40b':
   zero_life+=1
   if not first and not cons:
    cons=r
    assert int(r['w44e2_before'])==40467 and r['u464e']=='240'
   elif not first:
    first=r
    assert int(r['w44e2_before'])==33635 and r['u464e']=='241'
assert reset and cons and first
out=p/'evidence'
with (out/'adc6.reset_continuous_excerpt.csv').open('w') as f:
 w=csv.DictWriter(f,phase[0]);w.writeheader();w.writerows(phase)
(out/'reset_route.json').write_text(json.dumps({'original_rom_topology_opcode_start_windows':codes,'executed_diagnostic_route':{x:cov[x] for x in seq},'c8b0_reset_cycle':int(reset['cycle']),'one_prior_factor_consume_after_reset':int(cons['cycle']),'first_zero_factor_consume':int(first['cycle']),'samples_e40b_after_reset':zero_life,'corrected_readout_after_reset':zero_life-1},indent=2)+'\n')
print('PASS native ADC6 boundary, decrement count, RAM reset, one carried factor, replacement and persistence')
