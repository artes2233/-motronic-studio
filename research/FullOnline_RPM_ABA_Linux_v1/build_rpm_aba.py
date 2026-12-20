"""Compose a narrow prerecorded RPM input plan into the exact one-app M9 release."""
import argparse,json,zipfile
from pathlib import Path
from hashlib import sha256
from rpm_aba_plan import config,rendered,canonical,audit
H=lambda b:sha256(b).hexdigest()
BASE="41bf7b6a07a216d815f5ad33f592d6462e00ebf604a276dada9873acf685f137"
HTML="a9f335d6a73ac4c245b28b77f3f310e680951e611d16a05628288cb227ae0f52"
HOST="ec365279727ec0c7459168386306a6c702c2edb9741c42a6386e755cddcaa773"
BRIDGE="2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32"
ROOT=Path(__file__).resolve().parent
COPY=("observer","run405.py","full_journal_shared.py","native_ui_window_shared.py","f20a_lesson.py","f8ca_lesson.py",
      "adc2_profile.py","adc2_bench_v1.json","rpm_profile.py","rpm2500_bench_v1.json",
      "input_capabilities.json","audit_input_capabilities.py","f8ca_install_receipt.json")

def one(s,b,a):
    if s.count(b)!=1:raise ValueError("NONUNIQUE_PATCH_ANCHOR:"+repr(b[:80]))
    return s.replace(b,a,1)

