"""Two compile-time routes, preserve B25 bytes and use separate exact ZERO VM app observer."""
from hashlib import sha256
from pathlib import Path
import ast,re

H=Path(__file__).resolve().parent
SRC=H/"b25"
HTML="a69476eb099ea2e6bb9ddfcd7f64057cb3aefec4de8693d0c72f8a4a59f14325"
SERVER="6360545053467987eadb75af09dbe120305b10cd1e6e1f52765eed4c134cc21c"
B25="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
ZERO="f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb"
BASE_ROUTE="/api/m31-virtual-b25-long/start"
ZERO_ROUTE="/api/m31-virtual-zero14400-long/start"
BASE_SCOPE="NEW_GUARDED_VIRTUAL_B25_LONG"
ZERO_SCOPE="NEW_GUARDED_VIRTUAL_ZERO_CAL_14400_LONG"
OLD_PROFILE="VIRTUAL_DME31_60S"
ZERO_PROFILE="ZERO_CAL_14400_VIRTUAL_DME31_60S"
BASE_FIX="d7c3e1e6049645183aac4d3e9e40ca9bfe152673250e87c00c190ffc81315e5d"
ZERO_FIX="b13c9b2c2797ff25563c7861138b24a92aeb7ea0533d040117d2e7e15fccb3b2"
Z_REG="ca82302f769c1aa5279fda57056807d87a308f4553350996a74662d11a091825"
PILOT="752cd5a2e4314f11b39ada37ba592a3c"
RUN="564eefbeb1d649ac9f04f94155db983c"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
SOURCES={
 "run_registered_long_zero14400.py":"e50a049782fe1a13589315233c917fa4c5d39cfaea725194e9699ccde4566cf3",
 "readable_zero14400_controller.py":"9beb0a23ebd25ce51fbd61e7a7c326c998f34b5d336b468bb2ccb310ccc7fc3f",
 "native_long_worker_tail.cpp":"5a6de4c2b8ae23d717f21825c214f31a25794f56a8033b28f44ee120bfb6c5aa"}
PILOT_FILES={
 "Fresh_Profile_Receipt.json":"006e8d93ad98a2fc88c5414f511bcc3e691b8c6f4e4f5b5315f4721ade48a1c0",
 "Native_Sealed_Attestation.json":"d03e14c818938fd91323b45475143d14dc6f2b27f44bb0a2248b18482f752533",
 "native_primary.log":"546709fd1ac124d9137b0fc5a83c8212cdbb4dad3a42d51dfe41cfb2a61924c9",
 "capture/stdout.log":"2b0086d5a54d45a9d1ed3410437264d3211328017704c3571ad08d1bff364c7b"}
def h(b):return sha256(b).hexdigest()
def swap(t,a,b):
 assert t.count(a)==1,a
 return t.replace(a,b,1)
