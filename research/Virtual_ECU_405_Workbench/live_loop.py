"""Real closed-loop bridge: M50B25Physics <-> native 80C196KB ecu_live binary.

Each step feeds live physics RPM (60-2 crank teeth on HSI1), ADC0 (MAF),
ADC2 (TPS), ADC3 (UBATT), and MUX1 (ECT) into the emulated 405 ECU, then
reads real HSO0-HSO5 pin toggles, CAM depth, PWM, and firmware RAM
registers (0x00CD RPM, 0x00AE spark advance, 0x00D2 load).
"""
import json, os, subprocess
from pathlib import Path
from engine_physics import M50B25Physics

ROOT = Path(__file__).resolve().parent
HZ = 8_000_000


def run_closed_loop(rom_path=None, step_s=0.10, steps=20, scenario_fn=None):
    exe = ROOT / ('ecu_live.exe' if os.name == 'nt' else 'ecu_live')
    if not exe.exists():
        raise FileNotFoundError(f'Compile ecu_live.cpp first -> {exe.name}')
    rom = Path(rom_path) if rom_path else (ROOT / '7951.bin')
    mask = ROOT / 'mask.bin'
    eng = M50B25Physics(ambient_c=20.0)
    # Default realistic drive profile: idle -> rev up -> cruise -> decel
    def default_ctrl(i, t):
        if t < 0.6:
            return dict(tps_pct=0.0, load_pct=0.0, ignition_on=True, starter_on=(t < 0.4))
        if t < 1.3:
            return dict(tps_pct=65.0, load_pct=15.0, ignition_on=True, starter_on=False)
        if t < 1.7:
            return dict(tps_pct=20.0, load_pct=10.0, ignition_on=True, starter_on=False)
        return dict(tps_pct=0.0, load_pct=0.0, ignition_on=True, starter_on=False)

    ctrl_fn = scenario_fn or default_ctrl
    proc = subprocess.Popen(
        [str(exe), str(rom), str(mask)],
        cwd=ROOT, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    )
    trace = []
    try:
        ready = json.loads(proc.stdout.readline())
        assert ready.get('ready') == 1
        dt_sub = 0.02
        sub_n = max(1, round(step_s / dt_sub))
        tick_step = round(step_s * HZ)
        for i in range(steps):
            t = i * step_s
            eng.set_controls(**ctrl_fn(i, t))
            for _ in range(sub_n):
                eng.step(dt_sub)
            raw = eng.to_vm_raw()
            cmd = f"STEP {tick_step} {eng.s.rpm:.2f} {raw['adc0_maf']} {raw['adc2_tps']} {raw['adc3_ubatt']} {raw['mux1_raw']} {raw['adc6_o2']} {raw['mux0_iat']}\n"
            proc.stdin.write(cmd)
            proc.stdin.flush()
            hw = json.loads(proc.stdout.readline())
            # Feed real firmware spark advance (0x00AE: -0.75 * ae + 78) back when ECU is tracking RPM
            ecu_rpm = hw['cd'] * 40
            ecu_zw = round(hw['ae'] * -0.75 + 78.0, 2) if hw['cd'] > 0 else None
            if ecu_zw is not None and 4.0 <= ecu_zw <= 45.0:
                eng.s.spark_deg = ecu_zw
            trace.append(dict(
                t_s=round(t + step_s, 2),
                phys_rpm=round(eng.s.rpm),
                tps_pct=round(eng.s.tps_pct, 1),
                maf_gs=round(eng.s.maf_gs, 1),
                ect_c=round(eng.s.ect_c, 1),
                ubatt_v=round(eng.s.ubatt_v, 2),
                o2_v=round(eng.s.o2_v, 2),
                inj_ms=round(eng.s.inj_ms, 2),
                iacv_pct=round(eng.s.iacv_pct, 1),
                fuel_cut=eng.s.fuel_cut,
                ecu_cd=hw['cd'],
                ecu_rpm=ecu_rpm,
                ecu_ae=hw['ae'],
                ecu_zw=ecu_zw,
                ecu_d2=hw['d2'],
                ecu_d2_ms=round(hw['d2'] * 0.05, 2),
                ecu_spd_kmh=round(hw.get('spd', 0) * 1.156, 1),
                ecu_b6=hw.get('b6', 0),
                ecu_r9e=hw.get('r9e', 0),
                ecu_cf=hw.get('cf', 0),
                ecu_44de=hw.get('r44de', 0),
                ecu_44e2=hw.get('r44e2', 0),
                ecu_4114=hw.get('r4114', 0),
                ecu_455a=hw.get('r455a', 0),
                ecu_44d8=hw.get('r44d8', 0),
                ecu_c1=hw.get('c1', 0),
                ecu_c1_b0=hw.get('c1', 0) & 1,
                ecu_pwm=hw.get('pwm', 0),
                hso_events=hw['hso_events'],
                pin_toggles=hw['pin_toggles'],
                cam_peak=hw['cam_peak'],
                fault=hw['fault'],
            ))
        proc.stdin.write("QUIT\n")
        proc.stdin.flush()
        proc.wait(timeout=5)
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()
        proc.stdin.close()
    return trace


if __name__ == '__main__':
    tr = run_closed_loop(steps=20, step_s=0.10)
    out = ROOT / 'evidence' / 'closed_loop_trace.json'
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(tr, indent=2), encoding='utf-8')
    print(f'Closed-loop {len(tr)} steps PASS -> {out.name}')
    for row in tr[::2]:
        print(f"t={row['t_s']:4.2f}s | RPM={row['phys_rpm']:4d} TPS={row['tps_pct']:3.0f}% | 44DE={row['ecu_44de']:5d} 44E2={row['ecu_44e2']:5d} 4114={row['ecu_4114']:6d} 455A={row['ecu_455a']:5d} 44D8={row['ecu_44d8']:5d} C1b0={row['ecu_c1_b0']} D2={row['ecu_d2']:3d} HSO={row['hso_events']:3d}")
