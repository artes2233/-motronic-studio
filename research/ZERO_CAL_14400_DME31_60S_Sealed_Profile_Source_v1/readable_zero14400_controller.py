#!/usr/bin/env python3
"""Separate exact ZERO_CAL_14400 read-only driver. B25/short registrations are not modified or used for this run."""
import csv, decimal, hashlib, json, pathlib, secrets, subprocess, sys, tempfile
from types import MappingProxyType
R=pathlib.Path('/case')
sys.path.insert(0,str(R))
from dme31 import DME31,Query,Value
from prg_named_scale import SPEC,load

CASE="ZERO_CAL_14400"
ROM="f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb"
PILOT="ZERO_CAL_14400_CADENCE_PROBE"
LONG="ZERO_CAL_14400_VIRTUAL_DME31_60S"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
STOCK={"STATUS_MOTORDREHZAHL":"Motordrehzahl","STATUS_MOTORTEMPERATUR":"Motortemperatur"}
GAP=5200000
FIRST=19000000
INTER=600000
ENV={"PATH":"/usr/bin:/bin","LC_ALL":"C","PYTHONDONTWRITEBYTECODE":"1"}
FIELDS="tick retired native_wire uart_store opportunities queued received stops drops resets watchdog hsi_drops overrun collision immutable".split()
def need(ok,reason):
 if not ok:raise ValueError(reason)
