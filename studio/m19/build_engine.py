"""Rebuild the exact current Full Online release with an additive engine plan."""
from pathlib import Path,PurePosixPath
import argparse,hashlib,json,stat,zipfile,re
from engine_backend_patch import patch,once

BASE="34703cde2923cf577fffdf3fbb809e74bcaadc10edff05d9f549ed1355eeb773"
HTML="d4c3643dfab7f8b8cb6fba4d8f46d050d12c2f2e0f67587b18d5d9c82e4928c4"
HOST="3571907003dc8eadbaa4c228e72f9b7e0950ab41a348af8edaeea0cee3caf35e"
BIN={"observer","f20a_material/map_qualified","f8ca_material/f8ca_vm_fixed","f13a_material/f13a_observer"}
ROOT=Path(__file__).resolve().parent

def sha(b):return hashlib.sha256(b).hexdigest()

def field(label,i,v,lo,hi):
    return f'<label>{label} <input id="{i}" type="number" min="{lo}" max="{hi}" step="1" value="{v}" style="width:5.5em"></label> '

def select(label,i,v):
    return f'<label>{label} <select id="{i}">'+"".join(f'<option value="{n}"'+(" selected" if n==v else "")+f'>{n}</option>' for n in (2000,2500,1600))+'</select></label> '

def panel():
    return ('<details id="enginePlanPanel" hidden><summary>Настраиваемый план двигателя ADC0 + ADC2 + RPM</summary>'
       '<p class="notice">Только до запуска оригинальной B25 в VM. A→B→A, 36 модельных групп. Нет физического ЭБУ, K-line или live-настройки.</p>'
       '<label><input id="enginePlanEnabled" type="checkbox"> Использовать этот план для следующего запуска</label>'
       '<div id="enginePlanControls" hidden><p>Группа определяется по ленте HSI1; ADC применяется через 113 тактов после начала выбранной группы. '
       'Возврат A подразумевается. Выберите четыре разные группы для ADC.</p><div>'+
       select('RPM A','engineRpmA',2000)+select('RPM B','engineRpmB',1600)+
       field('группа RPM B','engineRpmBGroup',8,8,10)+field('группа возврата RPM','engineRpmReturnGroup',16,16,22)+
       '</div>'+''.join('<div><strong>ADC'+str(i)+'</strong> '+
        field('A RAW10',f'engineAdc{i}A',a,256,511)+field('B RAW10',f'engineAdc{i}B',b,512,767)+
        field('группа ADC B',f'engineAdc{i}BGroup',bg,9,20)+field('группа возврата ADC',f'engineAdc{i}ReturnGroup',ag,17,33)+'</div>'
        for i,a,b,bg,ag in ((0,400,640,10,24),(2,333,600,12,27)))+
       '<p><small>ADC B: между группами RPM B+1 и возврат−2. Возврат ADC: между группами возврата RPM+1 и 33.</small></p>'
       '<pre id="enginePlanPreview" role="status"></pre></div></details>')

