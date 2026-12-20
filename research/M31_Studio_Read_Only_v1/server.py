#!/usr/bin/env python3
"""M31 Studio: finite local archive viewer. No ECU, firmware execution, or write path."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import socket
import stat
import sys
from bisect import bisect_right
from pathlib import Path

BIN_MAX = 2 * 1024 * 1024
CSV_MAX = 2 * 1024 * 1024
SCHEMA_MAX = 64 * 1024
PREVIEW_BYTES = 128
MAX_ROWS = 10000
MAX_AXIS = 32
HEX_SHA = re.compile(r"[0-9a-fA-F]{64}\Z")
NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z")
KINDS = {"FRAME", "GAP"}
CAUSES = {"REV_LIMIT", "DFCO", "GENERAL_CUT"}
MAP_TYPES = {"base_pw_ms": "ms", "base_ign_deg": "deg"}
STORAGE = {"u8": (1, False), "i8": (1, True), "u16le": (2, False), "i16le": (2, True)}
COMMON = ("rpm", "aem_30_0300_afr", "ignition_deg", "pw_ms", "tps_pct", "coolant_c", "base_pw_ms", "base_ign_deg")
FIELDS = ("rpm", "load", *COMMON[1:])
UNITS = {"rpm":"rpm","aem_30_0300_afr":"AFR","ignition_deg":"deg","pw_ms":"ms",
         "tps_pct":"%","coolant_c":"°C","base_pw_ms":"ms","base_ign_deg":"deg"}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def exact_bytes(path, limit, label):
    """The only input paths come from local CLI arguments, never from HTTP."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        st = os.fstat(fd)
        need(stat.S_ISREG(st.st_mode) and 0 < st.st_size <= limit, f"{label}: expected a regular file, 1–{limit} bytes")
        with os.fdopen(fd, "rb", closefd=False) as f:
            b = f.read(limit + 1)
        need(len(b) == st.st_size and len(b) <= limit, f"{label}: file changed or exceeded limit while reading")
        return b
    finally:
        os.close(fd)


def pairs(xs):
    out = {}
    for k, v in xs:
        need(k not in out, "duplicate schema key")
        out[k] = v
    return out


def parse_schema_bytes(b):
    need(isinstance(b, bytes) and 0 < len(b) <= SCHEMA_MAX, "schema exceeds size limit")
    return json.loads(b.decode("utf-8-sig"), object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("schema has a non-finite constant")))


def intv(x, lo, hi, what):
    need(type(x) is int and lo <= x <= hi, f"{what}: invalid integer")
    return x


def num(x, lo, hi, what):
    need(type(x) in (int, float) and lo <= x <= hi and math.isfinite(x), f"{what}: invalid number")
    return float(x)


def fields(d, req, optional=()):
    need(type(d) is dict and set(req) <= d.keys() <= set(req)|set(optional), "wrong schema object keys")


def read_values(b, desc, n):
    fields(desc, ("offset","storage","mult","add"))
    key = desc["storage"]
    need(isinstance(key,str) and key in STORAGE, "unsupported storage")
    width, signed = STORAGE[key]
    a = intv(desc["offset"], 0, len(b)-1, "offset")
    need(1 <= n and a + n * width <= len(b), "array exceeds BIN bounds")
    mul = num(desc["mult"], -1e6, 1e6, "mult"); need(mul != 0, "zero multiplier")
    add = num(desc["add"], -1e7, 1e7, "add")
    vals = [int.from_bytes(b[i:i+width], "little", signed=signed)*mul+add for i in range(a,a+n*width,width)]
    need(all(math.isfinite(v) and abs(v) <= 1e8 for v in vals), "decoded value outside numeric bounds")
    return vals


