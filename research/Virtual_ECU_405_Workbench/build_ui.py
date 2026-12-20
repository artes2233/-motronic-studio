import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = json.loads((BASE / 'evidence' / 'run30.json').read_text(encoding='utf-8'))
META = json.loads((BASE / 'normal_dme31.json').read_text(encoding='utf-8'))
LOOP = json.loads((BASE / 'evidence' / 'closed_loop_trace.json').read_text(encoding='utf-8'))

compact = {
    'hz': DATA['hz'],
    'start': DATA['start'],
    'stop': DATA['stop'],
    'end': DATA['end'],
    'inputs': DATA['inputs'],
    'sha256': DATA['sha256'],
    'prg': DATA['prg'],
    'rows': DATA['rows'],
    'wire_len': len(DATA['wire']),
    'ntc': META['ntc'],
    'closed_loop': LOOP,
}

HTML_TEMPLATE = r'''<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Virtual ECU 405 · Bosch Motronic M3.1 (ScanDoc VM)</title>
<style>
:root{
  --bg:#e9edf1;--win:#ffffff;--surface:#f4f6f8;--card:#ffffff;--line:#dde3ea;--line-strong:#c5ced8;
  --text:#1f2933;--muted:#616e7c;--label:#7b8794;
  --accent:#1a73e8;--accent-soft:#e8f1fd;--ok:#15803d;--ok-bg:#eaf7ee;
  --warn:#b45309;--warn-bg:#fef6e7;--cold:#0369a1;--cold-bg:#e8f4fc;
  --bad:#b91c1c;--bad-bg:#fdecec;--sim:#6d28d9;--sim-bg:#f3efff;
  --font:'Segoe UI',system-ui,-apple-system,Roboto,sans-serif;--mono:'Cascadia Mono','Consolas','JetBrains Mono',monospace;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:13px/1.38 var(--font);-webkit-font-smoothing:antialiased}
.window{max-width:1360px;margin:8px auto;background:var(--win);border:1px solid #c9d2dc;border-radius:8px;box-shadow:0 4px 20px rgba(15,23,42,.08);overflow:hidden}

/* ScanDoc top vehicle breadcrumb bar */
.titlebar{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;padding:9px 16px;background:#ffffff;color:#1f2933;border-bottom:1px solid var(--line);font-size:13px}
.sd-crumb{display:flex;align-items:center;gap:6px;font-weight:500;color:#4b5563;letter-spacing:.01em}
.sd-crumb b{color:#111827;font-weight:600}
.sd-crumb .sep{color:#b0bac5}
.sd-brand{display:inline-flex;align-items:center;gap:6px;font-weight:700;color:#1a73e8;margin-right:8px}
.sd-brand .dot{width:8px;height:8px;border-radius:50%;background:#1a73e8;display:inline-block}
.titlebar .meta{display:flex;align-items:center;gap:6px;font-size:11.5px}
.pill{padding:2px 9px;border-radius:999px;font-size:11px;font-weight:600;background:#f1f5f9;color:#334155;border:1px solid #d7dfe8;white-space:nowrap}
.pill.live{background:#eaf7ee;color:#15803d;border-color:#b7e3c4}
.pill.manual{background:#fef6e7;color:#b45309;border-color:#f3d296}
.pill.patch{background:#f3efff;color:#6d28d9;border-color:#d4c2fa}

/* ScanDoc flat action toolbar / tabs */
.tabs{display:flex;flex-wrap:wrap;align-items:center;gap:4px;padding:6px 14px;background:#fafbfc;border-bottom:1px solid var(--line)}
.tab{padding:6px 12px;border:1px solid #d8e0e8;border-radius:5px;background:#ffffff;color:#334155;font:500 12px var(--font);cursor:pointer;transition:background .12s,border-color .12s,color .12s}
.tab:hover{background:#f2f6fa;border-color:#b9c7d6}
.tab.active{background:#e8f1fd;border-color:#1a73e8;color:#0f56b3;font-weight:600}

.toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:6px 14px;background:#f7f9fb;border-bottom:1px solid var(--line)}
.seg{display:inline-flex;border:1px solid #cbd5e1;border-radius:5px;overflow:hidden;background:#fff}
.seg button{padding:4px 10px;border:0;background:transparent;color:#475569;font:500 11.5px var(--font);cursor:pointer}
.seg button.active{background:#1a73e8;color:#fff;font-weight:600}
.btn{padding:4px 11px;border:1px solid #cbd5e1;border-radius:5px;background:#ffffff;color:#1e293b;font:500 11.5px var(--font);cursor:pointer;white-space:nowrap}
.btn:hover{background:#f1f5f9;border-color:#94a3b8}
.btn.primary{background:#1a73e8;border-color:#1558b0;color:#fff;font-weight:600}
.btn.run-vm{background:#15803d;border-color:#116430;color:#fff;font-weight:600}
.btn:disabled{opacity:.5;cursor:not-allowed}
.scrubber{flex:1;min-width:140px;display:flex;align-items:center;gap:8px;color:#475569}
.scrubber input[type=range]{flex:1;accent-color:var(--accent)}

.preset-bar{display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:6px 14px;background:#ffffff;border-bottom:1px solid var(--line)}
.preset-bar .lbl{font-size:11.5px;font-weight:600;color:var(--muted);margin-right:2px}
.preset-btn{padding:3px 9px;border:1px solid #d5dde6;border-radius:999px;background:#fafbfc;color:#334155;font:500 11px var(--font);cursor:pointer}
.preset-btn:hover{background:var(--accent-soft);border-color:var(--accent);color:#0f56b3}

.panel{display:none;padding:0}
.panel.active{display:block}
#tab-dis,#tab-protocol,#tab-patches,#tab-loop,#tab-gaps,#tab-adc{padding:14px}

/* Signature ScanDoc top KPI strip */
.sd-kpi-strip{display:grid;grid-template-columns:repeat(6,1fr);border-bottom:1px solid var(--line);background:#ffffff}
@media(max-width:960px){.sd-kpi-strip{grid-template-columns:repeat(3,1fr)}}
@media(max-width:560px){.sd-kpi-strip{grid-template-columns:repeat(2,1fr)}}
.sd-kpi{padding:10px 14px;border-right:1px solid #eef2f6;display:flex;flex-direction:column;gap:2px}
.sd-kpi:last-child{border-right:none}
.sd-kpi .k{font-size:11px;color:#64748b;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sd-kpi .v{font:300 22px/1.15 var(--font);color:#111827;letter-spacing:-.01em}
.sd-kpi .v small{font:500 11.5px var(--font);color:#64748b;margin-left:3px}

/* ScanDoc full-width engine-bay schematic canvas */
.sd-canvas{background:#f4f6f8;border-bottom:1px solid var(--line);padding:10px 14px 8px}
.engine-svg{width:100%;height:auto;max-height:275px;display:block}
.sd-canvas-foot{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-top:6px;font-size:11px;color:#64748b}

/* Bottom Split: ScanDoc Live Data Rows + Embedded Oscilloscope */
.sd-bottom{display:grid;grid-template-columns:1.15fr 1fr;border-bottom:1px solid var(--line);background:#ffffff}
@media(max-width:980px){.sd-bottom{grid-template-columns:1fr}}
.sd-list-wrap{border-right:1px solid var(--line)}
.sd-sec-head{display:flex;align-items:center;justify-content:space-between;padding:7px 14px;background:#fafbfc;border-bottom:1px solid var(--line);font-size:11.5px;font-weight:600;color:#475569}
.sd-param-row{display:flex;align-items:center;justify-content:space-between;padding:6.5px 14px;border-bottom:1px solid #eef2f6;cursor:pointer;transition:background .1s;font-size:12.5px}
.sd-param-row:hover{background:#f5f8fc}
.sd-param-row.active{background:#edf4fe;border-left:3px solid #1a73e8;padding-left:11px}
.sd-param-row .pname{color:#334155}
.sd-param-row .pval{font-family:var(--mono);font-weight:600;color:#111827;font-size:12px}
.sd-param-row .ptag{font-size:10px;color:#64748b;margin-left:6px;background:#f1f5f9;padding:1px 5px;border-radius:3px}

/* Embedded Oscilloscope (like ScanDoc waveform overlay) */
.sd-scope-box{display:flex;flex-direction:column;background:#ffffff}
.sd-scope-stage{position:relative;flex:1;min-height:195px;padding:6px 10px 4px;background:#ffffff}
.sd-scope-stage canvas{width:100%;height:175px;display:block}
.sd-scope-overlay{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;pointer-events:none;font:300 44px/1 var(--font);color:rgba(15,23,42,.42);letter-spacing:-.02em}
.sd-scope-tabs{display:flex;flex-wrap:wrap;gap:4px;padding:6px 12px;border-top:1px solid #eef2f6;background:#fafbfc}
.scope-btn{padding:2px 8px;border:1px solid #d2dbe5;border-radius:4px;background:#fff;color:#475569;font:500 11px var(--font);cursor:pointer}
.scope-btn.active{background:#1a73e8;border-color:#1558b0;color:#fff}

/* Compact Actuator Strip + Input Sensors Drawer */
.sd-act-strip{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;padding:10px 14px;background:#fafbfc;border-bottom:1px solid var(--line)}
@media(max-width:960px){.sd-act-strip{grid-template-columns:1fr}}
.sd-ctrl-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;padding:12px 14px;background:#f4f6f8}
@media(max-width:1040px){.sd-ctrl-grid{grid-template-columns:repeat(2,1fr)}}
@media(max-width:640px){.sd-ctrl-grid{grid-template-columns:1fr}}

.group{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:8px 11px}
.group h3{margin:0 0 6px;font-size:11.5px;font-weight:600;color:#334155;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #eef2f6;padding-bottom:4px}
.tag-vm{font-size:9.5px;font-weight:600;padding:1px 5px;border-radius:3px;background:var(--ok-bg);color:var(--ok)}
.tag-sim{font-size:9.5px;font-weight:600;padding:1px 5px;border-radius:3px;background:var(--sim-bg);color:var(--sim)}
.tag-est{font-size:9.5px;font-weight:600;padding:1px 5px;border-radius:3px;background:var(--warn-bg);color:var(--warn)}
.sensor-ctrl{padding:1px 0}
.sensor-head{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:3px}
.sensor-name{font-size:11.5px;font-weight:500;color:#334155}
.valbox{min-width:86px;text-align:right;font-family:var(--mono);font-weight:600;font-size:11.5px;padding:2px 7px;border:1px solid #cbd5e1;border-radius:4px;background:#f8fafc;color:#111827}
.valbox.ok{background:var(--ok-bg);border-color:#9dd6b0;color:var(--ok)}
.valbox.cold{background:var(--cold-bg);border-color:#90c8ed;color:var(--cold)}
.valbox.warn{background:var(--warn-bg);border-color:#ecc482;color:var(--warn)}
.valbox.bad{background:var(--bad-bg);border-color:#ea9f9f;color:var(--bad)}
.valbox.sim{background:var(--sim-bg);border-color:#cdb6fb;color:var(--sim)}
input[type=range].slider{width:100%;height:5px;border-radius:4px;accent-color:var(--accent);cursor:pointer;margin:2px 0 3px}
input[type=range].slider.sim{accent-color:var(--sim)}
.slider-ticks{display:flex;justify-content:space-between;font-size:10px;color:var(--muted);font-family:var(--mono)}
.sub{font-size:10px;color:var(--muted);font-family:var(--mono);margin-top:2px}
.kv{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:3px 0;font-size:11.5px}
.kv + .kv{border-top:1px solid #eef2f6}
.kv .lbl{color:#475569}

.led-row{display:grid;grid-template-columns:repeat(6,1fr);gap:4px;margin-top:4px}
.led{border:1px solid #cbd5e1;border-radius:3px;padding:3px 0;text-align:center;font:700 10px var(--mono);background:#f1f5f9;color:#475569;transition:background .08s,color .08s}
.led.coil-on{background:#f59e0b;border-color:#b45309;color:#fff}
.led.inj-on{background:#0284c7;border-color:#0369a1;color:#fff}
.badge-row{display:flex;flex-wrap:wrap;gap:5px}
.chip{font-size:10.5px;padding:2px 7px;border-radius:4px;border:1px solid var(--line);background:#fff;color:#334155;font-family:var(--mono)}
.chip.active{border-color:#9dd6b0;background:var(--ok-bg);color:var(--ok)}
.hint-box{font-size:11px;color:#475569}

table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);font-size:12px}
th,td{padding:6px 8px;border-bottom:1px solid #eef2f6;text-align:left;vertical-align:top}
th{background:#f4f6f8;color:#334155;font-weight:600;position:sticky;top:0}
tr:hover td{background:#f8fafc}
.mono{font-family:var(--mono);font-size:11.5px}
.scroll-box{max-height:430px;overflow:auto;border:1px solid var(--line);border-radius:6px;background:#fff}
.controls-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin-bottom:10px}
.field{display:flex;flex-direction:column;gap:4px;font-size:12px}
.field select,.field input{padding:6px 9px;border:1px solid #cbd5e1;border-radius:5px;font:12px var(--font);background:#fff}
.dropzone{border:2px dashed #b9c7d6;border-radius:8px;padding:22px;text-align:center;background:#fafbfc;color:#334155;cursor:pointer}
.dropzone:hover,.dropzone.drag{border-color:var(--accent);background:var(--accent-soft)}
.kpi-row{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:8px;margin:10px 0}
.kpi{background:#fff;border:1px solid var(--line);border-radius:6px;padding:9px 11px}
.kpi .k{font-size:11px;color:var(--muted)}
.kpi .v{font:600 16px var(--mono);color:#111827;margin-top:2px}
.charts-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:10px}
.chart-card{background:#fff;border:1px solid var(--line);border-radius:6px;padding:9px 11px}
.chart-card h4{margin:0 0 5px;font-size:12px;color:#334155;display:flex;justify-content:space-between}
.notice{padding:8px 12px;border-radius:6px;border:1px solid #e7c582;background:var(--warn-bg);color:#78350f;font-size:12px;margin-bottom:10px}
.notice.ok{border-color:#9dd6b0;background:var(--ok-bg);color:#14532d}
.notice.bad{border-color:#ea9f9f;background:var(--bad-bg);color:#7f1d1d}

/* Authentic BMW DIS (GT1) Diagnostic Screen */
.dis-bezel{background:#23323e;border:3px solid #101920;border-radius:10px;padding:12px;color:#e5eef5;box-shadow:inset 0 2px 10px rgba(0,0,0,.45)}
.dis-head{display:flex;justify-content:space-between;align-items:center;padding:5px 10px;background:#0b2f48;border:1px solid #2b6185;color:#ffe66d;font:700 12.5px var(--mono);margin-bottom:10px}
.dis-grid{display:grid;grid-template-columns:1fr 200px;gap:12px}
@media(max-width:860px){.dis-grid{grid-template-columns:1fr}}
.dis-screen{background:#061b29;border:2px solid #2a5f82;border-radius:4px;padding:12px 14px;min-height:330px;font:12.5px/1.55 var(--mono);color:#d7edf9}
.dis-row{display:flex;justify-content:space-between;padding:4px 6px;border-bottom:1px solid rgba(72,139,184,.22)}
.dis-row .k{color:#7fd4ff}
.dis-row .v{color:#ffe66d;font-weight:700}
.dis-row .u{color:#9cc2d9;margin-left:6px}
.dis-log{background:#04121c;border:1px solid #1e4b69;padding:8px;margin-top:10px;max-height:170px;overflow:auto;font:11.5px/1.45 var(--mono);color:#7cf0a7;white-space:pre-wrap}
.dis-menu{display:flex;flex-direction:column;gap:7px}
.dis-btn{padding:9px 10px;background:linear-gradient(180deg,#1a4d70,#113650);border:1px solid #4181ab;border-radius:4px;color:#fff;font:700 12px var(--font);cursor:pointer;text-align:left}
.dis-btn:hover{background:#21618c}
.dis-btn.active{background:#c99612;border-color:#ffe66d;color:#111}
.dis-btn.connect{background:linear-gradient(180deg,#168a57,#0f633e);border-color:#53d19a;text-align:center}

.sd-drawer{background:#f7f9fb;border-top:1px solid var(--line)}
.sd-drawer summary{padding:8px 14px;cursor:pointer;font-size:12px;font-weight:600;color:#334155;background:#fafbfc;list-style:none;display:flex;align-items:center;justify-content:space-between;user-select:none}
.sd-drawer summary::-webkit-details-marker{display:none}
.sd-drawer summary::after{content:'▾ Развернуть';font-size:11px;color:#1a73e8;font-weight:500}
.sd-drawer[open] summary::after{content:'▴ Свернуть'}
.sd-drawer[open] summary{border-bottom:1px solid var(--line)}
</style>
</head>
<body>
<div class="window">
  <div class="titlebar">
    <div class="sd-crumb">
      <span class="sd-brand"><span class="dot"></span>ScanDoc VM</span>
      <span>Car</span><span class="sep">|</span>
      <span>BMW</span><span class="sep">|</span>
      <span>E34 525i</span><span class="sep">|</span>
      <b>M50B25 · 2.5L I6</b><span class="sep">|</span>
      <span>Bosch Motronic M3.1 (405)</span>
    </div>
    <div class="meta">
      <span id="ecuVolt" class="pill">-- В</span>
      <span id="sourcePill" class="pill">VM_ONLY</span>
      <span id="modePill" class="pill live">Физика ДВС</span>
    </div>
  </div>

  <div class="tabs">
    <button class="tab active" data-tab="scheme">Live Data (схема)</button>
    <button class="tab" data-tab="dis">BMW DIS</button>
    <button class="tab" data-tab="protocol">Протокол KW71</button>
    <button class="tab" data-tab="patches">Патчи 7951</button>
    <button class="tab" data-tab="loop">Замкнутый цикл</button>
    <button class="tab" data-tab="adc">Графики VM30</button>
    <button class="tab" data-tab="gaps">Статус 100%</button>
  </div>

  <div class="toolbar">
    <div class="seg">
      <button id="modePhysics" class="active">Физика ДВС</button>
      <button id="modeManual">Ползунки</button>
      <button id="modeReplay">Запись VM30</button>
    </div>
    <button id="playBtn" class="btn primary">▶ Пуск</button>
    <div class="scrubber" id="scrubWrap" style="opacity:.45">
      <span class="mono" id="timeLbl">0.00 с</span>
      <input id="scrub" type="range" min="0" max="119" value="0">
      <span class="mono" id="idxLbl">1/120</span>
    </div>
    <button id="liveEcuBtn" class="btn">Live ЭБУ</button>
    <button id="runVmTop" class="btn run-vm">▶ Проверить на ЭБУ</button>
    <button id="exportCsv" class="btn">CSV</button>
  </div>

  <div class="preset-bar" id="physicsBar">
    <span class="lbl">ДВС:</span>
    <button id="ignBtn" class="btn primary" style="padding:3px 9px">Зажигание: ВКЛ</button>
    <button id="crankBtn" class="btn run-vm" style="padding:3px 9px">Стартер</button>
    <label class="mono" style="margin-left:4px;font-size:11px">Нагрузка: <input id="sLoad" type="range" min="0" max="100" value="0" style="width:86px;vertical-align:middle"> <span id="vLoad">0%</span></label>
    <label class="mono" style="margin-left:4px;font-size:11px">Улица: <input id="sAmb" type="range" min="-20" max="40" value="20" style="width:72px;vertical-align:middle"> <span id="vAmb">20°C</span></label>
    <span id="fanBadge" class="chip">Вентилятор: ВЫКЛ</span>
    <span id="cutBadge" class="chip">Отсечка: НЕТ</span>
    <span style="margin-left:auto;display:flex;gap:4px;flex-wrap:wrap">
      <button class="preset-btn" data-preset="cold">Холодный</button>
      <button class="preset-btn" data-preset="idle">Холостой</button>
      <button class="preset-btn" data-preset="city">Город 2500</button>
      <button class="preset-btn" data-preset="wot">WOT</button>
      <button class="preset-btn" data-preset="lowbatt">АКБ↓</button>
    </span>
  </div>

  <!-- TAB 1: AUTHENTIC SCANDOC LIVE DATA VIEW -->
  <div class="panel active" id="tab-scheme">
    <!-- Signature ScanDoc Top KPI Strip -->
    <div class="sd-kpi-strip">
      <div class="sd-kpi"><span class="k">Battery voltage (АКБ)</span><span class="v"><span id="kUbatt">12.6</span><small>V</small></span></div>
      <div class="sd-kpi"><span class="k">Coolant temperature (ОЖ)</span><span class="v"><span id="kEct">72</span><small>°C</small></span></div>
      <div class="sd-kpi"><span class="k">Engine speed (ДПКВ)</span><span class="v"><span id="kRpm">850</span><small>rpm</small></span></div>
      <div class="sd-kpi"><span class="k">Ignition timing (УОЗ)</span><span class="v"><span id="kZw">12.1</span><small>°</small></span></div>
      <div class="sd-kpi"><span class="k">Throttle position (TPS)</span><span class="v"><span id="kTps">0</span><small>%</small></span></div>
      <div class="sd-kpi"><span class="k">Air mass flow (MAF)</span><span class="v"><span id="kMaf">2.27</span><small>V</small></span></div>
    </div>

    <!-- Full-width ScanDoc horizontal airflow schematic -->
    <div class="sd-canvas">
      <svg class="engine-svg" viewBox="0 0 1120 265" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="intakeGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#e3f0fc"/><stop offset="50%" stop-color="#bdd8f2"/><stop offset="100%" stop-color="#96bee6"/>
    </linearGradient>
    <linearGradient id="exhaustGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#f7efe3"/><stop offset="50%" stop-color="#ebd5bb"/><stop offset="100%" stop-color="#d2b08a"/>
    </linearGradient>
    <linearGradient id="blockGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#cfd6de"/><stop offset="50%" stop-color="#e4e8ed"/><stop offset="100%" stop-color="#bfc7d1"/>
    </linearGradient>
    <linearGradient id="valveGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#606d7a"/><stop offset="50%" stop-color="#47535f"/><stop offset="100%" stop-color="#37414b"/>
    </linearGradient>
    <linearGradient id="catGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#e2d5c4"/><stop offset="50%" stop-color="#c9b499"/><stop offset="100%" stop-color="#aa9070"/>
    </linearGradient>
    <filter id="sdShadow" x="-10%" y="-10%" width="120%" height="130%">
      <feDropShadow dx="0" dy="1" stdDeviation="1.4" flood-color="#0f172a" flood-opacity="0.10"/>
    </filter>
  </defs>

  <rect x="0" y="0" width="1120" height="265" fill="#f3f5f7"/>

  <!-- Subtle electrical harness dashed line from ECU -->
  <path d="M 815,58 L 815,74 L 620,74" fill="none" stroke="#94a3b8" stroke-width="1.2" stroke-dasharray="3,3"/>
  <path d="M 815,74 L 775,74 L 775,100" fill="none" stroke="#94a3b8" stroke-width="1.1" stroke-dasharray="3,3"/>
  <path d="M 142,42 L 222,42 L 222,108" fill="none" stroke="#94a3b8" stroke-width="1.1" stroke-dasharray="3,3"/>

  <!-- Detailed 12V Battery (top-left) -->
  <g filter="url(#sdShadow)">
    <rect id="svgBattBox" x="34" y="18" width="108" height="48" rx="4" fill="#ffffff" stroke="#64748b" stroke-width="1.5"/>
    <rect x="34" y="18" width="108" height="11" rx="3" fill="#475569"/>
    <rect x="46" y="12" width="12" height="6" rx="1" fill="#dc2626"/>
    <text x="52" y="11" text-anchor="middle" font-size="8" font-weight="700" fill="#dc2626">+</text>
    <rect x="116" y="12" width="12" height="6" rx="1" fill="#1e293b"/>
    <text x="122" y="11" text-anchor="middle" font-size="8" font-weight="700" fill="#1e293b">−</text>
    <text x="88" y="42" text-anchor="middle" font-size="8.5" font-weight="600" fill="#64748b">BATTERY · ADC3</text>
    <text id="svgBatt" x="88" y="57" text-anchor="middle" font-size="13" font-weight="700" font-family="monospace" fill="#15803d">12.6 В</text>
  </g>

  <!-- Detailed Air Filter Housing with pleated element -->
  <g filter="url(#sdShadow)">
    <path d="M 32,108 L 42,96 L 122,96 L 126,108 L 126,162 L 42,162 L 32,150 Z" fill="#e2e8f0" stroke="#64748b" stroke-width="1.6"/>
    <rect x="44" y="102" width="70" height="54" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="1"/>
    <g stroke="#94a3b8" stroke-width="1.3">
      <line x1="52" y1="104" x2="52" y2="154"/><line x1="60" y1="104" x2="60" y2="154"/>
      <line x1="68" y1="104" x2="68" y2="154"/><line x1="76" y1="104" x2="76" y2="154"/>
      <line x1="84" y1="104" x2="84" y2="154"/><line x1="92" y1="104" x2="92" y2="154"/>
      <line x1="100" y1="104" x2="100" y2="154"/><line x1="108" y1="104" x2="108" y2="154"/>
    </g>
    <text x="79" y="177" text-anchor="middle" font-size="9.5" font-weight="600" fill="#64748b">AIR FILTER</text>
  </g>

  <!-- Intake duct with airflow arrow -->
  <rect x="126" y="114" width="368" height="28" fill="url(#intakeGrad)" stroke="#5b88b8" stroke-width="1.5"/>
  <polygon points="154,128 144,123 144,133" fill="#2563eb" opacity="0.55"/>
  <polygon points="348,128 338,123 338,133" fill="#2563eb" opacity="0.55"/>

  <!-- Corrugated rubber intake boot -->
  <g fill="#4b5563" stroke="#374151" stroke-width="0.9">
    <rect x="260" y="112" width="6" height="32" rx="1"/>
    <rect x="268" y="111" width="6" height="34" rx="1"/>
    <rect x="276" y="112" width="6" height="32" rx="1"/>
    <rect x="284" y="111" width="6" height="34" rx="1"/>
  </g>

  <!-- Bosch Hot-Wire MAF housing + plug + ScanDoc white callout -->
  <rect x="198" y="106" width="44" height="44" rx="3" fill="#94a3b8" stroke="#475569" stroke-width="1.4"/>
  <rect x="210" y="114" width="20" height="28" rx="1" fill="#dbeafe" stroke="#2563eb" stroke-width="1"/>
  <line x1="220" y1="114" x2="220" y2="142" stroke="#0f172a" stroke-width="1.2"/>
  <line x1="220" y1="150" x2="220" y2="174" stroke="#475569" stroke-width="1.2"/>
  <g filter="url(#sdShadow)">
    <rect x="169" y="174" width="102" height="26" rx="3" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.2"/>
    <text id="svgMaf" x="220" y="191" text-anchor="middle" font-size="12" font-weight="700" font-family="monospace" fill="#0f172a">2.27 В</text>
  </g>
  <text x="220" y="213" text-anchor="middle" font-size="9" font-weight="600" fill="#64748b">MAF · ADC0</text>

  <!-- IACV Bypass Branch above intake -->
  <path d="M 312,114 L 312,68 L 418,68 L 418,114" fill="none" stroke="#cbd5e1" stroke-width="10" stroke-linejoin="round"/>
  <path d="M 312,114 L 312,68 L 418,68 L 418,114" fill="none" stroke="#7c3aed" stroke-width="2" stroke-dasharray="5,3" stroke-linejoin="round"/>
  <g filter="url(#sdShadow)">
    <rect x="319" y="54" width="92" height="28" rx="3" fill="#ffffff" stroke="#7c3aed" stroke-width="1.4"/>
    <rect id="svgIacvBar" x="321" y="56" width="32" height="24" rx="2" fill="#ede9fe"/>
    <text id="svgIacv" x="365" y="72" text-anchor="middle" font-size="11" font-weight="700" font-family="monospace" fill="#5b21b6">РХХ 35%</text>
  </g>
  <text x="365" y="45" text-anchor="middle" font-size="9" font-weight="600" fill="#64748b">IACV BYPASS</text>

  <!-- Detailed Aluminum Throttle Body + Live Butterfly + TPS -->
  <rect x="424" y="106" width="44" height="44" rx="4" fill="#cbd5e1" stroke="#475569" stroke-width="1.5"/>
  <rect x="430" y="114" width="32" height="28" rx="2" fill="#e2e8f0" stroke="#64748b" stroke-width="1"/>
  <g id="throttleBlade" transform="translate(446,127) rotate(53)">
    <line x1="-14" y1="0" x2="14" y2="0" stroke="#b45309" stroke-width="4" stroke-linecap="round"/>
  </g>
  <circle cx="446" cy="127" r="3" fill="#1e293b"/>
  <line x1="446" y1="150" x2="446" y2="174" stroke="#475569" stroke-width="1.2"/>
  <g filter="url(#sdShadow)">
    <rect x="401" y="174" width="90" height="26" rx="3" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.2"/>
    <text id="svgTps" x="446" y="191" text-anchor="middle" font-size="11.5" font-weight="700" font-family="monospace" fill="#0f172a">TPS 0%</text>
  </g>
  <text x="446" y="213" text-anchor="middle" font-size="9" font-weight="600" fill="#64748b">THROTTLE · ADC2</text>

  <!-- M50B25 Cutaway Engine Block (tall ScanDoc cross-section) -->
  <g filter="url(#sdShadow)">
    <!-- Outer cast iron block -->
    <rect x="494" y="34" width="194" height="176" rx="12" fill="url(#blockGrad)" stroke="#475569" stroke-width="2"/>
    <!-- DOHC 24V valve cover strip -->
    <rect x="504" y="18" width="174" height="26" rx="6" fill="url(#valveGrad)" stroke="#1e293b" stroke-width="1.5"/>
    <line x1="518" y1="25" x2="664" y2="25" stroke="#94a3b8" stroke-width="1.2"/>
    <line x1="518" y1="31" x2="664" y2="31" stroke="#94a3b8" stroke-width="1.2"/>
    <text x="591" y="39" text-anchor="middle" font-size="8.5" font-weight="700" fill="#e2e8f0">BMW M50B25 · 1-5-3-6-2-4</text>

    <!-- Cooling jacket inner cutout -->
    <rect x="510" y="52" width="162" height="132" rx="6" fill="#edf2f7" stroke="#94a3b8" stroke-width="1.1"/>

    <!-- Fuel rail bar across top of cylinders -->
    <rect x="524" y="58" width="134" height="7" rx="2" fill="#0284c7" stroke="#0369a1" stroke-width="1"/>
  </g>

  <!-- 6 inline cylinders (vertical cutaway sleeves with subtle pistons) -->
  <g fill="#cfd8e3" stroke="#475569" stroke-width="1.3">
    <rect x="524" y="84" width="20" height="68" rx="2"/>
    <rect x="548" y="84" width="20" height="68" rx="2"/>
    <rect x="572" y="84" width="20" height="68" rx="2"/>
    <rect x="596" y="84" width="20" height="68" rx="2"/>
    <rect x="620" y="84" width="20" height="68" rx="2"/>
    <rect x="644" y="84" width="20" height="68" rx="2"/>
  </g>
  <!-- Pistons (staggered positions) -->
  <g fill="#94a3b8" stroke="#334155" stroke-width="1">
    <rect x="526" y="102" width="16" height="16" rx="1"/>
    <rect x="550" y="128" width="16" height="16" rx="1"/>
    <rect x="574" y="112" width="16" height="16" rx="1"/>
    <rect x="598" y="112" width="16" height="16" rx="1"/>
    <rect x="622" y="128" width="16" height="16" rx="1"/>
    <rect x="646" y="102" width="16" height="16" rx="1"/>
  </g>

  <!-- Live ignition coils K1-K6 (amber sparks) -->
  <g id="sparks">
    <circle cx="534" cy="91" r="4.8" fill="#f59e0b" opacity="0.22"/>
    <circle cx="558" cy="91" r="4.8" fill="#f59e0b" opacity="0.22"/>
    <circle cx="582" cy="91" r="4.8" fill="#f59e0b" opacity="0.22"/>
    <circle cx="606" cy="91" r="4.8" fill="#f59e0b" opacity="0.22"/>
    <circle cx="630" cy="91" r="4.8" fill="#f59e0b" opacity="0.22"/>
    <circle cx="654" cy="91" r="4.8" fill="#f59e0b" opacity="0.22"/>
  </g>
  <!-- Live Bosch injectors F1-F6 (blue spray) -->
  <g id="injs">
    <rect x="530" y="65" width="8" height="14" rx="1" fill="#0284c7" opacity="0.22"/>
    <rect x="554" y="65" width="8" height="14" rx="1" fill="#0284c7" opacity="0.22"/>
    <rect x="578" y="65" width="8" height="14" rx="1" fill="#0284c7" opacity="0.22"/>
    <rect x="602" y="65" width="8" height="14" rx="1" fill="#0284c7" opacity="0.22"/>
    <rect x="626" y="65" width="8" height="14" rx="1" fill="#0284c7" opacity="0.22"/>
    <rect x="650" y="65" width="8" height="14" rx="1" fill="#0284c7" opacity="0.22"/>
  </g>

  <!-- Crankshaft center bar -->
  <rect x="520" y="162" width="142" height="14" rx="7" fill="#64748b" stroke="#334155" stroke-width="1.2"/>
  <text id="svgRpm" x="591" y="200" text-anchor="middle" font-size="12" font-weight="700" font-family="monospace" fill="#0f56b3">850 об/мин</text>

  <!-- ECT callout pill below block -->
  <line x1="591" y1="210" x2="591" y2="222" stroke="#475569" stroke-width="1.2"/>
  <g filter="url(#sdShadow)">
    <rect id="svgEctBox" x="535" y="222" width="112" height="25" rx="3" fill="#eaf7ee" stroke="#7bc494" stroke-width="1.4"/>
    <text id="svgEct" x="591" y="239" text-anchor="middle" font-size="11.5" font-weight="700" font-family="monospace" fill="#15803d">ОЖ 88 °C</text>
  </g>

  <!-- Exhaust pipe + O2 Lambda + Honeycomb Catalyst -->
  <rect x="688" y="116" width="398" height="24" fill="url(#exhaustGrad)" stroke="#9c7046" stroke-width="1.5"/>
  <polygon points="738,128 728,123 728,133" fill="#b45309" opacity="0.5"/>
  <polygon points="1030,128 1020,123 1020,133" fill="#b45309" opacity="0.5"/>

  <!-- O2 Sensor with hex nut and pigtail -->
  <rect x="768" y="102" width="14" height="14" rx="1" fill="#64748b" stroke="#334155" stroke-width="1.2"/>
  <rect x="771" y="88" width="8" height="14" rx="1" fill="#94a3b8" stroke="#334155" stroke-width="1"/>
  <circle id="svgO2Dot" cx="775" cy="84" r="6" fill="#16a34a" stroke="#1e293b" stroke-width="1.2"/>
  <line x1="775" y1="140" x2="775" y2="174" stroke="#475569" stroke-width="1.2"/>
  <g filter="url(#sdShadow)">
    <rect x="725" y="174" width="100" height="26" rx="3" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.2"/>
    <text id="svgO2" x="775" y="191" text-anchor="middle" font-size="11.5" font-weight="700" font-family="monospace" fill="#15803d">O2 0.45 В</text>
  </g>
  <text x="775" y="213" text-anchor="middle" font-size="9" font-weight="600" fill="#64748b">O2 SENSOR</text>

  <!-- Catalytic converter with honeycomb pattern -->
  <g filter="url(#sdShadow)">
    <path d="M 862,116 L 878,100 L 966,100 L 982,116 L 982,140 L 966,156 L 878,156 L 862,140 Z" fill="url(#catGrad)" stroke="#7c5a37" stroke-width="1.6"/>
    <g stroke="#8c6943" stroke-width="0.9" opacity="0.65">
      <line x1="888" y1="104" x2="888" y2="152"/><line x1="898" y1="104" x2="898" y2="152"/>
      <line x1="908" y1="104" x2="908" y2="152"/><line x1="918" y1="104" x2="918" y2="152"/>
      <line x1="928" y1="104" x2="928" y2="152"/><line x1="938" y1="104" x2="938" y2="152"/>
      <line x1="948" y1="104" x2="948" y2="152"/><line x1="958" y1="104" x2="958" y2="152"/>
    </g>
    <text x="922" y="172" text-anchor="middle" font-size="9.5" font-weight="600" fill="#64748b">CATALYST</text>
  </g>

  <!-- Bosch Motronic M3.1 ECU aluminum box (top-right) -->
  <g filter="url(#sdShadow)">
    <rect x="740" y="16" width="174" height="44" rx="4" fill="#ffffff" stroke="#1a73e8" stroke-width="1.5"/>
    <rect x="740" y="16" width="174" height="11" rx="3" fill="#e8f1fd"/>
    <text x="827" y="25" text-anchor="middle" font-size="8" font-weight="700" fill="#0f56b3">BOSCH MOTRONIC M3.1 · 405</text>
    <text id="svgZw" x="827" y="48" text-anchor="middle" font-size="12.5" font-weight="700" font-family="monospace" fill="#111827">УОЗ 12.1 °</text>
  </g>
</svg>
      <div class="sd-canvas-foot">
        <div class="hint-box" id="modeHint">Нажмите на любую строку в списке параметров ниже, чтобы вывести её график на осциллограф. Ползунки ниже управляют только входными датчиками.</div>
        <div class="badge-row">
          <span class="chip active">KW71: 55 00 81</span>
          <span class="chip active">F6: 5040021620</span>
          <span class="chip" id="chipStatus">Готов к работе</span>
        </div>
      </div>
    </div>

    <!-- Authentic ScanDoc Live Data Parameter List + Embedded Oscilloscope -->
    <div class="sd-bottom">
      <div class="sd-list-wrap">
        <div class="sd-sec-head">
          <span>Параметры реального времени (Live Data)</span>
          <span class="mono" style="color:#64748b">клик → осциллограф</span>
        </div>
        <div class="sd-param-row active" data-sig="o2">
          <span class="pname">O2 sensor 1, bank 1 voltage <span class="ptag">Датчик</span></span>
          <span class="pval" id="lvO2">0.45 В</span>
        </div>
        <div class="sd-param-row" data-sig="rpm">
          <span class="pname">Engine speed (ДПКВ 0x00CD) <span class="ptag">VM</span></span>
          <span class="pval" id="lvRpm">850 об/мин</span>
        </div>
        <div class="sd-param-row" data-sig="maf">
          <span class="pname">Mass air flow (MAF ADC0) <span class="ptag">VM</span></span>
          <span class="pval" id="lvMaf">2.27 В</span>
        </div>
        <div class="sd-param-row" data-sig="inj">
          <span class="pname">Injection Ti (расчёт JS; RAW слово VM: 0x44D8) <span class="ptag">Расчёт</span></span>
          <span class="pval" id="lvInj">2.60 мс</span>
        </div>
        <div class="sd-param-row" data-sig="zw">
          <span class="pname">Ignition timing (УОЗ 0x00AE) <span class="ptag">VM</span></span>
          <span class="pval" id="lvZw">12.1 °</span>
        </div>
        <div class="sd-param-row" data-sig="iacv">
          <span class="pname">IACV bypass (оценка JS; порт 0x6002 без %) <span class="ptag">ЭБУ</span></span>
          <span class="pval" id="lvIacv">35 %</span>
        </div>
        <div class="sd-param-row" data-sig="ubatt">
          <span class="pname">Battery voltage (АКБ ADC3) <span class="ptag">VM</span></span>
          <span class="pval" id="lvUbatt">14.0 В</span>
        </div>
      </div>

      <div class="sd-scope-box">
        <div class="sd-sec-head">
          <span id="scopeTitle">Осциллограф: O2 sensor 1 (В)</span>
          <span class="mono" style="color:#64748b" id="scopeRange">0.00 .. 1.00</span>
        </div>
        <div class="sd-scope-stage">
          <canvas id="sdScopeCanvas" width="560" height="175"></canvas>
          <div class="sd-scope-overlay" id="scopeOverlay">0.450</div>
        </div>
        <div class="sd-scope-tabs" id="scopeTabs">
          <button class="scope-btn active" data-sig="o2">O2</button>
          <button class="scope-btn" data-sig="rpm">RPM</button>
          <button class="scope-btn" data-sig="maf">MAF</button>
          <button class="scope-btn" data-sig="inj">Ti</button>
          <button class="scope-btn" data-sig="zw">УОЗ</button>
          <button class="scope-btn" data-sig="iacv">РХХ</button>
          <button class="scope-btn" data-sig="ubatt">АКБ</button>
        </div>
      </div>
    </div>

    <details class="sd-drawer">
      <summary>Панель ручного управления датчиками (ползунки) и выходы ЭБУ (K1–K6, F1–F6, HSO/CAM)</summary>
<!-- Read-Only ECU Actuators Strip -->
    <div class="sd-act-strip">
      <div class="group">
        <h3>Катушки K1–K6 (1-5-3-6-2-4) <span class="tag-sim">Выход ЭБУ</span></h3>
        <div class="sensor-head"><span class="sensor-name">УОЗ и накопление</span><span class="valbox sim" id="vDwell">УОЗ 12.1° · 2.7 мс</span></div>
        <div class="led-row" id="coilLeds">
          <div class="led">K1</div><div class="led">K2</div><div class="led">K3</div>
          <div class="led">K4</div><div class="led">K5</div><div class="led">K6</div>
        </div>
      </div>

      <div class="group">
        <h3>Форсунки F1–F6 (впрыск Ti) <span class="tag-sim">Выход ЭБУ</span></h3>
        <div class="sensor-head"><span class="sensor-name">Длительность / AFR</span><span class="valbox sim" id="vInj">Ti 2.6 мс</span></div>
        <div class="led-row" id="injLeds">
          <div class="led">F1</div><div class="led">F2</div><div class="led">F3</div>
          <div class="led">F4</div><div class="led">F5</div><div class="led">F6</div>
        </div>
      </div>

      <div class="group">
        <h3>Реальные регистры 80C196KB <span class="tag-vm">HSO / CAM</span></h3>
        <div class="kv"><span class="lbl">HSO / CAM пик</span><span class="mono" style="font-weight:600"><span id="hsoTotal">3404</span> · <span id="hsoCam">6 / 8</span></span></div>
        <div class="kv"><span class="lbl">CD / AE / D2</span><span class="mono" id="hsoRegs">33 / 97 / 200</span></div>
        <div class="kv"><span class="lbl">Прошивка · Ответов · CMD06</span><span class="mono"><span id="vRom">7951.bin</span> · <span id="vCount">120</span> · <span id="vClose">--</span></span></div>
        <div class="sub" id="hsoPins">HSO0:1138 · HSO1:5 · HSO2:846 · HSO3:847 · HSO4:568 · HSO5:0</div>
      </div>
    </div>

    <!-- Input Sensors Controls (Sliders ONLY for Input Sensors) -->
    <div class="sd-ctrl-grid">
      <div class="group">
        <h3>Питание АКБ <span class="tag-vm">VM · ADC3</span></h3>
        <div class="sensor-ctrl">
          <div class="sensor-head"><span class="sensor-name">Напряжение бортсети</span><span class="valbox ok" id="vUbatt">12.6 В</span></div>
          <input type="range" class="slider" id="sUbatt" min="0" max="1023" value="740">
          <div class="slider-ticks"><span>0 В</span><span>12.6 В</span><span>17.4 В</span></div>
          <div class="sub" id="rUbatt">raw 740 · ADC3</div>
        </div>
      </div>

      <div class="group">
        <h3>Расходомер (MAF) <span class="tag-vm">VM · ADC0</span></h3>
        <div class="sensor-ctrl">
          <div class="sensor-head"><span class="sensor-name">Сигнал MAF</span><span class="valbox ok" id="vMaf">2.27 В</span></div>
          <input type="range" class="slider" id="sMaf" min="0" max="1023" value="117">
          <div class="slider-ticks"><span>1.90 В</span><span>3.50 В</span><span>5.15 В</span></div>
          <div class="sub" id="rMaf">raw 117 · ADC0</div>
        </div>
      </div>

      <div class="group">
        <h3>Дроссель (TPS) <span class="tag-vm">VM · ADC2</span></h3>
        <div class="sensor-ctrl">
          <div class="sensor-head"><span class="sensor-name">Положение дросселя</span><span class="valbox ok" id="vTps">0.00 В (0%)</span></div>
          <input type="range" class="slider" id="sTps" min="0" max="1023" value="0">
          <div class="slider-ticks"><span>0%</span><span>50%</span><span>100%</span></div>
          <div class="sub" id="rTps">raw 0 · ADC2</div>
        </div>
      </div>

      <div class="group">
        <h3>Температура ОЖ (ECT) <span class="tag-vm">VM · MUX1</span></h3>
        <div class="sensor-ctrl">
          <div class="sensor-head"><span class="sensor-name">Датчик ОЖ</span><span class="valbox ok" id="vEct">72 °C</span></div>
          <input type="range" class="slider" id="sEct" min="0" max="1023" value="300">
          <div class="slider-ticks"><span>194 °C</span><span>72 °C</span><span>-65 °C</span></div>
          <div class="sub" id="rEct">raw 300 · таблица NTC</div>
        </div>
      </div>

      <div class="group">
        <h3>ДПКВ (RPM) и РХХ <span class="tag-vm">0x00CD</span></h3>
        <div class="sensor-ctrl">
          <div class="sensor-head"><span class="sensor-name">Частота ДПКВ</span><span class="valbox ok" id="vRpm">850 об/мин</span></div>
          <input type="range" class="slider" id="sSpeed" min="80" max="140" value="100">
          <div class="kv" style="margin-top:3px"><span class="lbl">РХХ (выход ЭБУ)</span><span class="valbox sim" id="vIacv" style="min-width:auto">35%</span></div>
          <div style="height:5px;background:#ece6fa;border-radius:3px;overflow:hidden;margin-top:3px"><div id="iacvGauge" style="height:100%;width:35%;background:#7c3aed"></div></div>
        </div>
      </div>

      <div class="group">
        <h3>Лямбда-зонд (O2) <span class="tag-est">Вход</span></h3>
        <div class="sensor-ctrl">
          <div class="sensor-head"><span class="sensor-name">Напряжение O2</span><span class="valbox ok" id="vO2">0.45 В</span></div>
          <input type="range" class="slider sim" id="sO2" min="5" max="95" value="45">
          <div class="slider-ticks"><span>0.05 В</span><span>0.45 В</span><span>0.95 В</span></div>
          <div class="sub" id="rO2">стехиометрия · коррекция ≈ 0%</div>
          <div style="display:none"><span id="vZw">12.1 °</span></div>
        </div>
      </div>
    </div>
  
    </details>
  </div>

  <!-- TAB: BMW DIS DIAGNOSTIC WINDOW EMULATOR -->
  <div class="panel" id="tab-dis">
    <div class="dis-bezel">
      <div class="dis-head">
        <span>BMW DIS · Diagnose E34 525i · Motronic M3.1 (DME 3.1)</span>
        <span id="disConnState">● НЕ ПОДКЛЮЧЕН (K-Line)</span>
      </div>
      <div class="dis-grid">
        <div>
          <div class="dis-screen" id="disScreen"></div>
          <div class="dis-log" id="disLog">[DIS] Готов. Нажмите «Подключить DIS (KW71)» для инициализации 5-baud / 0x55 0x00 0x81...</div>
        </div>
        <div class="dis-menu">
          <button class="dis-btn connect" id="disConnectBtn">▶ Подключить DIS (KW71)</button>
          <button class="dis-btn active" data-dis="status">Запросы статуса</button>
          <button class="dis-btn" data-dis="ident">Идентификация</button>
          <button class="dis-btn" data-dis="dtc">Коды ошибок (DTC)</button>
          <button class="dis-btn" data-dis="act">Исп. механизмы</button>
          <button class="dis-btn" data-dis="kw">Кадры KW71</button>
        </div>
      </div>
    </div>
  </div>

  <!-- TAB 2: PROTOCOL TRACE -->
  <div class="panel" id="tab-protocol">
    <div class="controls-grid">
      <div class="field">
        <label>Фильтр по каналу DME31</label>
        <select id="jobFilter">
          <option value="ALL">Все каналы</option>
          <option value="STATUS_MOTORDREHZAHL">Обороты (STATUS_MOTORDREHZAHL)</option>
          <option value="STATUS_MOTORTEMPERATUR">Температура ОЖ (STATUS_MOTORTEMPERATUR)</option>
          <option value="STATUS_LMM_VOLT">Расходомер MAF (STATUS_LMM_VOLT)</option>
          <option value="STATUS_DKP_VOLT">Дроссель TPS (STATUS_DKP_VOLT)</option>
          <option value="STATUS_UBATT">Напряжение АКБ (STATUS_UBATT)</option>
          <option value="STATUS_ZUENDWINKEL">УОЗ (STATUS_ZUENDWINKEL)</option>
        </select>
      </div>
      <div class="field">
        <label>Сводка обмена KW71</label>
        <div class="notice ok" style="margin:0">Wake <span class="mono">55 00 81</span> → <span class="mono">7E</span> → F6 <span class="mono">5040021620</span> → запросы с ACK <span class="mono">b^FF</span> → закрытие <span class="mono">CMD 06</span>. Байт: <b id="wireCount">--</b>.</div>
      </div>
    </div>
    <div class="scroll-box">
      <table>
        <thead><tr><th>#</th><th>t (с)</th><th>seq</th><th>Канал</th><th>Запрос HEX</th><th>Ответ HEX</th><th>raw</th><th>Значение</th><th>Δ raw</th></tr></thead>
        <tbody id="protoBody"></tbody>
      </table>
    </div>
  </div>

  <!-- TAB 3: PATCHES & DIFF -->
  <div class="panel" id="tab-patches">
    <div id="patchNotice" class="notice">
      Загрузите любую прошивку <b>32 КБ (.bin)</b> для проверки размера, контрольной суммы 16-bit и (при запуске через <b>studio.py</b>) реального теста на ядре <b>80C196KB</b>.
    </div>
    <div class="dropzone" id="dropzone">
      <b>Перетащите .bin прошивку сюда</b> или нажмите для выбора файла (ровно 32 768 байт)
      <input type="file" id="patchFile" accept=".bin,.BIN" hidden>
    </div>
    <div class="kpi-row">
      <div class="kpi"><div class="k">Файл</div><div class="v" id="pName" style="font-size:13px">7951.bin (stock)</div></div>
      <div class="kpi"><div class="k">Размер</div><div class="v" id="pSize">32 768 Б</div></div>
      <div class="kpi"><div class="k">Сумма 16-bit</div><div class="v" id="pSum">--</div></div>
      <div class="kpi"><div class="k">Отличий от 7951.bin</div><div class="v" id="pDiffs">--</div></div>
    </div>
    <div style="display:flex;gap:8px;align-items:center;margin-bottom:10px;flex-wrap:wrap">
      <button id="runPatchBtn" class="btn run-vm" disabled>▶ Проверить патч на виртуальном ЭБУ</button>
      <label class="mono"><input id="pLong" type="checkbox"> Полный прогон 30 с (120 ответов)</label>
      <span id="patchRunStatus" class="mono" style="color:var(--muted)"></span>
    </div>
    <div class="scroll-box" style="max-height:260px">
      <table>
        <thead><tr><th>Смещение</th><th>Stock 7951</th><th>Патч</th></tr></thead>
        <tbody id="diffBody"><tr><td colspan="3" style="color:var(--muted)">Загрузите .bin и нажмите «Проверить патч на виртуальном ЭБУ» (при запущенном studio.py).</td></tr></tbody>
      </table>
    </div>
  </div>

  <!-- TAB: CLOSED LOOP TRACE (REAL 80C196KB <-> M50B25Physics) -->
  <div class="panel" id="tab-loop">
    <div class="notice ok">
      <b>Реальный замкнутый цикл (`live_loop.py` ↔ `ecu_live.cpp` на 7951.bin):</b> 20 шагов по 100 мс (стартер → разгон TPS 65% → круиз 20% → сброс газа). Зубья <code>60-2</code> на <code>HSI1</code>, <code>ADC0/2/3</code> и <code>MUX1</code> подаются в настоящее ядро <code>80C196KB</code>, а <code>0x00CD</code>, <code>0x00AE</code>, <code>0x00D2</code> (ось <code>F0FC</code>), <code>0x44DE/44E2/4114/44D8</code> (RAW), <code>0x00C1.0</code>, <code>HSO</code> и <code>CAM</code> читаются обратно из процессора.
    </div>
    <div class="scroll-box">
      <table>
        <thead><tr><th>t (с)</th><th>Физика RPM</th><th>TPS %</th><th>ЭБУ rCD</th><th>ЭБУ RPM</th><th>rAE (УОЗ°)</th><th>0x44DE</th><th>0x44E2</th><th>0x4114</th><th>0x44D8</th><th>C1.0</th><th>0x00D2</th><th>HSO</th><th>CAM</th></tr></thead>
        <tbody id="loopBody"></tbody>
      </table>
    </div>
  </div>

  <!-- TAB 4: 100% GAP ANALYSIS -->
  <div class="panel" id="tab-gaps">
    <div class="group" style="margin-bottom:10px">
      <h3>Паспорт заводских параметров BMW M50B25 (non-VANOS · Motronic M3.1 405) <span class="tag-vm">Вшито в физику</span></h3>
      <div class="kpi-row" style="margin:6px 0 2px">
        <div class="kpi"><div class="k">Объём / Цилиндры</div><div class="v" style="font-size:13px">2 494 см³ · I6 24V</div></div>
        <div class="kpi"><div class="k">Диаметр × Ход · СЖ</div><div class="v" style="font-size:13px">84 × 75 мм · 10.0:1</div></div>
        <div class="kpi"><div class="k">Мощность / Момент</div><div class="v" style="font-size:13px">192 л.с. / 245 Н·м</div></div>
        <div class="kpi"><div class="k">Порядок работы</div><div class="v" style="font-size:13px">1-5-3-6-2-4</div></div>
        <div class="kpi"><div class="k">Форсунки (0 280 150 415)</div><div class="v" style="font-size:13px">190.2 см³/мин @ 3.5 бар</div></div>
        <div class="kpi"><div class="k">Термостат / Отсечка</div><div class="v" style="font-size:13px">88 °C / 6 500 об/мин</div></div>
      </div>
    </div>
    <div class="notice ok" style="margin-bottom:10px">
      <b>Что уже работает в ядре 80C196KB:</b> штатные <code>7951.bin</code> и <code>mask.bin</code> с reset <code>0x2080</code>, Timer1/2, HSI/HSO/CAM, WSR14/15, Watchdog, ADC0–7 (10 бит), MUX 8:1, UART и протокол KW71/DME31.
    </div>
    <div class="scroll-box">
      <table>
        <thead><tr><th>Подсистема</th><th>Статус</th><th>Чего не хватает до 100% ЭБУ</th><th>Приоритет</th></tr></thead>
        <tbody>
          <tr><td><b>Катушки и форсунки (замкнутый цикл)</b></td><td><span class="tag-sim">Симуляция UI</span></td><td>В ядре есть выходы <code>HSO/CAM</code>, но нет обратной связи от искры/впрыска к оборотам и смеси.</td><td>Высокий</td></tr>
          <tr><td><b>РХХ (IACV)</b></td><td><span class="tag-sim">Симуляция UI</span></td><td>Клапан ХХ не связан с реальным расходом воздуха и стабилизацией оборотов в ядре VM.</td><td>Высокий</td></tr>
          <tr><td><b>Лямбда-зонд (O2 / коррекции)</b></td><td><span class="tag-sim">Симуляция UI</span></td><td>Нет модели смеси (AFR) и адаптаций топлива (KAM) в прошивке.</td><td>Высокий</td></tr>
          <tr><td><b>Адреса запуска патча</b></td><td><span class="tag-est">Частично</span></td><td>В <code>ecu.cpp</code> зашиты <code>PC==0x2FAE</code>, <code>0x4518/4519/46B5</code> и <code>0x26AD/0x26B0</code>.</td><td>Высокий</td></tr>
          <tr><td><b>Детонация (Bosch ASIC)</b></td><td><span class="tag-est">Нет в VM</span></td><td>Нет модели чипа фильтра/интегратора детонации на <code>0x6000–0x60FF</code>.</td><td>Средний</td></tr>
          <tr><td><b>Физический K+L / ADS</b></td><td><span class="tag-est">Нет в VM</span></td><td><code>IdealRx</code> не моделирует 5-baud wake, эхо линии, дрейф скорости и помехи.</td><td>Средний</td></tr>
          <tr><td><b>Кварц и формулы DIOLUM</b></td><td><span class="tag-est">Условно</span></td><td><code>8 МГц</code> заданы условно; пересчёт не сверен с реальным ADS-стендом.</td><td>Низкий</td></tr>
        </tbody>
      </table>
    </div>
  </div>

  <!-- TAB 5: CHARTS -->
  <div class="panel" id="tab-adc">
    <div class="charts-grid" id="chartsGrid"></div>
  </div>
</div>

<script>
const BOOT = DATA_HERE;
const NTC = BOOT.ntc;
const FIRING_ORDER = [0, 4, 2, 5, 1, 3]; // M50: 1-5-3-6-2-4 (0-indexed)
let session = { hz: BOOT.hz, end: BOOT.end, rows: BOOT.rows, wire_len: BOOT.wire_len };
let mode = 'physics';
let idx = 0, playTimer = null, fireTimer = null, fireStep = 0;
let selectedPatch = null;
const LIVE_MODE = !location.protocol.startsWith('file') && location.pathname.length > 2;
const $ = id => document.getElementById(id);

const PRESETS = {
  cold:    { speed: 112, ect: 852, maf: 560, tps: 210, ubatt: 685, o2: 74 },
  idle:    { speed: 82,  ect: 220, maf: 280, tps: 120, ubatt: 810, o2: 46 },
  city:    { speed: 115, ect: 195, maf: 520, tps: 380, ubatt: 805, o2: 48 },
  wot:     { speed: 140, ect: 185, maf: 940, tps: 980, ubatt: 790, o2: 86 },
  lowbatt: { speed: 88,  ect: 300, maf: 310, tps: 150, ubatt: 560, o2: 44 },
};
const ecuIacv = (ectVal, rpmVal, tpsRaw) => {
  const cold = ectVal < 20 ? 78 : (ectVal < 60 ? 52 : 30);
  const rpmTrim = rpmVal < 950 ? 12 : (rpmVal > 1600 ? -6 : 0);
  const tpsBoost = tpsRaw > 500 ? 18 : 0;
  return Math.max(12, Math.min(98, Math.round(cold + rpmTrim + tpsBoost)));
};

const mafV   = r => r * 0.003175 + 1.899;
const tpsV   = r => r * 0.005;
const ubattV = r => r * 0.017025;
const ectC   = r => NTC[Math.max(0, Math.min(1023, r))];
const estRpm = pct => Math.round((pct / 100) * 1320 / 40) * 40;
const estInj = (mafRaw, ectVal, o2Val, tpsRaw) => {
  const base = 1.6 + (mafRaw / 1023) * 7.8;
  const cold = ectVal < 40 ? 1.35 : (ectVal < 70 ? 1.1 : 1.0);
  const trim = 1 + (0.45 - o2Val) * 0.35;
  return tpsRaw < 30 ? 0 : Math.max(1.2, base * cold * trim);
};
const estDwell = ub => Math.max(1.8, Math.min(4.8, 2.7 + (13.2 - ub) * 0.38));

document.querySelectorAll('.tab').forEach(btn => {
  btn.onclick = () => {
    document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    $('tab-' + btn.dataset.tab).classList.add('active');
  };
});

function setMode(m){
  mode = m;
  $('modePhysics').classList.toggle('active', m === 'physics');
  $('modeManual').classList.toggle('active', m === 'manual');
  $('modeReplay').classList.toggle('active', m === 'replay');
  $('physicsBar').style.display = m === 'physics' ? 'flex' : 'none';
  $('scrubWrap').style.opacity = m === 'replay' ? '1' : '.45';
  if(m === 'physics'){
    if(playTimer){ clearInterval(playTimer); playTimer = null; $('playBtn').textContent = '▶ Пуск'; }
    $('modePill').textContent = 'Физика M50B25 (онлайн)';
    $('modePill').className = 'pill live';
    startPhysLoop(); stepPhysics(0.02);
  } else if(m === 'manual'){
    stopPhysLoop();
    if(playTimer){ clearInterval(playTimer); playTimer = null; $('playBtn').textContent = '▶ Пуск'; }
    $('modePill').textContent = LIVE_MODE ? 'Ползунки + живая VM' : 'Ручной режим (ползунки)';
    $('modePill').className = 'pill ' + (LIVE_MODE ? 'live' : 'manual');
    renderManual();
  } else {
    stopPhysLoop();
    $('modePill').textContent = 'Запись VM30 (120 отв.)';
    $('modePill').className = 'pill';
    renderReplay();
  }
}

$('modeManual').onclick = () => setMode('manual');
$('modeReplay').onclick = () => setMode('replay');

function applyVisuals({ ubatt, maf, tps, tpsRaw, rpm, ect, zw, iacv, o2 }){
  // Battery
  const bCls = ubatt < 11.2 ? 'bad' : (ubatt < 12.2 ? 'warn' : 'ok');
  $('vUbatt').className = 'valbox ' + bCls;
  $('vUbatt').textContent = `${ubatt.toFixed(2)} В`;
  $('ecuVolt').textContent = `${ubatt.toFixed(1)} В`;
  $('svgBatt').textContent = `${ubatt.toFixed(1)} В`;
  $('svgBatt').setAttribute('fill', bCls === 'bad' ? '#b3261e' : (bCls === 'warn' ? '#9a5800' : '#0c5f3d'));
  $('svgBattBox').setAttribute('stroke', bCls === 'bad' ? '#b3261e' : '#476689');

  // MAF & TPS
  $('vMaf').textContent = `${maf.toFixed(2)} В`;
  $('svgMaf').textContent = `${maf.toFixed(2)} В`;
  const tpsPct = Math.round((tpsRaw / 1023) * 100);
  $('vTps').textContent = `${tps.toFixed(2)} В (${tpsPct}%)`;
  $('svgTps').textContent = `TPS ${tpsPct}%`;
  const angle = 80 - (tpsPct * 0.8);
  $('throttleBlade').setAttribute('transform', `translate(446,127) rotate(${angle.toFixed(1)})`);

  // IACV
  const steps = Math.round(iacv * 1.6);
  $('vIacv').textContent = `${iacv}% (${steps} ш.)`;
  $('svgIacv').textContent = `РХХ ${iacv}%`;
  $('svgIacvBar').setAttribute('width', String(Math.max(4, Math.round(iacv * 1.08))));
  $('iacvGauge').style.width = `${iacv}%`;

  // Lambda O2
  const o2State = o2 < 0.35 ? 'бедная' : (o2 > 0.65 ? 'богатая' : 'стехиометрия');
  const o2Cls = o2 < 0.35 ? 'cold' : (o2 > 0.65 ? 'warn' : 'ok');
  const o2Color = o2 < 0.35 ? '#0b57a4' : (o2 > 0.65 ? '#d97706' : '#16a34a');
  const trimPct = Math.round((0.45 - o2) * 35);
  $('vO2').className = 'valbox ' + o2Cls;
  $('vO2').textContent = `${o2.toFixed(2)} В`;
  $('rO2').textContent = `${o2State} · оценка коррекции ${trimPct >= 0 ? '+' : ''}${trimPct}%`;
  $('svgO2').textContent = `O2 ${o2.toFixed(2)} В`;
  $('svgO2').setAttribute('fill', o2Color);
  $('svgO2Dot').setAttribute('fill', o2Color);

  // RPM & ECT
  $('vRpm').textContent = `${rpm} об/мин`;
  $('svgRpm').textContent = `${rpm} об/мин`;
  const eCls = ect < 45 ? 'cold' : (ect > 100 ? 'bad' : 'ok');
  $('vEct').className = 'valbox ' + eCls;
  $('vEct').textContent = `${ect} °C`;
  $('svgEct').textContent = `ОЖ ${ect} °C`;
  $('svgEctBox').setAttribute('fill', eCls === 'cold' ? '#e6f2ff' : (eCls === 'bad' ? '#fdeceb' : '#e6f6ee'));
  $('svgEctBox').setAttribute('stroke', eCls === 'cold' ? '#5e9ad6' : (eCls === 'bad' ? '#d4635d' : '#5ba986'));
  $('svgEct').setAttribute('fill', eCls === 'cold' ? '#0b57a4' : (eCls === 'bad' ? '#b3261e' : '#0c5f3d'));

  // Ignition dwell & Injector Ti previews
  const zwVal = (zw !== null && zw !== undefined) ? Number(zw) : 8.3;
  const dwell = estDwell(ubatt);
  const inj = estInj(Number($('sMaf').value), ect, o2, tpsRaw);
  $('vZw').textContent = `${zwVal.toFixed(1)} °`;
  $('svgZw').textContent = `УОЗ ${zwVal.toFixed(1)} °`;
  $('vDwell').textContent = `УОЗ ${zwVal.toFixed(1)}° · ${dwell.toFixed(1)} мс`;
  $('vInj').textContent = inj === 0 ? 'Отсечка (0 мс)' : `Ti ${inj.toFixed(1)} мс`;
}

function renderManual(){
  const spd = Number($('sSpeed').value);
  const ectRaw = Number($('sEct').value);
  const mafRaw = Number($('sMaf').value);
  const tpsRaw = Number($('sTps').value);
  const ubRaw = Number($('sUbatt').value);
  const iacv = ecuIacv(ectC(ectRaw), estRpm(spd), tpsRaw);
  const o2 = Number($('sO2').value) / 100;

  $('rUbatt').textContent = `raw ${ubRaw} · ADC3`;
  $('rMaf').textContent = `raw ${mafRaw} · ADC0`;
  $('rTps').textContent = `raw ${tpsRaw} · ADC2`;
  $('rEct').textContent = `raw ${ectRaw} · MUX1 · NTC`;

  applyVisuals({ ubatt: ubattV(ubRaw), maf: mafV(mafRaw), tps: tpsV(tpsRaw), tpsRaw, rpm: estRpm(spd), ect: ectC(ectRaw), zw: null, iacv, o2 });
}

function lastByJob(upTo){
  const map = {};
  for(let i = 0; i <= upTo && i < session.rows.length; i++) map[session.rows[i][6]] = session.rows[i];
  return map;
}

function renderReplay(){
  const r = session.rows[idx] || session.rows[0];
  const m = lastByJob(idx);
  $('scrub').max = Math.max(0, session.rows.length - 1);
  $('scrub').value = idx;
  $('idxLbl').textContent = `${idx + 1}/${session.rows.length}`;
  $('timeLbl').textContent = `${Number(r[2]).toFixed(2)} с`;
  $('vCount').textContent = `${idx + 1} / ${session.rows.length}`;
  $('vClose').textContent = session.end ? String(session.end) : '--';

  const ub = m['STATUS_UBATT'], maf = m['STATUS_LMM_VOLT'], tps = m['STATUS_DKP_VOLT'];
  const rpm = m['STATUS_MOTORDREHZAHL'], ect = m['STATUS_MOTORTEMPERATUR'], zw = m['STATUS_ZUENDWINKEL'];
  if(ub){ $('sUbatt').value = ub[9]; $('rUbatt').textContent = `raw ${ub[9]} · VM t=${Number(ub[2]).toFixed(2)}с`; }
  if(maf){ $('sMaf').value = maf[9]; $('rMaf').textContent = `raw ${maf[9]} · VM t=${Number(maf[2]).toFixed(2)}с`; }
  if(tps){ $('sTps').value = tps[9]; $('rTps').textContent = `raw ${tps[9]} · VM t=${Number(tps[2]).toFixed(2)}с`; }
  if(ect){ $('sEct').value = ect[9]; $('rEct').textContent = `raw ${ect[9]} · VM t=${Number(ect[2]).toFixed(2)}с`; }

  applyVisuals({
    ubatt: ub ? Number(ub[10]) : ubattV(Number($('sUbatt').value)),
    maf: maf ? Number(maf[10]) : mafV(Number($('sMaf').value)),
    tps: tps ? Number(tps[10]) : tpsV(Number($('sTps').value)),
    tpsRaw: tps ? Number(tps[9]) : Number($('sTps').value),
    rpm: rpm ? Math.round(Number(rpm[10])) : estRpm(Number($('sSpeed').value)),
    ect: ect ? Math.round(Number(ect[10])) : ectC(Number($('sEct').value)),
    zw: zw ? Number(zw[10]) : null,
    iacv: ecuIacv(ect ? Math.round(Number(ect[10])) : ectC(Number($('sEct').value)), rpm ? Math.round(Number(rpm[10])) : estRpm(Number($('sSpeed').value)), tps ? Number(tps[9]) : Number($('sTps').value)),
    o2: Number($('sO2').value) / 100,
  });
}

['sSpeed', 'sEct', 'sMaf', 'sUbatt', 'sO2'].forEach(id => {
  $(id).addEventListener('input', () => { if(mode !== 'manual') setMode('manual'); else renderManual(); });
});
$('sTps').addEventListener('input', () => { if(mode === 'replay') setMode('manual'); else if(mode === 'manual') renderManual(); });

document.querySelectorAll('.preset-btn').forEach(btn => {
  btn.onclick = () => {
    const p = PRESETS[btn.dataset.preset];
    $('sSpeed').value = p.speed; $('sEct').value = p.ect; $('sMaf').value = p.maf;
    $('sTps').value = p.tps; $('sUbatt').value = p.ubatt; $('sO2').value = p.o2;
    setMode('manual');
    $('chipStatus').textContent = `Режим: ${btn.textContent}`;
  };
});

// Animate coils K1-K6 & injectors F1-F6 in true M50 firing order 1-5-3-6-2-4
function startFiringLoop(){
  if(fireTimer) clearInterval(fireTimer);
  fireTimer = setInterval(() => {
    const cyl = FIRING_ORDER[fireStep % 6];
    const injCyl = FIRING_ORDER[(fireStep + 5) % 6];
    const sp = $('sparks').children, inj = $('injs').children;
    const cLeds = $('coilLeds').children, fLeds = $('injLeds').children;
    for(let i = 0; i < 6; i++){
      sp[i].setAttribute('opacity', i === cyl ? '0.95' : '0.16');
      inj[i].setAttribute('opacity', i === injCyl ? '0.95' : '0.16');
      cLeds[i].classList.toggle('coil-on', i === cyl);
      fLeds[i].classList.toggle('inj-on', i === injCyl);
    }
    fireStep++;
  }, 190);
}

$('scrub').oninput = e => { idx = Number(e.target.value); if(mode !== 'replay') setMode('replay'); else renderReplay(); };
$('playBtn').onclick = () => {
  if(playTimer){ clearInterval(playTimer); playTimer = null; $('playBtn').textContent = '▶ Пуск'; return; }
  setMode('replay');
  $('playBtn').textContent = '❚❚ Пауза';
  playTimer = setInterval(() => { idx = (idx + 1) % session.rows.length; renderReplay(); }, 260);
};

async function runOnVm(patchObj, isLong){
  if(!LIVE_MODE){
    $('chipStatus').textContent = 'Нужен studio.py';
    alert('Для прогона значений и .bin патчей через настоящее ядро 80C196KB распакуй Virtual_ECU_405_Workbench.zip и запусти START.cmd или python3 studio.py.');
    return;
  }
  $('chipStatus').textContent = 'Запуск 80C196KB VM...';
  $('runVmTop').disabled = true;
  if($('runPatchBtn')) $('runPatchBtn').disabled = true;
  try{
    const body = {
      speed: Number($('sSpeed').value), raw: Number($('sEct').value),
      adc0: Number($('sMaf').value), adc2: Number($('sTps').value), adc3: Number($('sUbatt').value),
      long: Boolean(isLong),
    };
    if(patchObj){ body.patch_name = patchObj.name; body.patch_b64 = patchObj.b64; }
    const res = await fetch(location.pathname, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if(!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    session = {
      hz: 8000000, end: data.closed, wire_len: data.wire.length,
      rows: data.rows.map(r => [r[0], r[1]/8e6, r[1]/8e6, r[1], r[1], r[2], r[3], '—', r[4], r[5], r[6], r[7], null, null]),
    };
    idx = session.rows.length - 1;
    $('sourcePill').textContent = data.source;
    $('sourcePill').className = 'pill ' + (data.source === 'VM_PATCH' ? 'patch' : 'live');
    $('vRom').textContent = data.patch_name;
    $('vCount').textContent = String(data.rows.length);
    $('vClose').textContent = String(data.closed);
    if(data.hso_hw){
      const h = data.hso_hw;
      $('hsoTotal').textContent = String(h.hso_events);
      $('hsoCam').textContent = `${h.cam_peak} / 8`;
      $('hsoRegs').textContent = `${h.last_cd} / ${h.last_ae} / ${h.last_d2}`;
      $('hsoPins').textContent = h.pin_toggles.map((v, i) => `HSO${i}:${v}`).join(' · ');
    }
    $('chipStatus').textContent = `OK · ${data.rows.length} отв.`;
    if(data.patch_info){
      $('pDiffs').textContent = data.patch_info.diff_count;
      $('diffBody').innerHTML = data.patch_info.first_diffs.length
        ? data.patch_info.first_diffs.map(d => `<tr><td class="mono">${d.offset}</td><td class="mono">${d.stock}</td><td class="mono"><b>${d.patch}</b></td></tr>`).join('')
        : '<tr><td colspan="3">Побайтово идентичен штатной 7951.bin</td></tr>';
    }
    if(patchObj) $('patchRunStatus').textContent = `OK · ${data.rows.length} отв. · закрытие ${data.closed}`;
    renderProto(); renderCharts(); setMode('replay');
  } catch(e){
    $('chipStatus').textContent = `Ошибка: ${e.message}`;
    if(patchObj) $('patchRunStatus').textContent = `Ошибка: ${e.message}`;
  } finally {
    $('runVmTop').disabled = false;
    if($('runPatchBtn') && LIVE_MODE && selectedPatch) $('runPatchBtn').disabled = false;
  }
}

$('runVmTop').onclick = () => runOnVm(selectedPatch, false);
$('runPatchBtn').onclick = () => runOnVm(selectedPatch, $('pLong').checked);

function renderProto(){
  const flt = $('jobFilter').value;
  $('wireCount').textContent = session.wire_len || '—';
  const rows = session.rows.filter(r => flt === 'ALL' || r[6] === flt);
  $('protoBody').innerHTML = rows.map((r, i) => `
    <tr><td class="mono">${i + 1}</td><td class="mono">${Number(r[2]).toFixed(2)}</td><td class="mono">${r[5]}</td>
    <td class="mono">${r[6]}</td><td class="mono">${r[7]}</td><td class="mono">${r[8]}</td>
    <td class="mono"><b>${r[9]}</b></td><td class="mono">${r[10]} ${r[11]}</td><td class="mono">${r[13] === null ? '—' : r[13]}</td></tr>`).join('');
}

function renderCharts(){
  const jobs = [
    ['STATUS_MOTORDREHZAHL', 'Обороты (RPM)', '#0b57d0'],
    ['STATUS_MOTORTEMPERATUR', 'Температура ОЖ (°C)', '#0f7b4f'],
    ['STATUS_LMM_VOLT', 'Расходомер MAF (В)', '#6d28d9'],
    ['STATUS_DKP_VOLT', 'Дроссель TPS (В)', '#b45309'],
    ['STATUS_UBATT', 'Напряжение АКБ (В)', '#be123c'],
    ['STATUS_ZUENDWINKEL', 'УОЗ (°)', '#0369a1'],
  ];
  $('chartsGrid').innerHTML = jobs.map(([job, title, color]) => {
    const pts = session.rows.filter(r => r[6] === job).map(r => [Number(r[2]), Number(r[10])]);
    if(!pts.length) return '';
    const ys = pts.map(p => p[1]), xs = pts.map(p => p[0]);
    const minY = Math.min(...ys), maxY = Math.max(...ys), spanY = (maxY - minY) || 1;
    const minX = Math.min(...xs), maxX = Math.max(...xs), spanX = (maxX - minX) || 1;
    const poly = pts.map(([x, y]) => `${(12 + (x - minX) / spanX * 296).toFixed(1)},${(82 - (y - minY) / spanY * 68).toFixed(1)}`).join(' ');
    return `<div class="chart-card">
      <h4><span>${title}</span><span class="mono">${minY.toFixed(1)} .. ${maxY.toFixed(1)}</span></h4>
      <svg viewBox="0 0 320 94" width="100%" height="94">
        <rect x="10" y="8" width="300" height="78" fill="#f8fbff" stroke="#dde6f0"/>
        <polyline fill="none" stroke="${color}" stroke-width="2" points="${poly}"/>
        ${pts.map(([x, y]) => `<circle cx="${(12 + (x - minX) / spanX * 296).toFixed(1)}" cy="${(82 - (y - minY) / spanY * 68).toFixed(1)}" r="2.6" fill="${color}"/>`).join('')}
      </svg>
    </div>`;
  }).join('');
}

$('jobFilter').onchange = renderProto;
$('exportCsv').onclick = () => {
  const hdr = 'source;request_s;response_s;request_tick;response_tick;seq;job;request_hex;response_hex;raw;display;unit;input_at_request;delta_raw';
  const body = session.rows.map(r => r.join(';')).join('\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([hdr + '\n' + body], {type:'text/csv;charset=utf-8'}));
  a.download = 'virtual_ecu405_dme31.csv';
  a.click();
};

const dz = $('dropzone'), fi = $('patchFile');
dz.onclick = () => fi.click();
dz.ondragover = e => { e.preventDefault(); dz.classList.add('drag'); };
dz.ondragleave = () => dz.classList.remove('drag');
dz.ondrop = e => { e.preventDefault(); dz.classList.remove('drag'); if(e.dataTransfer.files[0]) handlePatch(e.dataTransfer.files[0]); };
fi.onchange = () => { if(fi.files[0]) handlePatch(fi.files[0]); };

async function handlePatch(file){
  const buf = await file.arrayBuffer();
  const bytes = new Uint8Array(buf);
  let sum = 0; for(let i = 0; i < bytes.length; i++) sum = (sum + bytes[i]) & 0xffff;
  let bin = ''; for(let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  selectedPatch = { name: file.name, bytes, b64: btoa(bin) };
  $('pName').textContent = file.name;
  $('pSize').textContent = `${bytes.length.toLocaleString('ru-RU')} Б`;
  $('pSum').textContent = `0x${sum.toString(16).toUpperCase().padStart(4, '0')}`;
  if(bytes.length !== 32768){
    $('patchNotice').className = 'notice bad';
    $('patchNotice').textContent = `Неверный размер: ${bytes.length} Б. Для Motronic 405 требуется ровно 32 768 байт.`;
    $('runPatchBtn').disabled = true; return;
  }
  $('runPatchBtn').disabled = !LIVE_MODE;
  $('patchNotice').className = LIVE_MODE ? 'notice ok' : 'notice';
  $('patchNotice').textContent = LIVE_MODE
    ? `Файл ${file.name} готов к реальному прогону на ядре 80C196KB.`
    : `Файл ${file.name} проверен (32 768 Б, sum16=0x${sum.toString(16).toUpperCase().padStart(4,'0')}). Для исполнения кода запустите studio.py из архива.`;
}

if(LIVE_MODE){
  $('modePill').textContent = 'Ползунки + живая VM';
  $('modePill').className = 'pill live';
}


// --- Closed-loop M50B25 engine physics (mirrors engine_physics.py) ---
const phys = {
  rpm: 0, ect: 20, amb: 20, mafGs: 0, mafV: 1.9, tpsPct: 0, tpsV: 0,
  ubatt: 12.6, o2: 0.45, afr: 14.7, iacv: 68, inj: 0, zw: 10, dwell: 2.9,
  load: 0, cut: false, fan: false, ign: true, starter: false, running: false,
  idleI: 0, o2Trim: 1.0,
};
let physTimer = null, crankHold = null;
const tempToMuxRaw = c => {
  let bi = 300, bd = 1e9;
  for(let i = 0; i < NTC.length; i++){
    const d = Math.abs(NTC[i] - Math.round(c));
    if(d < bd){ bd = d; bi = i; }
  }
  return bi;
};

function stepPhysics(dt){
  phys.tpsPct = Math.round((Number($('sTps').value) / 1023) * 100);
  phys.load = Number($('sLoad').value);
  phys.amb = Number($('sAmb').value);
  $('vLoad').textContent = `${phys.load}%`;
  $('vAmb').textContent = `${phys.amb}°C`;
  phys.running = phys.ign && phys.rpm > 350;

  const warm = Math.max(0, Math.min(1, (phys.ect - 10) / 60));
  const targetIdle = 1150 * (1 - warm) + 850 * warm;
  const baseIacv = 68 * (1 - warm) + 28 * warm;
  let idleSparkKick = 0;
  if(phys.running && phys.tpsPct < 3){
    const err = targetIdle - phys.rpm;
    phys.idleI = Math.max(-25, Math.min(62, phys.idleI + err * 0.28 * dt));
    const antiStall = phys.rpm < 680 ? 35 : (phys.rpm < 760 ? 16 : 0);
    phys.iacv = Math.max(12, Math.min(98, baseIacv + err * 0.14 + phys.idleI + antiStall));
    idleSparkKick = Math.max(-4, Math.min(14, err * 0.045));
  } else {
    phys.iacv = Math.max(12, Math.min(98, baseIacv + (phys.tpsPct > 25 ? 12 : 0)));
  }

  const area = 0.24 * (phys.iacv / 100) + 0.76 * Math.pow(phys.tpsPct / 100, 1.35);
  const rpmEff = Math.max(phys.rpm, phys.starter ? 180 : 0);
  const ve = 0.72 + 0.16 * Math.min(1, rpmEff / 4200) - 0.06 * Math.max(0, (rpmEff - 5200) / 1300);
  const mafTarget = 0.0020 * rpmEff * (0.06 + 0.94 * area) * ve * 16.0;
  if(phys.running || phys.starter){
    phys.mafGs += (mafTarget - phys.mafGs) * Math.min(1, dt * 10);
  } else {
    phys.mafGs = 0;
  }
  phys.mafV = phys.mafGs > 0 ? Math.max(1.90, Math.min(5.05, 1.90 + 0.215 * Math.pow(phys.mafGs, 0.515))) : 1.90;
  phys.tpsV = (phys.tpsPct / 100) * 5.0;

  phys.zw = Math.max(4, Math.min(40, 9 + (phys.rpm / 6500) * 24 - (phys.tpsPct / 100) * 6 + (1 - warm) * 3 + idleSparkKick));
  phys.dwell = Math.max(1.8, Math.min(4.8, 2.7 + (13.2 - phys.ubatt) * 0.38));

  const decelCut = phys.running && phys.tpsPct < 2 && phys.rpm > 1800;
  const revCut = phys.rpm >= 6500;
  phys.cut = (!phys.ign) || decelCut || revCut || (!phys.running && !phys.starter);

  const coldEnr = 1 + 0.42 * (1 - warm);
  const wotEnr = 1 + (phys.tpsPct > 75 ? 0.14 : 0);
  const airCyl = rpmEff > 1 ? phys.mafGs / Math.max((rpmEff / 120) * 6, 1) : 0;
  if(phys.cut){
    phys.inj = 0;
    phys.afr = phys.running ? 22.0 : 14.7;
  } else {
    const baseAfr = 14.7 / Math.max(0.7, coldEnr * wotEnr * phys.o2Trim);
    const fuelG = airCyl / baseAfr;
    const deadtime = 0.72 + (13.8 - phys.ubatt) * 0.08;
    phys.inj = Math.max(1.2, Math.min(24, (fuelG / 2.361) * 1000 + deadtime));
    const tAfr = 14.7 / Math.max(0.7, coldEnr * wotEnr * phys.o2Trim);
    phys.afr += (Math.max(11, Math.min(18.5, tAfr)) - phys.afr) * Math.min(1, dt * 6);
  }
  phys.timeS = (phys.timeS || 0) + dt;
  const closedLoop = phys.running && !phys.cut && phys.ect > 50 && phys.tpsPct < 75;
  let o2T = 0.45;
  if(phys.cut){
    o2T = 0.07;
  } else if(closedLoop){
    const oscHz = Math.min(2.0, Math.max(0.55, 0.55 + (phys.rpm - 800) / 3000));
    const ditherAfr = 0.28 * Math.sin(2 * Math.PI * oscHz * phys.timeS);
    const effAfr = phys.afr + ditherAfr;
    o2T = 0.49 + 0.39 * Math.tanh((14.7 - effAfr) * 5.8);
    phys.o2Trim = Math.max(0.85, Math.min(1.15, phys.o2Trim + (0.45 - phys.o2) * 0.04 * dt));
  } else if(phys.tpsPct >= 75 && phys.running){
    o2T = 0.88;
  } else if(phys.running){
    o2T = phys.afr < 14.2 ? 0.72 : 0.52;
  }
  phys.o2 += (o2T - phys.o2) * Math.min(1, dt * (closedLoop || phys.cut ? 12 : 6));

  const spEff = Math.max(0.65, 1 - Math.pow((phys.zw - 24) / 45, 2)) + ((phys.running && phys.tpsPct < 3 && phys.rpm < targetIdle - 40) ? 0.14 : 0);
  const tStart = (phys.starter && phys.rpm < 550) ? 68 : 0;
  const tComb = phys.cut ? 0 : Math.min(245, (phys.mafGs * 5.2 + 8.5) * spEff);
  const tFric = 8 + 0.016 * phys.rpm;
  const tLoad = (phys.load / 100) * (phys.load <= 50 ? 18.0 : 58.0 + (phys.load - 50) * 1.55) * Math.min(1, Math.pow(phys.rpm / 900, 1.2));
  let omega = phys.rpm * (2 * Math.PI / 60);
  omega += ((tStart + tComb - tFric - tLoad) / 0.22) * dt;
  phys.rpm = Math.max(0, Math.min(6800, omega * (60 / (2 * Math.PI))));

  if(phys.ect >= 97) phys.fan = true;
  else if(phys.ect <= 91) phys.fan = false;
  const heatIn = phys.running ? (0.18 + phys.mafGs * 0.018) * (phys.cut ? 0.6 : 1) : 0;
  const tstat = phys.ect >= 88 ? 1.0 : (phys.ect < 82 ? 0.35 : 0.35 + 0.65 * (phys.ect - 82) / 6);
  phys.ect = Math.max(phys.amb, Math.min(122, phys.ect + (heatIn - (phys.fan ? 0.028 : 0.0085) * tstat * (phys.ect - phys.amb)) * dt));

  const vT = (phys.starter && phys.rpm < 450) ? 10.1 : (phys.rpm > 650 ? (14.0 - (phys.fan ? 0.35 : 0)) : 12.6);
  phys.ubatt += (vT - phys.ubatt) * Math.min(1, dt * 8);

  // Sync sensor readouts cleanly
  const mafRaw = Math.max(0, Math.min(1023, Math.round((phys.mafV - 1.899) / 0.003175)));
  const ubRaw = Math.max(0, Math.min(1023, Math.round(phys.ubatt / 0.017025)));
  const ectRaw = tempToMuxRaw(phys.ect);
  $('sMaf').value = mafRaw; $('sUbatt').value = ubRaw; $('sEct').value = ectRaw;
  $('sO2').value = Math.round(phys.o2 * 100);
  $('sSpeed').value = Math.max(80, Math.min(140, Math.round((phys.rpm / 1320) * 100)));
  $('rMaf').textContent = `${phys.mafGs.toFixed(1)} г/с · raw ${mafRaw} · ADC0`;
  $('rUbatt').textContent = `raw ${ubRaw} · ${phys.rpm > 650 ? 'генератор' : 'АКБ'}`;
  $('rEct').textContent = `${phys.ect.toFixed(1)} °C · raw ${ectRaw} · MUX1`;
  $('fanBadge').textContent = `Вентилятор: ${phys.fan ? 'ВКЛ' : 'ВЫКЛ'}`;
  $('fanBadge').className = 'chip' + (phys.fan ? ' active' : '');
  $('cutBadge').textContent = `Отсечка: ${phys.cut && phys.running ? 'ДА' : 'НЕТ'}`;
  $('cutBadge').style.background = (phys.cut && phys.running) ? '#fdeceb' : '#fff';
  $('cutBadge').style.color = (phys.cut && phys.running) ? '#b3261e' : '#2e4257';

  applyVisuals({ ubatt: phys.ubatt, maf: phys.mafV, tps: phys.tpsV, tpsRaw: Number($('sTps').value), rpm: Math.round(phys.rpm), ect: Math.round(phys.ect), zw: phys.zw, iacv: Math.round(phys.iacv), o2: phys.o2 });
  $('vDwell').textContent = `УОЗ ${phys.zw.toFixed(1)}° · ${phys.dwell.toFixed(1)} мс`;
  $('vInj').textContent = phys.cut ? 'Отсечка (0 мс)' : `Ti ${phys.inj.toFixed(1)} мс · AFR ${phys.afr.toFixed(1)}`;
}

function startPhysLoop(){
  if(physTimer) return;
  physTimer = setInterval(() => { if(mode === 'physics') stepPhysics(0.05); }, 50);
}
function stopPhysLoop(){
  if(physTimer){ clearInterval(physTimer); physTimer = null; }
}

$('modePhysics').onclick = () => setMode('physics');
$('ignBtn').onclick = () => {
  phys.ign = !phys.ign;
  $('ignBtn').textContent = `Зажигание: ${phys.ign ? 'ВКЛ' : 'ВЫКЛ'}`;
  $('ignBtn').className = 'btn ' + (phys.ign ? 'primary' : '');
  if(!phys.ign) phys.starter = false;
  if(mode !== 'physics') setMode('physics');
};
$('crankBtn').onclick = () => {
  if(!phys.ign){ phys.ign = true; $('ignBtn').textContent = 'Зажигание: ВКЛ'; $('ignBtn').className = 'btn primary'; }
  setMode('physics');
  phys.starter = true;
  if(crankHold) clearTimeout(crankHold);
  $('crankBtn').textContent = '⚡ Кручу стартер...';
  crankHold = setTimeout(() => { phys.starter = false; $('crankBtn').textContent = '🔑 Стартер (пуск)'; }, 1700);
};

setMode('physics');
renderProto();
renderCharts();

function renderLoop(){
  const tr = BOOT.closed_loop || [];
  $('loopBody').innerHTML = tr.map(r => `
    <tr>
      <td class="mono">${r.t_s.toFixed(2)}</td>
      <td class="mono"><b>${r.phys_rpm}</b></td>
      <td class="mono">${r.tps_pct.toFixed(0)}</td>
      <td class="mono">${r.ecu_cd}</td>
      <td class="mono"><b>${r.ecu_rpm}</b></td>
      <td class="mono">${r.ecu_ae} (${r.ecu_zw === null ? '—' : r.ecu_zw})</td>
      <td class="mono">${r.ecu_44de ?? 0}</td>
      <td class="mono"><b>${r.ecu_44e2 ?? 0}</b></td>
      <td class="mono">${r.ecu_4114 ?? 0}</td>
      <td class="mono">${r.ecu_44d8 ?? 0}</td>
      <td class="mono">${r.ecu_c1_b0 ?? 0}</td>
      <td class="mono">${r.ecu_d2 ?? 0}</td>
      <td class="mono"><b>${r.hso_events}</b></td>
      <td class="mono">${r.cam_peak}/8</td>
    </tr>`).join('');
}
renderLoop();

// --- BMW DIS Window Emulator ---
let disPage = 'status';
let disConnected = false;

function curLiveMetrics(){
  if(mode === 'physics'){
    return {
      rpm: Math.round(phys.rpm), zw: phys.zw.toFixed(1), ect: Math.round(phys.ect),
      mafV: phys.mafV.toFixed(2), mafGs: phys.mafGs.toFixed(1),
      tpsV: phys.tpsV.toFixed(2), tpsPct: phys.tpsPct,
      ubatt: phys.ubatt.toFixed(2), o2: phys.o2.toFixed(2), afr: phys.afr.toFixed(1),
      iacv: Math.round(phys.iacv), inj: phys.cut ? '0.00' : phys.inj.toFixed(2),
      fan: phys.fan ? 'ВКЛ' : 'ВЫКЛ', cut: phys.cut && phys.running ? 'ДА' : 'НЕТ',
    };
  }
  const ectRaw = Number($('sEct').value), mafRaw = Number($('sMaf').value), tpsRaw = Number($('sTps').value), ubRaw = Number($('sUbatt').value);
  const ectVal = ectC(ectRaw), mafVal = mafV(mafRaw), tpsVal = tpsV(tpsRaw), ubVal = ubattV(ubRaw);
  const rpmVal = estRpm(Number($('sSpeed').value)), o2Val = Number($('sO2').value) / 100;
  return {
    rpm: rpmVal, zw: '8.3', ect: ectVal,
    mafV: mafVal.toFixed(2), mafGs: '—',
    tpsV: tpsVal.toFixed(2), tpsPct: Math.round((tpsRaw / 1023) * 100),
    ubatt: ubVal.toFixed(2), o2: o2Val.toFixed(2), afr: '—',
    iacv: ecuIacv(ectVal, rpmVal, tpsRaw), inj: estInj(mafRaw, ectVal, o2Val, tpsRaw).toFixed(2),
    fan: ectVal >= 97 ? 'ВКЛ' : 'ВЫКЛ', cut: tpsRaw < 30 ? 'ДА' : 'НЕТ',
  };
}

function renderDis(){
  const sc = $('disScreen');
  if(!sc) return;
  const m = curLiveMetrics();
  if(disPage === 'ident'){
    sc.innerHTML = `<div style="color:#ffe66d;font-weight:700;margin-bottom:8px">ИДЕНТИФИКАЦИЯ БЛОКА УПРАВЛЕНИЯ (CMD F6)</div>
      <div class="dis-row"><span class="k">Блок управления</span><span class="v">Bosch Motronic M3.1</span></div>
      <div class="dis-row"><span class="k">Номер Bosch</span><span class="v">0 261 200 405</span></div>
      <div class="dis-row"><span class="k">Код прошивки</span><span class="v">7951 (BMW E34 M50B25)</span></div>
      <div class="dis-row"><span class="k">Ответ F6 (ASCII)</span><span class="v">5040021620</span></div>
      <div class="dis-row"><span class="k">Протокол</span><span class="v">KW71 / DME 3.1 (${LIVE_MODE ? 'живой studio.py' : 'автономная имитация + запись VM30'})</span></div>
      <div class="dis-row"><span class="k">Процессор</span><span class="v">Intel 80C196KB (32 КБ ROM / 8 КБ mask)</span></div>`;
  } else if(disPage === 'dtc'){
    sc.innerHTML = `<div style="color:#ffe66d;font-weight:700;margin-bottom:8px">ПАМЯТЬ НЕИСПРАВНОСТЕЙ (CMD 07 / 09)</div>
      <div class="dis-row"><span class="k">Статус опроса</span><span class="v" style="color:#7cf0a7">Ошибок не обнаружено (0 DTC)</span></div>
      <div class="dis-row"><span class="k">Примечание</span><span class="v" style="font-weight:400;color:#9cc2d9">Команды 07/09 поддержаны в dme31.py; энергонезависимой памяти KAM нет.</span></div>`;
  } else if(disPage === 'act'){
    sc.innerHTML = `<div style="color:#ffe66d;font-weight:700;margin-bottom:8px">СОСТОЯНИЕ ИСПОЛНИТЕЛЬНЫХ МЕХАНИЗМОВ (ТОЛЬКО ЧТЕНИЕ)</div>
      <div class="dis-row"><span class="k">Форсунки F1–F6 (Ti)</span><span class="v">${m.inj} <span class="u">мс</span></span></div>
      <div class="dis-row"><span class="k">Катушки K1–K6 (УОЗ)</span><span class="v">${m.zw} <span class="u">° KW</span></span></div>
      <div class="dis-row"><span class="k">РХХ / Клапан ХХ (IACV)</span><span class="v">${m.iacv} <span class="u">%</span></span></div>
      <div class="dis-row"><span class="k">Вентилятор радиатора</span><span class="v">${m.fan}</span></div>
      <div class="dis-row"><span class="k">Отсечка топлива</span><span class="v">${m.cut}</span></div>
      <div class="dis-row"><span class="k">Реальные фронты HSO (VM)</span><span class="v">${$('hsoTotal') ? $('hsoTotal').textContent : '3404'}</span></div>`;
  } else if(disPage === 'kw'){
    const tail = (session.rows || []).slice(-6);
    sc.innerHTML = `<div style="color:#ffe66d;font-weight:700;margin-bottom:8px">ПОСЛЕДНИЕ КАДРЫ DME31 / KW71</div>` +
      tail.map(r => `<div class="dis-row"><span class="k">${r[6]}</span><span class="v">${r[8]} (raw ${r[9]})</span></div>`).join('');
  } else {
    sc.innerHTML = `<div style="color:#ffe66d;font-weight:700;margin-bottom:8px">ЗАПРОСЫ СТАТУСА — ТЕКУЩИЕ ПАРАМЕТРЫ</div>
      <div class="dis-row"><span class="k">Обороты двигателя (0x00CD)</span><span class="v">${m.rpm}<span class="u">об/мин</span></span></div>
      <div class="dis-row"><span class="k">Температура ОЖ (MUX1)</span><span class="v">${m.ect}<span class="u">°C</span></span></div>
      <div class="dis-row"><span class="k">Расходомер LMM / MAF (ADC0)</span><span class="v">${m.mafV}<span class="u">В (${m.mafGs} г/с)</span></span></div>
      <div class="dis-row"><span class="k">Дроссель DKP / TPS (ADC2)</span><span class="v">${m.tpsV}<span class="u">В (${m.tpsPct}%)</span></span></div>
      <div class="dis-row"><span class="k">Напряжение бортсети (ADC3)</span><span class="v">${m.ubatt}<span class="u">В</span></span></div>
      <div class="dis-row"><span class="k">Угол зажигания ZW (0x00AE)</span><span class="v">${m.zw}<span class="u">° KW</span></span></div>
      <div class="dis-row"><span class="k">Лямбда-зонд O2 (Банк 1)</span><span class="v">${m.o2}<span class="u">В (AFR ${m.afr})</span></span></div>
      <div class="dis-row"><span class="k">Длительность впрыска Ti</span><span class="v">${m.inj}<span class="u">мс</span></span></div>`;
  }
}

document.querySelectorAll('.dis-btn[data-dis]').forEach(btn => {
  btn.onclick = () => {
    document.querySelectorAll('.dis-btn[data-dis]').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    disPage = btn.dataset.dis;
    renderDis();
  };
});

$('disConnectBtn').onclick = async () => {
  const log = $('disLog'), st = $('disConnState');
  log.textContent = '[DIS] Инициализация линии K-Line (5 baud addr 0x10)...\n';
  st.textContent = '● СОЕДИНЕНИЕ...'; st.style.color = '#ffe66d';
  const lines = [
    '[ECU → DIS] Wake keyword: 55 00 81',
    '[DIS → ECU] Complement ACK: 7E',
    '[ECU → DIS] CMD F6 ident: 5040021620 (Motronic 405 / 7951)',
    '[DIS → ECU] STATUS_MOTORDREHZAHL (01 00CD) → OK',
    '[DIS → ECU] STATUS_MOTORTEMPERATUR (08 MUX1) → OK',
    '[DIS → ECU] STATUS_LMM_VOLT (08 ADC0) → OK',
    '[DIS → ECU] STATUS_DKP_VOLT (08 ADC2) → OK',
    '[DIS → ECU] STATUS_UBATT (08 ADC3) → OK',
  ];
  for(const l of lines){
    await new Promise(r => setTimeout(r, 140));
    log.textContent += l + '\n';
    log.scrollTop = log.scrollHeight;
  }
  if(LIVE_MODE){
    log.textContent += '[DIS] Запуск реального сеанса KW71 через studio.py (80C196KB)...\n';
    await runOnVm(selectedPatch, false);
  }
  disConnected = true;
  st.textContent = LIVE_MODE ? '● ПОДКЛЮЧЕН (ЖИВАЯ VM)' : '● ПОДКЛЮЧЕН (ИМИТАЦИЯ + VM30)';
  st.style.color = '#7cf0a7';
  renderDis();
};

setInterval(() => {
  if($('tab-dis') && $('tab-dis').classList.contains('active')) renderDis();
}, 250);
renderDis();


startFiringLoop();

// --- ScanDoc Live KPI + Parameter List + Scrolling Oscilloscope ---
const scopeMeta = {
  o2:    { title: 'O2 sensor 1 (В)',       min: 0,    max: 1.0,  dec: 3, color: '#1e293b' },
  rpm:   { title: 'Engine speed (rpm)',    min: 0,    max: 6800, dec: 0, color: '#1a73e8' },
  maf:   { title: 'MAF voltage (В)',       min: 1.8,  max: 5.1,  dec: 2, color: '#0f766e' },
  inj:   { title: 'Injection Ti (мс)',     min: 0,    max: 18,   dec: 2, color: '#0284c7' },
  zw:    { title: 'Ignition timing (°)',   min: 0,    max: 42,   dec: 1, color: '#b45309' },
  iacv:  { title: 'IACV bypass (%)',       min: 0,    max: 100,  dec: 0, color: '#7c3aed' },
  ubatt: { title: 'Battery voltage (В)',   min: 8,    max: 16,   dec: 2, color: '#15803d' },
};
let activeScopeSig = 'o2';
const scopeBuf = { o2: [], rpm: [], maf: [], inj: [], zw: [], iacv: [], ubatt: [] };

function pushScopeSample(vals){
  for(const k of Object.keys(scopeBuf)){
    const v = Number(vals[k]);
    if(Number.isFinite(v)){
      scopeBuf[k].push(v);
      if(scopeBuf[k].length > 140) scopeBuf[k].shift();
    }
  }
  drawSdScope();
}

function drawSdScope(){
  const cv = $('sdScopeCanvas');
  if(!cv) return;
  const ctx = cv.getContext('2d');
  const w = cv.width, h = cv.height;
  const meta = scopeMeta[activeScopeSig];
  const arr = scopeBuf[activeScopeSig];
  ctx.clearRect(0, 0, w, h);

  // Clean ScanDoc light grid
  ctx.strokeStyle = '#eef2f6';
  ctx.lineWidth = 1;
  for(let y = 20; y < h; y += 35){
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
  }
  for(let x = 0; x < w; x += 56){
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
  }
  if(!arr.length) return;

  const span = Math.max(0.001, meta.max - meta.min);
  ctx.strokeStyle = meta.color;
  ctx.lineWidth = 1.8;
  ctx.beginPath();
  arr.forEach((v, i) => {
    const x = (i / Math.max(1, 139)) * w;
    const ny = Math.max(0, Math.min(1, (v - meta.min) / span));
    const y = h - 10 - ny * (h - 20);
    if(i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();

  const cur = arr[arr.length - 1];
  $('scopeOverlay').textContent = cur.toFixed(meta.dec);
  $('scopeTitle').textContent = `Осциллограф: ${meta.title}`;
  $('scopeRange').textContent = `${meta.min} .. ${meta.max}`;
}

function selectScopeSig(sig){
  if(!scopeMeta[sig]) return;
  activeScopeSig = sig;
  document.querySelectorAll('.sd-param-row').forEach(r => r.classList.toggle('active', r.dataset.sig === sig));
  document.querySelectorAll('.scope-btn').forEach(b => b.classList.toggle('active', b.dataset.sig === sig));
  drawSdScope();
}
document.querySelectorAll('.sd-param-row, .scope-btn').forEach(el => {
  el.addEventListener('click', () => selectScopeSig(el.dataset.sig));
});

const _origApplyVisuals = applyVisuals;
applyVisuals = function(args){
  _origApplyVisuals(args);
  const tpsPct = Math.round((args.tpsRaw / 1023) * 100);
  const zwVal = (args.zw !== null && args.zw !== undefined) ? Number(args.zw) : 8.3;
  const injVal = (typeof mode !== 'undefined' && mode === 'physics') ? phys.inj : estInj(Number($('sMaf').value), args.ect, args.o2, args.tpsRaw);
  // Top KPI strip
  $('kUbatt').textContent = args.ubatt.toFixed(1);
  $('kEct').textContent = String(args.ect);
  $('kRpm').textContent = String(args.rpm);
  $('kZw').textContent = zwVal.toFixed(1);
  $('kTps').textContent = String(tpsPct);
  $('kMaf').textContent = args.maf.toFixed(2);
  // Live Data rows
  $('lvO2').textContent = `${args.o2.toFixed(2)} В`;
  $('lvRpm').textContent = `${args.rpm} об/мин`;
  $('lvMaf').textContent = `${args.maf.toFixed(2)} В`;
  $('lvInj').textContent = injVal === 0 ? '0.00 мс (cut)' : `${injVal.toFixed(2)} мс`;
  $('lvZw').textContent = `${zwVal.toFixed(1)} °`;
  $('lvIacv').textContent = `${args.iacv} %`;
  $('lvUbatt').textContent = `${args.ubatt.toFixed(1)} В`;
  pushScopeSample({ o2: args.o2, rpm: args.rpm, maf: args.maf, inj: injVal, zw: zwVal, iacv: args.iacv, ubatt: args.ubatt });
};


// --- Live HTTP Bridge to ecu_live (live_server.py POST /api/step) ---
let liveEcuTimer = null;
let liveEcuBusy = false;

async function pollLiveEcu(){
  if(liveEcuBusy) return;
  liveEcuBusy = true;
  try{
    const ectRaw = Number($('sEct').value);
    const body = {
      step_ms: 100,
      rpm: mode === 'physics' ? phys.rpm : Math.round(Number($('sSpeed').value) * 13.2),
      adc0: Number($('sMaf').value),
      adc2: Number($('sTps').value),
      adc3: Number($('sUbatt').value),
      mux1: ectRaw,
      adc6: Math.round((Number($('sO2').value) / 100) / 0.00125),
      mux0: tempToMuxRaw(Number($('sAmb') ? $('sAmb').value : 20)),
    };
    const r = await fetch('/api/step', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if(!r.ok) throw new Error('HTTP ' + r.status);
    const hw = await r.json();
    $('hsoTotal').textContent = String(hw.hso_events);
    $('hsoCam').textContent = `${hw.cam_peak} / 8`;
    $('hsoRegs').textContent = `${hw.cd} / ${hw.ae} / ${hw.d2}`;
    $('hsoPins').textContent = (hw.pin_toggles || []).map((v, i) => `HSO${i}:${v}`).join(' · ');
    $('chipStatus').textContent = `LIVE 44DE:${hw.r44de} 44E2:${hw.r44e2} 44D8:${hw.r44d8} C1.0:${hw.c1 & 1}`;
    $('chipStatus').className = 'chip active';
  }catch(e){
    stopLiveEcu();
    $('chipStatus').textContent = 'Нужен live_server.py (http://127.0.0.1:8765)';
    $('chipStatus').className = 'chip';
  }finally{
    liveEcuBusy = false;
  }
}

function stopLiveEcu(){
  if(liveEcuTimer){ clearInterval(liveEcuTimer); liveEcuTimer = null; }
  const b = $('liveEcuBtn');
  if(b){ b.textContent = 'Live ЭБУ'; b.classList.remove('primary'); }
}

if($('liveEcuBtn')){
  $('liveEcuBtn').onclick = () => {
    if(liveEcuTimer){
      stopLiveEcu();
      $('chipStatus').textContent = 'Live ЭБУ остановлен';
    } else {
      $('liveEcuBtn').textContent = '■ Live ЭБУ';
      $('liveEcuBtn').classList.add('primary');
      liveEcuTimer = setInterval(pollLiveEcu, 220);
      pollLiveEcu();
    }
  };
}

</script>
</body>
</html>
'''

out_html = HTML_TEMPLATE.replace('DATA_HERE', json.dumps(compact, ensure_ascii=False))
(BASE / 'panel.html').write_text(out_html, encoding='utf-8')
deliverable = BASE.parent.parent / 'output' / 'Virtual_ECU_405_ScanDoc.html'
deliverable.write_text(out_html, encoding='utf-8')
print('Wrote:', deliverable, 'bytes:', deliverable.stat().st_size)