def page(b):
    if sha(b)!=HTML:raise ValueError("ENGINE_EXACT_UPSTREAM_HTML")
    s=b.decode("utf-8")
    at='<button id="freshRun" hidden>Запустить виртуальный B25</button>'
    s=once(s,at,panel()+at)
    at='<option id="freshRpmAbaSeries" value="rpm_aba_word4472_raw" hidden disabled>4472: запланированный RPM A/B/A</option>'
    s=once(s,at,at+'<option id="freshEngineSeries" value="engine_multi" hidden disabled>ADC0, ADC2 и 4472 · один прогон</option>')
    at='<pre id="freshRpmAbaWitness" hidden></pre>'
    s=once(s,at,at+'<p id="freshEngineSummary" hidden></p><pre id="freshEnginePoint" hidden></pre>')
    at='const adc2Example=(b)=>'
    s=once(s,at,(ROOT/'engine_plan_ui.js').read_text(encoding='utf-8')+'\n'+at)
    s=once(s,"txt('freshPoints','');txt('freshRpmWitness','');txt('freshRpmAbaWitness','');",
        "txt('freshPoints','');txt('freshRpmWitness','');txt('freshRpmAbaWitness','');txt('freshEnginePoint','');$('freshEnginePoint').hidden=true;")
    s=once(s,"rpmGate(false);abaGate(false);clearPlot();","rpmGate(false);abaGate(false);engineGate(false);clearPlot();")
    at="  const obj=await json('window',{...a.ids,start:from,end:to,series,limit:400});"
    s=once(s,at,"  if(series===ENGINE)return await enginePlot(a,from,to,requestId);\n"+at)
    s=once(s,'''  const useABA=abaArmed;
  const cfg=useABA?ABA_CONFIG:globalThis.MotronicFreshConfig();
  need(cfg.duration_model_cycles<=12000000,'Для нового прогона выберите 2–12 млн модельных тактов');''',
       '''  const draft=engineOn()?engineDraft(engineNonce()):null;
  const useABA=!draft&&abaArmed;
  const cfg=draft?draft.cfg:useABA?ABA_CONFIG:globalThis.MotronicFreshConfig();
  need((draft?.horizon??cfg.duration_model_cycles)<=12000000,'Для нового прогона выберите 2–12 млн модельных тактов');''')
    s=once(s,"useABA?Promise.resolve(ABA_TAPE):M405.sha(M405.tape(cfg))",
             "useABA?Promise.resolve(ABA_TAPE):M405.sha(draft?.tape??M405.tape(cfg))")
    at="  const a={receipt:take(obj,recKeys),ids:take(obj,ids),term:m.terminal,mode:obj.mode,adc2:b===null?null:p,rpm,aba};"
    s=once(s,at,"  const engine=engineAccept(m,obj,draft,tapeHash);\n"+at.replace(",rpm,aba};",",rpm,aba,engine};"))
    at="  txt('freshCounters',a.ids.run_id+' · NEW_STOCK_VM\\n'+"
    s=once(s,at,'''  engineGate(!!a.engine);
  if(a.engine){
   $('freshField').value=ENGINE;$('freshFrom').value='0';$('freshTo').value=String(a.term.terminal_tick);
   const z=a.engine.proof;
   const stages=ch=>z.adc_stages[ch].map(x=>x.input.raw10).join(' → ');
   txt('freshEngineSummary','Тот же новый прогон: ADC0 '+stages('adc0')+' RAW10 · ADC2 '+stages('adc2')+
    ' RAW10 · 4472 '+z.rpm.plateaus.map(x=>x.raw4472).join(' → ')+' RAW. Переходные секторы — оранжевые.');
  }
'''+at)
    at="$('freshRun').hidden=false;$('freshExample').hidden=false;"
    s=once(s,at,at+'''
$('enginePlanPanel').hidden=false;engineArm(false);
$('enginePlanEnabled').onchange=()=>{
 const on=engineOn();if(on&&abaArmed)armAba(false);
 invalidate();engineArm(on);
 txt('freshRunStatus',on?'Меняйте параметры до запуска.': 'Выбран обычный сценарий.');
};''')
    at=" let best=selected[0];for(const a of selected)if(Math.abs(a.x-x)<Math.abs(best.x-x))best=a;"
    s=once(s,at,''' const y=(e.clientY-rect.top)*cv.height/rect.height;
 const distance=p=>p.enginePoint?Math.abs(p.x-x)+4*Math.abs(p.y-y):Math.abs(p.x-x);
 let best=selected[0];for(const a of selected)if(distance(a)<distance(best))best=a;
 if(best.enginePoint)return enginePoint(best.enginePoint,best.engineLane);''')
    at=" const changed=/^(rpm|duration|phase|steps|adc[0-7])$/.test(e.target?.id||'');"
    s=once(s,at,''' const inputId=e.target?.id||'';
 if(/^engine(?:Rpm|Adc)/.test(inputId)&&engineOn()){
  if(busy||active)invalidate();
  engineArm(true);txt('freshRunStatus','План изменён. Нужен новый запуск.');return;
 }
'''+at+"\n if(changed&&engineOn())engineArm(false);")
    for evt,dst in (('m405-scenario-configured','document'),('m405-lesson-starting','window'),('m405-archive-selected','window')):
        at=f"{dst}.addEventListener('{evt}',()=>{{\n"
        s=once(s,at,at+" if(engineOn())engineArm(false);\n")
    found=re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>",b.decode(),re.S)
    new=re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>",s,re.S)
    assert len(found)==len(new)==9 and [i for i in range(9) if found[i]!=new[i]]==[3]
    return s.encode("utf-8")

def build(src,dst):
    if src.stat().st_size!=1186399 or sha(src.read_bytes())!=BASE:raise ValueError("ENGINE_EXACT_UPSTREAM_ZIP")
    with zipfile.ZipFile(src) as z:
        n=z.namelist();assert len(n)==len(set(n))==133
        assert all(not x.is_dir() and not stat.S_ISLNK(x.external_attr>>16) and
              not PurePosixPath(x.filename).is_absolute() and '..' not in PurePosixPath(x.filename).parts
              and x.file_size<4*1024*1024 for x in z.infolist())
        p={k:z.read(k) for k in n};manifest=p.pop("SHA256SUMS.txt").decode().splitlines()
        assert dict(row.split("  ",1)[::-1] for row in manifest)=={k:sha(x) for k,x in p.items()}
    oldhost=p["serve.py"]
    if sha(oldhost)!=HOST:raise ValueError("ENGINE_EXACT_UPSTREAM_HOST")
    p["START_RU.html"]=page(p["START_RU.html"])
    host=once(oldhost.decode(),f'HTML_SHA="{HTML}"',f'HTML_SHA="{sha(p["START_RU.html"])}"')
    at="                if endpoint=='run':retire(self.server.lesson,self.server.f8ca,self.server.f13a)\n"
    host=once(host,at,'''                if endpoint=='run':
                    if type(config) is dict and config.get("schema")==fresh_bridge.engine_plans.SCHEMA:
                        self.server.fresh.preflight_engine(config) # reject invalid/replayed plans before retirement
                    retire(self.server.lesson,self.server.f8ca,self.server.f13a)
''')
    p["serve.py"]=host.encode()
    p["fresh_bridge.py"]=patch(p["fresh_bridge.py"])
    for k in ("engine_plan.py","engine_profile.py","engine_plan_ui.js","engine_backend_patch.py","build_engine.py"):
        p[k]=(ROOT/k).read_bytes()
    dst.mkdir(mode=0o700,exist_ok=False)
    for k,x in p.items():
        path=dst/k;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(x)
        if k in BIN:path.chmod(0o755)
    print(json.dumps({"members":len(p),"sha256":{k:sha(x) for k,x in sorted(p.items())}},indent=2))

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("base",type=Path);a.add_argument("out",type=Path)
    x=a.parse_args();build(x.base,x.out)

