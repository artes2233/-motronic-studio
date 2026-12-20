"""Integrate exact M14 optional backend into the exact M13 Full Online HTML."""
from pathlib import Path,PurePosixPath
import argparse,hashlib,json,re,stat,sys,subprocess,tempfile,zipfile

BASE="fd9e0259833da45e8bff2bc029fdba2505c96f37b1653eb207d3ba21bbd2956b"
ADDON="0a3ab1a012908baa4c938436b4ee9ae2d7e5e45c3aa0e186c4b63da0b804b666"
OLD_HTML="467e226de83f4ae07c9347dd0a59bea53fce3d25db6ab2feeb7d0e2549db8830"
OLD_HOST="9a5ba3f9e09f2f4db65337eb037fac4b771ed6b3b8b6af05ebd913f0242e72e6"
WORKER="db7896492b7f4e5bfc1406010757b331cf8a4181e8b28330407b36f51babed29"
CONTRACT="daadde178b094a044cdbba316648fb8f27d91b7b41a55a2b25d8759febfe3195"
PROOF="31b88a08844783d17fea8097c56e8e1f48588a59e80bb608f074c919e44ae941"
RUNTIME="4ed9d1a4e4c37722da7d31280a57334eb783fcaf8541984fc8b1b6eae76bda7c"
ROOT=Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
def need(ok,why):
    if not ok:raise ValueError(why)
def one(s,a,b):
    need(s.count(a)==1,"PAUSE_UI_ANCHOR:"+repr(a[:75]))
    return s.replace(a,b,1)

PANEL='''<section id="pausedPanel" hidden>
<h3>Ручной режим виртуального B25: пауза и ADC</h3>
<input id="pausedModeMarker" type="hidden" value="M405_PAUSED_UI_DISABLED">
<p class="notice">Та же VM ждёт на границе инструкции. Можно изменить только виртуальные ADC0 и ADC2, одинаковый будущий такт для пары. Модельные 2000 и фаза фиксированы. Физический ЭБУ не подключается.</p>
<button id="pausedStart" type="button" disabled>Начать сеанс на паузе</button>
<button id="pausedObserve" type="button" disabled>Проверить паузу</button>
<p id="pausedStatus" role="status">Режим недоступен без локального стенда.</p>
<pre id="pausedState"></pre>
<p><label>До модельного такта <input id="pausedAdvanceTick" type="number" min="1" max="4321019" step="1" disabled></label>
<button id="pausedAdvance" type="button" disabled>Продолжить до такта</button></p>
<p><label>ADC0 RAW10 <input id="pausedAdc0" type="number" min="256" max="767" step="1" disabled></label>
<label>ADC2 RAW10 <input id="pausedAdc2" type="number" min="256" max="767" step="1" disabled></label>
<label>Будущий нечётный такт <input id="pausedStageTick" type="number" min="1" max="4121019" step="2" disabled></label>
<button id="pausedStage" type="button" disabled>Поставить оба входа в очередь</button></p>
<p><small>До двух пар за сеанс. Постановка в очередь не меняет состояние VM, пока она на паузе. Дойдите до конца (4 321 019 тактов), чтобы сохранить журнал с отдельной квитанцией.</small></p>
<button id="pausedSeal" type="button" disabled>Завершить и проверить журнал</button>
<button id="pausedRelease" type="button" disabled>Прервать сеанс без экспорта</button>
<div id="pausedEvidence" hidden>
<h4>Подтверждённые нативные выборки этого завершённого сеанса</h4>
<canvas id="pausedPlot" width="960" height="200" style="max-width:100%" aria-label="ADC0 и ADC2 RAW10, две шкалы на общей оси модельных тактов"></canvas>
<p id="pausedGraphInfo" role="status"></p><div id="pausedPoints"></div><pre id="pausedDetail"></pre>
<button id="pausedExport" type="button" disabled>Скачать проверенный ZIP сеанса</button>
<button id="pausedReceipt" type="button" disabled>Скачать отдельную квитанцию</button>
</div>
</section>
'''

