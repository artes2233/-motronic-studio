#!/usr/bin/env python3
"""Create an offline frontend overlay; no execution of original archives."""
import csv, hashlib, io, json, pathlib, sys, zipfile
PINS={
"Motronic_405_P01_Evidence59.zip":"8a6c3194db7049bf0cc19f826d02dec1c6941bced85bf78729a57baf3c2a5c93",
"Motronic_405_Local_Bench_All_In_One_MUX.zip":"b9cdcc2b71e9a3f0aec90cca6efeefdce1848d4dd6cd28155e0e78b1c3987be6",
"Motronic_405_Fuel62_D9_Native.zip":"74b885076a2bcf0f13eff011dcc4a28294c5f8a625ca401c5644e7a61b04de93",
"Motronic_P06_KB43_Warm_Phase_Slot_Mask_Delta.zip":"2b37e815824827802ad8efb8a630017a0e2f9d8f6c2581a77fc18a6283536d4b",
"Motronic_405_KB43_Reconciled.zip":"1c9a35b10bd5d52c24c5ddeee7a09a908a4dd9a41578d0b8db40e96ae342b7de"}
ROOT=pathlib.Path(__file__).resolve().parent
def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def read(z,n,sep=","):
    return list(csv.DictReader(io.StringIO(z.read(n).decode()),delimiter=sep))
