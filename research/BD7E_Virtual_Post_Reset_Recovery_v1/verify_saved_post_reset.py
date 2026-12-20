#!/usr/bin/env python3
"""Pure saved-evidence verifier. Does not run a worker, guest or transport."""
from pathlib import Path
import csv,hashlib,io,json,sys,zipfile

sha=lambda b:hashlib.sha256(b).hexdigest()
RA="194da23f459d76d556a5a0ce5f51b45f4ec7bc4bf773e149ac7c2712abf9088c"
RB="1521e5d3301aae395dfe6e25e47f4e7a1d38971ac1358de23926897c675d9541"
OLD="ffc4bd42f070dd6a361ec665cf4fd1677bf1816d10dd2678769e673dbcac0443"
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
GUARD="32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3"
def need(ok,why):
    if not ok:raise ValueError(why)
def verify(read):
    def readj(n,pin):
        b=read(n);need(sha(b)==pin,"receipt pin "+n);return json.loads(b)
    def rows(prefix,name):
        return list(csv.DictReader(io.StringIO(read(prefix+"/"+name).decode("ascii"),newline="")))
    def txt(p,n):return read(p+"/"+n).decode("ascii").splitlines()
    def without(items,fields):return [{k:v for k,v in r.items() if k not in fields} for r in items]
    need(sha(read("sources/guard_offline.py"))==GUARD,"unchanged network/resource guard")
    old="evidence/original_fail_closed";a="evidence/second_wake";b="evidence/hold_idle"
    previous=readj(old+"/receipt.json",OLD)
    main=readj(a+"/receipt.json",RA); negative=readj(b+"/receipt.json",RB)
    ra,rb=main["native_guest_reset"],negative["native_guest_reset"]
    for j in (main,negative):
        need(j["rom_sha"]==ROM and j["mask_sha"]==MASK and j["worker_returncode"]==0 and
             j["old_session_closed"] is False and j["power_off"]["guest_resets"]==1 and
             j["power_off"]["watchdog_resets"]==0 and j["power_on"]["guest_resets"]==0,"stock powered lifecycle")
        r=j["native_guest_reset"]
        need([r[x] for x in ("model_tick","reset_pc","native_next_pc","retired","guest_resets","crank_edges")]==
             [118339190,48510,8320,9178687,1,14815],"specific native RST")
        pending=r["discarded_unconfirmed_request"]
        need((pending["run_id"],pending["epoch"],pending["slot"],pending["job"],pending["request_tick"])==
             (j["run_id"],1,57,"STATUS_DKP_VOLT",118030000),"old pending request not valid")
        hold=j["host_stale_test"]
        need(hold["scope"]=="HOST_CLIENT_ONLY" and hold["value_after"]=="UNKNOWN" and hold["native_rx_injected"] is False,
             "host stale read refusal")
    need(main["run_id"]!=negative["run_id"]!=previous["run_id"] and main["run_id"]!=previous["run_id"],"separate three runs")
    need(previous["worker_returncode"]==3 and not previous["native_close"] and previous["power_off"] is None,"old fail-closed prefix")
    old_out=txt(old,"native_stdout.txt");old_log=txt(old,"native_replies.log")
    need(old_log[-1]=="VM_FAULT,118339190,48510,1,0,0,0,0","original VM_FAIL")
    raw_fault="EXPECTED_RST_OBSERVED,118339190,48510,8320,9178687,14815,1,0,0,0,0"
    rst_stdout="NATIVE_RST_FENCE 1 118339190 9178687 14815 48510 8320 1 0 0 0"
    prior_edge="118061468:1"
    need(old_log[-2].endswith(prior_edge),"last pre-fence crank edge")
    frozen_old_wire=rows(old,"wire.csv");frozen_old_diag=rows(old,"ecu.csv")
    all_points=[];all_plants=[];all_wires=[]
    for path,j,count in ((a,main,58),(b,negative,57)):
        o=txt(path,"native_stdout.txt"); m=txt(path,"native_replies.log")
        need(o[:len(old_out)]==old_out and o[len(old_out)]==rst_stdout and
             o.count(rst_stdout)==1 and o.count("POWERED 0 0 0 0 0")==1,"exact original prefix and one native RST")
        need(m[:len(old_log)-1]==old_log[:-1] and m[len(old_log)-1]==raw_fault and m.count(raw_fault)==1 and
             not any(f in line for line in m for f in ("VM_FAULT","BOUNDED_CAP","UNSOLICITED_AFTER_FENCE")),
             "exact pre-reset native input + fault-free observation window")
        close=[line.split() for line in o if line.startswith("EPOCH_CLOSE")]
        need(close==([["EPOCH_CLOSE","2","166029194","13240377","14815","1","0"]] if path==a else []),
             "only newly acknowledged close; old epoch never closed")
        power=[line for line in o if line.startswith("POWER_OFF")]
        need(len(power)==1 and int(power[0].split()[1])==j["power_off"]["model_tick"],"end of powered observation")
        w=rows(path,"wire.csv"); d=rows(path,"ecu.csv"); plant=rows(path,"model.csv")
        need(all(row["run_id"]==j["run_id"] for k in (w,d,plant) for row in k),
             "no cross-seal rows")
        need(len(d)==count and without(w[:len(frozen_old_wire)],("run_id",))==without(frozen_old_wire,("run_id",)) and
             without(d[:57],("run_id","host_ns"))==without(frozen_old_diag,("run_id","host_ns")),"archived diagnostic wire prefix unchanged")
        need(all(int(y["tick"])>int(x["tick"]) for x,y in zip(w,w[1:])) and
             all(int(y["response_tick"])>int(x["response_tick"]) for x,y in zip(d,d[1:])),"monotonic native clock and accepted replies")
        actual=[line.split(",") for line in m if line.startswith("PLANT_APPLIED,")]
        post=[x for x in actual if int(x[3])>118339190]
        need(len(post)>100 and all(int(q[5])==14815 and int(q[4])<40000 for q in post) and
             all(int(y[3])>int(x[3]) and int(y[6])>int(x[6]) for x,y in zip(post,post[1:])),
             "powered CPU keeps retiring without further HSI events")
        first_zero=next(x for x in post if x[4]=="0")
        need(int(first_zero[3])<144068182,"true model zero before optional wake")
        all_points.append(d);all_plants.append(plant);all_wires.append(w)
    plan_a,plan_b=all_plants
    skip=("run_id","native_action","native_applied_tick","retired")
    need(without(plan_a,skip)==without(plan_b,skip),"matched external plant controls")
    diff=[(x["target_tick"],x["native_action"],y["native_action"]) for x,y in zip(plan_a,plan_b)
          if x["native_action"]!=y["native_action"]]
    need(diff==[("144000000","1","0")],"sole change is ordinary second virtual wake")
    w=all_wires[0]
    second=[(i+2,r) for i,r in enumerate(w) if r["epoch"]=="2"]
    def wire_slice(lo,hi):
        rows=[x for i,x in second if lo<=i<=hi]
        need(len(rows)==hi-lo+1,"missing raw reply line")
        return rows,bytes(int(row["byte"]) for row in rows)
    i, ident=wire_slice(642,655)
    r, rpm=wire_slice(662,667)
    need(ident[0]==13 and ident[1]==1 and ident[2]==246 and ident[-1]==3 and ident[3:-1].decode()=="5040021620" and
         int(i[-1]["tick"])==163071310 and main["identity_receipts"][1]["model_tick"]==163071310,"new native ID")
    need(rpm[0]==5 and rpm[1]==3 and rpm[2]==254 and rpm[-1]==3 and
         all(int(k["next_byte"])==255-int(k["byte"]) for k in r[:-1]),"complete fresh RPM reply and acknowledgments")
    d=all_points[0][-1]
    need(int.from_bytes(rpm[3:4],"little")==0 and rpm[3:-1].hex()==d["payload_hex"] and
         d["epoch"]=="2" and d["job"]=="STATUS_MOTORDREHZAHL" and d["native_response_line"]=="667" and
         int(d["response_tick"])==int(r[-1]["tick"])==165151298 and
         int(d["request_tick"])==164000000 and d["raw"]=="0","fresh named RPM from exact wire")
    need(len(negative["identity_receipts"])==1 and len(all_wires[1])==len(frozen_old_wire) and not negative["native_close"],
         "no-wake negative stays unknown")
    return {"status":"PASS_STOCK_VIRTUAL_OBSERVATION_AFTER_ONE_NATURAL_RST_PER_CASE",
            "scope":"POST_RESET_RECOVERY_NOT_NO_RESET_CONTINUITY_NOT_PRODUCT_NOT_PHYSICAL",
            "exact_original_stdout_lines_preserved":len(old_out),
            "exact_original_wire_rows_preserved":len(frozen_old_wire),
            "old_confirmed_rows":57,"old_epoch_status":"ABORTED_BY_NATIVE_GUEST_RESET_NO_CLOSED",
            "native_reset":{"pc":"BD7E","next_pc":"2080","tick":118339190,"cumulative_retired":9178687},
            "last_native_HSI_transition_tick":118061468,"post_reset_HSI_delta":0,
            "new_epoch":{"wake_first_drive_tick":144068182,"native_id_tick":163071310,"identity_wire_lines":[642,655],
                          "rpm_tick":165151298,"rpm_raw":0,"rpm_wire_lines":[662,667],"native_close_tick":166029194},
            "control":{"no_new_identity_or_reply":True,"power_end_tick":176000008},
            "host_stale_replay":"UNKNOWN_NO_NATIVE_RX_INJECTED"}

def main():
    p=Path(sys.argv[1])
    if p.is_dir(): print(json.dumps(verify(lambda n:(p/n).read_bytes()),indent=2,ensure_ascii=False));return
    with zipfile.ZipFile(p) as z:
        need(z.testzip() is None,"ZIP_CRC")
        sm=z.read("SHA256SUMS.txt").decode("ascii").splitlines()
        need(len(sm)==len(z.namelist())-1,"manifest coverage")
        for line in sm:
            h,name=line.split("  ",1);need(sha(z.read(name))==h,"ZIP_MEMBER_PIN "+name)
        out=verify(z.read)
        need(out==json.loads(z.read("INDEPENDENT_QA.json")),"QA receipt exact reproduction")
        print(json.dumps(out,indent=2,ensure_ascii=False))
if __name__=="__main__":main()
