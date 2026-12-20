"""Offline evidence viewer, no serial transport or write APIs."""
import csv,io,zipfile,hashlib,json,html,sys,pathlib,copy
ROOT=pathlib.Path(__file__).resolve().parent
SOURCES={
"compact.zip":"9ba3ad9fa3ea5de220b260477ab1e5821a82cb5badd3405e2024499611941c3d",
"trim.zip":"3f2640a9f10c13ef75f0f9e91da42d30e07fa9783853e8fee1c5ad5c9bc2f62e"}
def require(v,msg):
    if not v: raise ValueError(msg)
def load(z,n):
    return list(csv.DictReader(io.StringIO(z.read(n).decode()),delimiter=";"))
def tick(r): return int(r["cycle"])
def hx(r,k): return int(r[k],16)
def chron(r): require(all(tick(x)<tick(y) for x,y in zip(r,r[1:])),"nonmonotonic source")
def compact(native,serial,uart):
    chron(native);chron(serial)
    starts=[i for i,r in enumerate(native) if r["pc"]=="228e"]
    sends=[r for r in serial if r["addr"]=="7"]
    done=[r for r in serial if r["addr"]=="ff"]
    require(len(sends)==len(done)==len(uart)==38,"TX count")
    for i,(s,d,u) in enumerate(zip(sends,done,uart)):
        require(hx(s,"value")==hx(d,"value")==u and tick(s)<int(d["deadline"])<=tick(d),"completion mismatch")
        if i+1<len(sends): require(tick(d)<tick(sends[i+1]),"TX overlap")
    require(len(starts)==4,"burst count")
    require(all(s["pc"]=="23e8" for s in sends[:6]),"unexpected preamble")
    addresses=[0x4472,0x4473,0x8e,0xd4,0xd0,0xca,0xd2,0xb6]
    result=[]
    for j,begin in enumerate(starts):
        group=native[begin:starts[j+1] if j+1<len(starts) else len(native)]
        reads=[r for r in group if r["pc"] in ("228e","2ecb")]
        clear=[r for r in group if r["pc"]=="2ed4"]
        require(len(reads)==8 and len(clear)==1,"incomplete native burst")
        require([hx(r,"source") for r in reads]==addresses,"wrong source")
        require(all(hx(r,"postC7")&0x20 and hx(r,"postC6")&0x10 and not hx(r,"postC6")&8 for r in reads),"gate mismatch")
        ss=sends[6+j*8:14+j*8];dd=done[6+j*8:14+j*8]
        require([s["pc"] for s in ss]==["2297"]+["2ecb"]*7,"TX PC mismatch")
        require(all(hx(r,"value")==hx(s,"value") and tick(r)<=tick(s) for r,s in zip(reads,ss)),"source mismatch")
        require(tick(reads[-1])<tick(clear[0])<tick(dd[-1]),"clear is not final TX completion")
        for i,(r,s,d) in enumerate(zip(reads,ss,dd)):
            result.append(dict(frame=j+1,index=i,address=f"{addresses[i]:04X}",raw=hx(r,"value"),read_tick=tick(r),tx_tick=tick(s),done_tick=tick(d),frame_done=tick(dd[-1]),age_at_frame_done=tick(dd[-1])-tick(r)))
    return result
def trim(consumer,access):
    chron(consumer);chron(access)
    starts=[i for i,r in enumerate(consumer) if r["pc"]=="9b83"]
    stores=[r for r in access if r["pc"]=="2730" and r["address"]=="4304" and r["rw"]=="W"]
    require(len(stores)==2,"store count")
    reads=[r for r in access if r["pc"]=="9b83" and r["address"]=="4304" and r["rw"]=="R"]
    require(len(starts)==len(reads)==15,"consumer count")
    result=[]
    for j,i in enumerate(starts):
        g=consumer[i:i+6]
        require([r["pc"] for r in g]==["9b83","9b8a","9b8e","9b97","9b9a","9b9f"],"consumer PC sequence")
        r=reads[j];k=hx(r,"value");x=hx(g[0],"x_pre");e=hx(g[0],"e_pre")
        require(tick(r)==tick(g[0]) and k==hx(g[0],"raw4304"),"read witness")
        prod=x*(k<<8);actual=(hx(g[1],"x_post")<<16)|hx(g[1],"r1c_post")
        require(prod==actual and hx(g[1],"coefficient_pre")==k<<8,"product")
        n=hx(g[2],"r27_after");require(n==1 and ((prod<<n)>>16)==hx(g[-1],"out44d4"),"normalization")
        require(hx(g[-1],"out464a")==e,"exponent")
        stage=sum(tick(r)>tick(s) for s in stores)
        result.append(dict(stage=stage,read_tick=tick(r),publish_tick=tick(g[-1]),coefficient=k,input=x,exponent=e,product=prod,mantissa=hx(g[-1],"out44d4")))
    return result,stores