def build(inputs,dest):
    for n,d in PINS.items():
        if digest(inputs/n)!=d:raise ValueError("Wrong SHA "+n)
    ez,bz,fz,pz=[zipfile.ZipFile(inputs/n) for n in list(PINS)[:4]]
    for z in (ez,bz,fz,pz):
        if z.testzip():raise ValueError("CRC")
    runs=[]
    def run(id,label,source,rows):
        if any(x["tick"]>y["tick"] for x,y in zip(rows,rows[1:])):raise ValueError("time order "+id)
        runs.append(dict(id=id,label=label,source=source,rows=rows))
    def row(t,field,raw,sample,kind,seq,detail="",repeat=""):
        return dict(tick=t,field=field,raw=raw,sample=sample,kind=kind,seq=str(seq),detail=detail,repeat=repeat)
    rows=[];prev=None
    compact=read(ez,"compact_fields.csv")
    frames=sorted(set(int(x["frame"]) for x in compact))
    for n in frames:
        group=[x for x in compact if int(x["frame"])==n]
        if [int(x["index"]) for x in group]!=list(range(8)):raise ValueError("frame order")
        payload=bytes(int(x["raw"]) for x in group).hex().upper()
        done=int(group[0]["frame_done"])
        for x in group:
            t=int(x["read_tick"])
            if int(x["frame_done"])!=done or done-t!=int(x["age_at_frame_done"]) or not t<=int(x["tx_tick"])<=int(x["done_tick"])<=done:raise ValueError("age witness")
            rows.append(row(done,x["address"],int(x["raw"]),t,"compact_byte",n,"index="+x["index"]+"; payload="+payload,"same_payload" if prev==payload else ""))
        prev=payload
    run("archive:compact","Архив: stock compact B25","Evidence59/compact_fields.csv",rows)
    rows=[]
    for i,x in enumerate(read(ez,"trim_comparison.csv"),1):
        tick=int(x["publish_tick"]);readtick=int(x["read_tick"])
        rows.append(row(tick,"44D4",int(x["mantissa"]),readtick,"trim_consumer",i,"9B83; private VM derivative; stage="+x["stage"]+"; control="+x["control"]+"; coefficient="+x["coefficient"]))
        rows.append(row(tick,"464A",int(x["exponent"]),readtick,"trim_consumer",i,"9B83; private VM derivative; input exponent"))
    run("archive:trim","Архив: частная VM-коррекция (не stock)","Evidence59/trim_comparison.csv",rows)
    for v in ("B20","B25","CFAF"):
        rows=[]
        for i,x in enumerate(read(fz,v+"/cam_phase_native.csv",";"),1):
            t=int(x["cycle"]);a8=int(x["after_a8"])
            rows.append(row(t,"A8",a8,t,"phase_observer",i,"PC="+x["actual_pc"]+"; before="+x["before_a8"]+"; A9="+x["after_a9"]))
            rows.append(row(t,"A8.6",int(bool(a8&64)),t,"phase_observer",i,"PC="+x["actual_pc"]+"; цифровой признак модели"))
        run("archive:fuel62:"+v,"Архив Fuel62 "+v+" · наблюдатель фазы","Fuel62/"+v+"/cam_phase_native.csv",rows)
    mask=read(pz,"mask_witness.csv")
    for case in sorted(set(x["case"] for x in mask)):
        rows=[]
        for i,x in enumerate(y for y in mask if y["case"]==case):
            t=int(x["mask_cycle"])
            rows.append(row(t,"6041",int(x["actual_hex"],16),t,"mask_observer",i,"slot="+x["slot"]+"; "+x["mode"]+"; no physical mapping"))
        run("archive:mask:"+case,"Архив масок "+case,"P06/mask_witness.csv",rows)
    html=bz.read("Motronic405_Local.html").decode()
    data=json.dumps(runs,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    panel=(ROOT/"panel.html").read_text()
    script=(ROOT/"journal.js").read_text()
    first="<script>"
    if html.count('<div id="graphs"></div>')!=1:raise ValueError("base changed")
    # UI module before original inline app; DOM panel already exists.
    html=html.replace(first,panel+"\n<script>\n"+script+"\nconst JournalUI=makeJournalUI("+data+");\n</script>\n"+first,1)
    patches=[
        ("const parsed=Bench.trace(res.trace_csv);\n draw(parsed);","const parsed=Bench.trace(res.trace_csv);\n JournalUI.trace(res.trace_csv,'batch-VM');\n draw(parsed);"),
        ("el('mux_witness').replaceChildren();\n }","el('mux_witness').replaceChildren();\n }"),
        ("if(res.status==='cancelled'){liveReset();","if(res.status==='cancelled'){JournalUI.end('cancelled');liveReset();"),
        ("liveSession=res.session;liveProfile=res.profile;liveMetrics(res.state,res.profile);","JournalUI.receipt(res,op);liveSession=res.session;liveProfile=res.profile;liveMetrics(res.state,res.profile);"),
        ("const parsed=Bench.trace(res.trace_csv);draw(parsed);","const parsed=Bench.trace(res.trace_csv);JournalUI.trace(res.trace_csv,'sealed-VM');JournalUI.end('sealed');draw(parsed);"),
        ("function liveReset(){\n liveSession=null;","function liveReset(){\n JournalUI.end('lost-or-reset');\n liveSession=null;"),
        ("const parsed=Bench.trace(await f.text());draw(parsed);","const imported=await f.text();const parsed=Bench.trace(imported);JournalUI.trace(imported,'imported-unverified');draw(parsed);")
    ]
    for old,new in patches:
        if html.count(old)!=1:raise ValueError("hook mismatch "+old)
        html=html.replace(old,new,1)
    dest.mkdir(parents=True,exist_ok=True)
    (dest/"Motronic405_Local.html").write_text(html)
    (dest/"archive_runs.json").write_text(json.dumps(runs,ensure_ascii=False,separators=(",",":"))+"\n")
    (dest/"input_sha256.json").write_text(json.dumps(PINS,indent=2)+"\n")
    fixtures={}
    for v in ("B20","B25","CFAF"):
        rr=[json.loads(x) for x in fz.read(v+"/receipts.jsonl").decode().splitlines()]
        fixtures[v]={"receipts":[x for x in rr if "id" in x],"trace":fz.read(v+"/trace.csv").decode()}
    (dest/"fixtures.json").write_text(json.dumps(fixtures,separators=(",",":")))
    print("archive",len(runs),"runs",sum(len(r["rows"]) for r in runs),"rows")
    print("base HTML",hashlib.sha256(bz.read("Motronic405_Local.html")).hexdigest())
    print("new HTML",digest(dest/"Motronic405_Local.html"))
if __name__=="__main__":build(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]))
