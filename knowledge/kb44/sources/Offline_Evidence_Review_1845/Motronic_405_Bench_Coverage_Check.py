#!/usr/bin/env python3
"""Motronic 405: inspect saved ZIP evidence only. No extraction or execution."""
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

# Library IDs and digests from the project passport; filenames only aid lookup.
PINS = {
 "batch": ("Motronic_405_Virtual_Engine_Bench_v1.zip","d11b96cbc2e2659720b7ac1aee0a4ba4c6e2e5ec7e9fea2e169127f889096286","187b42d001e08191a26a12badbb8eb26"),
 "runtime": ("Motronic_405_Runtime_ADC_Virtual_Bench.zip","6fdb3007c0cf7f3a7a985df1bd8653657c7280173f242181df07027eccd31b33","cdb19a3e620c81918313685f58680d19"),
 "mux": ("Motronic_405_Independent_MUX_Temperature_VM.zip","1e3168bb1fc39e7bcdb1e33e6647b902a5610377a8835420dbcbd61a52ef48fc","cb8e611f16808191a4ab2cf7f423aeb5"),
 "warm": ("Motronic_405_Warm_Idle_Virtual_Bench.zip","862e8201eaa59e5e9d4bffd6c1abac8b5fe829e204cca52bb3aa12e8f3172f95","8f378c180f90819197b702d6950ef1b5"),
 "phase": ("Motronic_405_Warm_Phase_Native_VM.zip","ac24cc45b1978ba0ffee7049751955e4a87291c671c1b22727fdf01292e74e19","ad6016991cdc8191a7a864fe7f50eeba"),
 "fuel62": ("Motronic_405_Fuel62_D9_Native.zip","74b885076a2bcf0f13eff011dcc4a28294c5f8a625ca401c5644e7a61b04de93","eda7773d2c488191b35fff56e6451ba9"),
 "diag": ("Motronic_405_Variable_Speed_Native_Diagnostics.zip","30f57ee14498411d2411fb259e01fe281a0286aa8ec00d19a07b2f58b391bc5a","7d35b19fcdc0819182b59dcd7fe49c7e"),
 "dtc": ("Motronic_405_DOT51_Native_DTC_Lifecycle.zip","8683c731ddb2bdc6288a9c9b57294fccc9383a5323c783596ce69661cd291fe3","8bea95b6201c8191881592ad9b0e6b0a"),
 "viewer": ("Motronic_405_P01_Evidence59.zip","8a6c3194db7049bf0cc19f826d02dec1c6941bced85bf78729a57baf3c2a5c93","b62f9494ba4481919b1321f07f5d4a94"),
 "ui": ("Motronic_405_Local_Bench_All_In_One_MUX.zip","b9cdcc2b71e9a3f0aec90cca6efeefdce1848d4dd6cd28155e0e78b1c3987be6","3db9da9307308191b1f6f5507ffbce3e"),
}

def verify(ok, message):
    if not ok:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def csv_rows(z, name, sep=";"):
    return list(csv.DictReader(z.read(name).decode("utf-8").splitlines(), delimiter=sep))

def ordered(x):
    return sorted(set(x))

def stock_fixture(z, p):
    first = z.read(p+"summary.txt").decode().splitlines()[0]
    s = dict(x.split("=",1) for x in first.split() if "=" in x)
    verify(s["status"]=="complete" and s["ROM_check"]=="PASS" and all(s[k]=="0" for k in
           ("resets","watchdog","HSI_lost","HSO_overwrite","overruns","collisions")), p+" failed stock/health")
    adc = csv_rows(z,p+"adc_conversions.csv")
    verify(all(0<=int(r["raw10"])<=1023 for r in adc),p+" ADC code")
    trace = csv_rows(z,p+"trace.csv")
    speed = csv_rows(z,p+"speed.csv")
    verify(len(speed)>30 and len(trace)>200,p+" incomplete traces")
    exchanges = csv_rows(z,p+"exchange.csv")
    verify(len(exchanges)==int(s["board_frames"]),p+" board frame count")
    return s,adc,trace,speed,exchanges

def get_temps(z,p):
    ns = csv_rows(z,p+"temperature_consumers.csv")
    return {r["address"]:int(r["raw"]) for r in ns}

def events(z,name,kind=None):
    rr = [line.split(";") for line in z.read(name).decode().splitlines() if line]
    return [r for r in rr if kind is None or r[1]==kind]

