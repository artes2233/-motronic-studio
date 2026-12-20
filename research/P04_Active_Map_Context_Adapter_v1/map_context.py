"""Read-only context join for exact P04 tracer runs. No ECU or VM execution."""
import bisect,csv,hashlib,io,json,sys,zipfile
from pathlib import Path
PIN="fc5bdacafa112e125cfa985f4554761a1dc09e972438eb279ce96ee32d188d76"
def sha(b):return hashlib.sha256(b).hexdigest()
def need(x,msg):
    if not x:raise ValueError(msg)
def csvrows(b):
    return list(csv.DictReader(io.StringIO(b.decode("utf-8")),delimiter=";"))
def read_source(p):
    b=p.read_bytes();need(sha(b)==PIN,"unrecognized tracer archive")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        need(z.testzip() is None,"CRC")
        for line in z.read("SHA256SUMS").decode().splitlines():
            h,n=line.split("  ",1);need(sha(z.read(n))==h,"member SHA "+n)
        return json.loads(z.read("active_maps.json"))
def projection(source,variant,files):
    v=source["variants"][variant]
    for n in ("trace.csv","exchange.csv","adc_requests.csv","maps.csv"):
        need(sha(files[n])==v["common_output_sha256"][n],"source mismatch: "+n)
    calls=v["calls"]
    groups={k:[c for c in calls if c["table"] in tables] for k,tables in {
        "base":("F0BB","F0FC"),"filter":("F8C4",)}.items()}
    keys={k:[c["return_tick"] for c in a] for k,a in groups.items()}
    for k,ts in keys.items():need(ts==sorted(set(ts)),"nonmonotonic map return")
    def previous(k,t):
        # Equal-tick order between different streams is not asserted.
        i=bisect.bisect_left(keys[k],t)-1
        if i<0:return None
        c=groups[k][i]
        return {"id":c["id"],"table":c["table"],"return_tick":c["return_tick"],
                "age_model_ticks":t-c["return_tick"],"result_raw":c["result"],
                "quality":"PREVIOUS_RETURN_CONTEXT_NOT_CAUSAL"}
    def make(kind,row,t,raw):
        return {"run_id":v["run_id"],"rom_sha256":v["rom_sha256"],"kind":kind,
                "line":row,"tick":t,"raw":raw,
                "base":previous("base",t),"filter":previous("filter",t)}
    observations=[]
    trace=csvrows(files["trace.csv"])
    for i,x in enumerate(trace,2):
        observations.append(make("PASSIVE_SNAPSHOT",i,int(x["cycles"]),
          {k:int(x[k]) for k in ("4472","457C","R8C","44CC","4006","44D0","44CE","D2","44D8","4528")}))
    frames=csvrows(files["exchange.csv"])
    for i,x in enumerate(frames,2):
        if x["length"]!="5":continue
        raw=int(x["word_le_raw"]);data=bytes.fromhex(x["data_hex"])
        need(len(data)==5 and int.from_bytes(data[3:5],"little")==raw==int(x["ram44d8"]),"frame mismatch")
        observations.append(make("FRAME_ACK",i,int(x["ack_cycle"]),
             {"word_le_raw":raw,"ram44d8":int(x["ram44d8"]),"command_hex":x["command_hex"]}))
    # A map result and the subsequent consumer observation are not the same event.
    # Observer records post-instruction RAM with pre-instruction tick t.
    # Keep that tick as instruction-start, not exact bus write or completion tick.
    native=csvrows(files["maps.csv"])
    stores=[(i,x) for i,x in enumerate(native,2) if x["kind"]=="filter_store_4528"]
    filters=groups["filter"]
    need(len(stores)==len(filters),"filter count")
    relations=[]
    for j,((line,x),c) in enumerate(zip(stores,filters)):
        t=int(x["cycle"])
        need(c["consumer_observed_tick"]<t and (j+1==len(filters) or t<filters[j+1]["call_tick"]),"filter ordering")
        need(int(x["result_q8_8"])==c["result"] and x["pc"]=="937d","filter result")
        relations.append({"call_id":c["id"],"map_return_tick":c["return_tick"],
            "consumer_observed_tick":c["consumer_observed_tick"],"store_instruction_start_tick":t,
            "store_pc":"937D","line":line,"map_raw":c["result"],
            "post_instruction_4528_raw":int(x["consumer_before_or_after"]),
            "quality":"POST_INSTRUCTION_VALUE_START_TICK_NOT_BUS_WRITE"})
    receipts=csvrows(files["adc_requests.csv"])
    return {"run_id":v["run_id"],"rom_sha256":v["rom_sha256"],
        "source_sha256":PIN,"member_sha256":{n:sha(b) for n,b in files.items()},
        "scope":"ARCHIVE_ONLY","observations":observations,
        "filter_store_context":relations,"adc_receipts":receipts}
def main():
    need(len(sys.argv)==5,"usage: map_context.py TRACER.zip VARIANT EXACT_RUN_DIR OUTPUT.json")
    src,variant,folder,out=sys.argv[1:]
    d=Path(folder);o=Path(out)
    files={n:(d/n).read_bytes() for n in ("trace.csv","exchange.csv","adc_requests.csv","maps.csv")}
    result=projection(read_source(Path(src)),variant,files)
    with o.open("x",encoding="utf-8") as f:json.dump(result,f,ensure_ascii=False,separators=(",",":"))
    print(variant,len(result["observations"]),len(result["filter_store_context"]))
if __name__=="__main__":main()
