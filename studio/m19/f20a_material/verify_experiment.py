"""Independent, read-only checker for this model-only F20A experiment.
It does not start, modify or control an ECU/VM.
"""
from pathlib import Path
import argparse,csv,collections,hashlib,io,json,re

ROOT=Path(__file__).resolve().parent
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
TAPE="aca734a2da6c0c5f12b56b9bf787ec0dc6c7c0c116a029734afc8ea21225cde2"
CONFIG="06b506c39856141e0244eed6055dcc5a602d0f4a3c46fda816302ed952c4e973"
WORKER="c8d428dca36c036c26e8546e168f307450a45bbf4de107d5c7f76c398a627cb4"
DERIVATIVE="3eb328b7a6f4ae91b9c50ebc49b984676f87d97dd18d4d219e8e91fe9d7bbe1e"
HORIZON=8164539
MAP,BODY,END,CELL=0xf20a,0xf21b,0xf245,0xf22c
CALL=33; OLD=85; NEW=86
NATIVE=("adc_conversions.csv","adc_lifecycle.csv","adc_ram_access.csv","adc_result_reads.csv",
        "bus_outputs.csv","diagnostics.csv","engine_status.csv","exchange.csv","maps.csv","speed.csv","summary.txt","trace.csv")
EXTRAS=("fallback_io.csv","map_reads.csv","map_calls.csv","vm_transactions.csv")
def need(c,m):
    if not c:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return (json.dumps(x,sort_keys=True,separators=(",",":"))+"\n").encode()
def path(p,cap):
    with p.open("rb") as f:b=f.read(cap+1)
    need(len(b)<=cap,"unexpected file "+p.name)
    return b
def exact(p,digest,cap,length=None):
    b=path(p,cap)
    need(sha(b)==digest and (length is None or len(b)==length),"input SHA "+p.name)
    return b
def manifest(files):
    return {k:{"bytes":len(v),"sha256":sha(v)} for k,v in sorted(files.items())}
def csvread(b,name):
    need(b.endswith(b"\n") and b"\r" not in b,"unsealed CSV "+name)
    r=csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";")
    out=list(r)
    need(r.fieldnames and len(set(r.fieldnames))==len(r.fieldnames),"duplicate CSV keys")
    need(all(None not in x and all(v is not None and (v!="" or name=="exchange.csv") for v in x.values()) for x in out),"CSV shape "+name)
    return out
def h(x):return int(x,16)
def i(x):return int(x)
def bucket(rows,key):
    d=collections.defaultdict(list)
    for r in rows:d[i(r[key])].append(r)
    return d
def stable_order(rows,number="seq"):
    need([i(x[number]) for x in rows]==list(range(1,len(rows)+1)),"native sequence closure")
    need(all(i(a["tick"])<=i(b["tick"]) for a,b in zip(rows,rows[1:])),"native clock order")
def terminal(files,mode,tape_rows):
    m={}
    for part in files["summary.txt"].decode("ascii").strip().split():
        k,v=part.split("=");need(k not in m,"duplicate summary key");m[k]=v
    required={"status":"complete","ROM_check":"PASS","offline_no_uart_client":"1",
              "resets":"0","watchdog":"0","HSI_lost":"0","HSO_overwrite":"0",
              "overruns":"0","collisions":"0","mask":"stock_B25"}
    need(all(m.get(k)==v for k,v in required.items()),"stock VM summary")
    end,steps={"A":(8164540,611161),"B":(8164550,611162)}[mode]
    need(m["events"]==f"{tape_rows}/{tape_rows}","input tape count, not observer")
    need((i(m["model_cycles"]),i(m["steps"]))==(end,steps),"terminal summary")
    r=csvread(files["trace.csv"],"trace")
    need((r[-1]["cycles"],r[-1]["step"])==(str(end),str(steps)) and
        (r[0]["cycles"],r[0]["step"])==("0","0"),"terminal trace")
    need(all(i(a["cycles"])<i(b["cycles"]) and i(a["step"])<i(b["step"])
        for a,b in zip(r,r[1:])),"trace ordering")
    n=sum(files[k].count(b"\n")-1 for k in ("adc_lifecycle.csv","adc_ram_access.csv","adc_result_reads.csv"))
    return {"input_events":tape_rows,"observer_events":n,"map_calls":98,
            "steps":steps,"trace_rows":len(r),"requested_tick":HORIZON,"terminal_tick":end,
            "overshoot_ticks":end-HORIZON,"end_44D8_raw":i(r[-1]["44D8"]),"end_457C_raw":i(r[-1]["457C"]),
            "end_R8C_raw":i(r[-1]["R8C"]),"stock_ROM_check":"PASS"}

