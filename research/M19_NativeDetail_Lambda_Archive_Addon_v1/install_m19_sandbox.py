"""Add the archive-only M19 card to a NEW local sandbox extracted from exact M16. Not a second release."""
import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

BASE_SIZE=3544854
BASE_SHA="e69c68a9fd8a49504935f66c9fe4ca6ec902c41b19e2c3a3a8b00508c5c7065a"
BASE_HTML_SHA="f7b1d5185488adb7464ebe896e2d58a0b9eea68fd9cf4ee11e5a6b7f85716299"
BASE_HOST_SHA="f30294c2eebbda622894b2a9f55596459aa9260edda9d121cdfd64034b9e3fa2"
M17_SIZE=245496
M17_SHA="bd7e0bd23d7110a55ba4224cd8a6824000d0467b4db3ad25dc1c6d6789f003ec"
M17_RAW_NAME="Motronic_405_M17_Archived_ADC6_Raw_Projection.zip"
M17_RAW_SHA="43b3c3e3ae93dfbde05b0ede872aa1466be9cc0d9bb6531b4cee53dcc3bad3b1"
M17_REPLAY_SHA="58fc44beee592bdf8ab0ff1bf955784b85760f410c0b1ecbccb51bfc98360c14"
ROM_SHA="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK_SHA="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
PRG_SHA="e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b"
DOT47_SHA="88adde566b8d8a495d6427390215585cb8776fa06abbc866818d1d6a90c23168"
FIELD="lambda_selector6_diagnostic_display"
PROFILE="bosch_0261200405_7951_b25_dme31_normal"
EVIDENCE_SCRIPTS={
    "project_sources.py":"ff2c4253ba16169cdbf60183ee6326d10fadf2604324706e10132eafe966f50c",
    "decode_adc6.py":"b69fa821962a8f1c0be14aa58ee9af34a2e0ba86872f0e8306ce56ebe2391412",
    "replay_adc6.py":"003203ce506e126de8d4eee08c2a4e69140ac6b31dd8f0fd130d79d6a0c45355",
}
SRC=Path(__file__).resolve().parent
MARKUP_BEGIN=b'<section id="nativeSection">'
MARKUP_ANCHOR=(b'<button id="nativeExport" disabled>'+ "Скачать исходную строку JSONL (+ второй байт, если есть)".encode("utf-8")
               + b'</button>\n</section>')
SCRIPT_ANCHOR=b"clearAll();\n})();\n\n</script>\n"
EXPECTED=(("a6_400_b25",400,"0.50000",26926792,26433790,6822),
          ("a0_400_b25",777,"0.97125",26918334,26434796,6822),
          ("a6_800_b25",800,"1.00000",26765144,26275426,6782))

def sha(x):return sha256(x).hexdigest()

def need(x,why):
    if not x:raise ValueError(why)

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def pretty(x):
    return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")

def pin(p,size,wanted,why):
    # Bound the stream prior to any ZIP/JSON parse. A file name/path is not evidence.
    with p.open("rb") as f:b=f.read(size+1)
    need(len(b)==size and sha(b)==wanted,why)
    return b

def relname(s):
    p=PurePosixPath(s)
    need(p.as_posix()==s and not p.is_absolute() and len(s)<=240 and
         re.fullmatch(r"[A-Za-z0-9_.\-/]+",s) is not None and
         all(x not in (".","..","") for x in p.parts),"ZIP_PATH")
    return p

def read_zip(b,*,n,maxmember,maxall):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        inf=z.infolist()
        need(len(inf)==n and sum(m.file_size for m in inf)<=maxall and
             len({m.filename for m in inf})==n,"ZIP_SHAPE")
        out={};modes={}
        for m in inf:
            relname(m.filename)
            mode=m.external_attr>>16
            need(not m.is_dir() and stat.S_IFMT(mode) in (0,stat.S_IFREG) and
                 0<=m.file_size<=maxmember,"ZIP_ROLE_TYPE")
            out[m.filename]=z.read(m)
            modes[m.filename]=0o755 if mode&0o100 else 0o644
        need(z.testzip() is None,"ZIP_CRC")
    return out,modes

def sums(f):
    wanted={}
    for line in f["SHA256SUMS.txt"].decode("ascii").splitlines():
        exp,n=line.split("  ",1)
        relname(n)
        need(re.fullmatch(r"[a-f0-9]{64}",exp) is not None and n not in wanted,"SHA_MANIFEST_FORMAT")
        wanted[n]=exp
    need(set(wanted)==set(f)-{"SHA256SUMS.txt"} and all(sha(f[n])==d for n,d in wanted.items()),"SHA_MANIFEST_WRONG")
    return wanted

