"""Closed-loop M50B25 (2.5L I6) engine physics model for Virtual ECU 405.

Computes crank RPM dynamics, manifold air/MAF flow, thermal ECT balance,
AFR/Lambda + narrowband O2 voltage, alternator/starter battery voltage,
and virtual ECU actuator outputs (IACV, Ti, spark advance, dwell, fuel cut).
"""
from dataclasses import dataclass
import json
from pathlib import Path

META = json.loads(Path(__file__).with_name('normal_dme31.json').read_text(encoding='utf-8'))
NTC = META['ntc']


def temp_to_mux_raw(temp_c: float) -> int:
    """Invert normal_dme31.json NTC lookup table to nearest 10-bit raw count."""
    target = round(temp_c)
    best_i, best_d = 300, 10**9
    for i, t in enumerate(NTC):
        d = abs(t - target)
        if d < best_d:
            best_d, best_i = d, i
    return best_i


def v_to_raw(val: float, a: float, b: float = 0.0) -> int:
    return max(0, min(1023, round((val - b) / a)))


@dataclass
class EngineState:
    rpm: float = 0.0
    ect_c: float = 20.0
    ambient_c: float = 20.0
    maf_gs: float = 0.0
    maf_v: float = 1.90
    tps_pct: float = 0.0
    tps_v: float = 0.0
    ubatt_v: float = 12.6
    o2_v: float = 0.45
    afr: float = 14.7
    iacv_pct: float = 75.0
    inj_ms: float = 0.0
    spark_deg: float = 10.0
    dwell_ms: float = 2.9
    load_pct: float = 0.0
    fuel_cut: bool = False
    fan_on: bool = False
    ignition_on: bool = True
    starter_on: bool = False
    running: bool = False
    # internal integrator states
    idle_i: float = 0.0
    o2_trim: float = 1.0
    time_s: float = 0.0


