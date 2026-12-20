"""Illustrative, isolated mean-value engine plant. No ECU/ROM/diagnostic interface.
All coefficients are hypothetical, not validated against BMW M50 measurements.
"""
from dataclasses import dataclass, asdict
import math

@dataclass(frozen=True)
class Params:
    displacement_m3: float = 0.002494  # BMW TIS geometry; other coefficients hypothetical
    inertia_kg_m2: float = 0.24
    manifold_tau_s: float = 0.18
    ambient_air_density_kg_m3: float = 1.18
    volumetric_efficiency: float = 0.75
    fuel_energy_j_kg: float = 43e6
    reference_air_fuel_ratio: float = 14.7
    illustrative_efficiency: float = 0.24
    thermal_capacity_j_k: float = 90000.0
    cooling_w_k: float = 95.0
    ambient_c: float = 20.0

@dataclass(frozen=True)
class Inputs:
    air_request: float = 0.20  # normalized manifold filling demand, not a real throttle calibration
    load_nm: float = 0.0
    starter_nm: float = 0.0
    combustion_enabled: bool = True

@dataclass(frozen=True)
class State:
    time_s: float = 0.0
    omega_rad_s: float = 0.0
    filling: float = 0.20
    coolant_c: float = 20.0
    angle_rad: float = 0.0
    @property
    def rpm(self): return self.omega_rad_s * 60/(2*math.pi)


def step(s: State, u: Inputs, dt: float, p: Params = Params()):
    positive = (p.displacement_m3, p.inertia_kg_m2, p.manifold_tau_s,
                p.ambient_air_density_kg_m3, p.volumetric_efficiency,
                p.fuel_energy_j_kg, p.reference_air_fuel_ratio, p.thermal_capacity_j_k)
    if not all(math.isfinite(x) and x > 0 for x in positive):
        raise ValueError('invalid positive model parameter')
    if not (math.isfinite(p.illustrative_efficiency) and 0 <= p.illustrative_efficiency <= 1
            and math.isfinite(p.cooling_w_k) and p.cooling_w_k >= 0
            and math.isfinite(p.ambient_c)):
        raise ValueError('invalid efficiency or thermal parameter')
    vals = [dt, u.air_request, u.load_nm, u.starter_nm, s.time_s, s.omega_rad_s, s.filling, s.coolant_c, s.angle_rad]
    if not all(math.isfinite(x) for x in vals) or not 0 < dt <= 0.02:
        raise ValueError('nonfinite values or step outside (0, 0.02] s')
    if not (0 <= u.air_request <= 1 and u.load_nm >= 0 and u.starter_nm >= 0 and s.omega_rad_s >= 0 and 0 <= s.filling <= 1):
        raise ValueError('out-of-domain input or state')
    if not isinstance(u.combustion_enabled, bool): raise ValueError('combustion_enabled must be bool')
    f = u.air_request + (s.filling-u.air_request)*math.exp(-dt/p.manifold_tau_s)
    w = s.omega_rad_s
    # Four-stroke mean-value throughput: one swept volume per two revolutions.
    air_per_rad = p.ambient_air_density_kg_m3*p.displacement_m3*p.volumetric_efficiency*f/(4*math.pi)
    air_kg_s = air_per_rad*w
    # Generic combustion availability at low speed; no actual ignition/injection control.
    availability = min(1.0, w/35.0) if u.combustion_enabled else 0.0
    combustion_nm = air_per_rad*p.fuel_energy_j_kg/p.reference_air_fuel_ratio*p.illustrative_efficiency*availability
    friction_nm = 8 + 0.07*w + 0.00065*w*w
    net_nm = combustion_nm+u.starter_nm-friction_nm-u.load_nm
    w1 = max(0., w+dt*net_nm/p.inertia_kg_m2)
    # Exact non-negative angle integral for the frozen acceleration used in this step.
    # Do not imply a physically accurate acceleration law.
    if w+dt*net_nm/p.inertia_kg_m2 < 0:
        moving_time = w/(-net_nm/p.inertia_kg_m2)
        avg_w = w*moving_time/(2*dt)
    else:
        avg_w = (w+w1)/2
    heat_w = 0.7*combustion_nm*avg_w + friction_nm*avg_w*0.4
    cooling_w = p.cooling_w_k*(s.coolant_c-p.ambient_c)
    temp = s.coolant_c+dt*(heat_w-cooling_w)/p.thermal_capacity_j_k
    next_s = State(s.time_s+dt,w1,f,temp,s.angle_rad+avg_w*dt)
    observed = dict(time_s=next_s.time_s, interval_start_s=s.time_s, interval_end_s=next_s.time_s, rpm=next_s.rpm, coolant_c=temp, filling=f,
        air_kg_s=air_kg_s, combustion_nm=combustion_nm, friction_nm=friction_nm, load_nm=u.load_nm,
        starter_nm=u.starter_nm, net_nm=net_nm, angle_rad=next_s.angle_rad)
    return next_s, observed
