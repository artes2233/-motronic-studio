"""Pure authority and source rules for the paused B25 ADC0/ADC2 prototype."""
import re
import fresh_bridge as F

PROFILE="B25_7951_MANUAL_ADC0_ADC2_FIXED_TIMING_VM_ONLY"
START="motronic405-live-adc-start.v1"
SESSION="motronic405-live-adc-session.v1"
RECEIPT="motronic405-live-adc-receipt.v1"
MANIFEST="motronic405-live-adc-manifest.v1"
PREFIX="/api/mvp03/live-adc/"
ROUTES=("start","status","advance","stage","seal","export","release")
MODE="LOCAL_PAUSED_STOCK_B25_VM"
HORIZON=4_321_019
BASE=(433,222,349,444,555,666,777,888)
MAX_COMMANDS=20
WORKER="db7896492b7f4e5bfc1406010757b331cf8a4181e8b28330407b36f51babed29"
SOURCE="d6413869b223cd6c1aaba902dce1e024567167603755270294f1ab37ef5bbbf5"
ARCHIVE="d7cf0dedc7c46b2bf832a9c3d00357f8b2d5370cc1987437fe080292f36d3539"
BASE_TAPE="eb0aaef85198e4921c34fd968437f1a7d06859d53ca20b5dfaa1fb42735e7e00"
WORKER_EXTRA=("live_inputs.csv","live_boundaries.csv","live_resume.csv")
OBSERVED=tuple("observed/"+n for n in F.NATIVE_NAMES+WORKER_EXTRA)
MEMBERS=set(OBSERVED)|{"initial_tape.csv","effective_tape.csv","fixed_profile.json","session.json","command_history.json","worker.stderr"}
IDS=("job_id","run_id","launcher_nonce")
IDS_PATTERN=(r"liveadcjob-[a-f0-9]{32}",r"liveadcrun-[a-f0-9]{32}",r"[a-f0-9]{48}")
PROC_KEYS=("pid","parent_pid","kernel_start_ticks","exe_sha256")
STATE_KEYS=("status","revision","pid","horizon","cycle","steps","pc_hex","native_seq","pending",
            "applied_pairs","raw0","raw2","sample_seen","fingerprint")
BOUNDARY_CSV="status;revision;pid;cycle;steps;pc_hex;native_seq;pending;applied_pairs;raw0;raw2;sample_seen;fingerprint"
RESUME_CSV="revision;from_step;from_cycle;from_pc_hex;from_native_seq;first_done_step;first_done_cycle;executed_pc_hex;next_pc_hex;first_done_native_seq"
INPUT_CSV="event;revision;queued_tick;target_tick;actual_tick;channel;old_raw10;new_raw10;native_seq;pc_hex"
STAGE_FIELDS=("target_model_cycle","expected_old_adc0","expected_old_adc2","new_adc0","new_adc2")
TEMP_AUTH=("revision","pause_nonce")
need=F.need

def check_keys(x,keys,label):
    need(type(x) is dict and set(x)==set(keys),label)

def integer(x,lo,hi,label):
    need(type(x) is int and lo<=x<=hi,label)
    return x

def hex32(x,label):
    need(type(x) is str and re.fullmatch("[a-f0-9]{32}",x),label)
    return x

def id_check(x):
    need(all(type(x.get(k)) is str and re.fullmatch(p,x[k]) for k,p in zip(IDS,IDS_PATTERN)),"PAUSE_SESSION_ID")

def start_check(x):
    check_keys(x,("schema","profile","request_nonce"),"PAUSE_START_EXACT_FIELDS")
    need(x["schema"]==START and x["profile"]==PROFILE,"PAUSE_START_PROFILE")
    hex32(x["request_nonce"],"PAUSE_START_NONCE")
    return x

def initial():
    config={"schema":"motronic405-bench-v1","rpm_nominal":2000,"adc_raw10":list(BASE),"phase_enabled":True,
            "duration_model_cycles":HORIZON,"steps":[]}
    c,b,h=F.render(config)
    need(F.sha(b)==BASE_TAPE and h==HORIZON and len(F.lines(b))==2060,"PAUSE_EXACT_INITIAL_TAPE")
    return c,b

def identity_fields(x,current):
    id_check(x)
    need(all(x[k]==current[k] for k in IDS),"PAUSE_FOREIGN_OR_STALE_SESSION")

def proc_check(p):
    check_keys(p,PROC_KEYS,"PAUSE_PROCESS_FIELDS")
    for k in PROC_KEYS[:3]:integer(p[k],1,1<<53,"PAUSE_PROCESS_ID_RANGE")
    need(p["exe_sha256"]==WORKER,"PAUSE_PROCESS_BINARY")

def state_check(x,pid):
    check_keys(x,STATE_KEYS,"PAUSE_WORKER_STATE_KEYS")
    need(type(x["status"]) is str and x["status"] in ("READY","PAUSED","QUEUED","SEALED"),"PAUSE_WORKER_STATUS")
    integer(x["pid"],pid,pid,"PAUSE_WORKER_PID")
    integer(x["horizon"],HORIZON,HORIZON,"PAUSE_WORKER_HORIZON")
    for k,lo,hi in (("revision",0,MAX_COMMANDS),("cycle",0,HORIZON+128),("steps",0,500000),
                    ("native_seq",1,F.SEQ_MAX),("pending",0,1),("applied_pairs",0,2),
                    ("raw0",256,767),("raw2",256,767),("sample_seen",0,3)):
        integer(x[k],lo,hi,"PAUSE_WORKER_FIELDS")
    F.hexa(x["pc_hex"])
    need(type(x["fingerprint"]) is str and re.fullmatch("[a-f0-9]{16}",x["fingerprint"]),"PAUSE_STATE_FINGERPRINT")
    return x

