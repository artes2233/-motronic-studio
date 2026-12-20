"""Install fixed RPM2500 into the exact Full Online ADC2 Linux v1 package."""
import argparse,hashlib,json,zipfile
from pathlib import Path
H=lambda b:hashlib.sha256(b).hexdigest()
UPSTREAM="97b977e56c9dc91a4fa0fb68e121b148f3a2da9bce3da0e7b07b565741b0f4ea"
REF_ZIP="a465e6430a2e0f63637dcbf03beaaa10f84b03c9d3c7f5f1a303c66a2f97d35d"
REF_REC="9078a430bd27d32e9b8470d98d2d7335b2de8b97d4ca32e852826200d3d693bd"
HTML="881cf32c4a16e22c7dbf44eb2305c265b99a3c2da93f9232d2b7ca9e6ff78136"
SERVE="7b71870b6a89a49723484b0e55525c91c0931320794f749a4fe12fb260cc67b9"
COPY=("fresh_bridge.py","observer","run405.py","full_journal_shared.py","native_ui_window_shared.py",
      "f20a_lesson.py","adc2_profile.py","adc2_bench_v1.json","input_capabilities.json","audit_input_capabilities.py")
REF_MEMBERS=("scenario.json","input_tape.csv","observed/speed.csv","observed/trace.csv","observed/summary.txt","manifest.json")
ROOT=Path(__file__).resolve().parent

def one(s,b,a):
    if s.count(b)!=1:raise ValueError("NONUNIQUE_PATCH_ANCHOR:"+repr(b[:75]))
    return s.replace(b,a,1)

def decorate(html,host):
    if H(html)!=HTML or H(host)!=SERVE:raise ValueError("PINNED_PREIMAGE_REQUIRED")
    h=html.decode("utf-8")
    options='<option id="freshAdc2Series" value="adc2_result_high" hidden disabled>ADC2: старший байт результата RAW</option>'
    button='<button id="freshAdc2Example" type="button" hidden>Пример ADC2: 333 → 617 → 333</button>'
    h=one(h,options,options+'<option id="freshRpmSeries" value="rpm_word4472_raw" hidden disabled>4472: код скорости RAW</option>')
    h=one(h,button,button+'<button id="freshRpmExample" type="button" hidden>Пример: постоянные 2500 модельных об/мин</button>')
    h=one(h,'<pre id="freshCounters"></pre>','<pre id="freshCounters"></pre><p id="freshRpmComparison" hidden></p><pre id="freshRpmWitness" hidden></pre>')
    key="const ADC2_FIELD='adc2_result_high', ADC2_UP=2923137, ADC2_DOWN=6743521;"
    h=one(h,key,key+'\n'+(ROOT/"rpm_ui_fragment.js").read_text(encoding="utf-8"))
    h=one(h," txt('freshPoints','');\n}"," txt('freshPoints','');txt('freshRpmWitness','');\n}")
    h=one(h,"$('freshControls').hidden=true;adc2Gate(false);clearPlot();",
            "$('freshControls').hidden=true;adc2Gate(false);rpmGate(false);clearPlot();")
    h=one(h,"function draw(res,key){\n const a=","function draw(res,key){\n const thisPlot=winGen,thisRun=active;\n const a=")
    h=one(h,'ctx.fillRect(x-2,y-2,4,4);selected.push({x,seq:p.seq});',
            'ctx.fillRect(x-2,y-2,4,4);selected.push(key===RPM_FIELD?{x,rpm:p}:{x,seq:p.seq});')
    h=one(h,"  const btn=document.createElement('button');btn.type='button';btn.textContent='seq '+p.seq+' · '+p.cycles+' / '+(p.plot_raw??'UNKNOWN');\n  btn.onclick=()=>globalThis.MotronicNativeFresh.at(p.seq);pre.append(btn);",
      """  const btn=document.createElement('button');btn.type='button';
  btn.textContent=(key===RPM_FIELD?'CSV '+p.source_line:'seq '+p.seq)+' · '+p.cycles+' / '+(p.plot_raw??'UNKNOWN');
  btn.onclick=()=>{if(thisPlot!==winGen||thisRun!==active)return;return key===RPM_FIELD?showRpmPoint(p):globalThis.MotronicNativeFresh.at(p.seq);};
  pre.append(btn);""")
    h=one(h,"  draw(obj.result,series);\n }catch(e){if(a===active&&requestId===winGen)txt('freshInfo','Отклонено: '+e.message);}",
      """  if(series===RPM_FIELD){
   const rows=obj.result.series[series].points;
   need(a.rpm&&obj.result.complete_source_verified===true&&obj.result.interpolation==='NONE'&&Array.isArray(rows)&&
    rows.every((r,i)=>rpmPointShape(r,a,from,to)&&(i===0||
       (r.source_line>rows[i-1].source_line&&r.cycles>rows[i-1].cycles))),
    '4472: точка не совпала с типом, границами или источником');
  }
  draw(obj.result,series);
 }catch(e){if(a===active&&requestId===winGen)txt('freshInfo','Отклонено: '+e.message);}""")
    h=one(h,"  const a={receipt:take(obj,recKeys),ids:take(obj,ids),term:m.terminal,mode:obj.mode,adc2:b===null?null:p};",
     """  const rpm=rpmMarker(obj,m,cfg,cfgHash);
  const a={receipt:take(obj,recKeys),ids:take(obj,ids),term:m.terminal,mode:obj.mode,adc2:b===null?null:p,rpm};""")
    h=one(h,"  if(a.adc2)$('freshField').value=ADC2_FIELD;\n  const step=",
     """  if(a.adc2)$('freshField').value=ADC2_FIELD;
  rpmGate(!!a.rpm);
  if(a.rpm){
   $('freshField').value=RPM_FIELD;
   txt('freshRpmComparison','2000 модельных об/мин: RAW '+rpm.reference.word4472_raw+
     ' (отдельный архивный контроль) · 2500: RAW '+rpm.word4472_raw+
     ' (этот прогон). Без перевода RAW в физические обороты.');
  }
  const step=""")
    h=one(h,"  const anchor=a.adc2?.first_step_applied_tick??step?.apply_tick??0;",
          "  const anchor=a.rpm?.first_steady_cycle??a.adc2?.first_step_applied_tick??step?.apply_tick??0;")
    h=one(h,"$('freshRun').onclick=run;$('freshPlot').onclick=plot;$('freshField').onchange=plot;",
     """$('freshRpmExample').hidden=false;
$('freshRpmExample').onclick=()=>{
 invalidate();globalThis.MotronicFreshConfig(rpmExample());
 txt('freshRunStatus','Пример: фиксированная настройка 2500 виртуальной модели. Запустите VM.');
};
$('freshRun').onclick=run;$('freshPlot').onclick=plot;$('freshField').onchange=plot;""")
    h=one(h," return globalThis.MotronicNativeFresh.at(best.seq);",
          " return best.rpm?showRpmPoint(best.rpm):globalThis.MotronicNativeFresh.at(best.seq);")
    hb=h.encode("utf-8");s=host.decode("utf-8")
    s=one(s,"import adc2_profile\n","import adc2_profile\nimport rpm_profile\n")
    s=one(s,"HTML_SHA=\""+HTML+"\"","HTML_SHA=\""+H(hb)+"\"")
    s=one(s,"s.fresh=adc2_profile.ProfileBridge(","s.fresh=rpm_profile.ProfileBridge(")
    return hb,s.encode("utf-8")

