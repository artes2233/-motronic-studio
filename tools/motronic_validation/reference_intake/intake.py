"""Offline intake for existing M50B25 recordings; no ECU or network access."""
import argparse, csv, hashlib, io, json, re, sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

BASE = ("rpm", "iat", "ect")
EVENT = {"injector_pulse": ("injector_open", "injector_close"),
         "coil_dwell": ("dwell_start", "dwell_end")}
KINDS = {"rpm": ("rpm", "observed_speed"),
         "iat": ("degC", "intake_air_temperature"),
         "ect": ("degC", "coolant_temperature"),
         "load": ("Nm", "measured_load_torque"),
         "pedal": ("pct", "measured_pedal_position"),
         **{k: ("ms", "measured_edge_pair") for k in EVENT}}
HEADER = "clock,t_s,channel,value,start_s,end_s".split(",")
SCHEMA = "m50-reference-intake/1"
class Refusal(ValueError): pass
def check(b, why):
    if not b: raise Refusal(why)
def name(v):
    return isinstance(v, str) and bool(v.strip()) and v.strip().lower() not in {"unknown","todo","n/a","?"}
def num(v):
    try: x = Decimal(str(v))
    except (InvalidOperation, TypeError, ValueError): raise Refusal("NOT_NUMERIC")
    check(x.is_finite(), "NON_FINITE")
    # A bounded representation keeps pathological exponents out of arithmetic.
    check(len(x.as_tuple().digits)<=15 and (x == 0 or -12 <= x.adjusted() <= 12), "NUMERIC_RANGE")
    return x
def sha(b): return hashlib.sha256(b).hexdigest()
def hash64(s): return isinstance(s, str) and re.fullmatch("[0-9a-f]{64}",s) is not None
def keypairs(pairs):
    d = {}
    for k,v in pairs:
        check(k not in d, "DUPLICATE_JSON_KEY"); d[k]=v
    return d
def readjson(p):
    return json.loads(p.read_text(encoding="utf-8"),object_pairs_hook=keypairs)
def descriptor(c):
    # Paths are transport details; units, clocks, provenance and role are not.
    return sha(json.dumps({k:v for k,v in c.items() if k!="csv"},sort_keys=True,
                          separators=(",",":"),ensure_ascii=False).encode())
def safe_csv(root, rel):
    check(isinstance(rel,str) and rel and not Path(rel).is_absolute(), "CSV_PATH")
    p=(root/rel).resolve()
    check(p!=root and root in p.parents and p.is_file(), "CSV_PATH")
    return p.read_bytes()
def scan(root,c,observation=None):
    check(isinstance(c,dict), "CAPTURE_SCHEMA")
    for k in ("run","acquisition","engine_id","instrument","clock","mode"):
        check(name(c.get(k)), "MISSING_"+k.upper())
    check(c.get("engine")=="M50B25" and c.get("origin")=="physical_stock_reference"
          and hash64(c.get("firmware_sha256")), "PROFILE")
    check(c.get("timebase")=="monotonic_elapsed_s","TIMEBASE")
    check(c.get("split") in ("calibration","holdout"),"SPLIT")
    ch=c.get("channels")
    check(isinstance(ch,dict) and set(BASE)<=ch.keys()<=KINDS.keys(),"CHANNEL_SET")
    ids={}; factors={}; periods={}
    for k,d in ch.items():
        check(isinstance(d,dict) and name(d.get("source_channel")),"SOURCE_CHANNEL")
        label=d["source_channel"]
        check(label not in ids,"SOURCE_REUSED");ids[label]=k
        check(d.get("clock")==c["clock"],"MIXED_CLOCK")
        check(d.get("quantity")==KINDS[k][1],"QUANTITY")
        check(d.get("unit")==KINDS[k][0],"UNIT")
        inp,conv=d.get("source_unit"),d.get("conversion")
        if inp==KINDS[k][0] and conv=="identity": factors[k]=Decimal(1)
        elif k in EVENT and inp=="us" and conv=="us_to_ms_exact": factors[k]=Decimal("0.001")
        else: raise Refusal("UNVERIFIED_CONVERSION")
        if k in EVENT:
            check(tuple(d.get("edges",[]))==EVENT[k],"EDGE_DEFINITION")
        else:
            periods[k]=num(d.get("nominal_hz"));check(periods[k]>0,"SAMPLE_RATE")
    raw=safe_csv(root,c.get("csv"))
    rows=csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""),strict=True)
    check(next(rows,[])==HEADER,"CSV_HEADER")
    series={k:[] for k in ch}
    for row in rows:
        check(len(row)==len(HEADER),"CSV_COLUMNS")
        clk,t,label,value,a,b=row
        check(clk==c["clock"],"MIXED_CLOCK")
        check(label in ids,"UNDECLARED_CHANNEL"); k=ids[label]; t=num(t); rec=series[k]
        check(t>=0 and (not rec or t>rec[-1][0]),"TIME_ORDER")
        v=num(value)*factors[k]
        if k in EVENT:
            check(a!="" and b!="","MISSING_EDGES"); a,b=num(a),num(b)
            check(0<=a<b==t and (b-a)*1000==v,"EDGE_DURATION")
        else:
            check(a==b=="","UNEXPECTED_EDGES")
            if k=="rpm": check(v>=0,"RPM_RANGE")
            if k=="pedal": check(0<=v<=100,"PEDAL_RANGE")
        rec.append((t,v))
    check(all(len(series[k])>=2 for k in BASE) and all(series.values()),"EMPTY_CHANNEL")
    lo=max(series[k][0][0] for k in BASE); hi=min(series[k][-1][0] for k in BASE)
    check(hi>lo,"NO_COMMON_WINDOW")
    check(all(any(lo<=t<=hi for t,_ in series[k]) for k in BASE),"NO_OBSERVED_OVERLAP")
    # Fingerprint excludes clock/channel labels, row order across channels and CSV formatting.
    # Absolute time offsets are normalized; a renamed, clock-shifted copy cannot be a new session.
    t0=min(series[k][0][0] for k in BASE)
    sig=[[k,[[str((t-t0).normalize()) if t!=t0 else "0",str(v.normalize()) if v else "0"]
             for t,v in series[k]]] for k in sorted(BASE)]
    sig=sha(json.dumps(sig,separators=(",",":")).encode())
    if observation is not None: observation[c["run"]]=(c,series,periods)
    return dict(run=c["run"],split=c["split"],original_sha256=sha(raw),
                descriptor_sha256=descriptor(c),series_sha256=sig,acquisition=c["acquisition"],
                rows={k:len(s) for k,s in series.items()},
                not_observed=sorted(set(EVENT)-set(series)),overlap_s=str(hi-lo))