def alter_html(b):
    h=b.decode("utf-8")
    rex='<button id="freshRpmExample" type="button" hidden>Пример: постоянные 2500 модельных об/мин</button>'
    h=one(h,rex,rex+'<button id="freshRpmAbaExample" type="button" hidden>Пример RPM A/B/A: 2000 → 1600 → 2000</button>'
       '<small id="freshRpmAbaPending" hidden>Установлен закреплённый план модели; изменения формы снимают план.</small>')
    old='<option id="freshRpmSeries" value="rpm_word4472_raw" hidden disabled>4472: код скорости RAW</option>'
    h=one(h,old,old+'<option id="freshRpmAbaSeries" value="rpm_aba_word4472_raw" hidden disabled>4472: запланированный RPM A/B/A</option>')
    h=one(h,'<pre id="freshRpmWitness" hidden></pre>',
      '<pre id="freshRpmWitness" hidden></pre><p id="freshRpmAbaSummary" hidden></p><pre id="freshRpmAbaWitness" hidden></pre>')
    source=one((ROOT/"rpm_aba_ui.js").read_text(encoding="utf-8"),"__COMPILED_ABA_CONFIG__",canonical(config()).decode().strip())
    mark="const RPM_FIELD='rpm_word4472_raw', RPM_NOMINAL=2500;"
    h=one(h,mark,mark+"\n"+source)
    h=one(h," txt('freshPoints','');txt('freshRpmWitness','');",
             " txt('freshPoints','');txt('freshRpmWitness','');txt('freshRpmAbaWitness','');")
    h=one(h,"adc2Gate(false);rpmGate(false);clearPlot();","adc2Gate(false);rpmGate(false);abaGate(false);clearPlot();")
    h=one(h,"   ctx.fillRect(x-2,y-2,4,4);selected.push(key===RPM_FIELD?{x,rpm:p}:{x,seq:p.seq});",
             """   if(key===ABA_FIELD)ctx.fillStyle=p.classification.startsWith('MIXED_')?'#a44f19':p.classification==='INITIAL_UNPAIRED'?'#586570':'#145d8c';
   ctx.fillRect(x-2,y-2,4,4);selected.push(key===ABA_FIELD?{x,aba:p}:key===RPM_FIELD?{x,rpm:p}:{x,seq:p.seq});""")
    h=one(h,"(key===RPM_FIELD?'CSV '+p.source_line:'seq '+p.seq)","((key===RPM_FIELD||key===ABA_FIELD)?'CSV '+p.source_line:'seq '+p.seq)")
    h=one(h,"return key===RPM_FIELD?showRpmPoint(p):globalThis.MotronicNativeFresh.at(p.seq);",
             "return key===ABA_FIELD?showAbaPoint(p):key===RPM_FIELD?showRpmPoint(p):globalThis.MotronicNativeFresh.at(p.seq);")
    h=one(h,"  draw(obj.result,series);",
      """  if(series===ABA_FIELD){
   const rows=obj.result.series[series].points;
   need(a.aba&&obj.result.complete_source_verified===true&&obj.result.interpolation==='NONE'&&
        obj.result.source.input_tape_sha256===ABA_TAPE&&Array.isArray(rows)&&
        rows.every((r,i)=>abaShape(r,a,from,to)&&(i===0||
          (r.source_line>rows[i-1].source_line&&r.cycles>rows[i-1].cycles))),
        'RPM A/B/A: неподтверждённый сектор или источник.');
  }
  draw(obj.result,series);""")
    h=one(h,"  const cfg=globalThis.MotronicFreshConfig();",
      "  const useABA=abaArmed;\n  const cfg=useABA?ABA_CONFIG:globalThis.MotronicFreshConfig();")
    h=one(h,"M405.sha(M405.tape(cfg))","useABA?Promise.resolve(ABA_TAPE):M405.sha(M405.tape(cfg))")
    old="  const rpm=rpmMarker(obj,m,cfg,cfgHash);\n  const a={receipt:take(obj,recKeys),ids:take(obj,ids),term:m.terminal,mode:obj.mode,adc2:b===null?null:p,rpm};"
    h=one(h,old,"  const rpm=rpmMarker(obj,m,cfg,cfgHash);\n  const aba=abaMarker(obj,m,cfgHash,tapeHash,useABA);\n"
      "  const a={receipt:take(obj,recKeys),ids:take(obj,ids),term:m.terminal,mode:obj.mode,adc2:b===null?null:p,rpm,aba};")
    h=one(h,"  $('freshTo').value=String(Math.min(a.term.terminal_tick,anchor+200_000));",
      """  $('freshTo').value=String(Math.min(a.term.terminal_tick,anchor+200_000));
  abaGate(!!a.aba);
  if(a.aba){
   $('freshField').value=ABA_FIELD;
   $('freshFrom').value=String(Math.max(0,a.aba.first_steady_cycle-160000));
   $('freshTo').value=String(Math.min(a.term.terminal_tick,Number($('freshFrom').value)+5000000));
   txt('freshRpmAbaSummary','Запланированные модельные RPM: 2000 → 1600 → 2000. '+
       'Нативные плато 4472 RAW: 8000 → 6400 → 8000. Оранжевым отдельно показаны переходные секторы. '+
       'Смены на границах групп t2040000 / t4440000; после старта скорость не изменяется вручную.');
  }""")
    h=one(h,"$('freshRun').onclick=run;$('freshPlot').onclick=plot;$('freshField').onchange=plot;",
      """$('freshRpmAbaExample').hidden=false;
$('freshRpmAbaExample').onclick=()=>{
 invalidate();globalThis.MotronicFreshConfig({
   schema:'motronic405-bench-v1',rpm_nominal:2000,adc_raw10:[...ABA_CONFIG.adc_raw10],
   duration_model_cycles:ABA_CONFIG.duration_model_cycles,phase_enabled:true,steps:[]});
 armAba(true);txt('freshRunStatus','Готов заранее запланированный модельный RPM A/B/A. Запустите штатную B25 VM.');
};
$('freshRun').onclick=run;$('freshPlot').onclick=plot;$('freshField').onchange=plot;""")
    h=one(h,"return best.rpm?showRpmPoint(best.rpm):globalThis.MotronicNativeFresh.at(best.seq);",
      "return best.aba?showAbaPoint(best.aba):best.rpm?showRpmPoint(best.rpm):globalThis.MotronicNativeFresh.at(best.seq);")
    h=one(h," if(/^(rpm|duration|phase|steps|adc[0-7])$/.test(e.target?.id||'')&&(busy||active)){",
      """ const changed=/^(rpm|duration|phase|steps|adc[0-7])$/.test(e.target?.id||'');
 if(changed&&abaArmed){armAba(false);txt('freshRunStatus','Закреплённый RPM-план снят: изменён обычный сценарий.');}
 if(changed&&(busy||active)){""")
    h=one(h,"document.addEventListener('m405-scenario-configured',()=>{",
      "document.addEventListener('m405-scenario-configured',()=>{\n if(abaArmed)armAba(false);")
    h=one(h,"window.addEventListener('m405-lesson-starting',()=>{\n if(busy||active){invalidate(false);txt('freshRunStatus','Штатный сеанс снят: выбран фиксированный урок F20A.');}",
      """window.addEventListener('m405-lesson-starting',()=>{
 if(abaArmed)armAba(false);
 if(busy||active){invalidate(false);txt('freshRunStatus','Штатный сеанс снят: выбран фиксированный урок.');}""")
    h=one(h,"window.addEventListener('m405-archive-selected',()=>{\n if(busy||active){invalidate(false);txt('freshRunStatus','Свежий сеанс снят: выбран архив.');}",
      """window.addEventListener('m405-archive-selected',()=>{
 if(abaArmed)armAba(false);
 if(busy||active){invalidate(false);txt('freshRunStatus','Свежий сеанс снят: выбран архив.');}""")
    return h.encode()

