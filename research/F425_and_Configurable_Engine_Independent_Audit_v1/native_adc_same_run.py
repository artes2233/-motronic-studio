#!/usr/bin/env python3
"""Independent model input -> native ADC S/B/C -> completed high-byte evidence. No VM launch."""
from collections import Counter,defaultdict
import csv,hashlib,io,re
LIFE="observed/adc_lifecycle.csv"
REG="observed/adc_result_reads.csv"
RAM="observed/adc_ram_access.csv"
CONV="observed/adc_conversions.csv"
NATIVE_FIELDS=("seq","cycle","pc","kind","address_hex","value","aux")
STARTS={0:("da4e",8),2:("dabe",10)}
READS={0:"dabb",2:"dae4"}
H=lambda b:hashlib.sha256(b).hexdigest()
def need(ok,why):
    if not ok:raise ValueError(why)
def number(x,lo=0,hi=0xffffffff):
    need(re.fullmatch(r"(?:0|-?[1-9][0-9]*)",x),"strict integer source")
    y=int(x);need(lo<=y<=hi,"bounded source integer");return y
def hx(x):
    need(re.fullmatch(r"(?:0|[1-9a-f][0-9a-f]{0,3})",x),"exact native hexadecimal")
    return int(x,16)
def native_csv(b,fields):
    r=csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";")
    need(tuple(r.fieldnames or ())==fields,"exact source CSV header")
    for line,x in enumerate(r,2):
        need(None not in x and None not in x.values(),"unambiguous source columns")
        yield line,x
def tape_rows(b,hi):
    need(0<len(b)<=512*1024 and b.endswith(b"\n") and b"\r" not in b,"exact bounded LF input tape")
    out=[];last=0
    for line,text in enumerate(b.decode("ascii").splitlines(),1):
        p=text.split(";")
        need(len(p)==4 and p[1] in ("BOARD","ADC","HSI","P23"),"only preplanned model input roles")
        t,k,a,r=number(p[0],0,hi),p[1],number(p[2],0,7),number(p[3],0,1023)
        need(t>=last,"nondecreasing tape order");last=t
        if k=="HSI":need(a==1 and r in (0,1),"only HSI1 binary input")
        elif k=="P23":need(a==0 and r in (0,1),"only P23 binary input")
        elif k=="BOARD":need((t,a,r,line)==(0,0,32,1),"one fixed board event")
        out.append({"input_tape_line":line,"tick":t,"kind":k,"channel_or_pin":a,"value":r})
    return out