def current_image(b=None, spec=None, kind="NO_BIN", spec_error=None):
    if b is None:
        return {"identity":None,"source":kind,"status":"NO_BIN","verification_reason":"No BIN selected","maps":[],"rev_limit":None}
    need(0 < len(b) <= BIN_MAX, "BIN: unsupported size")
    sha = digest(b)
    result = {"identity":{"sha256":sha,"bytes":len(b),"hex_preview":b[:PREVIEW_BYTES].hex(" ").upper(),
                          "preview_bytes":min(len(b),PREVIEW_BYTES)},
              "source":kind,"status":"RAW_ONLY_UNKNOWN_SCHEMA","verification_reason":"No SHA-bound schema; only byte identity verified",
              "maps":[],"rev_limit":None}
    if spec_error is not None:
        return {**result,"status":"SCHEMA_REJECTED","verification_reason":spec_error}
    if spec is None:
        return result
    try:
        fields(spec, ("schema","rom_sha256","rom_size","tables"), ("rev_limit",))
        need(spec["schema"] == "m31-studio-map-schema.v1", "wrong schema version")
        claimed = spec["rom_sha256"]
        need(isinstance(claimed,str) and HEX_SHA.fullmatch(claimed) and claimed.lower() == sha, "schema ROM SHA-256 mismatch")
        need(intv(spec["rom_size"],1,BIN_MAX,"rom_size") == len(b), "schema ROM size mismatch")
        tables = spec["tables"];need(type(tables) is list and len(tables)<=8, "too many tables")
        result_maps=[]; ids=set(); channels=set()
        for t in tables:
            fields(t, ("id","channel","unit","rows","cols","data"), ("tolerance",))
            id0=t["id"]; channel=t["channel"]
            need(isinstance(id0,str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,31}",id0) and id0 not in ids,"bad or duplicate table ID")
            need(isinstance(channel,str) and channel in MAP_TYPES and MAP_TYPES[channel]==t["unit"] and channel not in channels, "table must match a distinct, same-unit base channel")
            ids.add(id0); channels.add(channel)
            axes=[]
            for d, axis in ((t["rows"],"rpm"),(t["cols"],"load")):
                fields(d, ("channel","unit","count","data"))
                need(d["channel"]==axis and (d["unit"]=="rpm" if axis=="rpm" else d["unit"] in ("%","RAW")), "unsupported axis/unit")
                n=intv(d["count"],2,MAX_AXIS,"axis length")
                vv=read_values(b,d["data"],n)
                need(all(x<y for x,y in zip(vv,vv[1:])), "axis is not strictly increasing")
                if d["unit"]=="%": need(0<=vv[0]<vv[-1]<=100, "percent axis outside 0–100")
                if axis=="rpm": need(0<=vv[0]<vv[-1]<=30000, "RPM axis outside numeric domain")
                axes.append({"channel":axis,"unit":d["unit"],"values":vv})
            values=read_values(b,t["data"],len(axes[0]["values"])*len(axes[1]["values"]))
            tol=num(t["tolerance"],0,1e6,"tolerance") if "tolerance" in t else None
            result_maps.append({"id":id0,"channel":channel,"unit":t["unit"],"rows":axes[0],"cols":axes[1],
                                "values":values,"tolerance":tol})
        rev=None
        if "rev_limit" in spec:
            d=spec["rev_limit"]
            fields(d,("unit","data"));need(d["unit"]=="rpm","rev limit must declare rpm")
            rpm=read_values(b,d["data"],1)[0];need(100<=rpm<=30000,"rev limit outside numeric domain")
            rev={"rpm":rpm,"source":"SHA_BOUND_SCHEMA"}
        result.update(status="SCHEMA_VERIFIED",verification_reason="Identity, size, axes, storage, units and bounds verified. Not executable.",maps=result_maps,rev_limit=rev)
    except (ValueError, TypeError, OverflowError, KeyError, RecursionError) as e:
        result.update(status="SCHEMA_REJECTED",verification_reason=str(e)[:180],maps=[],rev_limit=None)
    return result


def numeric(s, name):
    if s=="": return None
    need(len(s)<=28 and NUMBER.fullmatch(s), f"invalid {name}")
    v=float(s)
    need(math.isfinite(v) and abs(v)<=1e8,f"invalid {name}")
    if name in ("tps_pct","load_pct"): need(0<=v<=100,f"invalid {name} domain")
    if name in ("rpm","pw_ms","base_pw_ms","aem_30_0300_afr"): need(v>=0,f"negative {name}")
    return v


def parse_csv(b):
    need(0<len(b)<=CSV_MAX,"CSV exceeds size limit")
    text=b.decode("utf-8-sig")
    need("\x00" not in text,"CSV contains NUL")
    lines=text.splitlines()
    need(lines and lines[0].strip(),"empty CSV header")
    delim=";" if ";" in lines[0] and "," not in lines[0] else ","
    reader=csv.reader(io.StringIO(text,newline=""),delimiter=delim,strict=True)
    heads=[x.strip() for x in next(reader,[])]
    allowed=set(COMMON)|{"time_s","load_raw","load_pct","kind","ecu_cut_flag","ecu_cut_cause","rom_sha256"}
    need("time_s" in heads and len(heads)==len(set(heads)) and set(heads)<=allowed,"CSV requires time_s and explicitly named columns")
    loads=[k for k in ("load_raw","load_pct") if k in heads]
    need(len(loads)<=1,"load must declare one unit")
    load_col=loads[0] if loads else None
    if "ecu_cut_cause" in heads: need("ecu_cut_flag" in heads,"cause without an ECU flag")
    out=[]; bound=set(); missing_binding=0; frame_count=0
    for line,row in enumerate(reader,2):
        if not row: continue
        try:
            need(len(row)==len(heads) and len(out)<MAX_ROWS,"wrong field or row count")
            d=dict(zip(heads,(s.strip() for s in row),strict=True))
            t=numeric(d["time_s"],"time_s");need(t is not None and 0<=t<=86400 and (not out or out[-1]["t"]<t),"time_s must increase and be nonnegative")
            k=d.get("kind","") or "FRAME";need(k in KINDS,"kind must be FRAME or GAP")
            flag=d.get("ecu_cut_flag","");need(flag in ("","0","1"),"ECU flag must be 0, 1 or blank")
            cause=d.get("ecu_cut_cause","");need(not cause or flag=="1" and cause in CAUSES,"ECU cause requires flag=1 and recognized code")
            sha=d.get("rom_sha256","")
            if sha:need(HEX_SHA.fullmatch(sha),"malformed ROM SHA-256")
            if k=="GAP":
                need(not any(d.get(c,"") for c in (*COMMON,"load_raw","load_pct","ecu_cut_flag","ecu_cut_cause")),"GAP contains values")
            else:
                frame_count+=1
                if sha: bound.add(sha.lower())
                else: missing_binding+=1
            vals={c:numeric(d.get(c,""),c) for c in COMMON}
            vals["load"]=numeric(d.get(load_col,""),load_col) if load_col else None
            out.append({"t":t,"kind":k,**vals,"ecu_cut_flag":None if not flag else int(flag),"ecu_cut_cause":cause or None})
        except ValueError as e:
            raise ValueError(f"CSV line {line}: {e}") from e
    need(frame_count>0,"CSV has no usable FRAME row")
    need(len(bound)<=1,"CSV mixes multiple ROM SHA-256 values")
    # No ROM association if any actual frame has no declared binding.
    return out,{"kind":"SAVED_CSV","rom_sha256":next(iter(bound),None) if not missing_binding else None,
                "source_sha256":digest(b),"load_unit":"%" if load_col=="load_pct" else "RAW" if load_col else None,
                "frame_count":frame_count,"afr_provenance":"declared AEM AFR numeric channel; no voltage conversion",
                "ecu_flag_provenance":"reported saved flag, not independently proven by CSV itself"}


def neighbors(ax, v):
    if v is None or not ax[0]<=v<=ax[-1]: return None
    i=min(len(ax)-2,bisect_right(ax,v)-1)
    return i,(v-ax[i])/(ax[i+1]-ax[i])


def bilinear(m, rpm, load):
    xs=m["rows"]["values"]; ys=m["cols"]["values"]
    a,b=neighbors(xs,rpm),neighbors(ys,load)
    if a is None or b is None: return None
    i,u=a; j,v=b; n=len(ys); q=m["values"]
    x0=q[i*n+j]*(1-v)+q[i*n+j+1]*v; x1=q[(i+1)*n+j]*(1-v)+q[(i+1)*n+j+1]*v
    return x0*(1-u)+x1*u


def same_profile(meta, img):
    return img["status"]=="SCHEMA_VERIFIED" and meta["rom_sha256"] is not None and img["identity"]["sha256"]==meta["rom_sha256"]


def effective_limit(meta,img):
    if same_profile(meta,img) and img["rev_limit"]:
        return img["rev_limit"]
    if meta["kind"]=="SYNTHETIC": return {"rpm":6500,"source":"SYNTHETIC_DEMO"}
    return None


def indicators(r, limit, synthetic):
    if not r or r["kind"]=="GAP":
        return {"state":"UNKNOWN","source":"GAP_OR_NO_FRAME","reason":None,"hints":[]}
    rpm,pw,tps=r["rpm"],r["pw_ms"],r["tps_pct"]; hints=[]
    if limit is not None and rpm is not None and rpm>=limit["rpm"]: hints.append("REV_LIMIT_HEURISTIC")
    if pw==0 and rpm is not None and rpm>1500 and tps is not None and tps<2: hints.append("DFCO_HEURISTIC")
    if r["ecu_cut_flag"] is not None:
        on=r["ecu_cut_flag"]==1
        return {"state":"ACTIVE" if on else "CLEAR","source":"SYNTHETIC_FLAG" if synthetic else "ECU_FLAG_REPORTED",
                "reason":(r["ecu_cut_cause"] or "GENERAL_CUT") if on else None,"hints":hints}
    if hints:
        return {"state":"HEURISTIC","source":"HEURISTIC","reason":hints[0] if len(hints)==1 else "AMBIGUOUS_HEURISTICS","hints":hints}
    return {"state":"UNKNOWN","source":"NO_CONFIRMED_FLAG","reason":None,"hints":[]}


def compare_base(r, m, meta, img):
    if r["kind"]!="FRAME":return {"status":"SKIP_GAP"}
    if not same_profile(meta,img):return {"status":"SKIP_PROFILE"}
    if meta["load_unit"]!=m["cols"]["unit"]:return {"status":"SKIP_UNIT"}
    v=r[m["channel"]]
    if v is None:return {"status":"SKIP_MISSING_BASE"}
    expected=bilinear(m,r["rpm"],r["load"])
    if expected is None:return {"status":"SKIP_DOMAIN"}
    d=v-expected;tol=m["tolerance"]
    status="DELTA_ONLY" if tol is None else "BASE_DIFFERENCE" if abs(d)>tol+1e-9 else "BASE_MATCH"
    return {"status":status,"expected":expected,"observed":v,"delta":d,"unit":m["unit"]}


def analysis_report(rows,meta,img,gap):
    limit=effective_limit(meta,img)
    markers=[]; diffs=[];counts={}
    prev=None; before=None
    for r in rows:
        if before is not None and r["t"]-before>gap+1e-9 and r["kind"]=="FRAME" and prev!=("GAP",):
            markers.append({"t":before,"kind":"TIME_GAP","until":r["t"],"source":"TIME_GAP"})
            prev=None
        c=indicators(r,limit,meta["kind"]=="SYNTHETIC")
        sig=(c["state"],c["source"],c["reason"])
        if r["kind"]=="GAP":
            if prev!=("GAP",):markers.append({"t":r["t"],"kind":"GAP","source":"SAVED_GAP"})
            prev=("GAP",)
        else:
            if sig!=prev and c["state"] in ("ACTIVE","CLEAR","HEURISTIC"):
                markers.append({"t":r["t"],"kind":c["state"],"source":c["source"],"reason":c["reason"],"hints":c["hints"]})
            prev=sig
        before=r["t"]
        for m in img["maps"]:
            a=compare_base(r,m,meta,img);st=a["status"]
            mcounts=counts.setdefault(m["id"],{});mcounts[st]=mcounts.get(st,0)+1
            if st=="BASE_DIFFERENCE" and len(diffs)<500:
                diffs.append({"t":r["t"],"table_id":m["id"],"base_channel":m["channel"],**a})
    return {"same_profile":same_profile(meta,img),"rev_limit":limit,"markers":markers,"base_results":counts,
            "base_differences_first_500":diffs,"notice":"Base-channel discrepancies only: not an engine fault diagnosis."}


def demo():
    # Numeric table bytes in memory: not a firmware file, not an executable image.
    b=bytearray(512)
    def store(offset, seq, signed=False):
        for i,v in enumerate(seq): b[offset+2*i:offset+2*i+2]=int(v).to_bytes(2,"little",signed=signed)
    raxis=[900,3000,5000,7000];laxis=[0,35,70,100]
    store(4,raxis);store(12,laxis);store(20,[6500])
    store(32,[120+40*i+45*j for i in range(4) for j in range(4)])
    store(64,[100+45*i-30*j for i in range(4) for j in range(4)],True)
    en=lambda offset,m=1,storage="u16le":{"offset":offset,"storage":storage,"mult":m,"add":0}
    axr={"channel":"rpm","unit":"rpm","count":4,"data":en(4)}
    axc={"channel":"load","unit":"%","count":4,"data":en(12)}
    spec={"schema":"m31-studio-map-schema.v1","rom_sha256":digest(b),"rom_size":len(b),"rev_limit":{"unit":"rpm","data":en(20)},
          "tables":[{"id":"demo_fuel","channel":"base_pw_ms","unit":"ms","rows":axr,"cols":axc,"data":en(32,.01),"tolerance":.12},
                    {"id":"demo_ign","channel":"base_ign_deg","unit":"deg","rows":axr,"cols":axc,"data":en(64,.1,"i16le"),"tolerance":.6}]}
    img=current_image(bytes(b),spec,"SYNTHETIC_BYTES_NOT_FIRMWARE")
    rows=[]
    for i in range(76):
        t=round(i*.2,2)
        if i in (25,26):
            rows.append({"t":t,"kind":"GAP",**dict.fromkeys(FIELDS),"ecu_cut_flag":None,"ecu_cut_cause":None});continue
        if t<2: rpm=1000+int(110*math.sin(t*2));load=14;tps=1.5
        elif t<8: rpm=int(2200+800*(t-2));load=min(97,26+12*(t-2));tps=min(95,30+10*(t-2))
        elif t<9.8: rpm=max(2400,int(7000-1450*(t-8)));load=18;tps=.5
        elif t<12.6:rpm=max(1280,int(4400-1040*(t-9.8)));load=9;tps=1
        else:rpm=1010+int(90*math.sin(t*2));load=16;tps=1.5
        if i==35:rpm=6500
        if i==39:rpm=7200
        e0=bilinear(img["maps"][0],rpm,load);e1=bilinear(img["maps"][1],rpm,load)
        base0=e0 if i!=12 else None;base1=e1
        if i==22 and base0 is not None:base0+=.42
        if i==57 and base1 is not None:base1-=1.55
        flag,cause=None,None
        if 35<=i<=37:flag,cause=1,"REV_LIMIT"
        if 49<=i<=52:flag,cause=1,"DFCO"
        if i==64:flag,cause=1,"GENERAL_CUT"
        if i in (39,53,65):flag=0
        pw=0 if flag==1 or (i in (41,42,54) and rpm>1500 and tps<2) else round((e0 or 2.4)+.40,3)
        rows.append({"t":t,"kind":"FRAME","rpm":rpm,"load":round(load,4),"aem_30_0300_afr":round(14.7+.55*math.sin(i/7),2),
                     "ignition_deg":round((e1 or 10)+1.8,3),"pw_ms":pw,"tps_pct":tps,"coolant_c":round(71+min(16,t*1.2),1),
                     "base_pw_ms":None if base0 is None else round(base0,4),"base_ign_deg":None if base1 is None else round(base1,4),
                     "ecu_cut_flag":flag,"ecu_cut_cause":cause})
    return rows,{"kind":"SYNTHETIC","rom_sha256":img["identity"]["sha256"],
                 "source_sha256":digest(json.dumps(rows,sort_keys=True,separators=(",",":")).encode()),"load_unit":"%",
                 "frame_count":sum(r["kind"]=="FRAME" for r in rows),"afr_provenance":"synthetic AEM-like demo, no sensor",
                 "ecu_flag_provenance":"synthetic training flag, not ECU traffic"},img


def app_for(rows,meta,img,gap,authority):
    from fastapi import FastAPI, Request, WebSocket
    from fastapi.responses import FileResponse, JSONResponse
    # Local annotations are resolved by FastAPI from this scope on Python 3.10+.
    globals().update(Request=Request,WebSocket=WebSocket)
    app=FastAPI(title="M31 Studio Read Only",docs_url=None,redoc_url=None,openapi_url=None)
    origin="http://"+authority
    assets=Path(__file__).resolve().parent
    session_id=digest((meta["source_sha256"]+":"+(meta["rom_sha256"] or "unknown")+":"+str(gap)).encode())[:24]
    session={"schema":"m31-studio-session.v1","session_id":session_id,**meta,"archive_only":True,"no_ecu_transport":True,
             "row_count":len(rows),"time_start_s":rows[0]["t"],"time_end_s":rows[-1]["t"],"max_gap_s":gap,
             "units":{**UNITS,"load":meta["load_unit"]},"limits":{"csv_bytes":CSV_MAX,"bin_bytes":BIN_MAX,"schema_bytes":SCHEMA_MAX}}
    rep=analysis_report(rows,meta,img,gap)
    securities={"Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self' ws://"+authority+"; img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
                "X-Content-Type-Options":"nosniff","Cross-Origin-Resource-Policy":"same-origin","Referrer-Policy":"no-referrer",
                "X-Frame-Options":"DENY","Cache-Control":"no-store"}

    def permitted(req):
        return req.client is not None and req.client.host=="127.0.0.1" and req.headers.get("host")==authority and req.headers.get("origin") in (None,origin) and req.headers.get("sec-fetch-site")!="cross-site"

    @app.middleware("http")
    async def local(request: Request, call_next):
        res=await call_next(request) if permitted(request) and request.method in ("GET","HEAD") else JSONResponse({"error":"local read-only access required"},status_code=(403 if not permitted(request) else 405))
        for k,v in securities.items(): res.headers[k]=v
        return res

    @app.get("/")
    def page():
        return FileResponse(assets/"index.html",media_type="text/html; charset=utf-8")

    @app.get("/styles.css")
    def styles():
        return FileResponse(assets/"styles.css",media_type="text/css; charset=utf-8")

    @app.get("/studio.js")
    def js():
        return FileResponse(assets/"studio.js",media_type="application/javascript; charset=utf-8")

    @app.get("/api/session")
    def session_api():
        return session

    @app.get("/api/telemetry")
    def telemetry_api():
        return {"session_id":session_id,"rows":rows}

    @app.get("/api/verification")
    def verification_api():
        return {"session_id":session_id,"bin":img,"same_session_rom":rep["same_profile"],"runtime":"NOT_RUN"}

    @app.get("/api/anomalies")
    def anomalies_api():
        return {"session_id":session_id,**rep}

    @app.websocket("/ws/archive")
    async def archive(ws: WebSocket):
        if not permitted(ws):
            await ws.close(code=1008);return
        await ws.accept()
        await ws.send_json({"type":"session","session":session})
        for i in range(0,len(rows),128):
            await ws.send_json({"type":"rows","session_id":session_id,"start":i,"rows":rows[i:i+128]})
        await ws.send_json({"type":"verification","session_id":session_id,"bin":img,"runtime":"NOT_RUN"})
        await ws.send_json({"type":"analysis","session_id":session_id,"analysis":rep})
        await ws.send_json({"type":"end","session_id":session_id,"row_count":len(rows)})
        await ws.close(code=1000)

    return app


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--csv",type=Path,help="explicit-unit saved local CSV")
    cli.add_argument("--bin",type=Path,help="read any local regular nonempty BIN up to 2 MiB; no execution")
    cli.add_argument("--schema",type=Path,help="optional exact SHA-bound schema for --bin")
    cli.add_argument("--port",type=int,default=8765,help="local IPv4 port only; 0 selects a free port")
    cli.add_argument("--gap-seconds",type=float,default=.75,help="do not interpolate beyond this interval")
    args=cli.parse_args()
    try:
        intv(args.port,0,65535,"port");num(args.gap_seconds,.001,60,"max gap")
        need(not args.schema or args.bin,"--schema requires --bin")
        if args.csv:
            rows,meta=parse_csv(exact_bytes(args.csv,CSV_MAX,"CSV"));img=current_image()
        else:
            rows,meta,img=demo()
        if args.bin:
            raw=exact_bytes(args.bin,BIN_MAX,"BIN"); spec=None; err=None
            if args.schema:
                try:spec=parse_schema_bytes(exact_bytes(args.schema,SCHEMA_MAX,"schema"));need(type(spec) is dict,"schema must be a JSON object")
                except (ValueError,OSError,RecursionError) as e:err=str(e)[:160]
            img=current_image(raw,spec,"LOCAL_CLI_FILE",err)
    except (ValueError,UnicodeError,OSError,csv.Error,RecursionError) as e:
        cli.error(str(e))
    try:
        import uvicorn
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1",args.port));s.listen(16)
            host="127.0.0.1:"+str(s.getsockname()[1])
            app=app_for(rows,meta,img,args.gap_seconds,host)
            print("M31_STUDIO http://"+host,flush=True)
            conf=uvicorn.Config(app,host="127.0.0.1",port=s.getsockname()[1],ws="websockets",ws_max_size=4096,ws_max_queue=4,access_log=False,proxy_headers=False)
            uvicorn.Server(conf).run(sockets=[s])
    except ImportError:
        cli.error("FastAPI, Uvicorn and websockets must already be installed for HTTP/WS")


if __name__=="__main__": main()
