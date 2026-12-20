"""Compile read-only F8CA evidence from the exact qualified M8 source archive."""
from pathlib import Path
import csv, hashlib, json, zipfile
H=lambda b:hashlib.sha256(b).hexdigest()
PROOF="b28849479a23b99c734a998658d496b5fc37af6df525e3b8584b7e1df58dbab8"
RECEIPT="671fb3a28b8c78cf5481bab0d455a28e900835eceedb3f5445a81ac2b614d29d"
REPORT="b6c16f817b69280b5386f05fd25bce34d7d85d5c0427020dbc7bff281a8a2c62"
PINS={"rom":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
      "mask":"5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
      "worker":"d1e086eacdf974ee1c032e0d2908d95d8449b1e926119367073a33959c93486a",
      "scenario":"813a9ee06c980d51a2dd8e4d65b61332a67bd8c52c25639a1ae78b5d04b03040",
      "tape":"8c68b6caeb9afcd67b4daacebca1e3602f65203ad78bbd6a3f867be791ee2098"}
ACCESS="f8c4_access.csv"
PHASE="f8c4_phases.csv"
VIEW="f8c4_view.csv"
META="capture/receipt.json"

def need(v,why):
    if not v:raise ValueError(why)

def canonical(a):return (json.dumps(a,sort_keys=True,separators=(",",":"),ensure_ascii=True)+"\n").encode("ascii")