def eligible_reads(payload,tape,terminal,minimum_epochs=2):
    hi=terminal["terminal_tick"]
    rows=tape_rows(tape,terminal["requested_horizon"])
    need(len(rows)==terminal["input_tape_rows"]==terminal["input_events_consumed"],"tape and consumed input counters")
    expected=[r for r in rows if r["kind"]=="ADC"];byseq={}
    hh={n:H(payload[n]) for n in (LIFE,REG,RAM,CONV)}
    for n,kinds in ((LIFE,"ZASBC"),(REG,"R"),(RAM,"wr")):
        seq=0
        for line,x in native_csv(payload[n],NATIVE_FIELDS):
            s=number(x["seq"],1,260000)
            need(s>seq and s not in byseq and x["kind"] in tuple(kinds),"unique native seq and correct role")
            seq=s
            byseq[s]={"seq":s,"cycle":number(x["cycle"],0,hi),"pc":x["pc"],"kind":x["kind"],
                "address":hx(x["address_hex"]),"value":number(x["value"],0,65535),
                "aux":number(x["aux"],-1,hi),"source_line":line,"source_member":n,"source_sha256":hh[n]}
    need(len(byseq)==terminal["observer_events"] and set(byseq)==set(range(1,len(byseq)+1)) and len(byseq)>len(rows),
       "complete role-bound native sequence, different from input count")
    analog={};epochs=defaultdict(list);highs=defaultdict(list)
    done=None;pending=None;result=None;busy=False;i=0;last=-1;samples=[];count=Counter();lag=Counter();ram={}
    for s in range(1,len(byseq)+1):
        x=byseq[s];t,pc,k,a,v,aux=(x[n] for n in ("cycle","pc","kind","address","value","aux"))
        hx(pc);need(t>=last,"native clock regression");last=t;count[k]+=1
        if k=="Z":
            need((s,t,pc,a,v,aux)==(1,0,"2080",2,32752,0),"single actual stock reset marker");result=v
        elif k=="A":
            need(i<len(expected),"stray native input application")
            e=expected[i];i+=1
            need((a,v,aux)==(e["channel_or_pin"],e["value"],e["tick"]) and 0<=t-aux<=1024,
                 "exact native input application, source channel, RAW10 and requested clock")
            epoch={"ordinal":len(epochs[a]),"input":e,"applied":x,"read_count":0}
            epochs[a].append(epoch);analog[a]=epoch
        elif k=="S":
            ch=a&7
            need(pending is None and not busy and ch in analog and v==analog[ch]["input"]["value"],
                 "matching native applied channel epoch without overlap")
            if done is not None and done["channel"] in STARTS:
                need("observed_consumer" in done,"qualified completed result was consumed before next sample")
            if ch in STARTS:need((pc,a)==STARTS[ch] and -1<=aux<=7,"target direct ADC0/2 sample command and site")
            samples.append((t,pc,a,aux,v))
            pending={"sample":x,"channel":ch,"epoch":analog[ch]}
        elif k=="B":
            need(pending is not None and not busy and a==2 and aux==0 and result is not None and
                 v==result|8 and t-pending["sample"]["cycle"]==16,"matching native busy flag and latency")
            pending["busy"]=x;result=v;busy=True
        elif k=="C":
            need(pending is not None and busy and a==2 and aux==0 and t-pending["sample"]["cycle"] in (182,316) and
                 v==((pending["sample"]["value"]<<6)|pending["channel"]),"same held ADC sample produces complete native result")
            lag[t-pending["sample"]["cycle"]]+=1
            pending["complete"]=x;done=pending;pending=None;busy=False;result=v
        elif k=="R":
            need(a in (2,3) and 0<=aux<=14 and result is not None and v==(result>>(8*(a-2)))&255,
                 "native result register read matches actual modeled byte")
            # DAE4 is shared by other background channels. Use completed channel state, not PC or RAW alone.
            if pc==READS[0] or (pc==READS[2] and done is not None and done["channel"]==2):
                ch=0 if pc==READS[0] else 2
                need(done is not None and pending is None and done["channel"]==ch and a==3 and aux==0 and
                     "observed_consumer" not in done and 0<t-done["complete"]["cycle"]<=64 and
                     v==done["sample"]["value"]>>2,"native completed high consumer, not sufficient to match by value or nearest timestamp")
                done["observed_consumer"]=x;e=done["epoch"]
                if not e["read_count"]:e["proof"]={q:done[q] for q in ("sample","busy","complete","observed_consumer")}
                e["read_count"]+=1;highs[ch].append({"ordinal":e["ordinal"],"input":e["input"],"apply":e["applied"],**{k0:done[k0] for k0 in ("sample","busy","complete","observed_consumer")}})
        else:
            need(a in (0x8c,0x8d,0x457c,0x457d) and 0<=v<=255 and aux==0,"scope of stock SRAM observer")
            if k=="w":ram[a]=v
            elif a in ram:need(ram[a]==v,"stock read after actual witnessed write")
    need(i==len(expected)==terminal["adc_apply_events"] and count["Z"]==1 and
         count["S"]==terminal["adc_samples"]==count["C"]+int(pending is not None) and
         int(pending is not None)==terminal["adc_pending"],"separate ADC apply and conversion terminal counts")
    tab=[(number(x["cycle"],0,hi),x["pc"],number(x["command"],0,255),number(x["selector"],-1,7),number(x["raw10"],0,1023))
       for _,x in native_csv(payload[CONV],("cycle","pc","command","selector","raw10"))]
    need(tab==samples,"native conversions exactly match lifecycle sampled entries")
    need(all(len(epochs[c])>=minimum_epochs and all(e["read_count"]>=2 for e in epochs[c]) for c in STARTS),
         "all target input stages reach their own actual completed reads")
    result={"native_observer_records":len(byseq),"input_tape_rows":len(rows),"input_adc_applied":i,
      "native_counts":dict(count),"native_member_sha256":hh,"completions_by_lag":dict(sorted(lag.items())),
      "per_channel_proven_epochs":{str(c):epochs[c] for c in STARTS},
      "consumer_total":{str(c):len(highs[c]) for c in STARTS}}
    return result,highs
