#!/usr/bin/env python3
"""Prepare raw archived F20A reply objects and verified UI bytes; no production import or launch."""
from argparse import ArgumentParser
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
import json,re

ARTIFACTS={
 "studio_v2":{"library_file_id":"libfile_fde3_f-80131af7944481918b9bbcba59a089c6_95bc02ee52f081919164aa33f980b9a6",
              "sha256":"2299f3d5adf8d5fdf8367fed1ffbf85a61623bf7b1374750011cf424a82c7387","bytes":989047},
 "live_evidence":{"library_file_id":"libfile_fde3_f-fdb60ff2dc9881918f404fd9bed2ff16_95bc02ee52f081919164aa33f980b9a6",
                  "sha256":"e058fc7d839b44afb80f8be2fc6191b96be4176160a0bda3c2c3d9cf0ec206a6","bytes":7788},
 "qualification":{"library_file_id":"libfile_fde3_f-d935641894d88191921eaa663ae4067b_95bc02ee52f081919164aa33f980b9a6",
                  "sha256":"ce5ac50cb1bfc79bf68eb359c629135ad0fcd5babd9a65390e1da3d38c69328e","bytes":687452}
}
ENTRY="65ab18f33ba95778b8bfda378dfb1c8c258b83321368c04cb45fc4b3d7f194e9"
EDITOR="2d434bba9c9f08ffea8e28a6a2f66e529e5678ba59e342e7cfb81eb22db5fe08"
HOST="2fb7bf61d28f9b9144d5ab09fe87d55ee75b30d3f5757f0e639e12e9fd3f52e6"
BRIDGE="f458d0d98ec6efba12ef78d589443c3662c9b672c324172ff2bc82c7afeeb0d8"


def h(data):
    return sha256(data).hexdigest()


def req(ok, msg):
    if not ok:raise ValueError(msg)


def archive_checks(path, role, z, manifest):
    pin=ARTIFACTS[role]
    req(path.stat().st_size==pin["bytes"] and h(path.read_bytes())==pin["sha256"],"ARCHIVE_PIN:"+role)
    names=z.namelist()
    req(len(names)==len(set(names)) and z.testzip() is None,"ARCHIVE_CRC:"+role)
    checks={}
    for line in z.read(manifest).decode().splitlines():
        m=re.fullmatch(r"([0-9a-f]{64})  (.+)",line)
        req(bool(m),"ARCHIVE_HASH_LIST:"+role)
        digest,name=m.groups()
        req(name not in checks and h(z.read(name))==digest,"ARCHIVE_MEMBER_SUM:"+name)
        checks[name]=digest
    req(set(checks)==set(names)-{manifest},"ARCHIVE_PARTIAL_MANIFEST:"+role)
    return {"members":len(names),"manifest_entries":len(checks)}


def objects_in_array(raw,name):
    txt=raw.decode("utf-8")
    key=re.compile('"'+re.escape(name)+r'"\s*:\s*\[')
    a=list(key.finditer(txt))
    req(len(a)==1,"ARCHIVE_ARRAY_LOCATION")
    pos=a[0].end()
    decoder=json.JSONDecoder()
    while True:
        while txt[pos].isspace():pos+=1
        if txt[pos]=="]":break
        endobj,end=decoder.raw_decode(txt,pos)
        span=txt[pos:end].encode("utf-8")
        lo=len(txt[:pos].encode("utf-8"))
        req(raw[lo:lo+len(span)]==span,"CHANGE_IN_UTF8_SPAN")
        yield endobj,span,[lo,lo+len(span)]
        pos=end
        while txt[pos].isspace():pos+=1
        if txt[pos]=="]":break
        req(txt[pos]==",","ARCHIVE_ARRAY_DELIMITER")
        pos+=1


def lines_of_events(values):
    return b"".join(json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()+b"\n" for x in values)