def load(p):
    p=Path(p)
    need(p.stat().st_size<=1024*1024 and H(p.read_bytes())==PROOF,"EXPECTED_FROZEN_M8_ZIP")
    with zipfile.ZipFile(p) as z:
        need(len(z.namelist())==len(set(z.namelist())),"M8_MEMBER_ROLE_DUPLICATE")
        def read(name,sha,size=None):
            x=z.getinfo(name)
            need(x.file_size<=512*1024 and (size is None or size==x.file_size),"M8_SIZE:"+name)
            b=z.read(x)
            need(H(b)==sha,"M8_PIN:"+name)
            return b
        receipt_bytes=read(META,RECEIPT);r=json.loads(receipt_bytes)
        report=read("witness_report.json",REPORT);w=json.loads(report)
        need(all(r["inputs_sha256"][k]==v for k,v in PINS.items()) and
             r["whole_state_rollback"] is False and r["transport"] is False and r["write_hardware"] is False and
             w["old_new_restore_raw"]==[37,38,37] and w["consumed_cell"]=="F8CA" and
             w["whole_state_rollback"] is False and w["original_guest_rom_bytes_changed"]==0 and w["physical_units"]=="UNKNOWN",
             "M8_RECEIPT_SCOPE_MISMATCH")
        runs={q["case"]:q for q in r["runs"]}
        need(runs["A"]["run_id"]!=runs["B"]["run_id"] and all(q["worker_sha256"]==PINS["worker"] and
             q["mode"]==mode and q["exit"]==0 and not q["physical"]
             for q,mode in ((runs["A"],"stock"),(runs["B"],"fixed_view"))),"M8_QUALIFICATION_A_B")
        assets={META:receipt_bytes,"witness_report.json":report}
        parsed={}
        for case in ("A","B"):
            for n in (ACCESS,PHASE,VIEW):
                k=f"capture/{case}/{n}";d=runs[case]["members"][n]; b=read(k,d["sha256"],d["bytes"])
                assets[k]=b
                parsed[case,n]=list(csv.DictReader(b.decode("ascii").splitlines(),delimiter=";"))

        def row(case,n,select):
            k=f"capture/{case}/{n}"
            matches=[(i,x) for i,x in enumerate(parsed[case,n],2) if select(x)]
            need(len(matches)==1,"M8_WITNESS_NOT_UNIQUE:"+k)
            i,x=matches[0]
            return {"source_member":k,"source_line":i,"source_sha256":H(assets[k]),"row":x}

        snapshots=[]
        for case,cl,role,val,q8,qnorm,w32 in (
            ("A",3,"ARCHIVED_BASELINE",37,9472,9600,6257908),
            ("B",3,"ARCHIVED_TREATMENT",38,9728,9856,6313716),
            ("B",4,"POST_RESTORE_IN_ARCHIVED_TREATMENT",37,9472,9600,10450702)):
            h=row(case,ACCESS,lambda r:r["call_id"]==str(cl) and r["pc"]=="36f0" and r["cpu_addr"]=="f8ca")
            p=row(case,PHASE,lambda r:r["call_id"]==str(cl) and r["phase"]=="PUBLISH_R54")
            q=row(case,PHASE,lambda r:r["call_id"]==str(cl) and r["phase"]=="FILTER_LSB_NORMALIZED")
            writes=[]
            for addr,pc in (("4526","9378"),("4527","9378"),("4528","937d"),("4529","937d")):
                writes.append(row(case,ACCESS,lambda r:r["call_id"]==str(cl) and r["kind"]=="W" and r["cpu_addr"]==addr and r["pc"]==pc))
            x=h["row"];ph=p["row"]
            need(x["kind"]=="R" and x["stock_raw"]=="37" and x["effective_raw"]==str(val) and
                 x["active_view"]==str(int(val==38)) and x["seq"]==str(104 if cl==3 else 149)
                 and x["cycle"]==str(571830 if cl==3 else 728290) and
                 ph["pc"]=="935e" and ph["c9"]=="3" and ph["r54"]==str(q8) and q["row"]["r54"]==str(qnorm) and
                 int.from_bytes(bytes(int(y["row"]["effective_raw"]) for y in writes),"little")==w32,
                 "M8_EXACT_RAW_CHAIN")
            snapshots.append({"role":role,"run_id":runs[case]["run_id"],"call":cl,"cell_raw":val,"r54_q8_8":q8,
                              "normalized_q8_8":qnorm,"filter_w4526_u32":w32,"read":h,"publish":p,
                              "normalize":q,"filter_word_byte_writes":writes})

        markers=[row("B",VIEW,lambda r:r["event"]==k) for k in
                 ("APPLY_PRIVATE_DATA_READ_VIEW","RESTORE_PRIVATE_DATA_READ_VIEW")]
        for a,expect in zip(markers,[("571280","935b","37","38","1"),("578348","9361","38","37","0")]):
            rowdata=a["row"]
            need(rowdata["cpu_addr"]=="f8ca" and rowdata["call_id"]=="3" and rowdata["guest_rom_differences"]=="0"
                 and tuple(rowdata[z] for z in ("cycle","pc","old_effective","new_effective","effective_view_differences"))==expect,
                 "M8_EXACT_ARM_RESTORE")
        a_after=w["next_same_axis_A"]
        need(a_after["filter_out_raw_u32"]==10395112 and a_after["axis_c9_raw"]==3 and a_after["q8_8"]==9472,
             "M8_STOCK_LATER_REFERENCE")
        decoded={"schema":"motronic405-f8ca-archived-lesson-card.v1","mode":"ARCHIVED_MODEL_EVIDENCE_ONLY",
                 "qualification_zip_sha256":PROOF,"receipt_sha256":RECEIPT,"report_sha256":REPORT,"pins":PINS,
                 "context":{"map_id":PINS["rom"]+":99","header_cpu":"F8C4","body_cpu":"F8CA","slot_cpu":"F994",
                            "cell_cpu":"F8CA","row":0,"col":0,"caller_pc":"935B","descriptor_cpu":"82CA",
                            "c9_raw":3,"original_body_raw":[37,37,53,53],"physical_units":"UNKNOWN"},
                 "phases":snapshots,"markers":markers,"stock_later_filter_w4526_u32":10395112,
                 "whole_state_rollback":False,"modified_rom_bytes":0,"transport":"NONE"}
        return decoded,assets