def h(data):return hashlib.sha256(data).hexdigest()
def b(k):return (R/k).read_bytes()
def J(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
class RPMECT(DME31):
 def __init__(self,out,scale):
  self.scale=scale
  m=scale.maps;d={}
  for name,field in STOCK.items():
   row=m[field];sel=int(row["ZELLE"],16)
   if name=="STATUS_MOTORDREHZAHL":
    need(row["QUELLE"]=="RAM" or row["QUELLE"]=="RAM_ZELLE" or (row["QUELLE"]!="ADC" and sel==0xcd),
         "ORIGINAL_RPM_PROFILE")
    need(sel==0xcd,"EXACT_STOCK_RPM_SELECTOR")
    d[name]=Query(1,sel,2,0xfe)
   else:
    need(row["QUELLE"]=="ADC" and sel==8,"ORIGINAL_ECT_PROFILE")
    d[name]=Query(8,sel,2,0xfb)
  self.queries=MappingProxyType(d)
  super().__init__(out,first_timeout=FIRST,inter_timeout=INTER,profile="bosch_405_verified_family")
 def decode(self,job,payload):
  u,val,unit=self.scale.convert(job,payload)
  return {"raw":Value(u,"RAW10" if SPEC[job][-1] else "RAW8","native ECU VM response"),
          "display":Value(decimal.Decimal(val),unit,"exact pinned DME31 display scale")}

def join(plan,source,rows,final,closing,started,received,attested,rom_before,mask_before):
 expected=plan["reads"]
 end=dict(zip(FIELDS,map(int,final[2:]),strict=True))
 need(final[1]=="NATIVE_CLOSED" and len(closing)==2 and closing==[(0x26ad,closing[0][1]),(0x26b0,end["tick"])],"NATIVE_CLOSED_NOT_OBSERVED")
 need(end["opportunities"]==len(rows)==expected and end["native_wire"]==end["uart_store"] and
      end["queued"]==end["received"]==end["stops"] and end["immutable"]==1 and all(not end[k] for k in
      ("drops","resets","watchdog","hsi_drops","overrun","collision")),"NOT_COMPLETE_SAFE_PROFILE")
 wire=[list(map(int,x[1:])) for x in source if x[0]=="WIRE"]
 stores=[list(map(int,x[1:])) for x in source if x[0]=="SBUF_STORE"]
 need(len(wire)==len(stores)==end["native_wire"],"MISSING_WIRE_OR_STORE")
 for i,(x,s) in enumerate(zip(wire,stores,strict=True)):
  need(x[0]==s[0]==i and x[2]==s[3] and x[1]>=s[1]+3200 and x[1]<=s[1]+3712,"NATIVE_TX_IDENTITY_AND_TIME")
 issued=[list(map(int,x[1:])) for x in source if x[0]=="VIRTUAL_RX_SCHEDULE"]
 rx=[list(map(int,x[1:])) for x in source if x[0]=="VIRTUAL_RX_DELIVERED"]
 stop=[list(map(int,x[1:])) for x in source if x[0]=="VIRTUAL_RX_STOP"]
 for i,(tx,x,y) in enumerate(zip(issued,rx,stop,strict=True)):
  need(tx[0]==x[0]==y[0]==i and tx[2]==x[2] and x[3]==0 and y[2:]==[0,1] and
       3040<=x[1]-tx[1]<=3552 and 3360<=y[1]-tx[1]<=3872 and y[1]<end["tick"],"STOP_BACKED_VIRTUAL_DELIVERY")
 need(len(issued)==end["queued"] and started<rows[0]["slot_native_tick"]<=rows[0]["rx_end_tick"] and
      rows[-1]["rx_end_tick"]<end["tick"] and received==started,"ONE_UNINTERRUPTED_FRESH_WINDOW")
 slots=[list(map(int,x[1:])) for x in source if x[0]=="READ_OPPORTUNITY"]
 wake=[list(map(int,x[1:])) for x in source if x[0]=="WAKE_APPLIED"]
 plants=[list(map(int,x[1:])) for x in source if x[0]=="PLANT_APPLIED"]
 need(len(wake)==11 and wake[1][1]==80_068_182 and 0<=wake[1][-1]<50 and len(plants)==plan["plant_count"],
      "STOCK_LATE_MODEL_WITNESSES")
 need(h(b("rom.bin"))==rom_before==ROM and h(b("mask.bin"))==mask_before==MASK,"ORIGINAL_BYTES_AFTER_RUN")
 for i,(x,s) in enumerate(zip(rows,slots,strict=True)):
  want=tuple(STOCK)[i%2]
  need(x["index"]==s[0]==i and x["job"]==want and x["epoch"]==1 and x["phase"]=="FRESH" and
       x["slot_due_model_tick"]==s[1]==started+(i+1)*GAP and x["slot_native_tick"]==s[2] and
       0<=s[2]-s[1]<=512,"BAD_FRESH_PROFILE_SLOT")
  first,last=x["wire_indices"]
  segment=wire[first:last+1];frame=bytes(j[2] for j in segment)
  need(frame.hex()==x["native_frame_hex"] and segment[-1][1]==x["rx_end_tick"] and
       segment[0][1]>x["slot_native_tick"],"RX_FRAME_PRIMARY_BYTES")
  need(x["sequence"]==2+2*i and 0<x["sequence"]<=254,"NO_SEQUENCE_REUSE")
 close_span=end["tick"]-started
 need(plan["mode"]==PILOT or close_span>=480_000_000,"LESS_THAN_60_MODEL_SECONDS_AFTER_ID")
 result={"result":"PASS","schema":"m31.zero14400.qualified_virtual_dme31_long_read.v1",
    "profile":plan["mode"],"run_id":attested["run_id"],"rom_sha256":rom_before,"mask_sha256":mask_before,
    "worker_sha256":attested["native_worker_sha256"],"fixture_sha256":attested["input_tape_sha256"],
    "clock":"8 MHz model; no physical or wall-clock claim","id_ascii":"5040021620","full_id_model_tick":started,
    "close_model_tick":end["tick"],"ID_to_CLOSE_model_ticks":close_span,"ID_to_CLOSE_model_s":close_span/8000000,
    "close_pc_path":[{"pc":f"{pc:04X}","tick":t} for pc,t in closing],"source_counters":end,
    "native_run_same_guest":True,"fresh_data_after_close":False,"reads":rows,"actually_applied_wake":wake,
    "actually_applied_model_inputs":plants,
    "samples":{key:{"fresh":sum(x["job"]==key for x in rows),"distinct_raw":sorted({x["raw"] for x in rows if x["job"]==key})}
       for key in STOCK},"registered_case":CASE,"exact_zero14400_only":True,"no_hardware_or_mutations":True}
 return result

def main():
 need(len(sys.argv)==5,"EXACT_GUARDED_FLAGS")
 _,run,declared_tape,declared_worker,namespaces=sys.argv
 tape=b("model_input.csv");plan=json.loads(tape)
 need(h(tape)==declared_tape and h(b("worker"))==declared_worker and h(b("rom.bin"))==ROM and h(b("mask.bin"))==MASK,
      "EXACT_SOURCE_PROFILE")
 need((plan["mode"],plan["reads"]) in ((PILOT,4),(LONG,96)) and plan["period"]==GAP and
      plan["first_timeout"]==FIRST and plan["inter_timeout"]==INTER and plan["profile_max"]==127 and
      plan["registered_case"]==CASE and plan["rom_sha256"]==ROM and plan["mask_sha256"]==MASK,"IMMUTABLE_NAMED_PROFILE")
 sha_list=json.loads(b("verified_module_sha.json"))
 need(set(sha_list)=={"dme31.py","prg_named_scale.py","normal_dme31.json","DME31.prg","attest.py"} and
      all(h(b(k))==v for k,v in sha_list.items()),"EXACT_STANDARD_COMPONENTS")
 scale=load(b("DME31.prg"),json.loads(b("normal_dme31.json")))
 tx=[];client=RPMECT(tx.append,scale);fence=object();sources=[];rows=[];closing=[]
 id_tick=None;current_slot=None;pending_reply_ticks=[];last_tick=-1;native_exit=None;final=None;failed=None
 active_path="/case/attest.py"
 # This pipe is created in the guarded process, inherited by the same-process attested native runner only.
 with tempfile.TemporaryFile() as app_err:
  p=subprocess.Popen(["/usr/bin/python3","-I","-B",active_path,CASE,run,ROM,MASK,declared_tape,declared_worker,namespaces],
        cwd=R,env=ENV,stdout=subprocess.PIPE,stdin=subprocess.PIPE,stderr=app_err,text=True,close_fds=True)
  def answer(mode,value,deadline=0):
   p.stdin.write(f"{mode} {value} {deadline}\n");p.stdin.flush()
  try:
   for line in p.stdout:
    n=line.strip().split(",");sources.append(n);print("PRIMARY,"+line.rstrip("\n"),flush=True)
    if n[0]=="BEGIN":
     need(n[1:4]==["0","8320",str(plan["reads"])],"EXACT_BEGIN")
    elif n[0]=="WAKE_APPLIED" and n[1]=="1":
     need(int(n[3])>=80_068_182,"EXPECTED_STOCK_LATE_WAKE")
     client.begin_observed_wake(int(n[3]),fence,idle_confirmed=True,independent_raw_cd=int(n[-1]))
    elif n[0]=="READ_OPPORTUNITY":
     i,due,now=map(int,n[1:])
     need(id_tick is not None and i==len(rows) and current_slot is None and due==id_tick+(i+1)*GAP and
          0<=now-due<=512 and client.state=="READY","ONLY_NAMED_MODEL_OPPORTUNITY")
     name=tuple(STOCK)[i%2];seq=client.seq
     need(client.request_read(now,name) and len(tx)==1,"NAMED_READ_REFUSED")
     current_slot=(i,due,now,name,seq);pending_reply_ticks=[]
     answer(1,tx.pop(),client.deadline)
    elif n[0]=="WIRE":
     ix,t,x=map(int,n[1:])
     need(t>last_tick and 0<=x<=255 and not tx,"NATIVE_RX_ORDER")
     last_tick=t;state=client.state
     if state in ("ANSWER","IDENT"):pending_reply_ticks.append((ix,t,x))
     client.receive(t,x,fence)
     if client.state=="FENCED":
      if client.why.startswith("close sent") and len(rows)==plan["reads"]:
       need(len(tx)==1,"ONLY_ACCEPTED_CLOSE")
       answer(3,tx.pop(),0);continue
      answer(4,-1,0);failed=client.why;continue
     if client.state=="READY":
      if client.completed==0:
       need(state=="IDENT" and client.identity==b"5040021620" and id_tick is None,"EXACT_FRESH_ID")
       id_tick=t
       print("FULL_ID,"+J({"id_ascii":client.identity.decode(),"tick_model":t,"wire_indices":[pending_reply_ticks[0][0],ix],
          "native_frame_hex":bytes(k[2] for k in pending_reply_ticks).hex(),"epoch":client.epoch}),flush=True)
      else:
       need(current_slot is not None and len(rows)+1==client.completed,"NOT_EXPECTED_QUERY_RESULT")
       i,due,now,tag,seq=current_slot;fresh,obs=client.observation(t,tag,max_age=0)
       need(fresh=="FRESH" and obs is not None and obs.received==t and state=="ANSWER","NO_FRESH_SAME_SESSION_REPLY")
       raw,display=obs.values["raw"],obs.values["display"]
       row={"index":i,"job":tag,"phase":fresh,"epoch":obs.epoch,"sequence":seq,"slot_due_model_tick":due,
            "slot_native_tick":now,"rx_end_tick":t,"wire_indices":[pending_reply_ticks[0][0],ix],
            "native_frame_hex":bytes(k[2] for k in pending_reply_ticks).hex(),"raw":raw.value,
            "display":str(display.value),"unit":display.unit}
       rows.append(row);current_slot=None
       print("LIVE_NAMED_RX,"+J(row),flush=True)
      pending_reply_ticks=[]
      need(not tx,"READY_MUST_NOT_SEND_UNTYPED_BYTES")
      if len(rows)==plan["reads"]:
       need(client.request_close(t) and len(tx)==1,"REFUSED_STOCK_CLOSE")
       answer(1,tx.pop(),client.deadline)
      else:answer(2,-1)
     elif tx:
      need(len(tx)==1 and client.deadline is not None,"SINGLE_APPROVED_BYTE_ONLY")
      answer(1,tx.pop(),client.deadline)
     else:
      need(client.deadline is not None,"PARSER_DEADLINE_REQUIRED")
      answer(0,-1,client.deadline)
    elif n[0]=="NATIVE_CLOSE_PC":closing.append((int(n[2]),int(n[1])))
    elif n[0]=="END":final=n
   native_exit=p.wait(timeout=3)
  except (ValueError,IndexError,BrokenPipeError,subprocess.SubprocessError) as e:
   failed=str(e)
  finally:
   if p.poll() is None:p.kill()
   p.wait(timeout=3)
   app_err.seek(0);att=app_err.read().splitlines()
  exact=[json.loads(x.split(b",",1)[1]) for x in att if x.startswith(b"ISOLATION_JSON,")]
  for e in att:print("NATIVE_ATTESTATOR,"+e.decode("utf-8","replace"),flush=True)
 need(len(exact)==1,"NATIVE_ISOLATION_NOT_ATTESTED")
 a=exact[0]
 need(a["run_id"]==run and a["case"]==CASE and a["rom_sha256"]==ROM and a["mask_sha256"]==MASK and
      a["native_worker_sha256"]==declared_worker and a["input_tape_sha256"]==declared_tape and
      a["native_exec"]=="same_process_already_guarded" and a["external_client_bytes"]==0 and
      a["exposed_device_nodes"]==[] and a["network_creation_blocked"]==
      {k:"EPERM" for k in ("AF_INET","AF_INET6","AF_UNIX","socketpair")},"EXACT_ATTESTED_VIRTUAL_PROCESS")
 prior=tuple(STOCK)
 client.end("end of actual guest")
 need(all(client.observation(max(0,client.time),k,max_age=0)==("UNKNOWN",None) for k in prior),
      "NO_FRESH_AFTER_END")
 print("APP_QUALITY,"+J({"state":"NO_FRESH","reason":"native terminal or incomplete","run_id":run}),flush=True)
 if failed or final is None or native_exit!=0:
  print("RESULT,"+J({"result":"NOT_ACCEPTED","phase":"UNKNOWN","why":failed,"native_terminal":final,
     "run_id":run,"named_response_prefix":len(rows),"started":id_tick,"native_exit":native_exit,"fresh_after_stop":False}),flush=True)
  return 6
 result=join(plan,sources,rows,final,closing,id_tick,id_tick,a,ROM,MASK)
 print("RESULT,"+J(result),flush=True)
 return 0
if __name__=="__main__":
 try:sys.exit(main())
 except (ValueError,OSError,KeyError) as e:
  print("RESULT,"+J({"result":"NOT_ACCEPTED","phase":"UNKNOWN","why":str(e)}),flush=True);sys.exit(6)
