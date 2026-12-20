"""Install the narrow ADC2 input adapter into exact Full Online Combined v1."""
import argparse
from pathlib import Path
import hashlib,json,zipfile
H=lambda b:hashlib.sha256(b).hexdigest()
UPSTREAM="9e5647247899b61d3f1bbfdcbe46018f48e048ec3dffc6593c7ad481ca36a1aa"
HTML="87127946d0a82051a9ba94f819661285b73d4fa029d79423d05775fc10918e6d"
SERVE="b158aac77abd3650f07190689abd534c0eb31f686b6b5a34ec889841ea57fbae"
RUNTIME={
    "fresh_bridge.py":"2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32",
    "native_ui_window_shared.py":"31bc2508f9637563de98dd89db96a40eb3d85dccea5bb66dc3cf3d2033c49224",
    "full_journal_shared.py":"4334871d0734791ab87616bf4e66897a1ad9a0d449353ecb241f3ad48dcb52e1",
    "run405.py":"79115fe2045997a4b84b51b675c076e816194e2e08bf215efd8cb2e776488af7",
    "observer":"ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416",
    "f20a_lesson.py":"fd916af8d4adbc3caa8de0d7e602e12ebceb046023e3cd16914220939f193bce",
}
ROOT=Path(__file__).resolve().parent

def exact(s,b,a):
    if s.count(b)!=1:raise ValueError("NONUNIQUE_PATCH_ANCHOR: "+repr(b[:75]))
    return s.replace(b,a,1)

