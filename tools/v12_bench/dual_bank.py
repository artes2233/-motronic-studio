"""Independent M70/S70 mechanical MODEL_ONLY coordination contract.

No ECU electrical interface or authorization logic. Model work cannot enter
the native qualification path. Values are illustrative, not BMW calibration.
"""
from dataclasses import dataclass, asdict
from eml_contract import native_inventory
from eml_sensor_model import Excitation, snapshot as eml_sensor_snapshot
from crank_reference import Motion, validate_phases, validate_availability, snapshot as crank_snapshot
from math import exp, isfinite, pi
from enum import Enum

BANKS = ((1,2,3,4,5,6), (7,8,9,10,11,12))
INJECTOR_GROUPS = (((1,3,5),(2,4,6)), ((7,9,11),(8,10,12)))
PHASE_ORDER = (1,7,5,11,3,9,6,12,2,8,4,10)
CYLINDER_ID = (6,12)  # identification pickups are on their spark leads
LHV_J_PER_KG = 43e6
RPM_PER_RAD_S = 30 / pi

class Mode(Enum):
    MODEL_ONLY = "MODEL_ONLY"
    NATIVE_BLOCKED = "NATIVE_BLOCKED"

@dataclass(frozen=True)
class Profile:
    name: str
    displacement_m3: float
    inertia_kg_m2: float  # illustrative
    friction_base_nm: float
    viscous_friction_nm_per_rad_s: float

PROFILES = {
    "M70B50": Profile("M70B50", 0.004988, .35, 20., .13),
    "S70B56": Profile("S70B56", 0.005576, .38, 22., .14),
}

def bounded(x, lo, hi, name):
    if not isfinite(x) or not lo <= x <= hi:
        raise ValueError(name)
    return x

def clamp(x, lo, hi):
    return min(hi, max(lo, x))

@dataclass(frozen=True)
class Controls:
    pedal: float = 0.0
    starter_nm: float = 0.0
    brake_nm: float = 0.0
    coolant_c: float = 85.0
    intake_c: float = 25.0
    voltage_v: float = 13.8
    # Independent model-only flow restrictions, e.g. intake imbalance.
    intake_factor: tuple[float,float] = (1.0,1.0)
    # Detached external sensor circuit stimuli; separate from voltage_v battery.
    sensor_rails: tuple[Excitation,Excitation,Excitation] = (Excitation(),Excitation(),Excitation())
    # Per-bank reference pickup availability for the detached MODEL_ONLY trace.
    # Does not decide ECU combustion or protection behaviour.
    crank_pickup_available: tuple[bool,bool] = (True,True)
    def validate(self):
        validate_availability(self.crank_pickup_available)
        if len(self.sensor_rails)!=3 or any(not isinstance(r,Excitation) for r in self.sensor_rails):
            raise ValueError("three external sensor excitations")
        bounded(self.pedal, 0,1,"pedal")
        bounded(self.starter_nm, 0,150,"starter")
        bounded(self.brake_nm, 0,450,"brake")
        bounded(self.coolant_c,-40,130,"coolant")
        bounded(self.intake_c,-40,90,"intake")
        bounded(self.voltage_v,8,17,"voltage")
        if len(self.intake_factor)!=2: raise ValueError("two intake factors")
        for x in self.intake_factor: bounded(x,.2,1.0,"intake factor")

@dataclass(frozen=True)
class Sensors:
    run_id: str
    seq: int
    bank: int
    cylinders: tuple[int,...]
    injection_groups: tuple[tuple[int,...],...]
    crank_deg: float
    crank_rpm: float
    throttle_fraction: float  # model opening, not voltage or physical angle
    airflow_kg_s: float
    air_charge_kg_per_cylinder: float
    coolant_c: float
    intake_c: float
    voltage_v: float
    source: str = "MODEL_SENSORS"

@dataclass(frozen=True)
class CylinderWork:
    cylinder: int
    fuel_kg: float
    spark: bool

@dataclass(frozen=True)
class BankReply:
    run_id: str
    seq: int
    bank: int
    outputs: tuple[CylinderWork,...]
    source: str = "MODEL_FIXTURE"

def fixture_reply(s: Sensors, enabled: bool=True):
    """Only for explicit model scenarios. Not an ECU diagnostic response."""
    fuel = s.air_charge_kg_per_cylinder/14.7 if enabled else 0.
    return BankReply(s.run_id,s.seq,s.bank,tuple(
        CylinderWork(c,fuel,enabled and fuel>0.) for c in s.cylinders))