def facts(rom,mask):
    read=lambda a,n:rom[a-0x8000:a-0x8000+n]
    need(read(0x823a,2)==b"\x42\x20" and read(0xf910,2)==b"\x0a\xf2","descriptor selection")
    need(int.from_bytes(read(0xf8ce,2),"little")==0xf8ce and
         0xf8ce+(0x2042&0x1ffe)==0xf910,"directory relation")
    need(read(0xc312,12).hex()=="a13a821aef2473c701634649","exact native call/store code")
    need(read(0xe0b6,4).hex()=="a301cc44","E0B6 excerpt")
    axes=[]
    for p,n,reg in [(MAP,6,0xcd),(MAP+8,7,0xcb)]:
        a=read(p,2+n);need(a[:2]==bytes([reg,n]),"F20A axis header")
        axes.append([256-sum(a[j+2:]) for j in range(n)])
    need(axes==[[20,30,45,65,90,125],[0,8,16,32,64,96,160]],"F20A RAW knots")
    body=read(BODY,END-BODY)
    need(sha(body)=="856f5b696702be208252d302891d5eb43ad54d609d421f6b45871dd6b556fe9f","F20A body pin")
    need(CELL==BODY+2*7+3 and body[CELL-BODY]==OLD,"F20A qualified targeted cell")
    k=CELL-0x8000
    # Only derive a digest; the changed virtual ROM is never written or returned.
    volatile_sha=sha(rom[:k]+bytes([NEW])+rom[k+1:])
    need(volatile_sha==DERIVATIVE,"virtual one-cell digest")
    need([mask[p-0x2000:p-0x2000+4].hex() for p in (0x3640,0x3657,0x3703,0x3722)]==
         ["a21b4889","a24c4c3d","7a4c49db","764c49f0"],"mask native reader bytes")
    return read,axes,body,volatile_sha

def bracket(knots,v):
    if v<=knots[0]:return 0,0,1
    for j in range(len(knots)-1):
        a,b=knots[j:j+2]
        if v<b:return j,v-a,b-a
    return len(knots)-1,0,1

