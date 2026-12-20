"""Deterministic merge of two exact NativeDetail68 extensions; no VM execution."""
import argparse
import io
import os
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

RAW_SHA = "24c51d50dadaa9c6d85289dbdeed681229cff0f9bb99a8f117d9b3038d01472c"
RAW_HTML = "59cad40ac8a53d9ff69622f2e82a8babd1a813d22057a55142efb59d3fcc652f"
FRESH_PINS = {
    "Fresh_NativeDetail68.html": "4d0c27b091b6d2adab1736ef7c093cae36fd54038d61ee3cbc2ee9e64d8c8afb",
    "serve_fresh.py": "31c990f024838847a8235cec9152980d4dc75a881fa31e982c62fa61613cc12a",
    "fresh_bridge.py": "2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32",
    "full_journal_shared.py": "4334871d0734791ab87616bf4e66897a1ad9a0d449353ecb241f3ad48dcb52e1",
    "native_ui_window_shared.py": "31bc2508f9637563de98dd89db96a40eb3d85dccea5bb66dc3cf3d2033c49224",
    "run405.py": "79115fe2045997a4b84b51b675c076e816194e2e08bf215efd8cb2e776488af7",
    "observer": "ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416",
}


def sha(data):
    return sha256(data).hexdigest()


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def once(s, old, new):
    need(s.count(old) == 1, "merge anchor not unique: " + repr(old[:130]))
    return s.replace(old, new, 1)


def between(s, left, right):
    need(s.count(left) == 1, "merge anchor not unique: " + repr(left))
    a = s.index(left)
    b = s.index(right, a + len(left))
    return s[a:b]


def pinned(path, digest):
    b = path.read_bytes()
    need(sha(b) == digest, "source changed: " + path.name)
    return b