class M50B25Physics:
    """Semi-implicit Euler engine simulator (default dt=0.02 s)."""
    # Verified factory BMW M50B25 (non-VANOS, Bosch Motronic M3.1 405) specs
    DISPLACEMENT_L = 2.494          # 84 mm bore x 75 mm stroke
    BORE_MM = 84.0
    STROKE_MM = 75.0
    COMPRESSION = 10.0
    FIRING_ORDER = (1, 5, 3, 6, 2, 4)
    PEAK_POWER_PS = 192.0           # at 6000 RPM (Euro)
    PEAK_TORQUE_NM = 245.0          # at 4700 RPM (Euro non-VANOS)
    FUEL_PRESSURE_BAR = 3.5         # Bosch 0 280 160 504 / 597
    INJ_FLOW_3BAR_CCMIN = 176.1     # Bosch 0 280 150 415 (15.9 ohm)
    INJ_FLOW_35BAR_CCMIN = 190.2    # 176.1 * sqrt(3.5 / 3.0)
    INJ_DEADTIME_MS = 0.72          # nominal at 13.8V
    THERMOSTAT_C = 88.0             # OEM 11 53 7 511 580
    INERTIA_KGM2 = 0.22
    REV_LIMIT_RPM = 6500.0
    IDLE_WARM_RPM = 850.0
    IDLE_COLD_RPM = 1150.0

    def __init__(self, ambient_c: float = 20.0):
        self.s = EngineState(ect_c=ambient_c, ambient_c=ambient_c)

    def set_controls(self, *, tps_pct: float, load_pct: float = 0.0,
                     ignition_on: bool = True, starter_on: bool = False,
                     ambient_c: float | None = None):
        self.s.tps_pct = max(0.0, min(100.0, tps_pct))
        self.s.load_pct = max(0.0, min(100.0, load_pct))
        self.s.ignition_on = ignition_on
        self.s.starter_on = starter_on
        if ambient_c is not None:
            self.s.ambient_c = max(-30.0, min(50.0, ambient_c))

    def step(self, dt: float = 0.02) -> EngineState:
        s = self.s
        dt = max(0.001, min(0.1, dt))
        s.time_s += dt
        s.running = s.ignition_on and s.rpm > 350.0

        # 1. Idle target & fast Motronic M3.1 closed-loop IACV (ECU output)
        warm_f = max(0.0, min(1.0, (s.ect_c - 10.0) / 60.0))
        target_idle = self.IDLE_COLD_RPM * (1.0 - warm_f) + self.IDLE_WARM_RPM * warm_f
        base_iacv = 68.0 * (1.0 - warm_f) + 28.0 * warm_f
        idle_spark_kick = 0.0
        if s.running and s.tps_pct < 3.0:
            err = target_idle - s.rpm
            s.idle_i = max(-25.0, min(62.0, s.idle_i + err * 0.28 * dt))
            anti_stall = 35.0 if s.rpm < 680.0 else (16.0 if s.rpm < 760.0 else 0.0)
            s.iacv_pct = max(12.0, min(98.0, base_iacv + err * 0.14 + s.idle_i + anti_stall))
            # Real Motronic reacts instantly with spark advance before air fills plenum
            idle_spark_kick = max(-4.0, min(14.0, err * 0.045))
        else:
            s.iacv_pct = max(12.0, min(98.0, base_iacv + (12.0 if s.tps_pct > 25.0 else 0.0)))

        # 2. Airflow (MAF g/s) with realistic intake plenum lag (tau ~0.10 s)
        area = 0.24 * (s.iacv_pct / 100.0) + 0.76 * ((s.tps_pct / 100.0) ** 1.35)
        rpm_eff = max(s.rpm, 180.0 if s.starter_on else 0.0)
        ve = 0.72 + 0.16 * min(1.0, rpm_eff / 4200.0) - 0.06 * max(0.0, (rpm_eff - 5200.0) / 1300.0)
        maf_target = 0.0020 * rpm_eff * (0.06 + 0.94 * area) * ve * 16.0
        if s.running or s.starter_on:
            s.maf_gs += (maf_target - s.maf_gs) * min(1.0, dt * 10.0)
        else:
            s.maf_gs = 0.0
        s.maf_v = max(1.90, min(5.05, 1.90 + 0.215 * (s.maf_gs ** 0.515))) if s.maf_gs > 0 else 1.90
        s.tps_v = (s.tps_pct / 100.0) * 5.0

        # 3. Spark advance (ECU output) with fast idle stabilization kick & dwell
        s.spark_deg = max(4.0, min(40.0,
            9.0 + (s.rpm / 6500.0) * 24.0 - (s.tps_pct / 100.0) * 6.0 + (1.0 - warm_f) * 3.0 + idle_spark_kick))
        s.dwell_ms = max(1.8, min(4.8, 2.7 + (13.2 - s.ubatt_v) * 0.38))

        # 4. Fuel cut logic (deceleration & 6500 RPM rev limiter)
        decel_cut = s.running and s.tps_pct < 2.0 and s.rpm > 1800.0
        rev_cut = s.rpm >= self.REV_LIMIT_RPM
        s.fuel_cut = (not s.ignition_on) or decel_cut or rev_cut or (not s.running and not s.starter_on)

        # 5. Injection duration Ti (ms) & AFR / Lambda
        cold_enr = 1.0 + 0.42 * (1.0 - warm_f)
        wot_enr = 1.0 + (0.14 if s.tps_pct > 75.0 else 0.0)
        air_per_cyl = (s.maf_gs / max((rpm_eff / 120.0) * 6.0, 1.0)) if rpm_eff > 1 else 0.0
        if s.fuel_cut:
            s.inj_ms = 0.0
            s.afr = 22.0 if s.running else 14.7
        else:
            # Exact fuel mass per cylinder event (g) = air_per_cyl / target_afr_base
            fuel_gps_inj = (self.INJ_FLOW_35BAR_CCMIN * 0.745) / 60.0  # ~2.36 g/s @ 3.5 bar
            deadtime = self.INJ_DEADTIME_MS + (13.8 - s.ubatt_v) * 0.08
            base_afr = 14.7 / max(0.7, cold_enr * wot_enr * s.o2_trim)
            fuel_g_cyl = air_per_cyl / base_afr
            s.inj_ms = max(1.2, min(24.0, (fuel_g_cyl / fuel_gps_inj) * 1000.0 + deadtime))
            # Simulated actual AFR reacts to enrichments & trim
            target_afr = 14.7 / max(0.7, cold_enr * wot_enr * s.o2_trim)
            s.afr += (max(11.0, min(18.5, target_afr)) - s.afr) * min(1.0, dt * 6.0)

        # Closed-loop narrowband zirconia O2 regulation (Bosch Motronic M3.1 dithers ~0.6-1.8 Hz)
        import math
        closed_loop = s.running and not s.fuel_cut and s.ect_c > 50.0 and s.tps_pct < 75.0
        if s.fuel_cut:
            o2_target = 0.07
        elif closed_loop:
            # Oscillate AFR slightly around 14.7 so the narrowband sensor sweeps 0.12..0.86 V
            osc_hz = min(2.0, max(0.55, 0.55 + (s.rpm - 800.0) / 3000.0))
            dither_afr = 0.28 * math.sin(2.0 * math.pi * osc_hz * s.time_s)
            eff_afr = s.afr + dither_afr
            # Steep zirconia step curve centered at 14.7 AFR
            o2_target = 0.49 + 0.39 * math.tanh((14.7 - eff_afr) * 5.8)
            s.o2_trim = max(0.85, min(1.15, s.o2_trim + (0.45 - s.o2_v) * 0.04 * dt))
        elif s.tps_pct >= 75.0 and s.running:
            o2_target = 0.88  # Open-loop WOT rich
        elif s.running:
            # Cold open-loop warm-up: gently rich until ECT > 50 C
            o2_target = 0.72 if s.afr < 14.2 else 0.52
        else:
            o2_target = 0.45
        s.o2_v += (o2_target - s.o2_v) * min(1.0, dt * (12.0 if closed_loop or s.fuel_cut else 6.0))

        # 6. Crankshaft torque balance
        spark_eff = max(0.65, 1.0 - ((s.spark_deg - 24.0) / 45.0) ** 2) + (0.14 if (s.running and s.tps_pct < 3.0 and s.rpm < target_idle - 40.0) else 0.0)
        t_starter = 68.0 if (s.starter_on and s.rpm < 550.0) else 0.0
        t_comb = 0.0 if s.fuel_cut else min(245.0, (s.maf_gs * 5.2 + 8.5) * spark_eff)
        t_fric = 8.0 + 0.016 * s.rpm
        t_load = (s.load_pct / 100.0) * (18.0 if s.load_pct <= 50.0 else 58.0 + (s.load_pct - 50.0) * 1.55) * min(1.0, (s.rpm / 900.0) ** 1.2)
        omega = s.rpm * (2.0 * 3.14159265 / 60.0)
        omega += ((t_starter + t_comb - t_fric - t_load) / self.INERTIA_KGM2) * dt
        s.rpm = max(0.0, min(6800.0, omega * (60.0 / (2.0 * 3.14159265))))

        # 7. Thermal balance (ECT °C) + radiator fan hysteresis (92..97 °C)
        if s.ect_c >= 97.0:
            s.fan_on = True
        elif s.ect_c <= 91.0:
            s.fan_on = False
        heat_in = 0.0 if not s.running else (0.18 + s.maf_gs * 0.018) * (0.6 if s.fuel_cut else 1.0)
        tstat = 1.0 if s.ect_c >= self.THERMOSTAT_C else (0.35 if s.ect_c < self.THERMOSTAT_C - 6.0 else 0.35 + 0.65 * (s.ect_c - (self.THERMOSTAT_C - 6.0)) / 6.0)
        cool_coeff = (0.028 if s.fan_on else 0.0085) * tstat
        s.ect_c += (heat_in - cool_coeff * (s.ect_c - s.ambient_c)) * dt
        s.ect_c = max(s.ambient_c, min(122.0, s.ect_c))

        # 8. Electrical system (battery sag on starter, alternator above 650 RPM)
        if s.starter_on and s.rpm < 450.0:
            v_target = 10.1
        elif s.rpm > 650.0:
            v_target = 14.0 - (0.35 if s.fan_on else 0.0)
        else:
            v_target = 12.6
        s.ubatt_v += (v_target - s.ubatt_v) * min(1.0, dt * 8.0)

        return s

    def to_vm_raw(self) -> dict:
        """Convert current physics state to 10-bit ADC/MUX raw values for ecu.cpp."""
        s = self.s
        return dict(
            speed_pct=max(80, min(140, round((s.rpm / 1320.0) * 100))),
            mux1_raw=temp_to_mux_raw(s.ect_c),
            adc0_maf=v_to_raw(s.maf_v, 0.003175, 1.899),
            adc2_tps=v_to_raw(s.tps_v, 0.005, 0.0),
            adc3_ubatt=v_to_raw(s.ubatt_v, 0.017025, 0.0),
            adc6_o2=v_to_raw(s.o2_v, 0.00125, 0.0),
            mux0_iat=temp_to_mux_raw(s.ambient_c),
        )