def lerp(a,b,f,d):
    delta=(b-a)*f
    return a+((1 if delta>=0 else -1)*(abs(delta)//d))
def expected_call(qbits,cd,cb,axes):
    r,f,d=bracket(axes[0],cd)
    c,x,y=bracket(axes[1],cb)
    need(r<5 and c<6,"scope is this natural tape only")
    nxt=r+1
    formula=lambda row:lerp(256*qbits[row*7+c],256*qbits[row*7+c+1],x,y)
    addr=lambda row,col:BODY+row*7+col
    reads=[(pc,addr(a,b)) for a in (r,nxt) for pc,b in ((0x36fc,c+1),(0x3703,c),(0x3722,c))]
    return lerp(formula(r),formula(nxt),f,d),reads

TRANSACTIONS=(
 ("2907092","220506","33","APPLY_PRIVATE_VM","c316","f22c","85","86","1"),
 ("2908758","220622","33","RESTORE_PRIVATE_VM","c31e","f22c","86","85","0"))
def audit(files,mode,rom,mask,tape_rows):
    t=terminal(files,mode,tape_rows)
    read,axes,body,volatile_sha=facts(rom,mask)
    calls=csvread(files["map_calls.csv"],"map calls")
    rows=csvread(files["map_reads.csv"],"map reads")
    io_rows=csvread(files["fallback_io.csv"],"fallback")
    tx=csvread(files["vm_transactions.csv"],"transactions")
    txk=("tick","step","call_id","phase","pc","cpu_addr","before","after","rom_delta_bytes")
    need(tuple(tuple(r[k] for k in txk) for r in tx)==(TRANSACTIONS if mode=="B" else ()),"one-cell isolation/restore protocol")
    stable_order(rows);stable_order(io_rows)
    cgroups=bucket(calls,"call_id");rgroups=bucket(rows,"call_id");iogr=bucket(io_rows,"source_call_id")
    need(list(cgroups)==list(rgroups)==list(range(1,99)) and len(rows)==2402,"all natural map calls")
    ids=[]
    for call,recs in cgroups.items():
        need([(r["phase"],r["pc"],r["next"]) for r in recs]==[
            ("ENTER","c312","c316"),("STORE_4663","c319","c31e"),("STORE_44CC","c356","c35b")],"specific native call path")
        a,s,l=recs
        ticks=[i(v["tick"]) for v in recs]
        need(ticks==sorted(ticks) and all(v["cd"]==a["cd"] and v["cb"]==a["cb"]
             and v["rw6e"]=="63694" and i(v["r27"])&1==0 for v in recs),"stable path context")
        need(a["r1a"]==str(0x823a),"native R1A descriptor")
        reads=rgroups[call]
        need(all(ticks[0]<=i(r["tick"])<=ticks[1] and i(a["step"])<=i(r["step"])<i(s["step"])
             for r in reads),"read outside native call window")
        need([(h(r["pc"]),h(r["cpu_addr"])) for r in reads[:4]]==[
             (0x3640,0x823a),(0x3640,0x823b),(0x3657,0xf910),(0x3657,0xf911)],"actual descriptor/slot read")
        effective=list(body)
        if mode=="B" and call==CALL:effective[CELL-BODY]=NEW
        pred,selected=expected_call(effective,i(a["cd"]),i(a["cb"]),axes)
        body_reads=[r for r in reads if BODY<=h(r["cpu_addr"])<END]
        need([(h(r["pc"]),h(r["cpu_addr"])) for r in body_reads]==selected,"physical read address and instruction")
        for r in reads:
            addr=h(r["cpu_addr"])
            need((MAP<=addr<END or addr in (0x823a,0x823b,0xf910,0xf911)) and
                 i(r["raw"])==(effective[addr-BODY] if BODY<=addr<END else read(addr,1)[0]),"raw byte differs from exact active view")
        need(i(s["q8_8"])==pred and i(s["ram4663"])==pred//256,"independent fixed-point prediction and actual RAM store")
        p=[r for r in iogr[call] if r["pc"]=="c34a"]
        need([(r["kind"],r["cpu_addr"],i(r["raw"])) for r in p]==[
              ("r","ea16",214),("r","ea17",169)] and all(ticks[1]<i(r["tick"])<ticks[2] for r in p),
              "actual native divisor address bytes")
        q=(25*i(s["ram4663"])*i(l["w4472"])//(214+256*169)+i(l["b465b"]))&65535
        need(i(l["w68_plus_0x16"])==43478 and i(l["ram44cc"])==q,"native lookup consumer 44CC")
        stores=[r for r in iogr[call] if r["pc"]=="c356"]
        need([(r["kind"],r["cpu_addr"],i(r["raw"])) for r in stores]==[
              ("w","44cc",q&255),("w","44cd",q>>8)] and all(i(r["tick"])==ticks[2] for r in stores),
              "native C356 write bytes")
        ids.append({"call_id":call,"enter_tick":ticks[0],"store_4663_tick":ticks[1],"store_44cc_tick":ticks[2],
                    "cd":i(a["cd"]),"cb":i(a["cb"]),"observed_raw_q8":pred,"observed_raw_4663":i(s["ram4663"]),
                    "observed_raw_44cc":q})
    obj=ids[32];match=ids[34]
    need((obj["enter_tick"],obj["cd"],obj["cb"])==(2907092,45,35),"qualified reference input")
    need(obj["observed_raw_q8"]==(22688 if mode=="B" else 22456),"treatment reference")
    need(match["cd"]==obj["cd"] and match["cb"]==obj["cb"] and match["observed_raw_q8"]==22456,
         "first comparable post-restore sample")
    load=[r for r in iogr[CALL] if r["pc"]=="e0b6"]
    want=obj["observed_raw_44cc"]
    need([(r["kind"],r["cpu_addr"],i(r["raw"])) for r in load]==[
           ("r","44cc",want&255),("r","44cd",want>>8)] and i(load[0]["tick"])==i(load[1]["tick"]),
           "ordered E0B6 native reread")
    s_tick=obj["store_44cc_tick"];r_tick=i(load[0]["tick"])
    need(s_tick<r_tick and not any(r["kind"]=="w" and h(r["cpu_addr"]) in (0x44cc,0x44cd)
         and s_tick<i(r["tick"])<=r_tick for r in io_rows),"intervening write before fallback use")
    adr=csvread(files["adc_ram_access.csv"],"ADC watched RAM")
    rb=[r for r in adr if r["pc"]=="e0c1" and r_tick<i(r["cycle"])<=r_tick+64 and r["kind"]=="w"]
    need([(r["address_hex"],i(r["value"])) for r in rb]==[("8c",want&255),("8d",want>>8)]
         and i(rb[0]["cycle"])==i(rb[1]["cycle"]) and i(rb[1]["seq"])==i(rb[0]["seq"])+1,
         "R8C fallback result exact paired observation")
    body_witnesses=[r for r in rgroups[CALL] if BODY<=h(r["cpu_addr"])<END]
    target={"summary":obj,"body_reads":body_witnesses,"fallback_reads_44cc":load,"r8c_store":rb}
    return {"terminal":t,"scope":"NATIVE_MODEL_ONLY","body_calls_verified":len(ids),
            "observed_byte_reads":len(rows),"target":target,"matched_inputs_after_restore":match,
            "transient_address":"F22C" if mode=="B" else None,"qualified_cell_rom_digest":volatile_sha if mode=="B" else None}

def get_pack(root,name,all_members):
    d=root/name
    need(d.is_dir() and {p.name for p in d.iterdir()}==set(all_members),"exact output members "+name)
    return {k:path(d/k,4*1024*1024) for k in all_members}

def negative(fa,fb,rom,mask,n):
    results={}
    def mutate(f,name,original,replacement):
        o=dict(f)
        need(original in o[name],"negative fixture absent")
        o[name]=o[name].replace(original,replacement,1)
        return o
    ghost=lambda f,name,v:dict(f,**{name:v})
    cases={
     "same_RAW_wrong_neighbor_address":mutate(fb,"map_reads.csv",b"804;2908134;220591;33;36fc;f22d;114\n",
                                             b"804;2908134;220591;33;36fc;f226;114\n"),
     "reuse_control_native_reads_in_treatment":ghost(fb,"map_reads.csv",fa["map_reads.csv"]),
     "phantom_second_delta":mutate(fb,"vm_transactions.csv",b";f22c;85;86;1\n",b";f22c;85;86;2\n"),
     "unrestored_candidate":ghost(fb,"vm_transactions.csv",b"".join(fb["vm_transactions.csv"].splitlines(keepends=True)[:-1])),
     "wrong_descriptor":mutate(fb,"map_reads.csv",b"786;2907126;220508;33;3640;823a;66\n",
                                b"786;2907126;220508;33;3640;823a;68\n"),
     "forged_after_restore_store":mutate(fb,"map_calls.csv",b";22456;87;520;59904;43478;7200;156;68\n",
                                         b";22688;88;520;59904;43478;7200;156;68\n"),
     "off_by_one_terminal":mutate(fb,"summary.txt",b"model_cycles=8164550",b"model_cycles=8164539"),
     "wrong_fallback_word":mutate(fb,"fallback_io.csv",b"143;2974902;225455;33;r;e0b6;44cc;7\n",
                                  b"143;2974902;225455;33;r;e0b6;44cc;6\n"),
    }
    for label,pack in cases.items():
        try:audit(pack,"B",rom,mask,n)
        except ValueError as e:results[label]=str(e)
        else:raise ValueError("accepted negative case "+label)
    return results

def validate(root,receipt_path,rom,mask,tape_rows,check_all):
    rec_data=path(receipt_path,65536);ledger=json.loads(rec_data)
    r={x["label"]:x for x in ledger["runs"]}
    need(len(r)==len(ledger["runs"]) and
      set(r) in [set(("A","B","Restock","B_repeat")),set(("A","B","Restock","B_repeat","baseline_passive"))],
      "separate launcher record roles")
    need(len({v["launcher_nonce"] for v in r.values()})==len(r) and
        len({v["pid_observed_by_launcher"] for v in r.values()})==len(r),
        "distinct processes and nonce")
    need(ledger["original_input_hashes"]=={"rom":ROM,"mask":MASK,"worker":WORKER,
         "input_tape":TAPE,"scenario":CONFIG} and ledger["input_tape_rows"]==tape_rows
        and ledger["requested_model_cycles"]==HORIZON and ledger["original_hashes_rechecked_after_all"],
        "exact launch receipt inputs")
    for name,r1 in r.items():
        expected="one_cell" if name in ("B","B_repeat") else ("passive_reference" if name=="baseline_passive" else "read_only")
        need(r1["mode"]==expected and r1["worker_sha256"]==
            ("ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416" if name=="baseline_passive" else WORKER)
            and r1["exit"]==0 and 0<r1["elapsed_monotonic_ns"]<=17_000_000_000 and
            re.fullmatch("[a-f0-9]{48}",r1["launcher_nonce"]) and r1["pid_observed_by_launcher"]>0,
            "launcher exact mode or status")
        ext=path(root/(name+".external_stdout.log"),8192)
        need(sha(ext)==r1["stdout_sha256"]==r1["files"]["summary.txt"]["sha256"],"independent captured stdout")
    need(r["A"]["files"]==r["Restock"]["files"] and r["B"]["files"]==r["B_repeat"]["files"],
        "deterministic fresh restarts")
    if "baseline_passive" in r:
        need({k:r["A"]["files"][k] for k in NATIVE}==r["baseline_passive"]["files"],
           "passive observer against previous runner")
    fa=get_pack(root,"A",NATIVE+EXTRAS);fb=get_pack(root,"B",NATIVE+EXTRAS)
    need(manifest(fa)==r["A"]["files"] and manifest(fb)==r["B"]["files"],"exact native member hashes")
    if check_all:
        for n in ("Restock","B_repeat","baseline_passive"):
            if n in r:need(manifest(get_pack(root,n,NATIVE if n=="baseline_passive" else NATIVE+EXTRAS))==r[n]["files"],
                           "repeated process outputs "+n)
    out_a=audit(fa,"A",rom,mask,tape_rows);out_b=audit(fb,"B",rom,mask,tape_rows)
    prefixes={}
    for key in ("map_reads.csv","map_calls.csv","fallback_io.csv","adc_lifecycle.csv","adc_result_reads.csv",
                "adc_ram_access.csv","trace.csv","speed.csv","diagnostics.csv","engine_status.csv","maps.csv","bus_outputs.csv","exchange.csv","adc_conversions.csv"):
        n=[]
        for pack in (fa,fb):
            rs=csvread(pack[key],key)
            t=next(k for k in ("tick","cycle","cycles","ack_cycle") if k in rs[0])
            n.append([x for x in rs if i(x[t])<2907092])
        need(n[0]==n[1],"matched pre-intervention observations "+key)
        prefixes[key]=len(n[0])
    return {"scope":"QUALIFIED_ONE_CELL_IN_CONTROLLED_MODEL; NOT_ECU_OR_UI_PERMISSION",
            "launch_receipts_sha256":sha(rec_data),"matched_pre_change_rows":prefixes,
            "same_mode_restart_members":len(r["A"]["files"]),"same_mode_treatment_repeat_members":len(r["B"]["files"]),
            "passive_reference_native_files_same":len(NATIVE) if "baseline_passive" in r else 0,
            "replay_outputs_read":check_all,
            "control":out_a,"treatment":out_b,"adversarial_rejections":negative(fa,fb,rom,mask,tape_rows),
            "interpretation_units":"UNKNOWN","all_other_cells_read_only":True,
            "single_patch_offset_decimal":29228,"raw_cell":"F22C","rom_changed_on_disk":False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rom",type=Path,required=True);p.add_argument("--mask",type=Path,required=True)
    p.add_argument("--captures",type=Path,required=True)
    p.add_argument("--report",type=Path)
    p.add_argument("--all-outputs",action="store_true")
    a=p.parse_args()
    rom=exact(a.rom,ROM,32768,32768);mask=exact(a.mask,MASK,8192,8192)
    tape=exact(ROOT/"input_tape.csv",TAPE,65536)
    exact(ROOT/"scenario.json",CONFIG,16384)
    out=validate(a.captures,a.captures/"launch_receipts.json",rom,mask,tape.count(b"\n"),a.all_outputs)
    if a.report:
        with a.report.open("xb") as f:f.write(canonical(out))
    print("PASS F20A: whole A/B natural read/consumer traces, exact single-cell restore and deterministic clean reset")
    print(out["control"]["target"]["summary"])
    print(out["treatment"]["target"]["summary"])
    print(out["adversarial_rejections"])
if __name__=="__main__":main()

