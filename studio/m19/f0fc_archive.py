"""Strict read-only M10 card builder. No worker, request route, or synthetic result."""
from pathlib import Path
import csv,hashlib,json,zipfile
H=lambda b:hashlib.sha256(b).hexdigest()
ZIP="8b8112d3e0be1b17ee80d57a0ddc86fc024973d3736714bf8d5efeb5fd15eb93"
RECEIPT="d75b35865b898925dbbc7d7ae9caec501993a3edf0716d923e72cecf8d3efc96"
REPORT="eb63c6d2c5f2ef4cd0f6b6f30c4ef91019edce653b5c41c88111690c0208e057"
LIB="libfile_fde3_f-e819d773496c819185780e4cab1b4cd6_95bc02ee52f081919164aa33f980b9a6"
MAP={"map_id":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822:27",
     "header_cpu":"F0FC","body_cpu":"F11C","slot_cpu":"F904","index_0":[2,6],"cell_cpu":"F13A"}
PINS={"rom":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
      "mask":"5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
      "worker":"a84d2079cac7ae0721761773fe04e4065316707816ed1f36aa3102eeb2d39f07",
      "tape":"123026ecaaa6bff96d43cfa69b79e006817145132af8cc5e9d472e149414004d"}
ACC="capture/native/native_access.csv"
STEPS="capture/native/native_steps.csv"

def need(ok,why):
    if not ok:raise ValueError(why)

def canon(x):return (json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True)+"\n").encode("ascii")

def load(path):
    p=Path(path)
    need(p.stat().st_size<2*1024*1024 and H(p.read_bytes())==ZIP,"EXACT_M10_ZIP_REQUIRED")
    with zipfile.ZipFile(p) as z:
        need(len(z.namelist())==len(set(z.namelist())),"M10_ROLE_KEYS")
        def read(k,expected,size=None):
            i=z.getinfo(k)
            need(i.file_size<=512*1024 and (size is None or i.file_size==size),"M10_SIZE:"+k)
            b=z.read(i)
            need(H(b)==expected,"M10_SOURCE_PIN:"+k)
            return b
        assets={"capture/receipt.json":read("capture/receipt.json",RECEIPT),
                "witness.json":read("witness.json",REPORT)}
        r=json.loads(assets["capture/receipt.json"])
        w=json.loads(assets["witness.json"])
        s=w["native"]
        need(r["scope"]=="STOCK_SENSOR_INPUTS_READ_ONLY_VM_NO_UART_CLIENT" and r["process_exit"]==0 and
             r["permitted_write"] is False and r["physical"] is False and w["this_reopen_is_fresh_run"] is False and
             w["future_candidate_only"]["not_executed"] is True and w["permitted_write"] is False and w["editable"] is False and
             r["run_id"]==w["run_id"] and w["detached_receipt_sha256"]==RECEIPT and
             all(r["inputs_sha256"][k]==w["source_pins"][k]==v for k,v in PINS.items()),"M10_READONLY_SCOPE")
        for k in (ACC,STEPS):
            d=r["member_inventory"][Path(k).name]
            assets[k]=read(k,d["sha256"],d["bytes"])

    def extract(k,seqs,index):
        rows=list(csv.DictReader(assets[k].decode("ascii").splitlines(),delimiter=";"))
        out=[]
        for q in seqs:
            m=[(i,x) for i,x in enumerate(rows,2) if x[index]==str(q)]
            need(len(m)==1,"M10_SEQ_NOT_UNIQUE:"+k+str(q))
            i,row=m[0]
            need(row["call_id"]=="132","M10_CALL_PIN")
            out.append({"source_member":k,"source_line":i,"source_sha256":H(assets[k]),"row":row})
        return out

    cells=extract(ACC,(543,570,538,617,640), "seq")
    q8=extract(ACC,(677,678),"seq")
    sink=extract(ACC,(764,765),"seq")
    ins=extract(STEPS,(237,238,269),"sequence")
    route=extract(ACC,(21,22,34,35,42,43,62,398),"seq")
    zero=extract(ACC,(655,656,657,658,659,660),"seq")
    need([(x["row"]["cpu_addr"],x["row"]["pc"],x["row"]["value_raw"],x["row"]["kind"]) for x in cells]==[
        ("f13a","3703","129","R"),("f13a","3710","129","R"),("f13b","36fc","128","R"),
        ("f146","3703","129","R"),("f146","3722","129","R")],"M10_CONTRASTING_CELL_AND_USE")
    need([(x["row"]["pc"],x["row"]["product_after"]) for x in ins]==[("9a55","1328714818"),
         ("9a59","2657429636"),("9b9a","2657429636")],"M10_ARITHMETIC_CHAIN")
    need([int(x["row"]["value_raw"]) for x in q8]+[int(x["row"]["value_raw"]) for x in sink]==[165,128,101,158] and
         all(x["row"]["kind"]=="W" for x in q8+sink),"M10_RAW_NATIVE_WRITES")
    need([(x["row"]["cpu_addr"],x["row"]["value_raw"]) for x in route]==[
       ("8228","54"),("8229","32"),("6e","206"),("6f","248"),("f904","252"),("f905","240"),("cd","33"),("d2","97")
    ] and [(x["row"]["cpu_addr"],x["row"]["value_raw"]) for x in zero]==[
      ("58","0"),("59","0"),("48","182"),("49","0"),("48","0"),("49","0")],"M10_ACTUAL_POINTER_AXIS_AND_ZERO_WEIGHT")
    need(s["qualified_read_case"]=="F0FC@9A52/8228" and s["geometry"]["shape"]==[16,12]
         and s["geometry"]["data_CPU_start"]=="F11C" and s["physical_units"]=="UNKNOWN" and
         s["selected_raw_cells"][0]["effective_weight"]=="9/14" and s["selected_raw_cells"][2]["effective_weight"]=="0",
         "M10_EXACT_GEOMETRY_OR_ROLE")
    return {"schema":"motronic405-f0fc-m10-readonly-card.v1","role":"ARCHIVED_M10_NATIVE_READ_ONLY",
       "source_zip_sha256":ZIP,"receipt_sha256":RECEIPT,"witness_sha256":REPORT,"source_library_id":LIB,
       "run_id":r["run_id"],"pins":PINS,"map":MAP,"input_axes_raw":{"CD":33,"D2":97,"D3_not_used":10},
       "source_axis_knots":{"CD":33,"D2":92},"use":{"call_id":132,"caller_pc":"9A52","descriptor_cpu":"8228","effective_weight":"9/14"},
       "native_rows":{"cells":cells,"route":route,"zero_outer":zero,"q8":q8,"steps":ins,"final_sink":sink},
       "actual":{"F13A_raw":129,"F13B_raw":128,"F146_raw":129,"R48_q8":32933,
                 "product_9a55_raw":1328714818,"normalized_9a59_raw":2657429636,"44d4_raw":40549},
       "physical_units":"UNKNOWN","write_permission":False,"fresh_run":False},assets
