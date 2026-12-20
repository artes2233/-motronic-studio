"""Install a fixed-profile/evidence registry in the existing Full Online panel."""
import argparse
from pathlib import Path
import zipfile, json
from f8ca_evidence import H, load, canonical, need

BASE="d342571d2b480f7450bc9c865f422ceeb7bb6d0a893c2d380bcb55008bc58f12"
HTML="baeefb8d3ca746c53903a3ea15c2492ec52d39a2fc1170623de2cb95b39c7eb6"
HOST="6b436f93ce68b79b78626a3e0cddc89c4ee0f38851597a75668dfa13ea2a90be"
CURRENT_FILES=("START_RU.html","serve.py","fresh_bridge.py","observer","run405.py","full_journal_shared.py",
             "native_ui_window_shared.py","f20a_lesson.py","adc2_profile.py","adc2_bench_v1.json",
             "input_capabilities.json","audit_input_capabilities.py","rpm_profile.py",
             "rpm2500_bench_v1.json","rpm_ui_fragment.js","build_rpm.py")
ROOT=Path(__file__).resolve().parent

def one(s,b,a):
    need(s.count(b)==1,"NONUNIQUE_PATCH_ANCHOR:"+repr(b[:75]))
    return s.replace(b,a,1)

def decorate(hb,sb,evidence):
    need(H(hb)==HTML and H(sb)==HOST,"PINNED_RPM2500_PREIMAGE")
    h=hb.decode("utf-8")
    h=one(h,"<h4>Новый фиксированный урок F20A</h4>",
      """<h4>Квалифицированные эксперименты VM</h4>
<label>Опыт <select id="lessonExperiment">
<option value="F20A">F20A · закреплённый виртуальный урок</option>
<option value="F8CA">F8C4 / F8CA · архивные доказательства</option>
</select></label>""")
    a='<p class="notice">Ровно одна временная операция в частной VM: F22C, RAW 85 → 86 → 85. Сценарий закреплён, полей правки нет. Штатный BIN не меняется; возврат байта не откатывает всю VM.</p>'
    h=one(h,a,'<p id="lessonScope" class="notice"></p>'
        '<details id="lessonArchiveCard" open hidden><summary>F8CA: A / B / после снятия (архив)</summary>'
        '<pre id="lessonArchiveEvidence"></pre></details>')
    marker="  const api=F20ALessonContract;\n  const token=document.querySelector"
    anchor="(() => {\n  const $=id=>document.getElementById(id);\n  const text=(id,x)=>{$(id).textContent=x;};\n"+marker
    js=one((ROOT/"experiments_evidence.js").read_text(encoding="utf-8"),
        "__COMPILED_F8CA_ARCHIVED_EVIDENCE__",canonical(evidence).decode("ascii").strip())
    h=one(h,anchor,js+"\n"+anchor)
    h=one(h,"  if(!/^[A-Za-z0-9_-]{43}$/.test(token||'')||!/^http:\\/\\/127\\.0\\.0\\.1:\\d+$/.test(location.origin))return;",
      r"""  const allowLocal=/^[A-Za-z0-9_-]{43}$/.test(token||'')&&/^http:\/\/127\.0\.0\.1:\d+$/.test(location.origin);""")
    h=one(h,"  let eligibility=false, active=null, generation=0, pending=false, ownSwitch=false, coords=[[],[]];",
      """  let mapContext=null, recipe=ExperimentEvidence.descriptor('F20A');
  let eligibility=false, active=null, generation=0, pending=false, ownSwitch=false, coords=[[],[]];
  const isF20A=()=>recipe?.id==='F20A';
  function contextStatus(){
    if(!recipe)return 'Неизвестный опыт. Запуск недоступен.';
    if(!isF20A())return 'F8CA доступен только как архивное доказательство. Новый прогон и экспорт сеанса отключены.';
    if(!allowLocal)return 'Запуск доступен только из существующего локального стенда.';
    if(eligibility)return 'B25 и F20A подтверждены. Доступен только закреплённый опыт.';
    return 'Выберите проверенный B25 и F20A в таблице выше.';
  }
  function renderRecipe(){
    const archive=recipe?.id==='F8CA';
    $('lessonArchiveCard').hidden=!archive;
    text('lessonArchiveEvidence',archive?ExperimentEvidence.show():'');
    text('lessonScope',archive
      ? 'Только архив B25. F8CA: эффективное чтение RAW 37 → 38 → 37. Оригинальный ROM не менялся.'
      : isF20A()?'Ровно одна временная операция в частной VM: F22C, RAW 85 → 86 → 85. Вызов 33. Полей правки нет; возврат байта не откатывает RAM или всю VM.'
      : 'Опыт вне закреплённого списка.');
  }""")
    h=one(h,"  const qualified=sel=>!!sel&&sel.rom_sha256===M405.ROM&&sel.mask_sha256===M405.MASK&&\n    sel.map_id===M405.ROM+':33'&&sel.header_cpu==='F20A'&&sel.body_cpu==='F21B'&&sel.slot_cpu==='F910';",
      "  const qualified=sel=>allowLocal&&isF20A()&&ExperimentEvidence.bound(recipe,sel);")
    h=one(h,"  function release(ids){if(ids)ask('release',ids).catch(()=>{});}","  function release(ids){if(allowLocal&&ids)ask('release',ids).catch(()=>{});}")
    h=one(h,"    $('lessonRun').disabled=!eligibility||pending;\n    $('lessonRelease').disabled=!active&&!pending;",
      """    $('lessonRun').hidden=!isF20A();
    $('lessonRun').disabled=!isF20A()||!eligibility||pending;
    $('lessonRelease').hidden=!isF20A();
    $('lessonRelease').disabled=!isF20A()||(!active&&!pending);""")
    h=one(h,"    if(!eligibility||pending)return;\n    invalidate('Проверяю фиксированный B25 урок и запускаю автономную VM…');",
      "    if(!allowLocal||!isF20A()||!eligibility||pending)return;\n    invalidate('Проверяю фиксированный B25 урок и запускаю автономную VM…');")
    h=one(h,"  $('lessonRun').onclick=run;","""  $('lessonExperiment').value='F20A';
  $('lessonExperiment').onchange=()=>{
    const want=ExperimentEvidence.descriptor($('lessonExperiment').value);
    if(want===recipe)return;
    recipe=want;eligibility=qualified(mapContext);
    invalidate(contextStatus());renderRecipe();
  };
  $('lessonRun').onclick=run;""")
    h=one(h,"    eligibility=qualified(event.detail);\n    if(!ownSwitch&&(active||pending))invalidate('Контекст карты изменён. Результат урока снят.');\n    if(!pending&&!active&&eligibility)text('lessonStatus','B25 и F20A подтверждены. Доступен только закреплённый опыт.');",
      """    mapContext=event.detail;eligibility=qualified(mapContext);
    if(!ownSwitch&&(active||pending))invalidate(isF20A()?'Контекст карты изменён. Результат урока снят.':contextStatus());
    if(!pending&&!active)text('lessonStatus',contextStatus());""")
    h=one(h,"    eligibility=false;if(active||pending)invalidate(why);else buttons();",
      "    mapContext=null;eligibility=false;if(active||pending)invalidate(isF20A()?why:contextStatus());else buttons();")
    h=one(h,"  $('lessonPanel').hidden=false;\n  clear();",
      "  $('lessonPanel').hidden=false;\n  renderRecipe();text('lessonStatus',contextStatus());clear();")
    h1=h.encode("utf-8")
    s=one(sb.decode("utf-8"),f'HTML_SHA="{HTML}"',f'HTML_SHA="{H(h1)}"').encode("utf-8")
    return h1,s

