"""Replay archived display rows; sensitivity is MODEL_ONLY, no ECU."""
import csv,json,math
from pathlib import Path
from physics import flow, P_ATM, VALVE_TAU
dt=.04
base=Path(__file__).parent
rows=list(csv.DictReader((base/'paired8-focus.csv').open()))
refs=json.loads((base/'paired8-receipt.json').read_text())
for ref in refs:
    pair=ref["pair"]
    aa=[[{k:float(s[k]) for k in ('slot','loadNm','modelRPM','HSO2','HSO3','areaMm2','inletKgHr','grossNm','netNm')} for s in rows if int(s['pair'])==pair and s['mode']==mode] for mode in ('live','frozen')]
    assert all(x['slot']==y['slot'] and x['loadNm']==y['loadNm'] for x,y in zip(*aa))
    b=[(x,y) for x,y in zip(*aa) if x['loadNm']==8]
    assert len(b)==50
    keys=('HSO2','areaMm2','inletKgHr','grossNm','netNm','modelRPM')
    first={k: next((round(dt*(i+1),2) for i,(x,y) in enumerate(b) if abs(x[k]-(b[0][0][k] if k=='HSO2' else y[k]))>1e-8), None) for k in keys}
    delta={k:sum(x[k]-y[k] for x,y in b)/50 for k in keys}
    d_mass=delta['inletKgHr']*1000*2/3600
    assert abs(d_mass-(ref['live']['intakeAirKg']-ref['frozen']['intakeAirKg'])*1000)<1e-10
    shaft=2*delta['netNm']/.20*60/(2*math.pi)
    assert abs(shaft-(b[-1][0]['modelRPM']-b[-1][1]['modelRPM']))<1e-8
    def fixture(tau, gain, windows=50):
        # Fixed exact recorded command, fixed assumed pressure and temperature;
        # no feedback and no flow→torque resimulation or measured calibration.
        a0=b[0][1]['areaMm2']; a=a0; g=0.
        for i in range(windows):
            prev=b[max(0,i-1)][0]
            target=a0+gain*((prev['HSO2']-prev['HSO3'])-(b[0][0]['HSO2']-b[0][0]['HSO3']))
            for _ in range(40):
                a+=(target-a)*(1-math.exp(-.001/tau))
                g+=flow(P_ATM,35000,253.15,(a-a0)*1e-6) # converted with 1 ms ×1000 g/kg
        return g
    f=fixture(VALVE_TAU,14)
    assert abs(f-d_mass)<1e-10
    assert abs(fixture(.08,7)-f/2)<1e-10 and abs(fixture(.08,28)-2*f)<1e-10
    assert fixture(.04,14)>f>fixture(.16,14)
    print(json.dumps(dict(pair=pair, first=first,deltas=delta,deltaIntakeG=d_mass,deltaCylinderG=1000*(ref['live']['cylinderAirKg']-ref['frozen']['cylinderAirKg']),fromShaftEqRPM=shaft,sensitivityG={'tau40ms':fixture(.04,14),'baseline':f,'tau160ms':fixture(.16,14),'gainHalf':fixture(.08,7),'gainDouble':fixture(.08,28)},earlySensitivityG={str(tau):fixture(tau,14,23) for tau in (.04,.08,.16)})))
