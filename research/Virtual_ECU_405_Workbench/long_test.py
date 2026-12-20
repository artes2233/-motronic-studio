"""Long 60-second closed-loop test: M50B25Physics <-> real 80C196KB (7951.bin)."""
import json, os, subprocess
from pathlib import Path
from engine_physics import M50B25Physics

ROOT = Path(__file__).resolve().parent
HZ = 8_000_000
STEP_S = 0.10
STEPS = 600  # 60 seconds total


def regime_for(t: float):
    if t < 2.0:
        return '1_cold_crank', dict(tps_pct=0.0, load_pct=0.0, ignition_on=True, starter_on=True)
    if t < 8.0:
        return '2_cold_idle', dict(tps_pct=0.0, load_pct=0.0, ignition_on=True, starter_on=False)
    if t < 12.0:
        return '3_warm_idle_0%', dict(tps_pct=0.0, load_pct=0.0, ignition_on=True, starter_on=False)
    if t < 16.0:
        return '4_warm_idle_load30', dict(tps_pct=0.0, load_pct=30.0, ignition_on=True, starter_on=False)
    if t < 20.0:
        return '5_warm_idle_load50', dict(tps_pct=0.0, load_pct=50.0, ignition_on=True, starter_on=False)
    if t < 32.0:
        return '6_city_cruise', dict(tps_pct=16.0, load_pct=25.0, ignition_on=True, starter_on=False)
    if t < 42.0:
        return '7_wot_accel', dict(tps_pct=100.0, load_pct=30.0, ignition_on=True, starter_on=False)
    if t < 50.0:
        return '8_decel_cut', dict(tps_pct=0.0, load_pct=0.0, ignition_on=True, starter_on=False)
    return '9_recovery_idle', dict(tps_pct=0.0, load_pct=0.0, ignition_on=True, starter_on=False)


def main():
    exe = ROOT / ('ecu_live.exe' if os.name == 'nt' else 'ecu_live')
    eng = M50B25Physics(ambient_c=20.0)
    proc = subprocess.Popen(
        [str(exe), str(ROOT / '7951.bin'), str(ROOT / 'mask.bin')],
        cwd=ROOT, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    )
    rows = []
    by_reg = {}
    warmed = False
    try:
        ready = json.loads(proc.stdout.readline())
        assert ready.get('ready') == 1
        tick_step = round(STEP_S * HZ)
        for i in range(STEPS):
            t = i * STEP_S
            if t >= 8.0 and not warmed:
                eng.s.ect_c = 88.0
                warmed = True
            reg, ctrl = regime_for(t)
            eng.set_controls(**ctrl)
            for _ in range(5):
                eng.step(0.02)
            raw = eng.to_vm_raw()
            cmd = f"STEP {tick_step} {eng.s.rpm:.2f} {raw['adc0_maf']} {raw['adc2_tps']} {raw['adc3_ubatt']} {raw['mux1_raw']} {raw['adc6_o2']} {raw['mux0_iat']}\n"
            proc.stdin.write(cmd)
            proc.stdin.flush()
            hw = json.loads(proc.stdout.readline())
            rec = dict(
                t_s=round(t + STEP_S, 2),
                regime=reg,
                phys_rpm=round(eng.s.rpm),
                ect_c=round(eng.s.ect_c, 1),
                tps_pct=round(eng.s.tps_pct, 1),
                o2_v=round(eng.s.o2_v, 2),
                maf_v=round(eng.s.maf_v, 2),
                ecu_cd=hw['cd'],
                ecu_rpm=hw['cd'] * 40,
                ecu_ae=hw['ae'],
                ecu_d2=hw['d2'],
                ecu_44de=hw['r44de'],
                ecu_44e2=hw['r44e2'],
                ecu_4114=hw['r4114'],
                ecu_455a=hw['r455a'],
                ecu_44d8=hw['r44d8'],
                ecu_c1_b0=hw['c1'] & 1,
                ecu_b6=hw['b6'],
                ecu_cf=hw['cf'],
                hso=hw['hso_events'],
                cam=hw['cam_peak'],
                resets=hw['resets'],
                fault=hw['fault'],
            )
            rows.append(rec)
            by_reg.setdefault(reg, []).append(rec)
        proc.stdin.write("QUIT\n")
        proc.stdin.flush()
        proc.wait(timeout=5)
    finally:
        if proc.poll() is None:
            proc.kill()

    out = ROOT / 'evidence' / 'long_test_60s.json'
    out.write_text(json.dumps(rows, indent=2), encoding='utf-8')
    faults = sum(1 for r in rows if r['fault'])
    resets = rows[-1]['resets'] - rows[0]['resets']
    print(f"DONE: {len(rows)} steps ({STEPS * STEP_S:.1f}s) | faults={faults} | resets_delta={resets} | saved={out.name}")
    print(f"{'Regime':<20} {'physRPM':>11} {'ecuRPM':>11} {'O2 V':>11} {'44DE':>13} {'44E2':>13} {'4114':>9} {'455A':>9} {'44D8':>11} {'C1.0':>5} {'HSO':>8}")
    for reg, arr in by_reg.items():
        rng = lambda k: f"{min(x[k] for x in arr)}..{max(x[k] for x in arr)}"
        c1s = ''.join(str(x) for x in sorted(set(r['ecu_c1_b0'] for r in arr)))
        print(f"{reg:<20} {rng('phys_rpm'):>11} {rng('ecu_rpm'):>11} {rng('o2_v'):>11} {rng('ecu_44de'):>13} {rng('ecu_44e2'):>13} {rng('ecu_4114'):>9} {rng('ecu_455a'):>9} {rng('ecu_44d8'):>11} {c1s:>5} {rng('hso'):>8}")


if __name__ == '__main__':
    main()