def main():
 b25=(H/"b25/START_RU.html").read_bytes()
 old=(H/"b25/RUN_STUDIO_B25_LONG.py").read_bytes()
 assert h(b25)==HTML and h(old)==SERVER
 assert (H/"b25/START_RU.html").read_bytes()==(SRC/"START_RU.html").read_bytes()
 assert (H/"b25/RUN_STUDIO_B25_LONG.py").read_bytes()==(SRC/"RUN_STUDIO_B25_LONG.py").read_bytes()
 s=old.decode().split("\nclass Local(",1)[0]+"\n"
 # This is a new isolated app consumer with its own pins; the original B25
 # app consumer above never receives a ZERO input.
 for a,b in ((BASE_ROUTE,ZERO_ROUTE),(BASE_SCOPE,ZERO_SCOPE),('"'+OLD_PROFILE+'"','"'+ZERO_PROFILE+'"'),
     (B25,ZERO),(BASE_FIX,ZERO_FIX),("5c19ada97085d40a8f7c06a88fec3a4dad1cf15003de2ffe2a9627cedf3318e1",Z_REG),
     ("ff044c29aae84bf2bed726ec0eff1185",PILOT),("eeebfc13af494731a899fc54e0c40873",RUN)):
  s=swap(s,a,b)
 s=swap(s,"One local Studio invocation of the approved standalone stock B25 VM profile.",
       "Exactly one local Studio invocation of the independently qualified exact ZERO CAL 14400 VM profile.")
 s=swap(s,'PAGE="'+HTML+'"\n',"")
 s=swap(s,'PROFILE="'+ZERO_PROFILE+'"',
    'PROFILE="'+ZERO_PROFILE+'"\nCASE="ZERO_CAL_14400"\nSHORT_REF="8960e0c7a8aae05d986f0afa41b15463ab02ec6da9c5fe279dc689d362f13b87"\n'+
    'STOCK_LONG_REF="18ebb3c9231e4fafac09034f7a82c4caf2835892937f8be4a9a31e55614fe358"')
 start=s.index("SOURCES={");end=s.index("SCOPES=",start)
 s=s[:start]+"SOURCES="+repr(SOURCES)+"\nPROBE_SOURCE="+repr(PILOT_FILES)+"\n"+s[end:]
 s=swap(s,'self.a=a;self.claimed=False;self.lock=Lock();self.page=read(HERE/"START_RU.html",PAGE).decode("utf-8")\n'+
      '  must(self.page.count("M31_LONG_SOURCE_LITERAL")==1 and self.page.count("NAME_LOCAL_TOKEN_VALUE")==1,"VALID_PINNED_UI_MARKERS")',
      'self.a=a;self.claimed=False;self.lock=Lock()')
 s=swap(s,'must(len(read(a.project/"stock25/b25/7951.bin",ROM,limit=32768))==32768,"EXACT_B25_SIZE")',
      'must(len(read(a.zero_rom,ROM,limit=32768))==32768,"EXACT_ZERO14400_SIZE")\n  read(a.short_evidence,SHORT_REF)\n  read(a.stock_long_evidence,STOCK_LONG_REF)\n'+
      '  p=decode(read(a.cadence_evidence/"Fresh_Profile_Receipt.json",PROBE_SOURCE["Fresh_Profile_Receipt.json"]))\n'+
      '  c=decode(read(a.cadence_evidence/"Native_Sealed_Attestation.json",PROBE_SOURCE["Native_Sealed_Attestation.json"]))\n'+
      '  must(p["run_id"]==c["run_id"]==OLD_PROBE and p["registered_case"]==c["case"]==CASE and p["rom_sha256"]==c["rom_sha256"]==ROM and p["result"]=="PASS" and p["observations"]==4,"EXACT_OWN_ZERO_PILOT")')
 s=swap(s,'str(runtime/"run_registered_long_b25.py"),"long",','str(runtime/"run_registered_long_zero14400.py"),"long",')
 s=swap(s,'"--probe",str(a.cadence_evidence),"--out",str(d)]',
   '"--probe",str(a.cadence_evidence),"--out",str(d),"--rom",str(a.zero_rom),\n        "--short-evidence",str(a.short_evidence),"--prior-stock-long",str(a.stock_long_evidence)]')
 s=swap(s,'"B25_PROFILE_REGISTERED_AND_ISOLATED_BUILD_COMPLETE"','"ZERO14400_PROFILE_REGISTERED_AND_ISOLATED_BUILD_COMPLETE"')
 s=swap(s,'run==r["run_id"]==o["run_id"]==a["run_id"] and r["prior_cadence_probe"]==OLD_PROBE and',
    'run==r["run_id"]==o["run_id"]==a["run_id"] and r["prior_cadence_probe"]==OLD_PROBE and\n'+
    '       r["registered_case"]==o["registered_case"]==a["case"]==reg["registered_case"]==CASE and o["exact_zero14400_only"] is True and')
 assert "stock25/" not in s and '"B25_PROFILE_REGISTERED' not in s and BASE_ROUTE not in s
 s=swap(s,'d=out/"new-native";born=time.time_ns()', 'd=out/"new-native";born=time.time_ns()\n  own_pilot=out/"sealed-zero-cadence";own_pilot.mkdir(mode=0o700)\n  for name,pin in PROBE_SOURCE.items():\n   dpath=own_pilot/name;dpath.parent.mkdir(mode=0o700,parents=True,exist_ok=True)\n   put(dpath,read(a.cadence_evidence/name,pin))')
 s=swap(s, '"--probe",str(a.cadence_evidence),"--out",str(d),"--rom"', '"--probe",str(own_pilot),"--out",str(d),"--rom"')
 ast.parse(s)
 (H/"zero14400_station.py").write_text(s)
 htemplate=(SRC/"long_panel.html").read_bytes()
 jsold=(SRC/"long_panel.js").read_bytes()
 assert h(htemplate)=="a93b19761143ed2c10ab505b77401e0fa719ff913efde50e2f4f975c5cf82716"
 assert h(jsold)=="1714e05d4bf8ca2bad4734cf4859ea0ebbce1857f07c8e3fbadb8db0cd7d7390"
 zhtml=htemplate.decode().replace("B25","ZERO CAL 14400").replace("m31L","m31Z")
 zhtml=zhtml.replace("m31-long-diagnostic-mode","m31-long-zero-diagnostic-mode").replace("M31_LONG_SOURCE_LITERAL","M31_LONG_ZERO_SOURCE_LITERAL")
 zhtml=zhtml.replace("Долгий ZERO CAL не допущен.","Образ 2400 здесь недоступен. 14400 в имени не измеряет скорость реального порта.")
 zhtml=zhtml.replace('<section id="m31ZPanel"','<section id="m31ZPanel" hidden')
 jzero=jsold.decode().replace("m31L","m31Z").replace("m31-long-diagnostic-mode","m31-long-zero-diagnostic-mode")
 for a,b in (("M31_EXACT_B25_LONG_ONLY","M31_EXACT_ZERO14400_LONG_ONLY"),(BASE_SCOPE,ZERO_SCOPE),(OLD_PROFILE,ZERO_PROFILE),
     (BASE_ROUTE,ZERO_ROUTE),(B25,ZERO),(BASE_FIX,ZERO_FIX),("eeebfc13af494731a899fc54e0c40873",RUN),
     ("ff044c29aae84bf2bed726ec0eff1185",PILOT)):
  jzero=swap(jzero,a,b)
 jzero=jzero.replace("отдельный B25","отдельный ZERO CAL 14400").replace(" · B25 · "," · ZERO CAL 14400 · ").replace("длительного B25","длительного ZERO CAL 14400")
 chooser='''<section id="m31ChooseLong" aria-label="Выбор профиля длительной диагностики" style="padding:1rem;margin:.5rem auto;max-width:75rem">
<label for="m31LongProfile">Профиль длительной диагностики (виртуальный ЭБУ)</label>
<select id="m31LongProfile">
<option value="B25">Штатный B25</option>
<option value="ZERO_CAL_14400">ZERO CAL 14400</option>
</select>
<p>Один новый сеанс на локальный запуск. Выбор не включает FAST, карты или запись.</p>
</section>
'''
 chooser_js="""(() => {
 const d=id=>document.getElementById(id), s=d('m31LongProfile');
 const pb=d('m31LPanel'), pz=d('m31ZPanel'), b=d('m31LStart'), z=d('m31ZStart');
 let fixed=false;
 const select=()=>{
   if(fixed)return;
   const v=s.value;
   pb.hidden=v!=='B25'; pz.hidden=v!=='ZERO_CAL_14400';
 };
 s.value='B25';s.onchange=select;select();
 for(const [node,key] of [[b,'B25'],[z,'ZERO_CAL_14400']]){
   const original=node.onclick;
   if(typeof original!=='function')continue;
   node.onclick=event=>{
    if(fixed||s.value!==key)return;
    fixed=true;s.disabled=true;return original(event);
   };
 }
})();"""
 # Old B25 panel and old B25 launcher bytes never change.
 loc=b25.index(b"<!-- B25 Virtual Long display");zero_loc=b25.rindex(b"</html>")
 one=chooser.encode()
 two=(zhtml+"<script>\n"+jzero+"</script>\n<script>\n"+chooser_js+"\n</script>\n").encode()
 b=b25[:loc]+one+b25[loc:zero_loc]+two+b25[zero_loc:]
 assert b.replace(one,b"",1).replace(two,b"",1)==b25 and b.count(b"/api/m31-virtual-zero14400-long/start")==1
 (H/"START_RU.html").write_bytes(b)
 (H/"zero14400_panel.js").write_text(jzero)
 print(h(b),h(s.encode()))
if __name__=="__main__":main()
