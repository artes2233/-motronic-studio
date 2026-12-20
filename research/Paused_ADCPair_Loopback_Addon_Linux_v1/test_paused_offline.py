"""Offline paused-protocol constraints. Fake states here are never evidence."""
import copy,json
import paused_contract as C
import paused_proof as P
import fresh_bridge as F

IDS={"job_id":"liveadcjob-"+'a'*32,"run_id":"liveadcrun-"+'b'*32,"launcher_nonce":"c"*48}
PROC={"pid":55,"parent_pid":10,"kernel_start_ticks":898832,"exe_sha256":C.WORKER}
REQ={"schema":C.START,"profile":C.PROFILE,"request_nonce":'d'*32}
M={"schema":C.SESSION,"profile":C.PROFILE,**IDS,"request_nonce":REQ["request_nonce"],"rom_sha256":F.ROM_SHA,
   "mask_sha256":F.MASK_SHA,"worker_sha256":C.WORKER,"worker_source_sha256":C.SOURCE,
   "initial_tape_sha256":C.BASE_TAPE,"process":PROC}
states=[];H=[];pairs=[];pending=None;neg=[]
def nonce(i):return str(i).rjust(32,'0')
def ready():
    x={"status":"READY","revision":0,"pid":55,"horizon":C.HORIZON,"cycle":0,"steps":0,"pc_hex":"2080","native_seq":9,
       "pending":0,"applied_pairs":0,"raw0":433,"raw2":349,"sample_seen":0,"fingerprint":"a"*16}
    states.append(x)
    H.append({"op":"start","request":REQ,"private_input_frame":None,"private_output_frame":F.canonical(x).decode(),
              "next_pause_nonce":nonce(0),"elapsed_ns":2000,"process":PROC})
def body(**data):return {**IDS,"revision":states[-1]["revision"],"pause_nonce":H[-1]["next_pause_nonce"],**data}
def append(op,req,**delta):
    old=states[-1];rev=old["revision"]+1
    msg=C.request_frame(op,req,IDS,old,H[-1]["next_pause_nonce"],len(pairs))
    new={**old,"revision":rev,**delta}
    states.append(new)
    H.append({"op":op,"request":req,"private_input_frame":msg,"private_output_frame":F.canonical(new).decode(),
              "next_pause_nonce":nonce(rev),"elapsed_ns":rev*1000000+2000,"process":PROC})
def denies(name,want,fn):
    try:fn()
    except ValueError as e:
        assert want in str(e),(name,e);neg.append(name);return
    raise AssertionError(name)
def test():
    fixed,tape=C.initial();assert len(F.lines(tape))==2060 and F.sha(tape)==C.BASE_TAPE
    ready()
    append("advance",body(target_model_cycle=1217031),status="PAUSED",cycle=1217032,steps=90120,
         pc_hex="dabb",native_seq=4891,fingerprint="b"*16)
    append("status",body(),status="PAUSED")
    s=body(target_model_cycle=1753111,expected_old_adc0=433,expected_old_adc2=349,new_adc0=719,new_adc2=612)
    for k,v,want in (("expected_old_adc0",432,"EXPECTED_OLD_ADC0"),("new_adc0",1024,"RAW10_RANGE"),
       ("target_model_cycle",1217031,"STAGE_FUTURE"),("target_model_cycle",1753110,"STAGE_TIMING"),
       ("channel",1,"COMMAND_EXACT_FIELDS"),("revision",0,"STALE_REVISION"),("pause_nonce",'f'*32,"STALE_REVISION"),
       ("launcher_nonce","0"*48,"FOREIGN_OR_STALE"),("new_adc2",True,"RAW10_RANGE")):
        denies(k,want,lambda:C.request_frame("stage",{**s,k:v},IDS,states[-1],H[-1]["next_pause_nonce"],0))
    append("stage",s,status="QUEUED",pending=1)
    pairs.append({k:s[k] for k in C.STAGE_FIELDS})
    append("advance",body(target_model_cycle=C.HORIZON),status="PAUSED",cycle=C.HORIZON+1,steps=322000,
        pc_hex="91f8",native_seq=22005,fingerprint="c"*16,pending=0,applied_pairs=1,raw0=719,raw2=612,sample_seen=3)
    append("seal",body(),status="SEALED")
    st,pa,adv=P.validate_history(M,H)
    assert len(st)==6 and len(pa)==1 and len(adv)==2 and len(F.lines(C.effective_tape(tape,pa)))==2062
    for i,key,value,reason in ((3,"private_input_frame","BAD\n","INPUT_MISMATCH"),
        (4,"process",{**PROC,"kernel_start_ticks":PROC["kernel_start_ticks"]+1},"ONE_CHILD_IDENTITY"),
        (2,"next_pause_nonce",nonce(0),"REUSED_REVISION_NONCE"),(4,"elapsed_ns",1000,"NONMONOTONIC")):
        d=copy.deepcopy(H);d[i][key]=value
        denies(key,reason,lambda:P.validate_history(M,d))
    d=copy.deepcopy(H);d[3]["private_output_frame"]=F.canonical({**states[3],"fingerprint":"f"*16}).decode()
    denies("changing_guest_while_queue","GUEST_CHANGED_WHILE_WAITING",lambda:P.validate_history(M,d))
    return {"status":"PASS","scope":"SYNTHETIC HOST PROTOCOL ONLY","native_worker_starts":0,"denials":neg,
            "initial_tape_pinned_sha256":C.BASE_TAPE}
if __name__=="__main__":print(json.dumps(test(),sort_keys=True))

