"""Patch the exact existing Full Online with read-only semantics and archived proof."""
import argparse
import csv
import io
import json
import os
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from semantic_loader import load, check_catalog, q8_8

HERE=Path(__file__).resolve().parent
MERGED_SHA="c49377083c1304e367985cfe9df89e76dca50133de53fbb368cbfe8ec7140ea7"
HTML_SHA="d5225fd0754adece20ae2722fd629d6ad1f4638e30c79ed60e01012f3891532b"
SERVER_SHA="f5726a7f64ffd5871d84e6686febba79c595228a4dfca02d30f5f34d5b9a6831"
SEMANTIC_SHA="2e112a4f3454f03960441e55ddf39c37d7ef152f1a9e4bb406947daff8af1e4f"
DELTA_SHA="08664b427b149193f8d59be4039662b78ef3d90428455120905b4d996978a8a4"
WITNESS_SHA="2b3a2e2ab062bc3fb5243a1d8f18465e5f86f2908a6356ae71dc150e18b8ce3d"
PROOF_SHA="ce5ac50cb1bfc79bf68eb359c629135ad0fcd5babd9a65390e1da3d38c69328e"
PROOF_ARCHIVE="Motronic_405_F20A_One_Cell_VM_Qualification_v1.zip"
REPORT_SHA="877396181d479b1236d0d4696c5bb168d99e25635a50efbd8646be158a13046c"
RECEIPT_SHA="9204568603bb1e58bbbc695535e092b015aed0a793c8b5cfc244ee88317ecb0c"
REFS={"observer":"ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416",
      "fresh_bridge.py":"2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32",
      "run405.py":"79115fe2045997a4b84b51b675c076e816194e2e08bf215efd8cb2e776488af7",
      "full_journal_shared.py":"4334871d0734791ab87616bf4e66897a1ad9a0d449353ecb241f3ad48dcb52e1",
      "native_ui_window_shared.py":"31bc2508f9637563de98dd89db96a40eb3d85dccea5bb66dc3cf3d2033c49224"}


def sha(b):
    return sha256(b).hexdigest()


def need(ok, why):
    if not ok:
        raise ValueError(why)


def once(s, anchor, rep):
    need(s.count(anchor)==1, "patch anchor not unique: "+repr(anchor[:100]))
    return s.replace(anchor,rep,1)


def pin(b, digest, name):
    need(sha(b)==digest,"wrong SHA-256 "+name)
    return b


def exact_zip(path, digest):
    return ZipFile(io.BytesIO(pin(path.read_bytes(),digest,path.name)))


