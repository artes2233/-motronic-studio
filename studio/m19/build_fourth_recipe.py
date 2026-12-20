"""Source-pinned fourth recipe UI graft on the already installed M15+F482 backend."""
from pathlib import Path
import argparse,hashlib,json,re,stat,sys,zipfile

BASE="a9e74d861abaedeee85409dea782a34dd3273c6c36d1ab7932ad43aac99426ff"
OLD_HTML="276b2b14f8a1c03bd321079755e00ba08cb9d1363b0a3b6f84ae726d32332328"
HOST="a3aa30dfca72504dda7fc17f77746c602a50757f6ad66cdb00f2de4c2fbefa2f"
MODULE="2baebabad96e9917afe1e8ce99da69c2d43ab02968951050eb46874aa2bfb4f7"
ADDON="779fba96280c8ad8b29bcc921188ba6ac08d195f3169cd4c307e27ab48f9556a"
RAW="46a27a9cb3e91200e7e1a30afac321456d44d88a4bed3a744503eeb8c90dfa29"
NORM="4726d76e11dcde8525eb6dc52cbd645a9055f02ec92ccb3f4d9edfccf08294df"
IDS={"job_id":"f482job-"+"0"*32,"run_id":"f482lessonrun-"+"1"*32,"launcher_nonce":"2"*48}
ROOT=Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
def need(v,e):
    if not v:raise ValueError(e)
def one(s,a,b):
    need(s.count(a)==1,"F482_UI_EXACT_ANCHOR:"+repr(a[:100]))
    return s.replace(a,b,1)

def bind(pre,raw,rom,mask,fixture):
    need(not raw.is_symlink() and raw.stat().st_size<2*1024*1024 and sha(raw.read_bytes())==RAW,"F482_EXACT_RAW_QUALIFICATION")
    sys.path.insert(0,str(pre.resolve()))
    import f482_lesson as F
    source=F.snapshot(pre/"f482_material",rom,mask)
    with zipfile.ZipFile(raw) as z:
        b={n:z.read("B/native/"+n) for n in F.NAMES}
    v,term=F.live_pair(source,b)
    g=F.graph(source,b,v,IDS)
    need(F.sha(F.canon(g))==NORM,"F482_QUALIFICATION_NORMALIZED_GRAPH")
    e=F.evidence(v)
    h=g["lanes"][0]
    archive={k:h[k] for k in ("qualification_library_id","qualification_zip_sha256","qualification_raw_capture_sha256","qualification_receipt_sha256")}
    flags={"fresh_run":True,"worker_executions":1,"physical_measurement":False,"physical_units":"UNKNOWN","transport":"NONE",
           "guest_rom_changed":False,"guest_mask_changed":False,"export_contains_rom":False,"whole_state_rollback":False,
           "allowed_device_write":False,"catalog_editable":False,"original_files_verified_unchanged_after":True,
           "treatment_kind":"ONE_FIXED_PRIVATE_DATA_READ_VIEW","source_qualification_matched_by_hash_only":True,"scope":F.SCOPE}
    data={"archived_lane":h["lane_id"],"scope":F.SCOPE,"archive_header":archive,"digest_ids":IDS,"graph_payload_sha256":NORM,
          "manifest_pins":F.pins(),"scope_flags":flags,"terminal":term,"evidence_sha":F.sha(F.canon(e)),"treatment_members":source.expected_b,
          "manifest_roles":sorted("observed/"+k for k in F.NAMES)+[]}
    data["manifest_roles"]=sorted([*data["manifest_roles"],"input_tape.csv","scenario.json","request.json","graph.json","worker.stdout"])
    if fixture is not None:
        # Compile a mock transport envelope for browser-contract tests only. Never ship it as new B.
        std=b["summary.txt"];req={**F.BASE_REQ,"request_nonce":"a"*32}
        pr={"pid":1,"start_utc":"2026-01-01T00:00:00+00:00","end_utc":"2026-01-01T00:00:00+00:00",
            "elapsed_monotonic_ns":1,"exit":0,"stdout_sha256":sha(std)}
        files,m,mb,gb=F.outputs(source,b,req,IDS,pr,std)
        cap=F.packed(files,mb);rec=F.receipt(IDS,req,mb,gb,cap)
        stub={"status":"TEST_TRANSPORT_FIXTURE_FROM_HISTORICAL_QUALIFICATION_NOT_FRESH",
              "request":req,"ack":{**rec,"manifest":m,"manifest_canonical":mb.decode(),"scope":F.SCOPE},
              "graph":{**rec,"graph_canonical":gb.decode()}}
        with fixture.open("xb") as f:f.write(F.canon(stub))
    return F.canon(data)