def main():
    p=ArgumentParser(description=__doc__)
    for key in (*ARTIFACTS,"out"):
        p.add_argument("--"+key.replace("_","-"),required=True,type=Path)
    a=p.parse_args()
    app,live,qual=(getattr(a,k) for k in ARTIFACTS)
    with ZipFile(app) as v,ZipFile(live) as old,ZipFile(qual) as q:
        scans={k:archive_checks(path,k,z,manifest) for k,path,z,manifest in
               (("studio_v2",app,v,"SHA256SUMS.txt"),("live_evidence",live,old,"SHA256SUMS"),
                ("qualification",qual,q,"SHA256SUMS"))}
        entry=v.read("START_RU.html");editor=v.read("editor_ui.js")
        server=v.read("serve.py");bridge=v.read("live_f20a.py")
        req([h(entry),h(editor),h(server),h(bridge)]==[ENTRY,EDITOR,HOST,BRIDGE],"STUDIO_V2_EXACT_SOURCES")
        scripts=re.findall(rb"<script([^>]*)>(.*?)</script>",entry,re.S)
        req(len(scripts)==10 and scripts[-1][1].strip()==editor.strip(),"EXACT_GATE_IS_INCLUDED_IN_FULL_PAGE")
        src=json.loads(old.read("source_manifest.json"))
        raw=old.read("ui/studio_panel_actual_e2e.json")
        e2e=json.loads(raw)
        req(h(raw)==src["ui_transcript_sha256"] and src["archive_corpus_sha256"]==ARTIFACTS["qualification"]["sha256"],
            "LIVE_EVIDENCE_MANIFEST_RELATION")
        req(server.count(ENTRY.encode())==1 and h(server.replace(ENTRY.encode(),src["ui_entry_source_sha256"].encode(),1))==src["serve_sha256"],
            "PREVIOUS_HTTP_WRAPPER_DIFF_OTHER_THAN_ENTRY_DIGEST")
        req(h(v.read("editor_vm/studio_one_actor"))==src["actor_sha256"] and
            h(v.read("editor_vm/input_tape.csv"))==src["tape_sha256"],"PREVIOUS_NATIVE_ACTOR_OR_TAPE_CHANGED")
        consoles={k:old.read(k) for k in ("vm/A_native_console.stdout","vm/B_native_console.stdout")}
        sums={k:old.read(k) for k in ("vm/A_native_console/summary.txt","vm/B_native_console/summary.txt")}
        req(len(set(map(h,consoles.values())))==len(set(map(h,sums.values())))==1,"HISTORICAL_CONSOLE_PAIR")
        spans=list(objects_in_array(raw,"engine_launches"))
        req(len(spans)==4 and [x[0] for x in spans]==e2e["engine_launches"] and
            len({x[0]["run_id"] for x in spans})==4,"HISTORICAL_TERMINAL_REPLIES")
        a.out.mkdir()
        (a.out/"START_RU.html").write_bytes(entry)
        (a.out/"editor_ui.js").write_bytes(editor)
        (a.out/"native_console_without_http_envelope.stdout").write_bytes(consoles["vm/A_native_console.stdout"])
        (a.out/"qualification_witness_not_a_reply.json").write_bytes(q.read("witness_report.json"))
        table=[]
        for i,(record,member_span,offsets) in enumerate(spans):
          req(record["source"]=="NATIVE_B25_VM_FIXED_OVERLAY" and
              record["worker_sha256"]==src["actor_sha256"] and record["tape_sha256"]==src["tape_sha256"] and
              record["rom_sha256"]==src["stock_rom_sha256"] and record["mask_sha256"]==src["mask_sha256"] and
              record["device_write"] is False and record["image_modified"] is False and record["native_rc"]==0,
              "ARCHIVED_TERMINAL_IDENTITY")
          ev=record["events"]
          preserved_native_lines=lines_of_events(ev)
          req(h(preserved_native_lines)==record["native_journal_sha256"],"ARCHIVED_EVENT_NDJSON_DIGEST")
          same_console=[s for s,b in consoles.items() if b==preserved_native_lines]
          same_summary=[s for s,b in sums.items() if h(b)==record["native_summary_sha256"]]
          labels=["BASE_NATIVE","APPLIED_NATIVE","RESTORED_NATIVE"]
          trace=[k for k in ev if k["event"] in labels]
          rb=[k for k in ev if k["event"].endswith("VIEW_READBACK")]
          req(ev[-1]["event"]=="COMPLETE" and ev[-1]["success"] is True and ev[-1]["input_count"]==3542,
              "EXACT_TERMINAL_RECORD")
          filename=f"engine_launch_{i+1}.json"
          (a.out/filename).write_bytes(member_span)
          table.append({"index":i+1,"source_member":"ui/studio_panel_actual_e2e.json","span_utf8_start_end_exclusive":offsets,
                        "span_file_name":filename,"span_sha256":h(member_span),"run_id":record["run_id"],
                        "terminal_phase":record["phase"],"terminal_reason":ev[-1]["rollback_reason"],
                        "terminal_tick":ev[-1]["tick"],"applied":ev[-1]["applied"],"inputs":ev[-1]["input_count"],
                        "readback":rb,"actual_read_pairs":[r["native_reads"] for r in trace],
                        "raw44cc":[r["raw44cc"] for r in trace],"q8":[r["q8"] for r in trace],
                        "rawR8C":[r["rawR8C"] for r in trace],
                        "journal_sha256":record["native_journal_sha256"],"summary_sha256":record["native_summary_sha256"],
                        "journal_unmodified_archived_console_matches":same_console,"summary_archived_byte_matches":same_summary,
                        "journal_serialization_from_received_events_digest_matches":True})
        historical={
          "schema":"m31.studio.f20a.archived_native_ledger.v1","mode":"ARCHIVED_ONLY_NO_VM_NO_SERVER",
          "inputs":ARTIFACTS,"crc_and_manifest":scans,"source_manifest":src,
          "v2":{"page_sha256":h(entry),"editor_sha256":h(editor),"serve_sha256":h(server),"bridge_sha256":h(bridge),
                "exact_worker_bytes_provenance":h(v.read("editor_vm/studio_one_actor")),
                "tape_sha256":h(v.read("editor_vm/input_tape.csv")),
                "archive_server_sha_recovered_replacing_only_document_sha":True},
          "actual_studio_archive":{"transcript_sha256":h(raw),"observed_legacy_button_routes":e2e["button_HTTP_calls"],
            "rejected_request_count":len(e2e["rejected_requests"]),"original_terminal_http_body_bytes_in_archive":False,
            "payloads_are_exact_embedded_UTF8_objects":True,"cases":table},
          "different_prior_native_corpus":{"witness_sha256":h(q.read("witness_report.json")),
            "launch_receipts_sha256":h(q.read("evidence/launch_receipts.json")),
            "native_transactions_sha256":h(q.read("evidence/B/vm_transactions.csv")),
            "runtime_ui_response_shape":False,"same_session_claim":False},
          "not_in_these_archives":["standalone actual READY/STAGED/ACTIVE response bodies",
             "actual same-run status HTTP response and timestamps before and after socket loss",
             "dedicated raw LEASE_TIMEOUT primary traces for the held-out mentioned only in passport"],
        }
    (a.out/"Historical_Native_Ledger.json").write_text(json.dumps(historical,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"cases":len(table),"coverage":[t["terminal_reason"] for t in table],"verified_ui_sha256":ENTRY},ensure_ascii=False))

if __name__=="__main__":
    main()