def qualify(z, profile, structural, rom):
    r=pin(z.read("witness_report.json"),REPORT_SHA,"F20A witness report")
    q=json.loads(r)
    rr=pin(z.read("evidence/launch_receipts.json"),RECEIPT_SHA,"F20A launch receipts")
    receipt=json.loads(rr)
    input_hash=receipt["original_input_hashes"]
    need(input_hash["rom"]==profile["rom_sha256"] and input_hash["mask"]==profile["mask_sha256"]
         and input_hash["input_tape"]==sha(z.read("input_tape.csv"))
         == "aca734a2da6c0c5f12b56b9bf787ec0dc6c7c0c116a029734afc8ea21225cde2"
         and receipt["input_tape_rows"]==3542 and receipt["original_hashes_rechecked_after_all"] is True
         and q["launch_receipts_sha256"]==RECEIPT_SHA and q["rom_changed_on_disk"] is False
         and q["all_other_cells_read_only"] is True and q["interpretation_units"]=="UNKNOWN"
         and q["raw_cell"]=="F22C" and q["single_patch_offset_decimal"]==0x722c,"F20A proof/profile conflict")
    runs={run["label"]:run for run in receipt["runs"]}
    need(len(runs)==len(receipt["runs"]) and all(runs[k]["exit"]==0 for k in ("A","B","Restock","B_repeat"))
         and runs["A"]["launcher_nonce"]!=runs["B"]["launcher_nonce"],"F20A run identity conflict")
    m,=(x for x in structural["maps"] if x["header_cpu"]=="F20A")
    need(m["id"]==profile["rom_sha256"]+":33" and m["editable"] is False and m["body_cpu"]=="F21B"
         and m["shape"]==[6,7] and m["offset"]+2*7+3==0x722c
         and m["axes"][0]["breakpoints_raw"][2]==45 and m["axes"][1]["breakpoints_raw"][3]==32
         and m["cells_raw"][2*7+3]==rom[0x722c]==85,"F22C geometry mismatch")

    def src(md,name,predicate,many=False):
        filename=f"evidence/{md}/{name}"
        raw=z.read(filename)
        h=sha(raw)
        need(runs[md]["files"][name]=={"bytes":len(raw),"sha256":h},"receipt/member mismatch "+filename)
        text=raw.decode("ascii")
        lines=text.splitlines()
        lst=[(i,row) for i,row in enumerate(csv.DictReader(io.StringIO(text),delimiter=";"),2) if predicate(row)]
        need(len(lst)==(2 if many else 1),"missing or ambiguous proof rows "+filename)
        return [(row,{"archive":PROOF_ARCHIVE,"archive_sha256":PROOF_SHA,"member":filename,
                      "member_sha256":h,"line":i,"raw_line":lines[i-1],"header":lines[0],
                      "line_sha256":sha(lines[i-1].encode())}) for i,row in lst]

    def call(md,cid,stage,pc):
        x,=src(md,"map_calls.csv",lambda r:r["call_id"]==str(cid) and r["phase"]==stage)
        row=x[0]
        need(row["pc"]==pc and (row["cd"],row["cb"])==("45","35"),"proof call mismatch")
        return x

    def cells(md,cid,val):
        xs=src(md,"map_reads.csv",lambda r:r["call_id"]==str(cid) and r["cpu_addr"]=="f22c",True)
        need([x[0]["pc"] for x in xs]==["3703","3722"] and [int(x[0]["raw"]) for x in xs]==[val,val],
             "F22C numeric/address proof conflict")
        return xs

    def le(rows,column):
        return int(rows[0][0][column])+256*int(rows[1][0][column])

    def point(md,raw,expected_q,expected_r,expected_f):
        cell=cells(md,33,raw)
        store=call(md,33,"STORE_4663","c319")
        fallback=call(md,33,"STORE_44CC","c356")
        reads=src(md,"fallback_io.csv",lambda r:r["source_call_id"]=="33" and r["kind"]=="r"
                  and r["pc"]=="e0b6" and r["cpu_addr"] in ("44cc","44cd"),True)
        r8=src(md,"adc_ram_access.csv",lambda r:r["seq"] in ("11807","11808"),True)
        a,b=store[0],fallback[0]
        read_word=le(reads,"raw")
        r8_word=le(r8,"value")
        need([x[0]["cpu_addr"] for x in reads]==["44cc","44cd"] and
             [x[0]["address_hex"] for x in r8]==["8c","8d"] and all(
             x[0]["pc"]=="e0c1" and x[0]["kind"]=="w" for x in r8),"RAW fallback witness address mismatch")
        need(int(a["q8_8"])==expected_q and int(a["ram4663"])==expected_r and
             int(b["ram44cc"])==read_word==r8_word==expected_f and
             int(a["tick"])<int(b["tick"])<int(reads[0][0]["tick"])<int(r8[0][0]["cycle"]),
             "F20A C319/fallback witness mismatch")
        return {"call_id":33,"cd":45,"cb":35,"cell_raw":raw,"q8_8":expected_q,"raw4663":expected_r,
                "fallback_44cc":read_word,"r8c":r8_word,"c319_tick":int(a["tick"]), "transaction":None,
                "witnesses":[x[1] for x in cell+[store,fallback]+reads+r8]}

    def tx(phase,pc,before,after,n,tick):
        (r,e),=src("B","vm_transactions.csv",lambda r:r["phase"]==phase)
        need(r["call_id"]=="33" and r["cpu_addr"]=="f22c" and r["pc"]==pc and
             tuple(int(r[k]) for k in ("before","after","rom_delta_bytes","tick"))==(before,after,n,tick),
             "F22C restore/apply proof mismatch")
        return {"pc":pc.upper(),"before":before,"after":after,"rom_delta_bytes":n,"tick":tick},e

    control=point("A",85,22456,87,515)
    treated=point("B",86,22688,88,519)
    applied,aref=tx("APPLY_PRIVATE_VM","c316",85,86,1,2907092)
    restored,rref=tx("RESTORE_PRIVATE_VM","c31e",86,85,0,2908758)
    final=call("B",35,"STORE_4663","c319")
    r=a=final[0]
    follow=cells("B",35,85)
    need(int(r["q8_8"])==q8_8(m,[45,35])==22456 and int(r["ram4663"])==87
         and applied["tick"]<treated["c319_tick"]<restored["tick"]<int(follow[0][0]["tick"])<int(r["tick"]),
         "F22C restore witness mismatch")
    control["label"]="A · исходный контрольный запуск"
    treated["label"]="B · исходный опыт, один байт временно отличался"
    treated["transaction"]=applied
    treated["witnesses"].append(aref)
    return {"mode":"ARCHIVED_VIRTUAL_EVIDENCE_ONLY","archive_sha256":PROOF_SHA,
            "archive_title":PROOF_ARCHIVE,"launch_receipts_sha256":RECEIPT_SHA,
            "witness_report_sha256":REPORT_SHA,"map_id":m["id"],
            "phases":{"A":control,"B":treated,
              "RESTORED":{"label":"После возврата в том же опыте B",
              "call_id":35,"cd":45,"cb":35,"cell_raw":85,"q8_8":22456,"raw4663":87,"fallback_44cc":None,
              "r8c":None,"c319_tick":int(r["tick"]),"transaction":restored,
              "witnesses":[rref]+[x[1] for x in follow]+[final[1]]}}}