def decode_frame(text,pid):
    need(type(text) is str and text.isascii() and 1<len(text)<2048 and text.endswith("\n") and "\n" not in text[:-1],
         "PAUSE_BAD_RESPONSE_FRAME")
    return state_check(F.parse(text.encode()),pid)

def request_frame(op,obj,identity,prev,pause_nonce,accepted):
    extra={"status":(),"advance":("target_model_cycle",),"stage":STAGE_FIELDS,"seal":()}[op]
    check_keys(obj,(*IDS,*TEMP_AUTH,*extra),"PAUSE_COMMAND_EXACT_FIELDS")
    identity_fields(obj,identity)
    need(type(obj["revision"]) is int and obj["revision"]==prev["revision"] and
         hex32(obj["pause_nonce"],"PAUSE_REVISION_NONCE")==pause_nonce and prev["status"]!="SEALED",
         "PAUSE_STALE_REVISION")
    k=prev["revision"]+1
    need(k<=MAX_COMMANDS,"PAUSE_COMMAND_CAP")
    if op=="status":cmd=("OBS",k)
    elif op=="advance":
        t=integer(obj["target_model_cycle"],prev["cycle"]+1,HORIZON,"PAUSE_ADVANCE_FUTURE")
        cmd=("ADVANCE",k,t)
    elif op=="stage":
        t=integer(obj["target_model_cycle"],prev["cycle"]+1024,HORIZON-200000,"PAUSE_STAGE_FUTURE")
        need(prev["cycle"]>=250000 and t%2==1 and accepted<2 and prev["pending"]==0 and
             (not accepted or prev["sample_seen"]==3),"PAUSE_STAGE_TIMING_OR_CAP")
        b0=integer(obj["expected_old_adc0"],prev["raw0"],prev["raw0"],"PAUSE_EXPECTED_OLD_ADC0")
        b2=integer(obj["expected_old_adc2"],prev["raw2"],prev["raw2"],"PAUSE_EXPECTED_OLD_ADC2")
        a0=integer(obj["new_adc0"],256,767,"PAUSE_ADC0_RAW10_RANGE")
        a2=integer(obj["new_adc2"],256,767,"PAUSE_ADC2_RAW10_RANGE")
        need(a0!=b0 and a2!=b2,"PAUSE_PAIR_BOTH_VALUES_MUST_CHANGE")
        cmd=("QUEUE",k,t,b0,b2,a0,a2)
    else:
        need(prev["cycle"]>=HORIZON and prev["pending"]==0 and
             1<=accepted==prev["applied_pairs"] and prev["sample_seen"]==3,"PAUSE_SEAL_NOT_COMPLETE")
        cmd=("SEAL",k)
    return " ".join(map(str,cmd))+"\n"

def immutable_pause(a,b):
    return all(a[k]==b[k] for k in ("pid","horizon","cycle","steps","pc_hex","native_seq","applied_pairs",
                                  "raw0","raw2","sample_seen","fingerprint"))

def next_state(op,prev,new,pending,obj):
    need(new["revision"]==prev["revision"]+1,"PAUSE_WORKER_REVISION")
    out={"status":"PAUSED","advance":"PAUSED","stage":"QUEUED","seal":"SEALED"}[op]
    need(new["status"]==out,"PAUSE_WORKER_BAD_TRANSITION")
    if op!="advance":
        need(immutable_pause(prev,new) and new["pending"]==prev["pending"]+(op=="stage"),"PAUSE_GUEST_CHANGED_WHILE_WAITING")
        return
    t=obj["target_model_cycle"]
    need(t<=new["cycle"]<=t+128 and new["steps"]>prev["steps"] and new["native_seq"]>=prev["native_seq"],
         "PAUSE_ADVANCE_NOT_OPCODE_BOUNDARY")
    if pending and pending["target_model_cycle"]<=new["cycle"]:
        need(new["pending"]==0 and new["applied_pairs"]==prev["applied_pairs"]+1 and
             (new["raw0"],new["raw2"])==(pending["new_adc0"],pending["new_adc2"]),"PAUSE_PAIR_NOT_APPLIED")
    else:
        need(new["pending"]==prev["pending"] and new["applied_pairs"]==prev["applied_pairs"] and
             (new["raw0"],new["raw2"])==(prev["raw0"],prev["raw2"]),"PAUSE_UNAUTHORIZED_EXTERNAL_INPUT")

def effective_tape(initial_tape,pairs):
    fixed=[(int(t),k,int(c),int(v)) for t,k,c,v in (x.split(";") for x in F.lines(initial_tape))]
    extra=[(p["target_model_cycle"],"ADC",ch,p["new_adc"+str(ch)]) for p in pairs for ch in (0,2)]
    tail=sorted(fixed[10:]+extra,key=lambda r:(r[0],{"ADC":0,"HSI":1,"P23":2}[r[1]],r[2]))
    return "".join(";".join(map(str,r))+"\n" for r in fixed[:10]+tail).encode("ascii")