def m17_verified_view(path):
    raw=pin(path,M17_SIZE,M17_SHA,"M17_RELEASE_EXTERNAL_SHA")
    f,_=read_zip(raw,n=12,maxmember=250_000,maxall=330_000)
    sums(f)
    need(len(f[M17_RAW_NAME])==233050 and sha(f[M17_RAW_NAME])==M17_RAW_SHA and
         sha(f["replay.json"])==M17_REPLAY_SHA,"M17_REPLAY_ROLE_PIN")
    # This executes only the fixed, individually pinned M17 STD-lib host replay in isolation.
    with tempfile.TemporaryDirectory(prefix="m19-host-replay-") as d:
        p=Path(d)
        for n,h in EVIDENCE_SCRIPTS.items():
            need(sha(f[n])==h,"M17_HOST_REPLAY_CODE_PIN")
            (p/n).write_bytes(f[n])
        (p/M17_RAW_NAME).write_bytes(f[M17_RAW_NAME])
        child=subprocess.run(
            [sys.executable,"-IB","-c",
             "import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); "
             "from replay_adc6 import replay,canon; "
             "sys.stdout.buffer.write(canon(replay(Path(sys.argv[2]).read_bytes())))",
             str(p),str(p/M17_RAW_NAME)],
            cwd=p,capture_output=True,timeout=7,check=True)
    need(sha(child.stdout)==M17_REPLAY_SHA and child.stdout==f["replay.json"],"M17_REPLAY_NOT_EXACT")
    r=json.loads(child.stdout)
    need(r["schema"]=="motronic405-diag-value-witness.v1" and r["scope"]=="HOST_ONLY_STOCK_ARCHIVE" and
         r["DOT47_source_SHA256"]==DOT47_SHA and r["raw_projection_SHA256"]==M17_RAW_SHA and
         r["fresh_VM_runs"]==r["physical_sessions"]==0 and r["write_enabled"] is r["transport_enabled"] is False,
         "M17_REPLAY_SCOPE")
    rows=[]
    for e,expected in zip(r["native_readonly_samples"],EXPECTED,strict=True):
        v,d,j=e["source"],e["display"],e["native_and_wire_join"]
        cid,n,display,rt,ct,cl=expected
        need((v["case"],e["raw10"],d["decimal"],j["response_cycle"],j["model_adc_start_cycle"],j["adc_conversion_log_line"])==expected
             and v["capture_sha256"]==M17_RAW_SHA and v["epoch"]==1 and v["scope"]=="ARCHIVED_STOCK_VM_ONLY"
             and (v["profile"],v["rom_sha256"],v["mask_sha256"],v["prg_sha256"])==(PROFILE,ROM_SHA,MASK_SHA,PRG_SHA)
             and e["field"]==FIELD and d["unit"]=="V" and d["microvolts_display_only"]==n*1250
             and e["fresh"] is e["physical"] is e["write_enabled"] is False
             and e["afr"] is e["lambda_ratio"] is e["physical_sensor_voltage"] is None
             and v["request_hex"]==j["request_hex"]=="040e080603"
             and v["reply_hex"]==j["reply_hex"]==f"050ffb{n:04x}03"
             and j["target_command_pc"]=="2B83" and j["native_serial_pc"]=="23E8"
             and j["actual_chip_channel_from_ad_command"]==6 and j["snapshot_line"]==8
             and j["modeled_wire_rx_lines"]==list(range(83,89)),"M17_CASE_SOURCE_BINDING")
        rows.append({
            "id":cid,"epoch":v["epoch"],"raw10":n,"display_v":display,"response_cycle":rt,
            "conversion_cycle":ct,"adc_conversion_line":cl,"clock":j["capture_model_clock_unit"],
            "request_hex":v["request_hex"],"reply_hex":v["reply_hex"],
            "quality":e["quality"],"adc_native_line":j["adc_native_log_line"],"adc_pc":j["target_command_pc"],
            "native_serial_lines":j["native_serial_tx_lines"],"serial_pc":j["native_serial_pc"],
            "wire_lines":j["modeled_wire_rx_lines"],"snapshot_line":j["snapshot_line"],
        })
    return canonical({"schema":"motronic405-m19-native-adc6-panel.v1","source_mode":"ARCHIVED_STOCK_VM_ONLY",
                      "report_sha256":M17_REPLAY_SHA,"release_sha256":M17_SHA,"projection_sha256":M17_RAW_SHA,
                      "dot47_sha256":DOT47_SHA,"rom_sha256":ROM_SHA,"mask_sha256":MASK_SHA,"prg_sha256":PRG_SHA,
                      "profile":PROFILE,"fresh":False,"physical":False,"write_enabled":False,
                      "transport_enabled":False,"cases":rows})

