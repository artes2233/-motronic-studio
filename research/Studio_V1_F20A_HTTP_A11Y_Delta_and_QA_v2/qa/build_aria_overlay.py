#!/usr/bin/env python3
"""Build only the F20A application UI from exact §0D4 and §0D5; no native execution."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

SPEC = {
    "runtime": ("Motronic_Studio_V1_F20A_Evidence_Gate_Linux_Copy_v1.zip", 990172, "54b3beab4ca57c2d23daedd29a1ac727471cc00d0fa347260d48a890709b490e",
                "libfile_fde3_f-4d609cc4b9d08191ab259e6de439b47e_95bc02ee52f081919164aa33f980b9a6"),
    "integration": ("Motronic_Studio_V1_F20A_Evidence_Gate_Integration_Sources_v1.zip", 123742, "1c617e0cdbdd72fb0ba449e47ccc52ed32e257280130423683e10bdc5feba288",
                    "libfile_fde3_f-b774e23442548191ba5bd4aa00be6989_95bc02ee52f081919164aa33f980b9a6"),
    "http01": ("Motronic_Studio_F20A_HTTP01_UI_Delta_and_QA_v1.zip", 64371, "2ea5020f49ead9716b17215e7ca60442514cfd1ccca264de859cf6b73d20c9e4",
               "libfile_fde3_f-6b3df8a001248191a3d04592b22ec4ed_95bc02ee52f081919164aa33f980b9a6"),
}
FILES = ("START_RU.html","editor_ui.js","serve.py")

def dig(b):
    return sha256(b).hexdigest()

def require(test, reason):
    if not test:
        raise ValueError(reason)

def pin(path, role):
    _,n,h,_=SPEC[role]
    require(path.is_file() and path.stat().st_size==n and dig(path.read_bytes())==h,"INPUT_SHA_MISMATCH:"+role)

def enc(o):
    return (json.dumps(o,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode("utf-8")

def patch_exact(b,a,z):
    a=a.encode("utf-8") if isinstance(a,str) else a
    z=z.encode("utf-8") if isinstance(z,str) else z
    require(b.count(a)==1,"EXACT_ANCHOR_NOT_UNIQUE")
    return b.replace(a,z,1)

def put(path,bytes_):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as o:
        o.write(bytes_)

def build(runtime,http01):
    pin(runtime,"runtime");pin(http01,"http01")
    with ZipFile(runtime) as z:
        base={n:z.read(n) for n in FILES}
        base_receipt=json.loads(z.read("Build_Receipt.json"))
        panel=z.read("editor_panel.html")
        parser_for_qa=z.read("fresh_bridge.py")
    with ZipFile(http01) as z:
        h1=json.loads(z.read("overlay/Candidate_Receipt.json"))
        ref_js=z.read("overlay/editor_ui.js")
    require(h1["base_zip_sha256"]==SPEC["runtime"][2] and
            {n:dig(b) for n,b in base.items()}==h1["base_members"],"HTTP01_BASE_IDENTITY")
    ref_html=patch_exact(base["START_RU.html"],base["editor_ui.js"].strip(),ref_js.strip())
    ref_serve=patch_exact(base["serve.py"],dig(base["START_RU.html"]),dig(ref_html))
    ref={"START_RU.html":ref_html,"editor_ui.js":ref_js,"serve.py":ref_serve}
    require({n:dig(b) for n,b in ref.items()}==h1["overlay_members"],"HTTP01_EXACT_OVERLAY_REQUIRED")

    js=patch_exact(ref_js,
'''   const visible=phase==='ACTIVE'?'86':phase==='UNKNOWN'?'?':'85';
   cellButton.textContent=visible;cellButton.dataset.observation=visible;''',
'''   const unknown=phase==='UNKNOWN'||$('oneState').dataset.phase==='UNKNOWN';
   const visible=unknown?'?':phase==='ACTIVE'?'86':'85';
   const confirmed=['READY','STAGED','ACTIVE','RESTORED','CANCELLED'].includes(phase);
   const evidence=unknown?'текущее значение неизвестно':(confirmed?'подтверждено RAW ':'исходное значение таблицы RAW ')+visible;
   const hint=cellButton.disabled?'':'. Начать чтение в VM';
   cellButton.textContent=visible;cellButton.dataset.observation=visible;
   cellButton.setAttribute('aria-label','F22C: '+evidence+hint);
   cellButton.title='CPU F22C · CD 45 / CB 32 · '+evidence+hint;''')
    js=patch_exact(js,
'''       const b=append(td,'button',v);b.type='button';b.id='oneCellF22C';b.setAttribute('aria-label','Прочитать F22C, RAW 85');
       b.title='CPU F22C · CD 45 / CB 32 · начать чтение в VM';''',
'''       const b=append(td,'button',v);b.type='button';b.id='oneCellF22C';''')
    js=patch_exact(js,
'''    $('oneActions').hidden=true;
    setState('UNKNOWN','Контекст сменился. Управление снято; при активной правке VM автоматически вернёт исходное значение.');''',
'''    $('oneActions').hidden=true;stamps=[];
    set('oneChoice','F22C · CD 45 / CB 32 · контекст сменился');
    set('oneNote','Нет подтверждённого текущего чтения.');
    setState('UNKNOWN','Контекст сменился. Текущее значение или возврат не подтверждены.');''')
    html=patch_exact(ref_html,ref_js.strip(),js.strip())
    serve=patch_exact(ref_serve,dig(ref_html),dig(html))
    now={"START_RU.html":html,"editor_ui.js":js,"serve.py":serve}
    require(patch_exact(serve,dig(html),dig(base["START_RU.html"]))==base["serve.py"],"HTTP_SERVING_DIFF_ONLY_PAGE_PIN")
    require(patch_exact(html,js.strip(),base["editor_ui.js"].strip())==base["START_RU.html"],"NON_EDITOR_APP_BYTES_UNCHANGED")
    require(patch_exact(html,js.strip(),ref_js.strip())==ref_html,"HTTP01_OUTSIDE_EDITOR_UNCHANGED")
    scripts=lambda x:re.findall(rb"<script([^>]*)>(.*?)</script>",x,re.S)
    old,current=scripts(base["START_RU.html"]),scripts(html)
    require(len(old)==len(current)==10 and old[:9]==current[:9] and current[-1][1].strip()==js.strip(),"INLINE_EDITOR_ONLY")
    build_receipt={
        **base_receipt, "schema":"motronicstudio.v1.f20a_http_a11y_copy.v2",
        "edition":"STUDIO_V1_LINUX_F20A_HTTP01_A11Y_2026",
        "scope":"NEW_FULL_LINUX_COPY; PREVIOUS_RELEASE_UNCHANGED; UI_ONLY; GUEST_AND_BACKEND_NOT_TESTED",
        "baseline_active_entry_sha256":dig(base["START_RU.html"]),
        "editor_gate_sha256":dig(js),"full_active_entry_sha256":dig(html),"runtime_serving_source_sha256":dig(serve),
        "inputs_library_v0":{role:{"sha256":v[2],"library_file_id":v[3],"file_name":v[0]} for role,v in SPEC.items()},
        "http01_reference_members_sha256":{n:dig(b) for n,b in ref.items()},
        "a11y_member_sha256":{n:dig(b) for n,b in now.items()},
        "unchanged_backend_except_entry_pin":True,"transport_changed":False,"vm_or_firmware_changed":False,
        "total_inline_blocks":10,"untouched_inline_blocks":9
    }
    return base,ref,now,build_receipt,panel,parser_for_qa

def main():
    p=ArgumentParser(description=__doc__)
    for n in ("runtime","http01","integration","out"):
        p.add_argument("--"+n,required=True,type=Path)
    a=p.parse_args();pin(a.integration,"integration")
    base,ref,now,build_receipt,panel,parse=build(a.runtime,a.http01)
    with ZipFile(a.integration) as z:
        require(all(z.read(n)==base[n] for n in FILES),"INTEGRATION_SOURCE_BYTES_MISMATCH")
        require(z.read("editor_panel.html")==panel,"INTEGRATION_PANEL_MISMATCH")
    a.out.mkdir(exist_ok=False)
    for n,b in ref.items():put(a.out/"http01_reference"/n,b)
    for n,b in {**now,"Build_Receipt.json":enc(build_receipt),"fresh_bridge.py":parse,"editor_panel.html":panel}.items():
        put(a.out/"app"/n,b)
    print(json.dumps({"reference":{n:dig(b) for n,b in ref.items()},"a11y":{n:dig(b) for n,b in now.items()},
                      "one_inline_changed":True,"serve_except_html_pin_unchanged":True},ensure_ascii=False))

if __name__=="__main__":
    main()