def wire(h,pins):
    need(sha(h)==OLD_HTML,"F482_EXACT_M15_HTML")
    s=h.decode()
    raw=json.loads(re.search(r'<script id="fullOnlineRawData" type="application/json">(.*?)</script>',s,re.S)[1])
    m=next(x for x in raw["b25"]["maps"] if x["index"]==58)
    need((m["header_cpu"],m["body_cpu"],m["slot_cpu"],m["shape"],m["cells_raw"][5*12+1])==("F425","F445","F942",[16,12],66),
         "F482_EXACT_READ_ONLY_CATALOG_CELL")
    a='<option value="F0FC">F0FC / F13A · закреплённый опыт чтения</option>'
    s=one(s,a,a+'\n<option value="F482">F425 / F482 · закреплённый опыт чтения</option>')
    a="   F0FC:Object.freeze({id:'F0FC',tag:'B25_7951_F0FC_F13A_CALL132_READ_VIEW_VM_ONLY',index:27,header:'F0FC',body:'F11C',slot:'F904'})"
    s=one(s,a,a+''',
   F482:Object.freeze({id:'F482',tag:'B25_7951_F425_F482_CD66_D2_30_PRIVATE_VIEW_ONLY',index:58,header:'F425',body:'F445',slot:'F942'})''')
    a="(() => {\n  const $=id=>document.getElementById(id);\n  const text=(id,x)=>{$(id).textContent=x;};\n  const token=document.querySelector('meta[name=\"m405-local-token\"]')?.content;\n"
    js=one((ROOT/"f482_contract.js").read_text(),"__PINNED_F482_M16_BINDINGS__",pins.decode("ascii").strip())
    s=one(s,a,js+"\n"+a)
    a="    F0FC:Object.freeze({key:'F0FC',name:'F0FC / F13A',contract:F13ALessonContract,"
    s=one(s,a,'''    F482:Object.freeze({key:'F482',name:'F425 / F482',contract:F482LessonContract,
      scope:'F425 #58 / слот F942 · только F482 [5,1], CD66/D2=30 · одно чтение PC 36F0 получает RAW67 вместо 66 в частной VM. Оригинальные ROM и таблица только для чтения.',
      returned:'Представление снято до возврата Q8.8. Вызов 2 D2=38: PC 3703 и 3722 действительно снова читают F482 RAW66. Это не откат всего состояния.',
      labels:{cell:'Чтение F482 и два поздних перечтения',q8:'R48 Q8.8',r20:'R20: F425, отдельная F337 и перезапись',
        publishedAD:'A386: опубликованный AD',consumedAD:'E597: прочитанный AD',markers:'Установка и снятие представления'}}),
'''+a)
    a="'карту #99 F8C4':'F20A')+' в таблице.'"
    s=one(s,a,"'карту #99 F8C4':driver.key==='F482'?'карту #58 F425':'F20A')+' в таблице.'")
    a="""    const f=driver?.key==='F8CA',m10=driver?.key==='F0FC';
    $('lessonArchiveCard').hidden=!f&&!m10;$('lessonArchiveCard').open=!!(f||m10);
    text('lessonArchiveCaption',m10?'F0FC / F13A: архивный нативный путь M10':'F8CA: A / B / после снятия (архив)');
    text('lessonArchiveEvidence',m10?F0FCArchiveCard.show():f?ExperimentEvidence.show():'');"""
    s=one(s,a,"""    const f=driver?.key==='F8CA',m10=driver?.key==='F0FC',f482=driver?.key==='F482';
    $('lessonArchiveCard').hidden=!f&&!m10&&!f482;$('lessonArchiveCard').open=!!(f||m10||f482);
    text('lessonArchiveCaption',f482?'F425 / F482: архивная квалификация M14':m10?'F0FC / F13A: архивный нативный путь M10':'F8CA: A / B / после снятия (архив)');
    text('lessonArchiveEvidence',f482?F482LessonContract.archive():m10?F0FCArchiveCard.show():f?ExperimentEvidence.show():'');""")
    a="    if(a.driver.key==='F0FC'&&p.view_read_source){"
    s=one(s,a,'''    if(a.driver.key==='F482'){
      if(p.multi_byte_atomicity==='NOT_CLAIMED')out.push('Два наблюдаемых байта RAW; атомарность записи неизвестна.');
      if(p.call_id===2)out.push('Другой вызов, D2=38: штатный путь. Два чтения того же F482 дают 66.');
      if(p.role==='E597_CONSUMED_AD_NO_OBSERVED_BRANCH_CHANGE')
        out.push('Это прочитанный операнд AD; изменения AF, PSW или ветвления не наблюдалось. Физического эффекта из этого не следует.');
    }
    if((a.driver.key==='F0FC'||a.driver.key==='F482')&&p.view_read_source){''')
    a="        :'Фиксированный вход M11. 44D4 RAW"
    s=one(s,a,"        :d.key==='F482'?'Фиксированный вход M14. R48 Q8.8 17314 → 17501; AD 61 → 60 прочитан в E597. Отличия ветвления не наблюдалось.'\n        :'Фиксированный вход M11. 44D4 RAW")
    old=re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',h.decode(),re.S)
    new=re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',s,re.S)
    need(len(old)==len(new)==9 and [i for i in range(9) if old[i]!=new[i]]==[8],"F482_UI_ONLY_LAST_SCRIPT_CHANGE")
    return s.encode()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("installed","raw","rom","mask","out"):p.add_argument(n,type=Path)
    p.add_argument("--offline-fixture",type=Path)
    x=p.parse_args();d=x.installed
    need(not (d/"f482_lesson.py").is_symlink() and sha((d/"f482_lesson.py").read_bytes())==MODULE,"F482_FROZEN_MODULE")
    files={}
    sums=dict(l.split("  ",1)[::-1] for l in (d/"SHA256SUMS.txt").read_text().splitlines())
    for name,v in sums.items():
        p=d/name;need(not p.is_symlink() and p.is_file() and p.stat().st_size<=8*1024*1024,"F482_PREIMAGE_MEMBER")
        files[name]=p.read_bytes()
        need(sha(files[name])==v,"F482_PREIMAGE_MEMBER_HASH:"+name)
    need(sha(files["serve.py"])==HOST and sha(files["START_RU.html"])==OLD_HTML,"F482_PAUSED_BASE_HOST")
    pins=bind(d,x.raw,x.rom,x.mask,x.offline_fixture)
    html=wire(files["START_RU.html"],pins)
    host=one(files["serve.py"].decode(),f'HTML_SHA="{OLD_HTML}"',f'HTML_SHA="{sha(html)}"').encode()
    compile(host,"serve.py","exec")
    files.update({"START_RU.html":html,"serve.py":host,"f482_ui_pins.json":pins})
    for n in ("build_fourth_recipe.py","f482_contract.js"):files[n]=(ROOT/n).read_bytes()
    out=x.out;out.mkdir(mode=0o700,exist_ok=False)
    for n,b in files.items():
        t=out/n;t.parent.mkdir(parents=True,exist_ok=True);t.write_bytes(b)
        if (d/n).exists() and (d/n).stat().st_mode&stat.S_IXUSR:t.chmod(0o755)
    print(json.dumps({"source":{"base":BASE,"backend_addon":ADDON,"compose_host":HOST,
                              "archive_pair":RAW,"normalized_graph":NORM},
        "runtime_members":len(files),"files":{k:sha(b) for k,b in sorted(files.items())}},indent=2))
if __name__=="__main__":main()