def decorate(html,host):
    if H(html)!=HTML or H(host)!=SERVE:raise ValueError("PINNED_PREIMAGE_REQUIRED")
    h=html.decode("utf-8")
    h=exact(h,'<option value="adc0_input">Применение входа ADC0</option>',
       '<option value="adc0_input">Применение входа ADC0</option><option id="freshAdc2Series" value="adc2_result_high" hidden disabled>ADC2: старший байт результата RAW</option>')
    import re
    button=re.findall(r'<button\b[^>]*\bid="freshExample"[^>]*>[^<]+</button>',h)
    if len(button)!=1:raise ValueError("MISSING_STOCK_EXAMPLE_ANCHOR")
    h=exact(h,button[0],button[0]+'<button id="freshAdc2Example" type="button" hidden>Пример ADC2: 333 → 617 → 333</button>')
    h=exact(h,'let gen=0,winGen=0,active=null,selected=[],busy=false;',
      """let gen=0,winGen=0,active=null,selected=[],busy=false;
const ADC2_FIELD='adc2_result_high', ADC2_UP=2923137, ADC2_DOWN=6743521;
const adc2Example=(b)=>({schema:'motronic405-bench-v1',rpm_nominal:2000,
 adc_raw10:[400,222,333,444,555,666,777,888],phase_enabled:true,duration_model_cycles:10123459,
 steps:[{cycle:ADC2_UP,adc_channel:2,raw10:b},{cycle:ADC2_DOWN,adc_channel:2,raw10:333}]});
const adc2Candidate=(cfg)=>{
 const b=cfg.steps?.[0]?.raw10;
 return Number.isInteger(b)&&b>=512&&b<=767&&stable(cfg)===stable(adc2Example(b))?b:null;
};
function adc2Gate(on){
 const opt=$('freshAdc2Series');opt.hidden=opt.disabled=!on;
 if(!on&&$('freshField').value===ADC2_FIELD)$('freshField').value='adc0_sample';
}""")
    h=exact(h," gen++;active=null;$('freshControls').hidden=true;clearPlot();txt('freshInfo','');txt('freshCounters','');",
            " gen++;active=null;$('freshControls').hidden=true;adc2Gate(false);clearPlot();txt('freshInfo','');txt('freshCounters','');")
    h=exact(h,'''  draw(obj.result,series);
 }catch(e){if(a===active&&requestId===winGen)txt('freshInfo','Отклонено: '+e.message);}''',
      '''  if(series===ADC2_FIELD){
   const read=obj.result.series[series];
   need(a.adc2&&obj.result.complete_source_verified===true&&obj.result.interpolation==='NONE'&&
        read.points.every(r=>r.native_kind==='R'&&r.stage==='ADC_REGISTER_READ'&&
         r.address_hex==='3'&&r.pc_hex==='dae4'&&r.adc_channel===2&&r.is_new_sample===false&&
         r.source_member==='observed/adc_result_reads.csv'&&r.source_member_sha256===a.adc2.read_member_sha256&&
         r.units_status==='RAW_ONLY'&&r.value_raw===r.plot_raw&&[83,a.adc2.candidate_raw10>>2].includes(r.plot_raw)),
        'ADC2: неподтверждённый тип точки или исходный CSV');
  }
  draw(obj.result,series);
 }catch(e){if(a===active&&requestId===winGen)txt('freshInfo','Отклонено: '+e.message);}''')
    h=exact(h,'''  const a={receipt:take(obj,recKeys),ids:take(obj,ids),term:m.terminal,mode:obj.mode};
  active=a;$('freshControls').hidden=false;
  const step=m.native_observations.adc0_step_receipts.find(s=>s.target_tick>0);
  const anchor=step?.apply_tick??0;''', 
      '''  const b=adc2Candidate(cfg);
  const p=obj.qualified_input_profile;
  if(b!==null){
   need(p?.id==='B25_ADC2_DIRECT_RAW_ABA_V1'&&p.series===ADC2_FIELD&&p.candidate_raw10===b&&
     p.scenario_sha256===cfgHash&&p.first_step_requested_tick===ADC2_UP&&
     Number.isSafeInteger(p.first_step_applied_tick)&&ADC2_UP<=p.first_step_applied_tick&&
     p.first_step_applied_tick<=ADC2_UP+1024&&
     SHA.test(p.read_member_sha256)&&p.read_member_sha256===m.files['observed/adc_result_reads.csv'].sha256,
     'ADC2: профиль не привязан к принятому результату');
  }else need(p===undefined,'ADC2: неожиданный профиль у другого сценария');
  const a={receipt:take(obj,recKeys),ids:take(obj,ids),term:m.terminal,mode:obj.mode,adc2:b===null?null:p};
  active=a;$('freshControls').hidden=false;
  adc2Gate(!!a.adc2);
  if(a.adc2)$('freshField').value=ADC2_FIELD;
  const step=m.native_observations.adc0_step_receipts.find(s=>s.target_tick>0);
  const anchor=a.adc2?.first_step_applied_tick??step?.apply_tick??0;''')
    h=exact(h,"$('freshRun').onclick=run;$('freshPlot').onclick=plot;$('freshField').onchange=plot;",
      """$('freshAdc2Example').hidden=false;
$('freshAdc2Example').onclick=()=>{
 invalidate();
 globalThis.MotronicFreshConfig(adc2Example(617));
 txt('freshRunStatus','Профиль ADC2 заполнен. В шагах можно изменить средний RAW10 (512–767). Запустите VM.');
};
$('freshRun').onclick=run;$('freshPlot').onclick=plot;$('freshField').onchange=plot;""")
    hb=h.encode("utf-8")
    s=host.decode("utf-8")
    s=exact(s,"import fresh_bridge\n","import fresh_bridge\nimport adc2_profile\n")
    s=exact(s,"HTML_SHA=\""+HTML+"\"","HTML_SHA=\""+H(hb)+"\"")
    s=exact(s,"s.fresh=fresh_bridge.FreshBridge(","s.fresh=adc2_profile.ProfileBridge(")
    return hb,s.encode("utf-8")

def build(src,dst):
    if src.stat().st_size>4*1024*1024 or H(src.read_bytes())!=UPSTREAM:
        raise ValueError("REQUIRES_EXACT_F20A_COMBINED_LINUX_V1_ZIP")
    with zipfile.ZipFile(src) as z:
        h,s=decorate(z.read("START_RU.html"),z.read("serve.py"))
        members={"START_RU.html":h,"serve.py":s}
        for k,pin in RUNTIME.items():
            b=z.read(k)
            if H(b)!=pin:raise ValueError("UPSTREAM_RUNTIME_PIN:"+k)
            members[k]=b
        materials=[x for x in z.namelist() if x.startswith("f20a_material/") and not x.endswith("/")]
        if len(materials)!=21:raise ValueError("F20A_MATERIAL_SET")
        members.update({k:z.read(k) for k in materials})
    for k in ("build_adc2.py","adc2_profile.py"):
        members[k]=(ROOT/k).read_bytes()
    dst.mkdir(exist_ok=False)
    for k,b in members.items():
        p=dst/k;p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(b)
        if k in {"observer","f20a_material/map_qualified"}:p.chmod(0o755)
    print(json.dumps({"status":"PASS","runtime_members":len(members),"sha256":{k:H(v) for k,v in members.items()}},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("upstream",type=Path);p.add_argument("destination",type=Path)
    a=p.parse_args();build(a.upstream,a.destination)