def compare(c,t):
    require(len(c)==len(t)==15,"pair count")
    result=[]
    for x,y in zip(c,t):
        require(all(x[k]==y[k] for k in ["stage","read_tick","publish_tick","input","exponent"]),"not matched actual inputs")
        require(x["coefficient"]==128 and y["coefficient"]==(129 if y["stage"]==1 else 128),"coefficient stage")
        result.append(dict(y,control=x["mantissa"],delta=y["mantissa"]-x["mantissa"]))
    require([sum(r["stage"]==s for r in result) for s in range(3)]==[6,8,1],"stage counts")
    return result
def export_csv(path,data):
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
def run():
    for name,sha in SOURCES.items():
        require(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==sha,"source SHA "+name)
    with zipfile.ZipFile(ROOT/"compact.zip") as b,zipfile.ZipFile(ROOT/"trim.zip") as a:
        require(b.testzip() is None and a.testzip() is None,"CRC")
        base="compact_fast_1745/compact/"
        native=load(b,base+"native.csv");serial=load(b,base+"serial.csv");uart=b.read(base+"uart.bin")
        compact_rows=compact(native,serial,uart)
        cc=load(a,"control/consumer.csv");ct=load(a,"control/trim.csv")
        tc=load(a,"treatment/consumer.csv");tt=load(a,"treatment/trim.csv")
        control,_=trim(cc,ct);treatment,stores=trim(tc,tt);paired=compare(control,treatment)
        negatives=0
        def reject(fn):
            nonlocal negatives
            try:fn()
            except ValueError:negatives+=1;return
            raise RuntimeError("negative unexpectedly passed")
        for i in range(6,38):
            u=bytearray(uart);u[i]^=1
            reject(lambda:compact(native,serial,u))
        for i,r in enumerate(native):
            if r["pc"] in ("228e","2ecb"):
                m=copy.deepcopy(native);m[i]["source"]="ffff"
                reject(lambda:compact(m,serial,uart))
        for i,r in enumerate(tc):
            if r["pc"]=="9b83":
                m=copy.deepcopy(tc);m[i]["raw4304"]="ff"
                reject(lambda:trim(m,tt))
        bad=copy.deepcopy(treatment);bad[7]["input"]+=1
        reject(lambda:compare(control,bad))
        bad=copy.deepcopy(treatment);bad[7]["publish_tick"]+=1
        reject(lambda:compare(control,bad))
    return compact_rows,paired,stores,negatives
if __name__=="__main__":
    c,t,s,n=run()
    export_csv(ROOT/"compact_fields.csv",c);export_csv(ROOT/"trim_comparison.csv",t)
    summary={"compact_fields":len(c),"frames":len(c)//8,"paired_consumers":len(t),"negative_tests":n,
    "read_span_ticks":[max(r["read_tick"] for r in c if r["frame"]==i)-min(r["read_tick"] for r in c if r["frame"]==i) for i in range(1,5)],
    "first_consume_delay":next(r["read_tick"] for r in t if r["stage"]==1)-tick(s[0]),
    "first_publish_delay":next(r["publish_tick"] for r in t if r["stage"]==1)-tick(s[0]),
    "restore_consume_delay":next(r["read_tick"] for r in t if r["stage"]==2)-tick(s[1]),
    "restore_publish_delay":next(r["publish_tick"] for r in t if r["stage"]==2)-tick(s[1])}
    (ROOT/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))
