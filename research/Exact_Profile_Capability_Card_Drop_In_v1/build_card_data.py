"""Build the offline display data from a pinned capability matrix and ZERO standalone evidence."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

MATRIX_SHA="79a80395835e0d04e43fe8dbf2ee91410d2784de13aec702ad81db33eb05a40f"
ZERO_SOURCE="df6d568bd8e8c0495afd63ef32656b5a4012771b13ca51817c5483ea62c721a7"
ZERO_RUN="564eefbeb1d649ac9f04f94155db983c"


def digest(data): return sha256(data).hexdigest()
def need(cond, msg):
    if not cond: raise ValueError(msg)


def generate(matrix_path, zero_path):
    m=matrix_path.read_bytes()
    need(digest(m)==MATRIX_SHA,"MATRIX_IDENTITY")
    matrix=json.loads(m)
    need(matrix["schema"]=="m31.capability-display.v1" and matrix["display_only"] is True, "MATRIX_FORMAT")
    zd=zero_path.read_bytes()
    need(digest(zd)==ZERO_SOURCE,"ZERO_ARCHIVE_IDENTITY")
    with ZipFile(io.BytesIO(zd)) as z:
        need(z.testzip() is None and len(set(z.namelist()))==len(z.namelist()),"ZERO_ARCHIVE_INTEGRITY")
        manifest={n:s for s,n in (line.split(None,1) for line in z.read("SHA256SUMS.txt").decode().splitlines())}
        refs={}
        def read(n):
            p=z.read(n)
            need(digest(p)==manifest[n],"ZERO_MEMBER_IDENTITY:"+n)
            refs[n]=dict(member=n,sha256=manifest[n],archive_sha256=ZERO_SOURCE)
            return p
        g=json.loads(read("long/Fresh_Profile_Receipt.json"))
        a=json.loads(read("Primary_Cross_Check.json"))
        read("long/native_primary.log")
        read("long/capture/stdout.log")
        read("long/Fixed_Profile_Registration.json")
        need(refs["long/native_primary.log"]["sha256"]==g["raw_trace_sha256"] and
             refs["long/capture/stdout.log"]["sha256"]==g["native_stdout_sha256"] and
             refs["long/Fixed_Profile_Registration.json"]["sha256"]==g["fresh_profile_registration_sha256"],"ZERO_PRIMARY_JOIN")
    zero=next(p for p in matrix["profiles"] if p["profile"]=="ZERO_CAL_14400")
    long=g["observed"]; cross=a["fresh_long_ZEROCAL14400"]
    need(g["registered_case"]==long["registered_case"]=="ZERO_CAL_14400" and
         g["run_id"]==long["run_id"]==cross["run_id"]==ZERO_RUN and
         g["rom_sha256"]==long["rom_sha256"]==zero["rom_sha256"] and g["mask_sha256"]==long["mask_sha256"]==zero["mask_sha256"] and
         g["result"]==long["result"]=="PASS" and g["native_exit"]==0 and long["fresh_data_after_close"] is False and
         long["exact_zero14400_only"] is True and long["native_run_same_guest"] is True and long["no_hardware_or_mutations"] is True and
         g["observations"]==cross["named_reads"]==96 and long["ID_to_CLOSE_model_ticks"]==cross["duration_ticks"]==500610386 and
         long["close_model_tick"]==cross["close_tick"] and cross["after_close"]=="NO_FRESH" and
         "Studio UI for this ZERO" in a["excluded"],"ZERO_STANDALONE_SCOPE")

    db={w["witness_id"]:w for w in matrix["witnesses"]}
    def identity(p):
        return {k:p[k] for k in ("profile","rom_sha256","mask_sha256")}
    def witness(w,role):
        rec=w["source_members"].get("receipt",w["source_members"]["source"])
        return dict(role=role,run_id=w["run_id"],receipt_sha256=w["receipt_sha256"],
                    archive_sha256=rec["archive_sha256"],source_sha256=w["source_sha256"])
    profiles=[]
    for p in matrix["profiles"]:
        short_or_long=p["capabilities"]["LIVE_DIAG"]
        key=p["profile"]
        r=dict(**identity(p),studied_channels=[],historical_run=None,studio_short_run=None,
               seconds_model=None,read_count=None,evidence=[],
               map_statuses={k:p["capabilities"][k]["status"] for k in ("EXTERNAL_MAP_READ","APPLIED_EFFECT","RESTORE")})
        need(all(v["control_enabled"] is False and v["physical_ecu"] is False and v["current_live"] is False
                 for v in p["capabilities"].values()),"MATRIX_NO_CONTROL")
        if key=="B25":
            w=db[short_or_long["witness_id"]]; effect=db[p["capabilities"]["RESTORE"]["witness_id"]]
            need(w["witness_kind"]=="STD_LONG_STUDIO_VM" and effect["witness_kind"]=="B25_F22C_NATIVE_VM_VIEW" and
                 all(w[k]==p[k] and effect[k]==p[k] for k in identity(p)) and
                 w["points"]["id_to_close_model_ticks"]==500616612 and w["points"]["fresh_status_responses"]==96 and
                 short_or_long["status"]=="VERIFIED_ARCHIVED_VIRTUAL","B25_SOURCE_SCOPE")
            r.update(status="STUDIO_LONG_PASS",studio_long="PASS",standalone_long=None,
                     studied_channels=w["points"]["standard_named"],seconds_model="62,577",read_count=96,historical_run=w["run_id"],
                     evidence=[witness(w,"STUDIO_LONG"),witness(effect,"VIRTUAL_SINGLE_CELL_ONLY")])
        elif key in ("ZERO_CAL_14400","ZERO_CAL_2400"):
            w=db[short_or_long["witness_id"]]
            need(w["witness_kind"]=="STD_SHORT_STUDIO_VM" and all(w[k]==p[k] for k in identity(p)) and
                 short_or_long["status"]=="VERIFIED_ARCHIVED_VIRTUAL" and all(v=="UNKNOWN" for v in r["map_statuses"].values()),
                 "ZERO_SHORT_SCOPE")
            r.update(studied_channels=w["points"]["standard_named"],studio_short_run=w["run_id"],
                     evidence=[witness(w,"STUDIO_SHORT")])
            if key=="ZERO_CAL_14400":
                r.update(status="STANDALONE_LONG_PASS_STUDIO_PENDING",studio_long="PENDING",standalone_long="PASS",
                         seconds_model="62,576",read_count=96,historical_run=ZERO_RUN)
                r["evidence"].insert(0,dict(role="STANDALONE_LONG",run_id=ZERO_RUN,
                    receipt_sha256=refs["long/Fresh_Profile_Receipt.json"]["sha256"],archive_sha256=ZERO_SOURCE,
                    source_sha256=refs["long/native_primary.log"]["sha256"]))
            else:
                r.update(status="STUDIO_SHORT_ONLY",studio_long="NOT_RUN",standalone_long="NOT_RUN",
                         read_count=w["points"]["fresh_status_responses"],historical_run=w["run_id"])
        else:
            need(key=="LOCKED" and short_or_long["status"]=="UNKNOWN" and
                 all(v=="UNKNOWN" for v in r["map_statuses"].values()),"LOCKED_SCOPE")
            r.update(status="STANDARD_DIAG_UNKNOWN",studio_long="NOT_ESTABLISHED",standalone_long="NOT_ESTABLISHED")
        profiles.append(r)
    return dict(schema="m31.capability-card-pinned-data.v1",matrix_sha256=MATRIX_SHA,
                zero14400_standalone_evidence_sha256=ZERO_SOURCE,profiles=profiles)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--matrix",type=Path,required=True); p.add_argument("--zero-evidence",type=Path,required=True)
    q=p.add_mutually_exclusive_group(required=True)
    q.add_argument("--emit",type=Path); q.add_argument("--verify",type=Path)
    a=p.parse_args()
    out=("/* Generated by build_card_data.py; pinned archived evidence only. */\nexport const PINS = "+
         json.dumps(generate(a.matrix,a.zero_evidence),ensure_ascii=False,indent=2)+";\n").encode()
    if a.emit:
        with a.emit.open("xb") as f:f.write(out)
    else:
        need(a.verify.read_bytes()==out,"DATA_REBUILD")
    print("PASS: pinned matrix + ZERO CAL 14400 standalone receipt projected to four exact display profiles.")


if __name__=="__main__": main()

