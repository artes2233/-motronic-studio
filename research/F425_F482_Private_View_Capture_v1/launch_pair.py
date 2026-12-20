#!/usr/bin/env python3
"""One matched A and then one fixed B, only after exact M13 A parity. Offline Linux only."""
from pathlib import Path
import argparse,io,json,platform,resource,secrets,stat,subprocess,tempfile,time,zipfile
from prepare_fixed import M13,M13_REC,PREFIX,DOT49,FUEL,STOP,sha,need,sealed
HERE=Path(__file__).resolve().parent
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER="503b20ebf51950c12f95d2f62798cca2184774986e141c73601fba49a6514bf4"
PROFILE="B25_7951_F425_F482_CD66_D2_30_PRIVATE_VIEW_ONLY"
M13_ROLES={"native_steps.csv":3*1024*1024,"native_access.csv":3*1024*1024,"windows.csv":8192,
           "applied_inputs.csv":512*1024,"summary.txt":2048}
ROLES={**M13_ROLES,"view_events.csv":4096,"view_reads.csv":8192,"ad_chain.csv":256*1024,"ad_compare_steps.csv":8192}
SCHEMA="motronic405-f425-f482-private-view-pair-receipt.v1"
def reg(p,cap,pin=None):
    s=p.lstat();need(stat.S_ISREG(s.st_mode) and s.st_size<=cap,"REGULAR_BOUNDED:"+str(p))
    if pin is not None:return sealed(p,cap,pin)
    with p.open("rb") as f:b=f.read(cap+1)
    need(len(b)<=cap,"MEMBER_READ_BOUND:"+p.name);return b
def canon(r):return (json.dumps(r,sort_keys=True,indent=2,ensure_ascii=True)+"\n").encode("ascii")
def digest(b):return {"bytes":len(b),"sha256":sha(b)}
def put(p,b):
    with p.open("xb") as f:f.write(b)
def limits():
    for k,n in ((resource.RLIMIT_CPU,12),(resource.RLIMIT_AS,768*1024*1024),
                (resource.RLIMIT_FSIZE,3*1024*1024),(resource.RLIMIT_CORE,0)):
        resource.setrlimit(k,(n,n))
def native_run(dst,case,mode,assets):
    case_root=dst/case;case_root.mkdir(mode=0o700)
    target=case_root/"native"
    run_id="f482run-"+secrets.token_hex(16);nonce=secrets.token_hex(24)
    with tempfile.TemporaryDirectory(prefix=".private-model-",dir=case_root) as td:
        stage=Path(td)
        for n,b in assets.items():put(stage/n,b)
        (stage/"worker").chmod(0o500)
        t0=time.time_ns();m0=time.monotonic_ns()
        with (case_root/"worker.stdout").open("xb") as f:
            with subprocess.Popen([*(str(stage/n) for n in ("worker","rom","mask","tape")),str(target),mode],
                                  cwd=stage,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,
                                  env={"LANG":"C","LC_ALL":"C"},preexec_fn=limits) as child:
                pid=child.pid
                try:code=child.wait(timeout=25)
                except subprocess.TimeoutExpired:child.kill();child.wait();code=124
        ended=time.time_ns();monotonic=time.monotonic_ns()-m0
        for n,b in assets.items():need(reg(stage/n,len(b))==b,"PRIVATE_STAGE_INPUT_UNCHANGED:"+n)
    std=reg(case_root/"worker.stdout",8192)
    seen={p.name for p in target.iterdir()} if target.is_dir() else set()
    need(seen<=set(ROLES),"UNEXPECTED_NATIVE_OUTPUT_ROLE")
    raw={n:reg(target/n,ROLES[n]) for n in sorted(seen)}
    terminal=None
    if code in (0,3):
        need(seen==set(ROLES) and std==raw["summary.txt"],"NATIVE_COMPLETE_SUMMARY_BINDING:"+case)
        terminal=dict(x.split("=",1) for x in std.decode("ascii").split())
    entry={"case":case,"mode":mode,"run_id":run_id,"launch_nonce":nonce,"pid":pid,"exit_code":code,
           "started_ns":t0,"finished_ns":ended,"elapsed_monotonic_ns":monotonic,
           "worker_stdout":digest(std),"native":{n:digest(b) for n,b in raw.items()},"terminal":terminal}
    return entry,raw