def merge_page(raw, fresh):
    section = between(raw, '<section id="fullOnlineRaw">', "</section>") + "</section>\n"
    extras = between(raw, '<script id="fullOnlineRawData" type="application/json">', "</html>")
    section = once(section, "4. RAW: окна ADC03 и каталог B25", "4. RAW: каталог B25 и архивные окна")
    old_caption = ("Выберите закреплённый архив ADC03 выше. Здесь только один архивный прогон B25; "
                   ".m405.json и синтетика с ним не связываются.")
    new_caption = ("Выберите закреплённый архив ADC03 или запустите виртуальный B25. "
                   ".m405.json и синтетика остаются отдельными.")
    section = once(section, old_caption, new_caption)
    section = once(section, "после проверки архива.", "после проверки сеанса.")
    extras = once(extras, old_caption, new_caption)
    extras = once(extras, "после проверки архива.", "после проверки сеанса.")
    extras = once(extras,
        "  async function bindRom(data, rom, run, pins, hash) {",
        """  function isFreshProfile(s, p) {
    return s?.source_mode === 'FRESH_STOCK_B25_VM' && s.rom_sha256 === p.rom && s.mask_sha256 === p.mask
      && /^job-[a-f0-9]{32}$/.test(s.job_id) && /^run-[a-f0-9]{32}$/.test(s.run_id)
      && /^[a-f0-9]{48}$/.test(s.launcher_nonce)
      && /^[a-f0-9]{64}$/.test(s.manifest_sha256) && /^[a-f0-9]{64}$/.test(s.export_sha256);
  }

  async function bindRom(data, rom, run, pins, hash) {""")
    extras = once(extras, "need(sameProfile(run, pins), 'Сначала выберите закреплённый архивный прогон');",
                  "need(sameProfile(run, pins) || isFreshProfile(run, pins), 'Сначала откройте проверенный сеанс B25');")
    extras = once(extras, "return {identity, sameProfile, bindRom, demo};",
                  "return {identity, sameProfile, isFreshProfile, bindRom, demo};")
    extras = once(extras, "return run && w && FullOnlineRaw.sameProfile(w.data.source, pins) ? w : null;",
        "return FullOnlineRaw.sameProfile(run, pins) && w && FullOnlineRaw.sameProfile(w.data.source, pins) ? w : null;")
    extras = once(extras, "if (!s) { set('rawGraphInfo', 'Нет активной архивной выборки.'); return; }",
        "if (!s) { set('rawGraphInfo', FullOnlineRaw.isFreshProfile(run,pins)"
        " ? 'Архивные окна скрыты. Свежий график находится в разделе 3.' : 'Нет активной архивной выборки.'); return; }")
    extras = once(extras, "run = event.detail === pins ? Object.freeze(FullOnlineRaw.identity(pins)) : null;",
        """const archived = event.detail === pins;
    const fresh = FullOnlineRaw.isFreshProfile(event.detail, pins);
    run = archived ? Object.freeze(FullOnlineRaw.identity(pins)) :
      fresh ? Object.freeze({...event.detail}) : null;""")
    extras = once(extras, "    if (run) {\n      for (const w of windowArtifacts.values())",
                  "    if (archived) {\n      for (const w of windowArtifacts.values())")
    extras = once(extras, "$('rawWindow').disabled = !run;", "$('rawWindow').disabled = !archived;")
    extras = once(extras,
        "set('rawProfile', run ? 'Закреплённый архив ' + run.run_id + ' · B25 · MODEL_CYCLES. Не новый запуск.'",
        "set('rawProfile', fresh ? 'Новый локальный прогон ' + run.run_id + ' · B25 · MODEL_CYCLES.'"
        "\n      : archived ? 'Закреплённый архив ' + run.run_id + ' · B25 · MODEL_CYCLES. Не новый запуск.'")
    # Preserve the original archive hashes in detail, show full receipt identity on fresh rows.
    fresh = once(fresh,
        "'Привязка: '+(r.source_manifest_sha256??'UNKNOWN'),'Источник прогона: '+(r.source_mode??'ARCHIVE'),",
        """...(r.source_mode==='FRESH_STOCK_B25_VM' ? [
 'Режим: '+r.source_mode, 'Задача: '+r.job_id, 'Nonce: '+r.launcher_nonce,
 'Worker: '+r.worker_sha256, 'Привязка: '+r.source_manifest_sha256
] : ['Архив прогона: '+r.source_archive_sha256,'Архив наблюдателя: '+r.observer_archive_sha256]),""")
    fresh = once(fresh, "function clearAll(){archive=null;",
        "function clearAll(){archive=null;document.dispatchEvent(new CustomEvent('m405-native-profile',{detail:null}));")
    fresh = once(fresh, "archive=a;$('nativeGo').disabled=false;",
        "archive=a;document.dispatchEvent(new CustomEvent('m405-native-profile',{detail:NativeDetail.P}));"
        "$('nativeGo').disabled=false;")
    fresh = once(fresh, " use(a){loadId++;clearAll();archive=a;",
        """ begin(){loadId++;clearAll();$('nativeFile').value='';s('nativeStatus','Ожидается новый локальный прогон.');},
 use(a){loadId++;clearAll();archive=a;
        document.dispatchEvent(new CustomEvent('m405-native-profile',{detail:a.profile}));""")
    old_detail = "</section>\n<script>\n 'use strict';\nconst M405"
    # The base source may not have an initial space. Require exactly one markup anchor.
    direct = "</section>\n<script>\n'use strict';\nconst M405"
    plain = "</section>\n<script>'use strict';\nconst M405"
    anchor = next((a for a in (old_detail, direct, plain) if fresh.count(a) == 1), None)
    if anchor is None:
        a = fresh.index('<section id="nativeSection">')
        i = fresh.index("</section>", a)
        anchor = fresh[i:i+len("</section>\n<script>")]
        need(anchor == "</section>\n<script>", "missing native-section closing anchor")
    fresh = once(fresh, anchor, "</section>\n" + section + anchor[len("</section>\n"):])
    fresh = once(fresh,
        "&&obj.result.source.source_mode==='FRESH_STOCK_B25_VM'&&obj.result.validated_events===a.term.observer_events,",
        "&&obj.result.source.source_mode==='FRESH_STOCK_B25_VM'&&obj.result.validated_events===a.term.observer_events\n"
        "     &&obj.result.window.start_model_cycle===from&&obj.result.window.end_model_cycle===to\n"
        "     &&obj.result.window.max_points_per_series===400&&Object.keys(obj.result.series).length===1\n"
        "     &&Object.hasOwn(obj.result.series,series),")
    fresh = once(fresh,
        "$('freshRun').onclick=run;$('freshPlot').onclick=plot;$('freshField').onchange=plot;",
        """$('freshRun').onclick=run;$('freshPlot').onclick=plot;$('freshField').onchange=plot;
for(const id of ['freshFrom','freshTo'])$(id).oninput=()=>{
 if(!active)return;clearPlot();txt('freshInfo','Границы изменены. Нажмите «Показать окно».');
};""")
    fresh = once(fresh, "function clearPlot(){",
        """function release(keys) {
 request('release',keys).catch(()=>{});
}
function stale(obj,turn) {
 if(turn===gen)return false;
 if(obj?.schema==='motronic405-fresh-receipt.v1'&&exactId(obj))release(take(obj,ids));
 return true;
}
function clearPlot(){""")
    fresh = once(fresh, " gen++;active=null;clearPlot();txt('freshInfo','');txt('freshCounters','');",
        """ const prior=active;
 gen++;active=null;$('freshControls').hidden=true;clearPlot();txt('freshInfo','');txt('freshCounters','');
 if(prior)release(prior.ids);""")
    fresh = once(fresh, " const turn=gen;\n try{",
                  " const turn=gen;\n let response=null;\n try{")
    fresh = once(fresh, "  busy=true;$('freshRun').disabled=true;",
                  "  globalThis.MotronicNativeFresh.begin();\n  busy=true;$('freshRun').disabled=true;")
    fresh = once(fresh, "  const obj=await json('run',cfg);", "  const obj=response=await json('run',cfg);")
    need(fresh.count("  if(turn!==gen)return;") == 3, "fresh await guards changed")
    fresh = fresh.replace("  if(turn!==gen)return;", "  if(stale(obj,turn))return;")
    fresh = once(fresh, "  const provider={mode:a.mode,events:a.term.observer_events,async at(seq,cancel){",
        """  const profile=Object.freeze({source_mode:a.mode,rom_sha256:m.rom_sha256,
   mask_sha256:m.mask_sha256,...a.ids,manifest_sha256:a.receipt.manifest_sha256,export_sha256:a.receipt.export_sha256});
  const provider={mode:a.mode,events:a.term.observer_events,profile,async at(seq,cancel){""")
    fresh = once(fresh, " }catch(e){if(turn===gen){invalidate();txt('freshRunStatus','Прогон не подтверждён: '+e.message);}}",
        """ }catch(e){
  if(response?.schema==='motronic405-fresh-receipt.v1'&&exactId(response)&&!active)release(take(response,ids));
  if(turn===gen){invalidate();txt('freshRunStatus','Прогон не подтверждён: '+e.message);}
 }""")
    fresh = once(fresh, "window.addEventListener('m405-archive-selected',()=>{if(busy||active){invalidate(false);$('freshControls').hidden=true;}});",
        """window.addEventListener('m405-archive-selected',()=>{
 if(busy||active){invalidate(false);txt('freshRunStatus','Свежий сеанс снят: выбран архив.');}
});""")
    return once(fresh, "</html>", extras + "</html>").encode()