def browser_sources(views, witness):
    refs=sorted({key for m in views["maps"] for u in m["uses"] for key in u["witnesses"]})
    ans={}
    for key in refs:
        r=witness["rows"][key]
        f=witness["files"][r["file_id"]]
        a=witness["archives"][f["archive_id"]]
        need(f["profile_id"]=="b25" and f["rom_sha256"]==views["rom_sha256"] and
             f["mask_sha256"]==views["mask_sha256"],"foreign B25 evidence")
        ans[key]={"archive":a["filename"],"archive_sha256":a["sha256"],"member":f["member"],
                  "member_sha256":f["member_sha256"],"header":f["header"],"line":r["line"],
                  "line_sha256":r["line_sha256"],"raw_line":r["raw_line"]}
    return ans


def assemble(merged,semantic,proof,catalog_path,rom_path,mask_path):
    with exact_zip(merged,MERGED_SHA) as z:
        html=pin(z.read("START_RU.html"),HTML_SHA,"merged HTML").decode()
        serve=pin(z.read("serve.py"),SERVER_SHA,"merged launcher").decode()
        runtime={n:pin(z.read(n),s,n) for n,s in REFS.items()}
    rom=rom_path.read_bytes()
    mask=mask_path.read_bytes()
    catalog=catalog_path.read_bytes()
    structs=check_catalog(catalog)["variants"]["b25"]
    with exact_zip(semantic,SEMANTIC_SHA) as z:
        need(z.read("semantic_loader.py")== (HERE/"semantic_loader.py").read_bytes(),
             "semantic source must be byte-identical to published validator")
        data=pin(z.read("semantic_delta.json"),DELTA_SHA,"semantic delta")
        rows=pin(z.read("witnesses.json"),WITNESS_SHA,"semantic witnesses")
    view=load(catalog,data,rows,rom,mask,trusted_delta_sha256=DELTA_SHA,expected_profile="b25")
    with exact_zip(proof,PROOF_SHA) as z:
        by_cell=qualify(z,view,structs,rom)
    sources=browser_sources(view,json.loads(rows))
    projection={"schema":"motronic405.fullonline_semantic_view.v1","profile_id":"b25",
                "rom_sha256":view["rom_sha256"],"mask_sha256":view["mask_sha256"],
                "semantic_delta_sha256":DELTA_SHA,"witnesses_sha256":WITNESS_SHA,
                "maps":view["maps"],"sources":sources,"proof":by_cell}
    raw_anchor='<pre id="rawMapMeta"></pre><pre id="rawMapTable"></pre>\n'
    html=once(html,raw_anchor,raw_anchor+(HERE/"semantic_ui.html").read_text(encoding="utf-8"))
    html=once(html,"set('rawMapMeta',''); set('rawMapTable','');\n  }",
        "set('rawMapMeta',''); set('rawMapTable','');\n"
        "    document.dispatchEvent(new CustomEvent('m405-semantic-map',{detail:null}));\n  }")
    name="set('rawMapTable', [header, ...body].join('\\n'));"
    html=once(html,name,name+"\n"
        "    document.dispatchEvent(new CustomEvent('m405-semantic-map',{detail:{map_id:m.id,\n"
        "      header_cpu:m.header_cpu,body_cpu:m.body_cpu,slot_cpu:m.slot_cpu,\n"
        "      rom_sha256:run.rom_sha256,mask_sha256:run.mask_sha256}}));")
    safely=json.dumps(projection,ensure_ascii=True,sort_keys=True,separators=(",",":"))
    safely=safely.replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    add=(HERE/"semantic_ui.js").read_text(encoding="utf-8")
    need("</script" not in add.lower(),"unexpected script markup")
    html=once(html,"</html>",'<script id="fullOnlineSemanticData" type="application/json">'+safely+
          '</script>\n<script>\n'+add+'\n</script>\n</html>').encode()
    serve=once(serve,'HTML_SHA="'+HTML_SHA+'"','HTML_SHA="'+sha(html)+'"')
    token="        page=page.replace('NAME_LOCAL_TOKEN_VALUE',self.server.token)"
    serve=once(serve,token,
               """        page=page.replace('<script id="fullOnlineSemanticData"', '<script nonce="'+nonce+'" id="fullOnlineSemanticData"')\n"""+token)
    return {"START_RU.html":html,"serve.py":serve.encode(),**runtime},projection


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("merged","semantic","proof","catalog","rom","mask","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    files,d=assemble(a.merged,a.semantic,a.proof,a.catalog,a.rom,a.mask)
    a.out.mkdir(exist_ok=True)
    need(not list(a.out.iterdir()),"use an empty new output directory")
    for k,raw in files.items():
        with (a.out/k).open("xb") as f:f.write(raw)
        if k=="observer":os.chmod(a.out/k,0o500)
        print(sha(raw),k)
    print("PASS B25 overlay with 99 structures, 16 RAW contexts, 83 UNKNOWN;"
          f" {len(d['sources'])} exact B25 semantic excerpts; F22C A/B/restore archive verified")


if __name__=="__main__":
    main()