def go(a):
    need(platform.system()=="Linux" and platform.machine()=="x86_64","LINUX_X86_64_PIN")
    m13_raw=sealed(a.m13,1024*1024,M13)
    with zipfile.ZipFile(io.BytesIO(m13_raw)) as z:
        historical=z.read("receipt.json");need(sha(historical)==M13_REC,"M13_DETACHED_BASE")
        historical_receipt=json.loads(historical)
        baseline={}
        for k,v in M13_ROLES.items():
            need(z.getinfo("native/"+k).file_size<=v,"M13_MEMBER_BOUND")
            b=z.read("native/"+k)
            need(digest(b)==historical_receipt["capture_members"][k],"M13_BASE_ROLE_HASH")
            baseline[k]=b
    assets={"rom":reg(a.rom,32768,ROM),"mask":reg(a.mask,8192,MASK),"worker":reg(HERE/"f482_fixed_observer",524288,WORKER),
            "tape":reg(HERE/"input_tape.csv",73195,PREFIX)}
    a.out.mkdir(exist_ok=False,mode=0o700);dst=a.out.resolve()
    ar,af=native_run(dst,"A","stock",assets)
    parity={n:{"M13_sha256":sha(b),"A_sha256":sha(af[n]) if n in af else None,
               "matches_byte_for_byte":n in af and af[n]==b} for n,b in baseline.items()}
    okA=ar["exit_code"]==0 and all(x["matches_byte_for_byte"] for x in parity.values())
    runs=[ar]
    if okA:
        br,bf=native_run(dst,"B","f482",assets);runs.append(br)
    a_after=reg(a.rom,32768,ROM);m_after=reg(a.mask,8192,MASK)
    need(a_after==assets["rom"] and m_after==assets["mask"],"ORIGINAL_FILES_UNCHANGED")
    label=("CAPTURED_A_AND_B" if okA and runs[1]["exit_code"]==0 else "PARTIAL_B" if okA else "BLOCKED_STOCK_PRECONDITION")
    lead={"schema":SCHEMA,"status":label,"profile":PROFILE,"batch_id":"f482batch-"+secrets.token_hex(16),
          "process_count":len(runs),"pinned_M13_capture_sha256":M13,"pinned_M13_receipt_sha256":M13_REC,
          "reference_stock_run_id":historical_receipt["run_id"],"M13_stock_native_parity_A":parity,
          "target":{"table":"F425","row_index":5,"column_index":1,"address":"f482","cd":66,"d2":30,"b6":0,
                    "stock_raw":66,"effective_raw":67,"fetched_pc":"36f0","step":414806,"tick":5516150,
                    "native_seq":449,"restore_before_tick_end":5516162,"mutable_slots":0,"expected_view_hit_count":1},
          "dot49_source_sha256":DOT49,"fuel_source_sha256":FUEL,"requested_tick":STOP,
          "input_identity":{n:digest(b) for n,b in assets.items()},
          "original_files_after":{"rom":digest(a_after),"mask":digest(m_after)},
          "runs":runs,
          "scope":{"model_only":True,"fixed_data_read_view":True,"writes_original_or_guest_memory":False,
                   "arbitrary_writes":False,"physical_ecu":False,"external_transport":False,
                   "export_modified_rom":False,"whole_state_rollback":False}}
    payload=canon(lead);put(dst/"pair_receipt.json",payload)
    print("PAIR",label,sha(payload),dst/"pair_receipt.json","exact stock map parity",sum(x["matches_byte_for_byte"] for x in parity.values()))
    for x in runs:
        print(x["case"],x["mode"],x["run_id"],x["pid"],x["exit_code"],x["terminal"])
    return label
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("m13","rom","mask","out"):p.add_argument(k,type=Path)
    a=p.parse_args()
    # Preserve an explicit partial receipt and files rather than silently erasing a bad result.
    go(a)