def build(base,out):
    if base.stat().st_size>2*1024*1024 or H(base.read_bytes())!=BASE:raise ValueError("NEED_EXACT_M9_RELEASE")
    with zipfile.ZipFile(base) as z:
        before={k:z.read(k) for k in ("START_RU.html","serve.py","fresh_bridge.py")}
        if [H(before[k]) for k in before]!=[HTML,HOST,BRIDGE]:raise ValueError("NEED_EXACT_M9_RUNTIME_PREIMAGE")
        current=[k for k in z.namelist() if k.startswith(("f20a_material/","f8ca_material/","f8ca_archive/","rpm_reference_2000/"))]
        if len(current)!=57:raise ValueError("M9_MATERIAL_MEMBER_COUNT:"+str(len(current)))
        dst={k:z.read(k) for k in (*COPY,*current)}
    h=alter_html(before["START_RU.html"])
    s=one(before["serve.py"].decode(),"import rpm_profile\n","import rpm_profile\nimport rpm_aba_profile\n")
    s=one(s,"s.fresh=rpm_profile.ProfileBridge(","s.fresh=rpm_aba_profile.ProfileBridge(")
    s=one(s,'HTML_SHA="'+HTML+'"','HTML_SHA="'+H(h)+'"')
    x=one(before["fresh_bridge.py"].decode(),"def render(c):\n    global RENDERER",
         """def render(c):
    if type(c) is dict and c.get("schema")=="motronic405-model-rpm-plan.v1":
        from rpm_aba_plan import rendered
        return rendered(c) # exactly one fully validated predefined RPM/HSI/P23 profile
    global RENDERER""")
    a,t,limit=rendered(config());report,_=audit(t)
    dst.update({"START_RU.html":h,"serve.py":s.encode(),"fresh_bridge.py":x.encode(),"rpm_aba_config.json":a,
                "rpm_aba_input_tape.csv":t,"rpm_aba_schedule_audit.json":canonical(report)})
    for name in ("build_rpm_aba.py","rpm_aba_ui.js","rpm_aba_profile.py","rpm_aba_plan.py"):dst[name]=(ROOT/name).read_bytes()
    out.mkdir(exist_ok=False)
    for n,b in dst.items():
        p=out/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        if n in ("observer","f8ca_material/f8ca_vm_fixed","f20a_material/map_qualified"):p.chmod(0o755)
    print(json.dumps({"runtime_members":len(dst),"sha256":{n:H(b) for n,b in sorted(dst.items())}},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("base",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();build(a.base,a.out)