if __name__ == '__main__':
    eng = M50B25Physics(ambient_c=20.0)
    # 1. Cold start cranking (1.5 s)
    eng.set_controls(tps_pct=0.0, ignition_on=True, starter_on=True)
    for _ in range(75):
        eng.step(0.02)
    print(f'1. Crank 1.5s: RPM={eng.s.rpm:.0f} UBATT={eng.s.ubatt_v:.2f}V ECT={eng.s.ect_c:.1f}C IACV={eng.s.iacv_pct:.1f}%')
    # 2. Release starter -> settle at idle (8 s)
    eng.set_controls(tps_pct=0.0, ignition_on=True, starter_on=False)
    for _ in range(400):
        eng.step(0.02)
    print(f'2. Idle 8s:    RPM={eng.s.rpm:.0f} UBATT={eng.s.ubatt_v:.2f}V MAF={eng.s.maf_gs:.1f}g/s AFR={eng.s.afr:.1f} O2={eng.s.o2_v:.2f}V Ti={eng.s.inj_ms:.2f}ms')
    # 3. WOT acceleration (3 s)
    eng.set_controls(tps_pct=100.0, load_pct=30.0, ignition_on=True, starter_on=False)
    for _ in range(150):
        eng.step(0.02)
    print(f'3. WOT 3s:     RPM={eng.s.rpm:.0f} MAF={eng.s.maf_gs:.1f}g/s ZW={eng.s.spark_deg:.1f}deg Ti={eng.s.inj_ms:.2f}ms CUT={eng.s.fuel_cut}')
    # 4. Decel fuel cut (0.2 s)
    eng.set_controls(tps_pct=0.0, load_pct=0.0, ignition_on=True, starter_on=False)
    for _ in range(10):
        eng.step(0.02)
    print(f'4. Decel cut:  RPM={eng.s.rpm:.0f} Ti={eng.s.inj_ms:.2f}ms O2={eng.s.o2_v:.2f}V CUT={eng.s.fuel_cut}')
    print('VM raw mapping:', eng.to_vm_raw())