def source(p,size,pin):
    if p.stat().st_size>size:raise ValueError("INPUT_BYTES")
    b=p.read_bytes()
    if H(b)!=pin:raise ValueError("INPUT_SHA:"+p.name)
    return b

def build(previous,control,receipt,dst):
    source(previous,4*1024*1024,UPSTREAM); source(control,4*1024*1024,REF_ZIP)
    rec=source(receipt,16384,REF_REC)
    with zipfile.ZipFile(previous) as z:
        h,s=decorate(z.read("START_RU.html"),z.read("serve.py"))
        members={"START_RU.html":h,"serve.py":s}
        material=[n for n in z.namelist() if n.startswith("f20a_material/") and not n.endswith("/")]
        if len(material)!=21:raise ValueError("F20A_MATERIAL_SET")
        members.update({k:z.read(k) for k in (*COPY,*material)})
    with zipfile.ZipFile(control) as z:
        members.update({"rpm_reference_2000/"+k:z.read(k) for k in REF_MEMBERS})
    members["rpm_reference_2000/launcher_receipt.json"]=rec
    for k in ("build_rpm.py","rpm_ui_fragment.js","rpm_profile.py"):members[k]=(ROOT/k).read_bytes()
    dst.mkdir(exist_ok=False)
    for k,b in members.items():
        p=dst/k;p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(b)
        if k in ("observer","f20a_material/map_qualified"):p.chmod(0o755)
    print(json.dumps({"status":"PASS","runtime_members":len(members),"sha256":{k:H(v) for k,v in sorted(members.items())}},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("previous","control","receipt","destination"):p.add_argument(k,type=Path)
    a=p.parse_args();build(a.previous,a.control,a.receipt,a.destination)