def compose_html(html,view,frag,js):
    need(html.count(MARKUP_ANCHOR)==1 and html.count(SCRIPT_ANCHOR)==1 and html.count(MARKUP_BEGIN)==1
         and html.index(MARKUP_BEGIN)<html.index(MARKUP_ANCHOR)<html.index(SCRIPT_ANCHOR),"NATIVE_PANEL_PREIMAGE")
    need(b'id="m19ArchiveFile"' not in html and b"BEGIN M19:" not in html and
         frag.count(b'id="m19ArchiveFile"')==1 and b"<script" not in frag.lower() and
         b"</script" not in js.lower(),"FRAGMENT_BOUNDARY")
    placeholder=b"/*__M19_VIEW_LITERAL__*/null"
    digest=b"__M19_VIEW_SHA__"
    need(js.count(placeholder)==js.count(digest)==1,"M19_RENDER_PLACEHOLDER")
    payload=json.dumps(view.decode("ascii"),ensure_ascii=True).encode("ascii")
    script=js.replace(placeholder,payload).replace(digest,sha(view).encode("ascii"))
    need(b"</script" not in script.lower(),"SCRIPT_ESCAPING")
    anchor_start=MARKUP_ANCHOR.removesuffix(b"</section>")
    patched=html.replace(MARKUP_ANCHOR,anchor_start+frag+b"</section>",1)
    patched=patched.replace(SCRIPT_ANCHOR,b"clearAll();\n})();\n\n"+script+b"\n</script>\n",1)
    need(patched.count(b"<script")==html.count(b"<script") and patched.count(b"</script>")==html.count(b"</script>"),
         "NO_NEW_SCRIPT_TAG")
    return patched

def install(base,m17,out,meta):
    need(not out.exists() and not meta.exists() and out.parent.is_dir() and meta.parent.is_dir() and
         not out.is_symlink() and not meta.is_symlink(),"OUTPUT_NEW_DIRECTORIES_ONLY")
    f,modes=read_zip(pin(base,BASE_SIZE,BASE_SHA,"M16_EXTERNAL_SHA"),n=239,maxmember=2_400_000,maxall=11_000_000)
    original=sums(f)
    need(sha(f["START_RU.html"])==BASE_HTML_SHA and sha(f["serve.py"])==BASE_HOST_SHA,"M16_HTML_HOST_PINS")
    need(len(original)==238,"M16_MANIFEST_SIZE")
    view=m17_verified_view(m17)
    frag=(SRC/"native_m19_fragment.html").read_bytes();js=(SRC/"native_m19_renderer.js").read_bytes()
    old_tag=f'HTML_SHA="{BASE_HTML_SHA}"'.encode("ascii")
    need(f["serve.py"].count(old_tag)==1,"HOST_HTML_PIN_ANCHOR")
    f["START_RU.html"]=compose_html(f["START_RU.html"],view,frag,js)
    new_html=sha(f["START_RU.html"])
    f["serve.py"]=f["serve.py"].replace(old_tag,f'HTML_SHA="{new_html}"'.encode("ascii"),1)
    expected=dict(original)
    expected.update({n:sha(f[n]) for n in ("START_RU.html","serve.py")})
    f["SHA256SUMS.txt"]="".join(f"{v}  {k}\n" for k,v in expected.items()).encode("ascii")
    need(sums(f)==expected,"INSTALLED_MANIFEST_WRONG")
    out.mkdir(mode=0o700)
    for name,data in sorted(f.items()):
        p=out/relname(name);p.parent.mkdir(parents=True,exist_ok=True)
        with p.open("xb") as o:o.write(data)
        p.chmod(modes[name])
    meta.mkdir(mode=0o700)
    (meta/"verified_projection.json").write_bytes(view)
    receipt={"schema":"motronic405-m19-native-adc6-install.v1","scope":"EXACT_M16_TEST_SANDBOX_ONLY",
             "base_zip_sha256":BASE_SHA,"source_m17_release_sha256":M17_SHA,"source_m17_raw_sha256":M17_RAW_SHA,
             "full_verified_m17_replay_sha256":M17_REPLAY_SHA,"projection_sha256":sha(view),
             "old_html_sha256":BASE_HTML_SHA,"new_html_sha256":new_html,"old_host_sha256":BASE_HOST_SHA,
             "new_host_sha256":sha(f["serve.py"]),"fragment_source_sha256":sha(frag),"renderer_template_sha256":sha(js),
             "all_runtime_and_evidence_members":len(f),"unchanged_full_members":len(f)-3,
             "only_members_changed":["START_RU.html","serve.py","SHA256SUMS.txt"],
             "new_VM_runs":0,"new_routes":0,"new_script_tags":0,
             "physical_sessions":0,"owning_existing_VM":False}
    (meta/"install_receipt.json").write_bytes(pretty(receipt))
    return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("m16","m17","out","meta"):p.add_argument("--"+n,type=Path,required=True)
    args=p.parse_args()
    try:
        print(pretty(install(args.m16,args.m17,args.out,args.meta)).decode("ascii"),end="")
    except (ValueError,zipfile.BadZipFile,FileNotFoundError,subprocess.SubprocessError) as e:
        p.exit(2,f"REFUSED: {e}\n")
