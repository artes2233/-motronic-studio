from pathlib import Path
import hashlib,zipfile,re,json
P=Path('/mnt/data/unified_intake');O=Path(__file__).parent
sha=lambda x:hashlib.sha256(x).hexdigest()
paths={k:next(P.glob(v)) for k,v in {'overview':'*Overview*','m19':'*Four*','ads':'*Graphs_v2*','engine02':'*Numerical*'}.items()}
expected={'overview':'63b86b2ae2f91c2068faca8d3373bfaefc0211824c5fb77d1f81cd16f55f2f25','m19':'cfc732a94f54c9afc29bc2327e5031bbc5097d46a300f51ae168ce90226b6e19','ads':'8b893d260b121c824b6f90a34478e1dc9f528b44f45920643797c6a0d07ecfbf','engine02':'4747a3e2282ff25c1423e96d6f11d52b3a16bba4c49c74e6ec7073e7c8117ddb'}
for k,p in paths.items():
 assert sha(p.read_bytes())==expected[k]
 with zipfile.ZipFile(p) as z: assert z.testzip() is None
with zipfile.ZipFile(paths['overview']) as z: comp=z.read('engine_overview_component.html'); original_candidate=z.read('START_RU.html'); meta=z.read('source_manifest.json')
with zipfile.ZipFile(paths['m19']) as z: base=z.read('START_RU.html')
with zipfile.ZipFile(paths['ads']) as z:
 ads=z.read('START_RU.html'); panel=z.read('proof/saved_ads_intake/intake_panel.html');script=z.read('proof/saved_ads_intake/saved_ads_intake.js');
 for n in ['test-ads-001.csv','observations.csv','report.json']:(O/n).write_bytes(z.read('proof/saved_ads_intake/'+n))
assert original_candidate.count(comp)==1 and original_candidate.replace(comp,b'')==base
assert ads.count(panel)==1 and ads.count(b'\n'+script)==1 and ads.replace(panel,b'').replace(b'\n'+script,b'')==base
# Candidate only: do not alter server's pinned HTML SHA or release manifest.
anchor=b'<h2>1. '
assert ads.count(anchor)==1
# Use same insertion point as the prior approved-for-review Overview delta.
pre,post=original_candidate.split(comp);assert base==pre+post
assert ads.startswith(pre)
candidate=ads[:len(pre)]+comp+ads[len(pre):]
assert candidate.replace(comp,b'',1)==ads
(O/'START_RU_CANDIDATE.html').write_bytes(candidate)
ids=lambda b:re.findall(rb'\bid="([\w-]+)"',b)
assert not set(ids(comp))&set(ids(ads))
# Standalone passive preview, exact production component bytes, no network/server/VM.
header='''<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'"><title>Motronic Studio · Архивный обзор</title><style>body{margin:0;background:#edf2f7;color:#13263e;font:15px/1.5 system-ui,"Segoe UI",sans-serif}main{max-width:1400px;margin:auto;padding:20px}header{display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap}h1{font-size:24px;margin:0}header small{color:#61748b}nav{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}nav button,#savedAdsIntake button{font:inherit;border:1px solid #cbd7e6;background:white;color:#13263e;border-radius:8px;padding:9px 14px;cursor:pointer}nav button[aria-selected=true]{background:#1763cc;color:white}button:disabled{opacity:.5;cursor:default}#savedAdsIntake,#un-map{background:white;border:1px solid #dce5ef;border-radius:14px;padding:20px}#savedAdsIntake h2,#un-map h2{margin-top:0;font-size:20px}#savedAdsIntake .notice,#un-map p{color:#52667d}#savedAdsResult>div{border:1px solid #dce5ef;border-radius:10px;padding:12px;margin:10px 0}#savedAdsResult table{border-collapse:collapse;width:100%}#savedAdsResult td,#savedAdsResult th{text-align:left;border-bottom:1px solid #e8eef5;padding:7px}#savedAdsResult svg{max-width:100%}[hidden]{display:none!important}footer{color:#61748b;font-size:12px;margin-top:18px}</style></head><body><main><header><div><h1>Motronic Studio</h1><small>BMW E34 · M50B25 · Bosch 405</small></div><small>АРХИВ / TEST · подключения нет</small></header><nav aria-label="Разделы"><button id="un-tab-engine" aria-selected="true">Двигатель</button><button id="un-tab-ads" aria-selected="false">Логгер ADS</button><button id="un-tab-map" aria-selected="false">Карты</button></nav><div id="un-engine">'''.encode()
page=header+comp+b'</div><div id="un-ads" hidden>'+panel+b'<script>\n'+script+b'</script></div>'+'''<section id="un-map" hidden><h2>Рабочая точка карты</h2><p>Нет подтверждённого источника осей карты для выбранных данных. Маркер скрыт. Map Tracer 01 не включён: исходный архив не получен.</p><p>Модельные RPM и температура не являются данными об обращении процессора к карте.</p></section><footer>ENGINE-01 — синтетический расчёт; ADS — отдельная тестовая запись. Время и источники не объединяются.</footer></main><script>(function(){const ids=['engine','ads','map'];const by=id=>document.getElementById(id);for(const id of ids){by('un-tab-'+id).onclick=()=>{for(const other of ids){by('un-'+other).hidden=id!==other;by('un-tab-'+other).setAttribute('aria-selected',String(id===other));}if(id!=='engine'&&by('ed-play').textContent.includes('Пауза'))by('ed-play').onclick();};}})();</script></body></html>'''.encode()
assert len(ids(page))==len(set(ids(page)))
(O/'Motronic_Studio_Unified_Archive.html').write_bytes(page)
(O/'source_manifest.json').write_bytes(meta)
(O/'integration.json').write_text(json.dumps({'inputs':expected,'checks':{'overview_delta_removal_exact_base':True,'ads_delta_removal_exact_base':True,'combined_delta_removal_exact_ads':True,'no_duplicate_component_ids':True},'candidate_html_sha256':sha(candidate),'preview_sha256':sha(page),'map_tracer':'BLOCKED_SOURCE_NOT_AVAILABLE','scope':'static archive UI only; no server/VM/physical tests, server pin unchanged'},ensure_ascii=False,indent=2)+'\n')
print('PASS: four archives, exact reversible composition, no ID collisions; preview',len(page),'candidate',len(candidate))