class Shaft:
    """Single mechanical state, shared by both banks."""
    def __init__(self):
        self.omega = 0.
        self.angle_deg = 0.
    def advance(self, dt, profile, work_nm, starter_nm, brake_nm):
        old_angle=self.angle_deg
        friction = profile.friction_base_nm + profile.viscous_friction_nm_per_rad_s*self.omega
        # Illustrative starter characteristic, not calibrated vehicle data.
        # The external starter cannot continue contributing at running RPM.
        starter_effective=starter_nm*clamp(1.-self.omega*RPM_PER_RAD_S/450.,0.,1.)
        total=work_nm+starter_effective-friction-brake_nm
        prev=self.omega
        # Same torque integration, but integrate only up to zero speed when the
        # brake stops the shaft within a step. This avoids phantom teeth.
        self.motion=Motion(old_angle,prev*180/pi,total/profile.inertia_kg_m2*180/pi,dt)
        self.omega=self.motion.end_dps*pi/180
        self.angle_deg=self.motion.end_deg
        # Absolute mathematical TDC opportunities: not observed spark output.
        first=int(old_angle//60)+1
        last=int(self.angle_deg//60)
        return tuple((n*60,PHASE_ORDER[n%12]) for n in range(first,last+1))

class EmlModel:
    """Illustrative throttle coordination only, not OEM EML software or wiring."""
    def __init__(self, balancing=True):
        self.throttle=[0.04,0.04]
        self.trim=0.
        self.balancing=balancing
        self.flow=[0.,0.]
    def advance(self, dt, pedal):
        demand=.04+.80*pedal
        total=sum(self.flow)
        # Model-only proportional-integral balance with explicit saturation.
        if self.balancing and total>1e-8:
            imbalance=(self.flow[0]-self.flow[1])/total
            self.trim=clamp(self.trim+.4*imbalance*dt,-.18,.18)
        else:
            self.trim=0.
        target=(clamp(demand-self.trim,0.,1.),clamp(demand+self.trim,0.,1.))
        alpha=1.-exp(-dt/.12)
        for i in range(2):
            self.throttle[i]+=(target[i]-self.throttle[i])*alpha

class Bench:
    def __init__(self, profile, mode: Mode, run_id: str, *, balancing=True, wheel_phase_deg=None):
        if profile not in PROFILES: raise ValueError("unsupported mechanical profile")
        if mode not in (Mode.MODEL_ONLY,Mode.NATIVE_BLOCKED): raise ValueError("mode")
        if not isinstance(run_id,str) or not run_id: raise ValueError("run identity")
        validate_phases(wheel_phase_deg)
        self.wheel_phase_deg=wheel_phase_deg
        self.elapsed_s=0.
        self.profile=PROFILES[profile]
        self.mode=mode
        self.run_id=run_id
        self.seq=0
        self.shaft=Shaft()
        self.eml=EmlModel(balancing)
        self.closed=False
    def close(self):
        self.closed=True
    def _sensors(self, ctrl):
        # Ideal-gas density at 101.325 kPa; volumetric efficiency and
        # throttle-flow relation are deliberately generic, not measured.
        density=101325/(287.05*(ctrl.intake_c+273.15))
        rpm=self.shaft.omega*RPM_PER_RAD_S
        for i in range(2):
            charge=(self.profile.displacement_m3/12)*density*.84*self.eml.throttle[i]*ctrl.intake_factor[i]
            mass_flow=charge*6*rpm/120.
            self.eml.flow[i]=mass_flow
            yield Sensors(self.run_id,self.seq,i+1,BANKS[i],INJECTOR_GROUPS[i],
                self.shaft.angle_deg,rpm,self.eml.throttle[i],mass_flow,
                charge if rpm>0 else 0.,ctrl.coolant_c,ctrl.intake_c,ctrl.voltage_v)
    @staticmethod
    def _validate_reply(s, r):
        if r is None: return None
        if (not isinstance(r,BankReply) or r.source!="MODEL_FIXTURE" or
            (r.run_id,r.seq,r.bank)!=(s.run_id,s.seq,s.bank)):
            return None
        if (not isinstance(r.outputs,tuple) or any(not isinstance(x,CylinderWork) for x in r.outputs) or
            tuple(x.cylinder for x in r.outputs)!=s.cylinders): return None
        for x in r.outputs:
            if not isfinite(x.fuel_kg) or not 0<=x.fuel_kg<=.0002 or type(x.spark) is not bool:
                return None
        return r
    def step(self, dt: float, ctrl: Controls, provider=None):
        if self.closed: raise RuntimeError("closed session")
        bounded(dt,.0001,.02,"dt")
        ctrl.validate()
        self.seq+=1
        # In the native-blocked mode, neither throttle model nor fixture
        # claims to be an authenticated DME or EML output.
        if self.mode is Mode.MODEL_ONLY:
            self.eml.advance(dt,ctrl.pedal)
        sensors=tuple(self._sensors(ctrl))
        replies=tuple(self._validate_reply(s,provider(s)) if
                      self.mode is Mode.MODEL_ONLY and provider is not None
                      else None for s in sensors)
        bank_torque=[]
        cyl=[]
        for s,r in zip(sensors,replies):
            out=() if r is None else r.outputs
            bank=[]
            for i,c in enumerate(s.cylinders):
                x=out[i] if out else None
                fuel=0. if x is None else x.fuel_kg
                # Oxygen-limited, illustrative mean shaft work over 720°.
                burn=min(fuel,s.air_charge_kg_per_cylinder/14.7) if x and x.spark else 0.
                torque=burn*LHV_J_PER_KG*.27/(4*pi)
                bank.append(torque)
                cyl.append({"cylinder":c,"bank":s.bank,"source":"MODEL_FIXTURE" if x else "UNAVAILABLE",
                            "fuel_kg":fuel if x else None,
                            "spark":x.spark if x else None,"model_torque_nm":torque})
            bank_torque.append(sum(bank))
        events=self.shaft.advance(dt,self.profile,sum(bank_torque),ctrl.starter_nm,ctrl.brake_nm)
        crank_reference=crank_snapshot(self.profile.name,self.run_id,self.seq,self.shaft.motion,self.elapsed_s,
            phases=self.wheel_phase_deg,available=ctrl.crank_pickup_available,
            native_blocked=self.mode is Mode.NATIVE_BLOCKED)
        self.elapsed_s+=dt
        # Phase opportunities do not imply sparks, and cylinder ID references derive only
        # from fixture ignition; no physical pin or waveform is synthesized.
        by_cylinder={x["cylinder"]:x for x in cyl}
        refs=[{"crank_deg":angle,"cylinder":c,"source":"MODEL_FIXTURE_REFERENCE"}
              for angle,c in events if c in CYLINDER_ID and by_cylinder[c]["spark"] is True]
        contributing=sum(v>0 for v in bank_torque)
        if self.mode is Mode.NATIVE_BLOCKED:
            state="NATIVE_ENGINE_NOT_RUN"
        elif contributing==2:
            state="MODEL_TWO_BANK_WORK"
        elif contributing==1:
            state="MODEL_ONE_BANK_WORK"
        elif ctrl.starter_nm>0 and self.shaft.omega>0:
            state="MODEL_MOTORING"
        else:
            state="MODEL_NO_COMBUSTION"
        return {"run_id":self.run_id,"seq":self.seq,"profile":self.profile.name,
                "mode":self.mode.value,"engine_state":state,"native_engine":"NOT_RUN",
                "eml_status":"MODEL_ONLY" if self.mode is Mode.MODEL_ONLY else "UNAVAILABLE",
                "eml_balance_basis":"MODEL_AIRFLOW_PROXY_NOT_FACTORY_TI" if self.mode is Mode.MODEL_ONLY else "UNAVAILABLE",
                "eml_connector":[asdict(role) for role in native_inventory()],
                "eml_external_sensor_model":eml_sensor_snapshot(self.profile.name,ctrl.pedal,
                    tuple(s.throttle_fraction for s in sensors),
                    native_blocked=self.mode is Mode.NATIVE_BLOCKED,rails=ctrl.sensor_rails),
                "crank_reference_model":crank_reference,
                "rpm":self.shaft.omega*RPM_PER_RAD_S,
                "crank_deg":self.shaft.angle_deg,"sensors":sensors,
                "banks":[{"bank":i+1,"source":"MODEL_FIXTURE" if r else "UNAVAILABLE",
                           "torque_nm":t} for i,(r,t) in enumerate(zip(replies,bank_torque))],
                "cylinder_outputs":cyl,"phase_events":events,"model_phase_references":refs}