def build(base,proof,dest):
    need(base.stat().st_size<=4*1024*1024 and H(base.read_bytes())==BASE,"NEED_CURRENT_RPM2500_ZIP")
    data,m8_material=load(proof)
    with zipfile.ZipFile(base) as z:
        h,s=decorate(z.read("START_RU.html"),z.read("serve.py"),data)
        material=[k for k in z.namelist() if k.startswith(("f20a_material/","rpm_reference_2000/")) and not k.endswith("/")]
        need(len(material)==28,"CURRENT_MATERIAL_SET")
        payload={k:z.read(k) for k in (*CURRENT_FILES,*material)}
    payload.update({"START_RU.html":h,"serve.py":s,"f8ca_archive/evidence.json":canonical(data)})
    payload.update({"f8ca_archive/"+name:b for name,b in m8_material.items()})
    for name in ("build_experiment_registry.py","experiments_evidence.js","f8ca_evidence.py"):
        payload[name]=(ROOT/name).read_bytes()
    dest.mkdir(exist_ok=False)
    for k,b in payload.items():
        n=dest/k;n.parent.mkdir(exist_ok=True,parents=True);n.write_bytes(b)
        if k in ("observer","f20a_material/map_qualified"):n.chmod(0o755)
    print(json.dumps({"status":"PASS","runtime_members":len(payload),"sha256":{k:H(b) for k,b in sorted(payload.items())}},indent=2))

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for a in ("base","proof","destination"):ap.add_argument(a,type=Path)
    a=ap.parse_args();build(a.base,a.proof,a.destination)
