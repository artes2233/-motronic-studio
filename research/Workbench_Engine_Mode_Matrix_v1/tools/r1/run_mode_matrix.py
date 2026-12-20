#!/usr/bin/env python3
"""Fixed read-only virtual engine acceptance matrix; no hardware and no physical units inferred."""
import argparse,csv,json,pathlib,secrets,subprocess,tempfile
from collections import defaultdict
from engine_dme31_bridge import ROOT,ENV,J,S,install_probe,pins,capture
RUNS=(('idle_A1','idle',True),('idle_A2','idle',True),('cold_start','cold',True),('warm_start','warm_start',True),
      ('varying_load','warm_load',True),('accel_and_decel','load_decel',True),('cold_idle','cold_idle',True),
      ('phase_control','phase_control',False),('phase_missing_restore','phase_missing',False))
COUNTS=('native_CA24_entries','native_C637_to_C651_inhibit','native_E40B_reads_op_count','native_E1C2_low','native_E1C2_high',
        'native_E1CD_phase_set','native_9266_phase_clear','native_9235_reads')
def summary(z):
    obs=z['dme31_status_observations']; phases=defaultdict(list); applied=z['native_sensor_APPLIED']
    for x in z['model_input_producer']:phases[x['requested_phase']].append(x)
    cpu={i['active_analog_slot']:i for i in z['native_cpu_windows']}
    native_counters={k:sum(x[k] for x in cpu.values()) for k in COUNTS}
    out=[]
    for k,v in phases.items():
        slots={x['slot'] for x in v}
        act=[cpu[i] for i in sorted(slots) if i in cpu]
        native=[r for r in obs if r['slot'] in slots]
        eng=[r['model_rpm_after'] for r in v]; last=eng[-min(len(eng),16):]
        steadied=None if len(last)<12 or not native else ('MODEL_RPM_SPREAD_LE_100' if max(last)-min(last)<=100 else 'MODEL_RPM_NOT_STEADY')
        cuts=[x for x in v if x['model_controls']['throttle_percent']<2 and x['model_rpm_before']>1800 and x['plant_estimates']['fuel_cut_formula']]
        r={'phase_requested':k,'first_plant_slot':v[0]['slot'],'last_plant_slot':v[-1]['slot'],
           'observed_model_rpm_min':min(eng),'observed_model_rpm_max':max(eng),'observed_model_rpm_last':eng[-1],
           'observed_model_rpm_last_window_spread':round(max(last)-min(last),3),'model_rpm_steady_classification':steadied,
           'n_planned_plant_steps':len(v),'n_applied_native_plant_steps':sum(x['slot'] in slots for x in applied),
           'n_completed_native_readonly_responses':len(native),'raw_ect_range':str([min(vs),max(vs)]) if (vs:=[x['raw'] for x in native if x['applied_input_name']=='MUX1']) else '',
           'plant_running_formula_samples':sum(x['plant_estimates']['running_formula'] for x in v),
           'plant_closed_throttle_pxh_formula_samples':len(cuts),'plant_injection_estimate_is_not_ecu_output':True,
           'phase_indicator_snapshot_sequence':''.join(str(y['A8_6_at_end']) for y in act),
           **{q:sum(w[q] for w in act) for q in COUNTS}}
        out.append(r)
    return {'status':z['status'],'responses':len(obs),'direct_raw_equal':sum(q.get('input_raw_proven_in_model') is not None for q in obs),
            'close_tick':z['native_close_tick'],'fail':z['failure'],'cpu_native_totals':native_counters,'phases':out}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('new_output_directory',type=pathlib.Path)
    arg=p.parse_args();dst=arg.new_output_directory.resolve();dst.mkdir(exist_ok=False,mode=0o700)
    install_probe();scales=pins();batch=secrets.token_hex(16)
    (dst/'prg_display_scale_proof.json').write_bytes(J(scales.evidence))
    stats={};data={}
    with tempfile.TemporaryDirectory(prefix='workbench_mode_matrix_') as te:
        exe=pathlib.Path(te)/'native_stock'
        subprocess.run(['/usr/bin/g++','-O2','-std=c++17','-fwrapv',str(ROOT/'stock_405_model_host.cpp'),'-o',str(exe)],cwd=ROOT,env=ENV,timeout=40,check=True)
        ww=S(exe.read_bytes())
        for role,name,fb in RUNS:
            z=capture(dst,role,exe,scales,name,feedback=fb)
            data[role]=z; st=summary(z); h=S((dst/role/'run.json').read_bytes())
            st.update({'distinct_session_sha256':S(J((batch,role,ww,h,z['virtual_input_tape_sha256']))),
                       'capture_sha256':h,'mode_case':name,'returns_spark_to_model':fb,'input_tape_sha256':z['virtual_input_tape_sha256']})
            stats[role]=st;(dst/role/'case_provenance.json').write_bytes(J(st))
            print(json.dumps({'case':role,**{k:v for k,v in st.items() if k not in ('phases','distinct_session_sha256','input_tape_sha256')}}),flush=True)
    same_idle=data['idle_A1']==data['idle_A2'] and data['idle_A1']['status']=='PASS'
    ctrl=data['phase_control'];pert=data['phase_missing_restore']
    stimulus=lambda case:[(x['raw_virtual_analog_inputs'],x['model_rpm_milli_to_crank'],x['model_controls']) for x in case['model_input_producer']]
    non_phase=stimulus(ctrl)==stimulus(pert)
    flags=lambda name,phase:next((p['phase_indicator_snapshot_sequence'] for p in stats[name]['phases'] if p['phase_requested']==phase),'')
    loss=flags('phase_missing_restore','PHASE_PULSES_SUPPRESSED'); rec=flags('phase_missing_restore','PHASE_PULSES_RESTORED'); stable=flags('phase_control','PHASE_CONTROL')
    phasepass=ctrl['status']==pert['status']=='PASS' and non_phase and '0' in loss and rec.endswith('1') and stable[-40:]=='1'*40
    wins=[k for k,v in stats.items() if v['status']=='PASS']
    out={'status':'MODE_MATRIX_PROCESSED_NOT_PHYSICAL_ACCEPTANCE','scenarios_tested':len(stats),
         'native_30s_cases_pass':len(wins),'native_complete_cases':wins,'matrix_has_native_gaps':len(wins)!=len(stats),
         'stable_control_exact_repeat':same_idle,
         'separate_model_phase_input_pair':{'verified_loss_and_restore':phasepass,'other_stimuli_exact':non_phase,
                    'loss_bits_observed':loss,'restore_bits_observed':rec,'control_bits_observed':stable,
                    'limits':'SYNTHETIC_P23_AND_STOCK_INTERNAL_A8_6; NOT PHYSICAL_CAM_TIMING; NO S750 OUTPUT'},
         'source_worker_sha256':ww,'case_results':stats,
         'not_modeled':['verified injector OPEN/CLOSE and Ti','physical ignition, dwell, actuator calibration','physical ADS K-L and cable',
             'closed-loop full fuel/air path driven by ECU outputs','physical sensor calibration and phase','all combinations of conditions'],
         'boundaries':['digital virtual wake, not ADS','exact virtual stock B25+mask',
            'fuel_cut_formula/injector_model_only_ms are NOT decoded ECU states',
            'C637-to-C651 and CA24 counts are executed native paths, not physical AFR or correction percent',
            'cold/warm-start begin with stopped virtual crank; starter is toy physics']}
    (dst/'mode_matrix.json').write_bytes(J(out))
    rows=[{'case':k,'case_status':v['status'],**pp} for k,v in stats.items() for pp in v['phases']]
    with (dst/'mode_matrix.csv').open('w',encoding='ascii',newline='') as f:
        fields=list(dict.fromkeys(k for row in rows for k in row));w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    print(json.dumps({'matrix':out['status'],'native_30s_cases_pass':len(wins),'stable_control_exact_repeat':same_idle,
                     'phase_loss_and_restore':phasepass,'matrix_sha256':S((dst/'mode_matrix.json').read_bytes())}),flush=True)
if __name__=='__main__':main()