def merge_serve(s, page_sha):
    # Restrict the checked server to the single bridge that this HTML can invoke.
    for line in ("import csv\n", "import importlib.util\n", "import io\n", "import resource\n"):
        s = once(s, line, "")
    s = once(s, between(s, "PINS={", "REQ_MAX=16384"), 'HTML_SHA="'+page_sha+'"\n')
    s = once(s, "FILE_MAX=4*1024*1024\n", "")
    s = once(s, between(s, "def pinned(", "class LocalServer(HTTPServer):"),
        "FRESH_ROUTES=('/api/mvp03/run','/api/mvp03/window','/api/mvp03/event','/api/mvp03/export','/api/mvp03/release')\n\n")
    s = once(s, "    def service_actions(self):\n        if hasattr(self,'live'):self.live.expire()\n", "")
    s = once(s, "        if self.path=='/api/maps':\n            self.send_data(200,self.server.map_bytes)\n            return\n", "")
    s = once(s, """        page=page.replace('NAME_LOCAL_TOKEN_VALUE',self.server.token)""",
        """        page=page.replace('<script id="fullOnlineRawData"', '<script nonce="'+nonce+'" id="fullOnlineRawData"')
        page=page.replace('NAME_LOCAL_TOKEN_VALUE',self.server.token)""")
    s = once(s, "if self.path not in ('/api/run','/api/live/start','/api/live/mux/start','/api/live/command')+FRESH_ROUTES:",
        "if self.path not in FRESH_ROUTES:")
    s = once(s, "config=json.loads(raw.decode('utf-8'),object_pairs_hook=renderer['no_aliases'])",
                  "config=fresh_bridge.parse(raw)")
    s = once(s, "            if self.path not in FRESH_ROUTES and self.path!='/api/live/command':config=renderer['validate'](config)\n", "")
    s = once(s, "                out=self.server.fresh.request(self.path.rsplit('/',1)[-1],config)",
        """                endpoint=self.path.rsplit('/',1)[-1]
                if endpoint=='release':
                    current=self.server.fresh.current
                    if current is None:raise ValueError('NO_ACTIVE_RUN')
                    current.check(config)
                    self.server.fresh.close()
                    out={'status':'released',**config}
                else:
                    out=self.server.fresh.request(endpoint,config)""")
    s = once(s, between(s, "        try:\n            if self.path=='/api/live/start':", "def main(argv=None):"), "\n")
    s = once(s, "            bench=Bench(Path(td),a.rom,a.mask)\n", "")
    s = once(s, "                s.bench=bench;s.live=local_api.ADCManager(bench,renderer,limits,read_data,FILE_MAX);s.page=(ROOT/'Fresh_NativeDetail68.html').read_text(encoding='utf-8')",
        """                page=(ROOT/'START_RU.html').read_bytes()
                if hashlib.sha256(page).hexdigest()!=HTML_SHA:raise ValueError('START_RU.html: SHA-256 mismatch')
                s.page=page.decode('utf-8')""")
    s = once(s, "                s.map_bytes=map_bytes()\n", "")
    return once(s, "                    s.live.close()\n", "").encode()


def assemble(raw_archive, fresh_dir):
    b = pinned(raw_archive, RAW_SHA)
    with ZipFile(io.BytesIO(b)) as z:
        raw = z.read("START_RU.html")
        need(sha(raw) == RAW_HTML, "incorrect RAW HTML")
    parts = {n: pinned(fresh_dir / n, pin) for n, pin in FRESH_PINS.items()}
    page = merge_page(raw.decode(), parts.pop("Fresh_NativeDetail68.html").decode())
    server = merge_serve(parts.pop("serve_fresh.py").decode(), sha(page))
    return {"START_RU.html":page, "serve.py":server, **parts}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw-archive", type=Path, required=True)
    p.add_argument("--fresh-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True, help="new or empty directory")
    a = p.parse_args()
    files = assemble(a.raw_archive, a.fresh_dir)
    a.out.mkdir(exist_ok=True)
    need(not list(a.out.iterdir()), "output directory is not empty")
    for name, data in files.items():
        path = a.out / name
        with path.open("xb") as f:
            f.write(data)
        if name == "observer":
            os.chmod(path, 0o500)
        print(sha(data), name)


if __name__ == "__main__":
    main()