def validate(manifest,registry,snapshot=None):
    m=readjson(manifest)
    check(isinstance(m,dict) and m.get("schema")==SCHEMA and isinstance(m.get("captures"),list)
          and len(m["captures"])==2,"MANIFEST_SCHEMA")
    captures=m["captures"]
    observations={} if snapshot is not None else None
    results=[scan(manifest.parent.resolve(),c,observations) for c in captures]
    check({r["split"] for r in results}=={"calibration","holdout"},"SPLIT")
    for k in ("run","acquisition","original_sha256","series_sha256"):
        check(results[0][k]!=results[1][k],"SPLIT_LEAK_"+k.upper())
    for k in ("firmware_sha256","engine_id","mode"):
        check(captures[0][k]==captures[1][k],"CONTEXT_MISMATCH_"+k.upper())
    if registry is None: return dict(status="FINGERPRINTS_ONLY",captures=results)
    check(manifest.parent.resolve() not in registry.resolve().parents,"INDEX_MUST_BE_EXTERNAL")
    reg=readjson(registry);check(isinstance(reg,dict) and reg.get("schema")=="m50-independent-index/1"
                                  and isinstance(reg.get("receipts"),list),"REGISTRY_SCHEMA")
    used=set()
    for r in results:
        hits=[s for s in reg["receipts"] if isinstance(s,dict) and s.get("acquisition")==r["acquisition"]]
        check(len(hits)==1,"INDEPENDENT_RECEIPT_MISSING_OR_AMBIGUOUS");h=hits[0]
        check(name(h.get("source_record")) and h["source_record"] not in used,"RECEIPT_REUSED")
        used.add(h["source_record"])
        check(all(h.get(k)==r[k] for k in ("original_sha256","descriptor_sha256","run","split")),
              "RECEIPT_MISMATCH")
    if snapshot is not None: snapshot.update(manifest=m, registry=reg, observations=observations)
    return dict(status="READY_FOR_SOURCE_REVIEW",physical_match_established=False,captures=results)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("manifest",type=Path)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--trusted-index",type=Path);g.add_argument("--fingerprints",action="store_true")
    a=p.parse_args()
    try: ans=validate(a.manifest,a.trusted_index)
    except (ValueError,OSError,UnicodeError,TypeError,KeyError,csv.Error,ArithmeticError) as e:
        print(json.dumps(dict(status="REJECTED",reason=str(e)),ensure_ascii=False));return 2
    print(json.dumps(ans,ensure_ascii=False,indent=2));return 0
if __name__=="__main__":sys.exit(main())