def page(b):
    need(sha(b)==OLD_HTML,"PAUSE_UI_EXACT_HTML")
    s=b.decode()
    a='<label>Архив native_full_export.jsonl.gz <input type="file" id="nativeFile" accept=".gz"></label>'
    s=one(s,a,PANEL+a)
    a="async function run(){\n if(busy)return;\n"
    s=one(s,a,"async function run(){\n if(busy||globalThis.MotronicPausedUI?.locked())return;\n")
    s=one(s," finally {busy=false;$('freshRun').disabled=false;}",
      " finally {busy=false;$('freshRun').disabled=!!globalThis.MotronicPausedUI?.locked();}")
    a="window.addEventListener('m405-archive-selected',()=>{\n if(engineOn())"
    s=one(s,a,'''window.addEventListener('m405-pause-starting',()=>{
 if(busy||active){invalidate();txt('freshRunStatus','Штатный сеанс снят: выбран ручной режим.');}
});
window.addEventListener('m405-paused-ownership',()=>{
 $('freshRun').disabled=busy||!!globalThis.MotronicPausedUI?.locked();
});
'''+a)
    a="</script>\n<script id=\"fullOnlineRawData\""
    s=one(s,a,(ROOT/'paused_ui.js').read_text()+'\n</script>\n<script id=\"fullOnlineRawData\"')
    a="    return allowLocal&&!!recipe?.contract&&ExperimentEvidence.bound("
    s=one(s,a,"    return allowLocal&&!globalThis.MotronicPausedUI?.locked()&&!!recipe?.contract&&ExperimentEvidence.bound(")
    a="    if(!allowLocal)return 'Запуск доступен только из существующего локального стенда.';"
    s=one(s,a,a+"\n    if(globalThis.MotronicPausedUI?.locked())return 'Освободите ручной сеанс перед запуском закреплённого опыта.';")
    a="                        ['m405-stock-starting','Начат штатный прогон. Активный опыт снят.']])"
    s=one(s,a,a.replace("']])","'],\n                        ['m405-pause-starting','Начат ручной сеанс. Активный опыт снят.']])"))
    a="  $('lessonPanel').hidden=false;renderRecipe();text('lessonStatus',idle());clear();"
    s=one(s,a,'''  window.addEventListener('m405-paused-ownership',()=>{
    if(!active&&!pending)text('lessonStatus',idle());buttons();
  });
'''+a)
    old=re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',b.decode(),re.S)
    new=re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',s,re.S)
    need(len(old)==len(new)==9 and [i for i in range(9) if old[i]!=new[i]]==[3,8],"PAUSE_UI_EXACT_SCRIPT_SCOPE")
    return s.encode()

def host(b,h):
    need(sha(b)==OLD_HOST,"PAUSE_UI_EXACT_M14_HOST")
    s=one(b.decode(),f'HTML_SHA="{OLD_HTML}"',f'HTML_SHA="{h}"')
    a="        page=page.replace('NAME_LOCAL_TOKEN_VALUE',self.server.token)\n"
    s=one(s,a,'''        if self.server.paused_lab is not None:
            page=page.replace('M405_PAUSED_UI_DISABLED','M405_PAUSED_UI_ENABLED',1)
'''+a)
    compile(s,"serve.py","exec")
    return s.encode()

def install(base,addon,out):
    need(base.stat().st_size==2827208 and sha(base.read_bytes())==BASE,"PAUSE_UI_EXACT_M13")
    need(addon.stat().st_size==333672 and sha(addon.read_bytes())==ADDON,"PAUSE_UI_EXACT_M14")
    req={"install_paused.py","paused_contract.py","paused_runtime.py","paused_proof.py","paused_worker"}
    with zipfile.ZipFile(addon) as z:
        n=z.namelist();need(len(n)==len(set(n))==34 and req<=set(n),"PAUSE_UI_ADDON_ROLES")
        sums=dict(s.split("  ",1)[::-1] for s in z.read("SHA256SUMS.txt").decode().splitlines())
        need(all(sha(z.read(k))==sums[k] for k in req),"PAUSE_UI_ADDON_COMPONENTS")
        with tempfile.TemporaryDirectory(prefix="m14_exact_",dir=out.parent) as tmp:
            for k in req:(Path(tmp)/k).write_bytes(z.read(k))
            result=subprocess.check_output([sys.executable,'-B',str(Path(tmp)/'install_paused.py'),str(base),str(out)])
    before=json.loads(result)
    pins={"paused_worker":WORKER,"paused_contract.py":CONTRACT,"paused_runtime.py":RUNTIME,"paused_proof.py":PROOF}
    need(all(sha((out/k).read_bytes())==v for k,v in pins.items()),"PAUSE_UI_RUNTIME_M14_EXACT")
    h=page((out/"START_RU.html").read_bytes());b=host((out/"serve.py").read_bytes(),sha(h))
    (out/"START_RU.html").write_bytes(h);(out/"serve.py").write_bytes(b)
    for n in ("build_paused_ui.py","paused_ui.js"):(out/n).write_bytes((ROOT/n).read_bytes())
    found={p.relative_to(out).as_posix():sha(p.read_bytes()) for p in out.rglob("*") if p.is_file() and p.name!="SHA256SUMS.txt"}
    (out/"SHA256SUMS.txt").write_text("".join(f"{v}  {k}\n" for k,v in sorted(found.items())))
    report={"schema":"motronic405-paused-ui-build.v1","base_sha256":BASE,"addon_sha256":ADDON,"html_sha256":sha(h),
            "host_sha256":sha(b),"unchanged_m14_runtime":pins,"m14_host_pre_ui_pin":OLD_HOST,
            "files":found,"m14_installer_contract":before,"ui_default_enabled":False}
    print(json.dumps(report,sort_keys=True,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for v in ("base","addon","out"):p.add_argument(v,type=Path)
    a=p.parse_args();install(a.base.resolve(),a.addon.resolve(),a.out.resolve())