def main(folder):
    root = Path(folder).resolve(strict=True)
    zs = {}
    for key,(name,sha,short) in PINS.items():
        candidates = list(root.rglob(name))
        matches = [p for p in sorted(candidates) if digest(p.read_bytes())==sha]
        verify(matches,"missing or wrong digest: "+name)
        z = ZipFile(matches[0])
        verify(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),name+" CRC/name failure")
        zs[key] = z
    suite = {
      "batch":["base/","adc/","rpm/"],
      "runtime":["results/control/","results/runtime_adc/"],
      "mux":["control/","mux0/","mux1/"],
      "warm":["base/","flow/"],
      "phase":["warm_phase_1758/result/","warm_phase_1800/result/"],
      "fuel62":["B20/","B25/","CFAF/"],
    }
    cases = {(k,p):stock_fixture(zs[k],p) for k,ps in suite.items() for p in ps}
    # A command is needed to distinguish ADC channels; selector alone is not a channel.
    direct, raw7_mux_off, mux = defaultdict(set),set(),defaultdict(set)
    observed_channel_rows=Counter()
    for (k,p),(_,ads,*_) in cases.items():
        for r in ads:
            ch,sel,v=int(r["command"])-8,int(r["selector"]),int(r["raw10"])
            observed_channel_rows[ch]+=1
            if ch==7 and k in ("batch","runtime"): raw7_mux_off.add(v)
            elif ch==7: mux[sel].add(v)
            elif 0<=ch<7: direct[ch].add(v)
    direct = {k:ordered(v) for k,v in sorted(direct.items())}
    mux = {k:ordered(v) for k,v in sorted(mux.items())}
    verify(direct=={0:[190,244,400,777],2:[80,333],3:[444,800],4:[555],5:[666],6:[400,777]},"ADC coverage mismatch")
    verify(raw7_mux_off=={888} and mux=={0:[641,715,840],1:[206,701,852],6:[912]},"MUX coverage mismatch")
    print("native fixture records",len(cases),"ADC by channel (1 absent)",direct,"ADC7 MUX-off",ordered(raw7_mux_off),"MUX-on",mux)
    print("ADC converter row counts by logical channel (includes matched/reused records)",[observed_channel_rows[k] for k in range(8)])
    print("native stock tail cases: source/case W4472 CD B6 A8 D4 457C R8C 4006 board frames")
    for (k,p),(s,_,rows,spd,frames) in cases.items():
        r=rows[-1]
        print(k,p,r["4472"],r["CD"],r["B6"],r["A8"],r["D4"],r["457C"],r["R8C"],r["4006"],len(frames))
    b,live=zs["batch"],zs["runtime"]
    fields="engine_status speed trace diagnostics bus_outputs exchange adc_conversions maps".split()
    for p,q in [("results/control/","base/"),("results/runtime_adc/","adc/")]:
        verify(all(live.read(p+x+".csv")==b.read(q+x+".csv") for x in fields),"runtime/batch output mismatch")
    a=csv_rows(live,"results/runtime_adc/adc_requests.csv")
    verify([(r["event"],int(r["actual_cycle"]),r["observed_raw"]) for r in a]==
           [("QUEUED",17000002,"-1"),("APPLIED",18000000,"777"),("FIRST_ADC_SAMPLE",18007430,"777")],"runtime receipt")
    r=cases["batch","adc/"][2][-1]
    verify((int(r["457C"]),int(r["R8C"]),int(r["4006"])&4)==(1665,544,4),"late MAF fallback boundary")
    print("runtime two profiles: 8/8 stock outputs equal batch per profile; ADC0 applied/sampled delay 7430; end LUT/R8C 1665/544, fallback set")
    m=zs["mux"]
    for p,temp in zip(suite["mux"],((210,213,72,69),(160,213,105,69),(210,175,72,96))):
        out=get_temps(m,p)
        verify(tuple(out[k] for k in ("463c","463d","d0","d4"))==temp,"MUX native publication")
        ar=[x for x in csv_rows(m,p+"adc_requests.csv") if x["event"]=="FIRST_ADC_SAMPLE"]
        verify([int(x["actual_cycle"]) for x in ar]==[18071798,18079772],"MUX sample timing")
        ap=csv_rows(m,p+"mux_publications.csv")
        for sample,address,val in zip(ar,("463c","463d"),temp[:2]):
            t=int(sample["actual_cycle"])
            pub=next(x for x in ap if x["address"]==address and int(x["cycle"])>=t)
            verify(int(pub["cycle"])==t+328 and int(pub["stored_raw8"])==val,"MUX sample/publication witness")
    print("MUX IAT/ECT independent, sample delays 71798/79772, then published +328 (see native archive)")
    for p,v,w in [("base/",112,(3511,3512)),("flow/",164,(5142,5143))]:
        s,ads,t,sp,f=cases["warm",p]; last=t[-750:]
        verify({int(x["B6"]) for x in last}=={2} and {int(x["4006"]) for x in last}=={0},"warm flags")
        verify(ordered(int(x["word_le_raw"]) for x in f[-50:])==list(w),"warm board raw")
        verify(ordered(int(x["457C"]) for x in last)==[v],"warm LUT")
        dtc=csv_rows(zs["warm"],p+"diagnostics.csv")
        verify(ordered(int(x["token_raw"],16) for x in dtc if x["kind"]=="entry_add")==[0x240,0x855],"warm DTC")
    f,ph=zs["fuel62"],zs["phase"]
    inv=json.loads(f.read("inputs.json"))["archive_B25_csv_matches"]
    verify(len(inv)==14 and all(digest(f.read("B25/"+n))==sha and f.read("B25/"+n)==ph.read("warm_phase_1800/result/"+n) 
           for n,sha in inv.items()),"Fuel62 duplicated B25 substrate")
    print("Fuel62 B25 reused exact stimulus; 14 of 14 shared CSV byte-identical. B20/CFAF same stimulus, distinct ROMs.")
    d=zs["diag"]; p="tau_cap127_idle_high_1711/"; q="engine_diag_tau_1734/"
    a0=events(d,p+"scenario.csv","ADC")
    verify(a0==events(d,q+"scenario.csv","ADC"),"diagnostic ADC control differs")
    h0=events(d,p+"scenario.csv"); h1=events(d,q+"scenario.csv")
    verify([r for r in h0 if r[1] not in ("HSI","P23")]==[r for r in h1 if r[1] not in ("HSI","P23")],"non-speed event changed")
    x,y=[csv_rows(d,x+"native/snapshot_read.csv") for x in (p,q)]
    verify(len(x)==len(y)==133 and x[:30]==y[:30],"diagnostic snapshots/early control")
    verify(all(sum(r["epoch"]==ep for r in yy)==n for yy in (x,y) for ep,n in [("1",127),("2",6)]),"diagnostic epochs")
    print("diagnostic: fixed analog schedule, 30 exact prechange snapshots; 127+6 for both; ADC0 points",ordered(int(r[-1]) for r in a0 if r[2]=="0"))
    dt=zs["dtc"]; s=events(dt,"coord51/scenario_final.csv","ADC")
    values=[int(r[-1]) for r in s if r[2]=="0"]
    verify(values==[111,0,111,1023,111],"legacy DTC stimulus")
    for p in ["b20","b25","cfaf"]:
        r=csv_rows(dt,"coord51/final/"+p+"/snapshot_read.csv")
        dx=[bytes.fromhex(k["data_hex"]) for k in r if k["data_hex"].split()[:1]==["29"]]
        verify([(s[1],s[4]) for s in dx]==[(114,50),(178,50),(242,51),(178,51),(178,51)],p+" DTC flags/count")
    vf=csv_rows(zs["viewer"],"compact_fields.csv",",")
    raw=[[int(r["raw"]) for r in vf if int(r["frame"])==i] for i in range(1,5)]
    verify(len(vf)==32 and all(len(x)==8 for x in raw) and raw[1]==raw[2],"viewer repeat records")
    verify(all(int(r["age_at_frame_done"])==int(r["frame_done"])-int(r["read_tick"]) for r in vf),"viewer age")
    s=zs["ui"].read("run405.py").decode()
    verify("rpm_nominal must be zero or at least 500" in s and "i(x['rpm_nominal'],0,6500" in s
           and "at most 32 ADC steps" in s and "i(step['raw10'],0,1023" in s,"UI input schema changed")
    print("archived DTC done on three ROMs, both ADC0 rails; Evidence59 4 frames / 32 archived fields, two equal payloads")
    print("PASS_READ_ONLY_COVERAGE: 10 SHA/CRC archive sources; 0 VM executions; no physical claim")

if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit("usage: python3 -B Motronic_405_Bench_Coverage_Check.py ARCHIVE_DIRECTORY")
    main(sys.argv[1])
