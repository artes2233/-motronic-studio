#!/usr/bin/env python3
"""A fixed, isolated virtual power-on control. No device or arbitrary jobs."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid
import zipfile

INPUTS = {
    'independent_wake': ('Motronic_405_DME31_IndependentWake_8_30s_v1.zip',
                         '3f26c4d102ceac5c3d58a0cc9fe2c402f6fdff9b4ae7a63bc6ef124947386c50'),
    'matrix': ('Motronic_405_Workbench_Engine_Mode_Matrix_v1.zip',
               'b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a'),
    'studio_1_2': ('Motronic_Studio_Native_v1_2_Pedal_Windows_CANDIDATE.zip',
                   '564842c2af7d5ce25ee168ae9dab6c90fff79e0bc192b6a950cff839477d49bd'),
}
PINS = {
    '7951.bin': '57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
    'DME31.prg': 'e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b',
    'board.inc': '43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b',
    'core58.inc': '9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963',
    'dme31.py': '557fe875bbfe8514fabee9ee1e8a5ef42fac7e1dadd2359a0fdcfd0bc54407ef',
    'engine_dme31_bridge.py': '018cd09359277cfc18ad6c99873430b4a075f8bc04c14eed090e2c4e916d9aa7',
    'engine_physics.py': '4e99909f7adb90b305fbcc6de963439c8bc7df7b49d828e93d1b7d7c24299532',
    'guard_offline.py': '32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3',
    'mask.bin': '5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
    'normal_dme31.json': 'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60',
    'prg_named_scale.py': '1fc729333f9574716776f1aae0134eb4a135ca003c2e138654a8d8abbc494bd8',
    'stock_405_model_host_bounded127.cpp': 'c65c2a650b5d193f539838c101e879e547554c2bcdbda1ed03764c5184af1461',
}
# Same first applied analog inputs as R3 warm_start, then freeze in both lanes.
RAW = {'ADC0':112,'ADC2':0,'ADC3':695,'ADC6':194,'MUX0':728,'MUX1':240}
ROTATE_AT_SLOT = 8
ROTATING_RPM_MILLI = 950000
N = 16

def sha(b):
    return hashlib.sha256(b).hexdigest()

def need(ok, label):
    if not ok:
        raise ValueError(label)

def dump(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, ensure_ascii=True, indent=2)+'\n', encoding='ascii')

def read_wire(path):
    with path.open(newline='',encoding='ascii') as f:
        return [{k:int(v) for k,v in row.items()} for row in csv.DictReader(f)]

def case_information(run, path):
    wire = read_wire(path / 'native_wire.csv')
    ident = None
    # Receive-specific receipt only. Validation, complements, frame IDs and
    # allowlisting were enforced by the unchanged R3 client.
    if len(wire) >= 17 and [r['ecu_byte'] for r in wire[:3]] == [85,0,129]:
        frame = bytes(r['ecu_byte'] for r in wire[3:17])
        need(frame[:3] == bytes([13,1,246]) and frame[3:-1] == b'5040021620'
             and frame[-1] == 3,'NATIVE_ID_FRAME_SHAPE')
        ident = {'id_ascii':frame[3:-1].decode('ascii'),'raw_ecu_frame_hex':frame.hex(),
                 'ecu_byte_ticks':[r['model_tick'] for r in wire[3:17]],
                 'wire_csv_lines_inclusive':[5,18], 'accepted_by_live_parser': bool(run['dme31_status_observations'])}
    e = run['native_end']
    marks = [(no,line) for no,line in enumerate((path/'native.log').read_text().splitlines(),1)
             if line.startswith(('VM_FAULT,','Time limit:','MODEL_END,'))]
    return {'outcome':run['status'],'id':ident,'first_gap':run['failure'],
            'native_close_tick':run['native_close_tick'],'native_end':e,
            'native_crank_edge_count':int(e.split(',')[2]) if e else None,
            'native_end_or_fault_lines':marks,
            'applied':run['native_sensor_APPLIED'],'responses':run['dme31_status_observations'],
            'cpu_counter_windows':run['native_cpu_windows'],
            'full_local_capture_sha256':{name:sha((path/name).read_bytes()) for name in
                 ('fixed_boot_input.csv','native.log','native_wire.csv','diagnostic.csv','run.json')}}

def guarded(root):
    src = root/'input_copy'
    before = {name:sha((src/name).read_bytes()) for name in PINS}
    need(before==PINS,'INPUT_COPY_PIN')
    sys.path.insert(0, str(src))
    import engine_dme31_bridge as bridge
    bridge.install_probe()     # unchanged guard must actually block network
    scales = bridge.pins()
    # This adapter furnishes only two fixed crank timelines and identical
    # analog model samples. The R3 capture and the C++ worker are unmodified.
    class FixedInput(bridge.Plant):
        def __init__(self, _feedback, scenario):
            super().__init__(False, 'warm_start')   # unchanged STOPPED_BOOT loader
            self.rotates = scenario=='starts_rotating'
            need(scenario in ('held_zero','starts_rotating'),'LANE_NOT_FIXED')
            self.engine.to_vm_raw = lambda: dict(zip(bridge.SOURCE_KEYS, RAW.values()))
        def advance(self, i, t_request):
            rpm = ROTATING_RPM_MILLI if self.rotates and i>=ROTATE_AT_SLOT else 0
            before_rpm = self.tokens[-1]['model_rpm_after'] if self.tokens else 0
            row = {'slot':i, 'scheduled_model_input_tick':t_request-bridge.LEAD,
                   'plant_model_time_s':(i+1)/4, 'requested_phase':'FIXED_CRANK_ONLY_CONTROL',
                   'model_controls':{'throttle_percent':None,'load_percent':None,
                                     'intake_ambient_model_c':None,'starter':None},
                   'model_rpm_before':before_rpm,'model_rpm_after':rpm/1000,
                   'model_rpm_milli_to_crank':rpm,'phase_input_enabled':False,
                   'reference_phase_clock_fixture':False, 'model_test_bench_brake':None,
                   'raw_virtual_analog_inputs':dict(RAW), 'feedback':None,
                   'plant_estimates':dict.fromkeys(('ect_model_c','airflow_model_g_s','o2_sensor_model_v',
                                                   'injector_model_only_ms','fuel_cut_formula'))}
            self.tokens.append(row)
            return row
    bridge.Plant = FixedInput
    worker = root/'native_1_2_linux_worker'
    subprocess.run(['/usr/bin/g++','-O2','-std=c++17','-fwrapv',
                    str(src/'stock_405_model_host_bounded127.cpp'),'-o',str(worker)],
                   cwd=src,env=bridge.ENV,timeout=37,check=True)
    proof = src/'archived_wake_rows.json'
    ref = json.loads(proof.read_text(encoding='ascii'))
    runs = {}
    for name in ('held_zero','starts_rotating'):
        z=bridge.capture(root,name,worker,scales,name,False,False,N)
        path = root/name
        boot = (path/'fixed_boot_input.csv').read_text().splitlines()
        need([r for r in boot if ';BUS;' in r]==ref,'INDEPENDENT_DIGITAL_WAKE_PATTERN_MISMATCH')
        need([r for r in boot if ';STOPPED_BOOT;' in r]==['0;STOPPED_BOOT;0;1'],'NO_STOPPED_BOOT')
        need(not any('PHASE_CLOCK_REFERENCE' in r or ';HSI;' in r for r in boot),'PRE_INJECTED_CRANK')
        runs[name] = case_information(z,path)
        row = runs[name]
        print(json.dumps({'case':name,'status':row['outcome'],'id':(row['id'] or {}).get('id_ascii'),
                          'frame_count':len(row['responses']),'gap':row['first_gap'],
                          'native_end':row['native_end'],'closed':row['native_close_tick'],
                          'rpm_frames':[(r['slot'],r['payload_hex'],r['raw'],r['response_tick']) for r in row['responses']
                                        if r['job']=='STATUS_MOTORDREHZAHL']}),flush=True)
    a, b = runs['held_zero'], runs['starts_rotating']
    need((root/'held_zero'/'fixed_boot_input.csv').read_bytes()
         ==(root/'starts_rotating'/'fixed_boot_input.csv').read_bytes(),'BOOT_INPUTS_NOT_IDENTICAL')
    ready = False
    if a['outcome']==b['outcome']=='PASS':
        need(a['id']==b['id'] and a['id']['accepted_by_live_parser'],'SAME_NATIVE_PRE_CRANK_WITNESS')
        need(a['responses'][:ROTATE_AT_SLOT]==b['responses'][:ROTATE_AT_SLOT],
             'SAME_FRESH_PREFIX_BEFORE_CRANK')
        for i,(pa,pb) in enumerate(zip(a['applied'],b['applied'],strict=True)):
            need(pa['values']==pb['values']==RAW and not pa['phase_input_enabled']
                and not pb['phase_input_enabled'] and not pa['reference_phase_clock_fixture']
                and not pb['reference_phase_clock_fixture']
                and pa['scheduled_model_input_tick']==pb['scheduled_model_input_tick'],
                'MATCH_OTHER_INPUTS '+str(i))
            need(pa['rpm_milli']==pa['crank_model_halfslot_ticks']==0 and
                 pb['rpm_milli']==(ROTATING_RPM_MILLI if i>=ROTATE_AT_SLOT else 0)
                 and (pb['crank_model_halfslot_ticks']>0)==(i>=ROTATE_AT_SLOT), 'SEPARATE_CRANK_ONLY '+str(i))
        need(len(a['applied'])==len(a['responses'])==len(b['responses'])==N,'COMPLETE_BOTH_LANES')
        ra,rb=(list(r for r in w['responses'] if r['job']=='STATUS_MOTORDREHZAHL') for w in (a,b))
        need([(r['slot'],r['raw'],r['payload_hex']) for r in ra]==[(0,0,'0000'),(8,0,'0000')]
             and [(r['slot'],r['raw']) for r in rb]==[(0,0),(8,rb[1]['raw'])]
             and rb[1]['raw']>0,'NATIVE_ZERO_VS_ROTATING_RPM_REQUIRED')
        need(a['native_crank_edge_count']==0 and b['native_crank_edge_count']>0,'NATIVE_EDGE_CONTRAST')
        ready = True
    need({name:sha((src/name).read_bytes()) for name in PINS}==before,'INPUT_COPY_CHANGED')
    doc={'schema':'motronic.405.virtual-power-on-koeo.ab/1','result':'READY' if ready else 'FIRST_GAP',
         'scope':'FRESH_GUARDED_LINUX_STOCK_VIRTUAL_ONLY_NOT_WINDOWS_ELECTRICAL_OR_PHYSICAL',
         'source_archives':INPUTS,'input_file_sha256':before,'inputs_unchanged_after':True,
         'worker_sha256':sha(worker.read_bytes()), 'reproducer_sha256':sha(Path(__file__).read_bytes()),
         'guarded_offline':True,'batch_id':uuid.uuid4().hex, 'observations_per_lane_planned':N,
         'rotation_set_slot':ROTATE_AT_SLOT,'other_inputs':{'models_p23_high_no_phase_pulses':True,
           'fixed_adc_mux_raw10':RAW,'both_reset_once_by_initial_model_power_on':True,'identical_wake_tape':True},
         'inputs_distinct_from_dme_observations':True,
         'raw_rpm_proof_is_from_STATUS_not_input_or_absence_of_HSI':ready,'cases':runs}
    dump(root/'receipt.json',doc)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source_directory',type=Path)
    p.add_argument('fresh_output_directory',type=Path)
    arg=p.parse_args()
    files={}
    for key,(name,digest) in INPUTS.items():
        f=arg.source_directory/name
        need(sha(f.read_bytes())==digest,'ARCHIVE_PIN '+key)
        files[key]=f
    root=arg.fresh_output_directory.resolve()
    root.mkdir(mode=0o700,exist_ok=False)
    src=root/'input_copy'
    src.mkdir(mode=0o700)
    with zipfile.ZipFile(files['matrix']) as matrix, zipfile.ZipFile(files['studio_1_2']) as studio:
        for n,digest in PINS.items():
            b=(studio.read('native-source/'+n) if n.endswith('.cpp') else matrix.read('tools/r3/'+n))
            need(sha(b)==digest,'ZIP_MEMBER_PIN '+n)
            peer=('native-source/'+n if n.endswith('.inc') else 'runtime-win/'+n)
            if peer in studio.namelist():
                need(studio.read(peer)==b,'STUDIO_R3_COMMON_PIN '+n)
            (src/n).write_bytes(b)
            (src/n).chmod(0o400)
        ned = matrix.read('evidence/r1/warm_start/run.json')
        rr = json.loads(ned)['native_sensor_APPLIED'][0]['values']
        need(rr==RAW,'R3_WARM_START_ANALOG_SOURCE')
    with zipfile.ZipFile(files['independent_wake']) as z:
        text = z.read('captures/step_A1/input_tape.csv').decode('ascii')
        dump(src/'archived_wake_rows.json',[r for r in text.splitlines() if ';BUS;' in r])
    subprocess.run(['/usr/bin/python3',str(src/'guard_offline.py'),'/usr/bin/python3',
                    str(Path(__file__).resolve()),'--internal-guarded',str(root)],
                   cwd=root,timeout=110,check=True)
    need(all(sha(files[k].read_bytes())==v[1] for k,v in INPUTS.items()),'INPUT_ARCHIVE_CHANGED')

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--internal-guarded':
        guarded(Path(sys.argv[2]).resolve())
    else:
        main()
