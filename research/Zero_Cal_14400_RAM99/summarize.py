"""Reject incomplete 99-ID output and summarize observable levels without conflation."""
from argparse import ArgumentParser
from collections import Counter
import csv,json
from pathlib import Path

def summarize(rows):
    a,*r=rows
    if a.get('phase')!='BASELINE' or a.get('windows')!=433 or [x.get('id') for x in r]!=list(range(1,100)):
        raise SystemExit('incomplete or reordered run')
    if any(x.get('no_serial') is not True or not 0x54fc<=int(x['ram'],16)<=0x5ecd for x in r):
        raise SystemExit('outside calibration RAM envelope')
    if any(x['patched_ram'] and abs(x['before']-x['after'])!=1 for x in r):
        raise SystemExit('unexpected intervention')
    exposed=[x for x in r if x['patched_ram'] and x['exact_byte_read_B']>0]
    effects=[x for x in exposed if x['sampled_change_at_or_after_observation']]
    natural=[x['id'] for x in r if x['map_windows_baseline']>0]
    missing=[x['id'] for x in r if x['exact_byte_read_B']==0]
    if len(natural)!=a['maps']:
        raise SystemExit('inconsistent baseline aggregation')
    return dict(mode='VIRTUAL_RAM_CALIBRATION_FIXTURE_NOT_KLINE',maps_in_RAM_baseline_copy=99,
       baseline_maps_read=len(natural),tested_cells=len(r),ram_edit_confirmed=sum(x['patched_ram'] for x in r),
       restored_and_clean_off=sum(x['restored_ram'] and x['clean_off'] for x in r),
       all_rom_mask_unchanged=all(x['rom_mask_unchanged_checks_pass'] for x in r),
       guest_read_changed_byte=len(exposed),guest_reread_restored_byte=sum(x['exact_byte_read_A2']>0 for x in exposed),
       detected_effects=[dict(id=x['id'],**x['sampled_change_at_or_after_observation'],
               sampled_return_in_first_six_windows=x['downstream_returns_in_first_six_windows']) for x in effects],
       missing_B_exact_byte_read=missing,calibration_physical_units='UNVERIFIED')

if __name__=='__main__':
    p=ArgumentParser(description=__doc__);p.add_argument('result',type=Path);p.add_argument('--csv',type=Path);a=p.parse_args()
    rows=[json.loads(s) for s in a.result.read_text().splitlines()]
    result=summarize(rows)
    if a.csv:
        keys=('id','ram','before','after','patched_ram','restored_ram','map_windows_baseline','exact_byte_read_A1','exact_byte_read_B','exact_byte_read_A2','sampled_change_at_or_after_observation','downstream_returns_in_first_six_windows','clean_off')
        with a.csv.open('x',encoding='utf-8',newline='') as w:
            table=csv.DictWriter(w,keys,extrasaction='ignore')
            table.writeheader()
            for x in rows[1:]:
                flat=dict(x)
                effect=x['sampled_change_at_or_after_observation']
                flat['sampled_change_at_or_after_observation']=(';'.join(effect['signals']) if effect else '')
                table.writerow(flat)
    print(json.dumps(result,indent=2))
