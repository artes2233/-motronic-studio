'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const set = (id, value) => { $(id).textContent = value; };
  const option = (select, value, label) => {
    const o = document.createElement('option');
    o.value = String(value); o.textContent = label; $(select).append(o);
  };
  const def = M405.parse($('fullOnlineRawData').textContent);
  const pins = NativeDetail.P;
  const windowArtifacts = new Map(def.windows.map(w =>
    [w.id, {...w, data:M405.parse(w.json)}]));
  const seriesNames = {
    adc0_input:'Вход ADC0', adc0_sample:'Выборка ADC0',
    ram_457c_write:'457C запись', ram_r8c_write:'R8C запись',
    ram_457c_read:'457C чтение', ram_r8c_read:'R8C чтение'
  };
  let run = null, romRequest = 0, maps = null;
  let points = [], positions = [];
  const graph = $('rawGraph'), ctx = graph.getContext('2d');

  function download(name, text, type) {
    const a = document.createElement('a'), url = URL.createObjectURL(new Blob([text], {type}));
    a.href = url; a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function clearGraph() {
    points = []; positions = [];
    if (ctx) ctx.clearRect(0, 0, graph.width, graph.height);
    $('rawPoint').replaceChildren(); $('rawPoint').disabled = true; $('rawJump').disabled = true;
  }
  function windowSelected() {
    const w = windowArtifacts.get($('rawWindow').value);
    return run && w && FullOnlineRaw.sameProfile(w.data.source, pins) ? w : null;
  }
  function paintGraph() {
    if (!ctx) return;
    ctx.clearRect(0, 0, graph.width, graph.height);
    const left = 44, right = graph.width - 20, top = 16, bottom = graph.height - 33;
    ctx.strokeStyle = '#7d94a3'; ctx.beginPath(); ctx.moveTo(left, top); ctx.lineTo(left, bottom);
    ctx.lineTo(right, bottom); ctx.stroke();
    const w = windowSelected();
    if (!w || !points.length) return;
    const y = points.filter(p => Number.isSafeInteger(p.plot_raw)).map(p => p.plot_raw);
    if (!y.length) return;
    let lo = Math.min(...y), hi = Math.max(...y);
    if (lo === hi) { lo -= .5; hi += .5; }
    const {start_model_cycle:from, end_model_cycle:to} = w.data.window;
    const selected = Number($('rawPoint').value);
    positions = [];
    points.forEach(p => {
      if (!Number.isSafeInteger(p.plot_raw)) return;
      const x = left + (right - left) * (p.cycles - from) / Math.max(1, to - from);
      const py = bottom - (bottom - top) * (p.plot_raw - lo) / (hi - lo);
      ctx.fillStyle = p.seq === selected ? '#ad4c00' : '#126383';
      ctx.beginPath(); ctx.arc(x, py, p.seq === selected ? 6 : 4, 0, Math.PI * 2); ctx.fill();
      positions.push({x, y:py, seq:p.seq});
    });
    ctx.fillStyle = '#183c4d'; ctx.font = '13px sans-serif';
    ctx.fillText(String(hi), 3, top + 4); ctx.fillText(String(lo), 3, bottom);
    ctx.fillText(String(from), left, bottom + 20); ctx.fillText(String(to), right - 76, bottom + 20);
  }
  function seriesSelected() {
    clearGraph();
    const w = windowSelected();
    const s = w?.data.series[$('rawSeries').value];
    if (!s) { set('rawGraphInfo', 'Нет активной архивной выборки.'); return; }
    points = s.points;
    set('rawGraphInfo', s.status === 'OBSERVED'
      ? points.length + ' из ' + s.raw_matching_count + ' · RAW · модельные такты · ' + w.sha256
      : 'Нет наблюдений в окне.');
    for (const p of points) option('rawPoint', p.seq,
      'seq ' + p.seq + ' · такт ' + p.cycles + ' · ' + (p.plot_raw === null ? 'RAW неизвестно' : 'RAW ' + p.plot_raw));
    $('rawPoint').value = points.length ? String(points[0].seq) : '';
    $('rawPoint').disabled = !points.length; $('rawJump').disabled = !points.length;
    paintGraph();
  }
  function chooseWindow() {
    const w = windowSelected();
    $('rawSeries').replaceChildren();
    if (w) {
      const fields = Object.keys(w.data.series);
      for (const k of fields) option('rawSeries', k, seriesNames[k] || k);
      $('rawSeries').value = fields[0] || '';
    }
    $('rawSeries').disabled = !w; $('rawWindowExport').disabled = !w;
    seriesSelected();
  }
  $('rawWindow').onchange = chooseWindow;
  $('rawSeries').onchange = seriesSelected;
  $('rawPoint').onchange = paintGraph;
  graph.onclick = ev => {
    if (!positions.length) return;
    const rect = graph.getBoundingClientRect();
    const x = (ev.clientX - rect.left) * graph.width / rect.width;
    const y = (ev.clientY - rect.top) * graph.height / rect.height;
    const hit = positions.map(p => ({p, d:(p.x-x)**2+(p.y-y)**2})).sort((a,b)=>a.d-b.d)[0];
    if (hit && hit.d <= 12**2) { $('rawPoint').value = String(hit.p.seq); paintGraph(); }
  };
  $('rawJump').onclick = async () => {
    if (!windowSelected() || $('nativeGo').disabled) return;
    const seq = Number($('rawPoint').value);
    if (!points.some(p => p.seq === seq)) return;
    $('nativeSeq').value = String(seq);
    $('nativeSeq').oninput();
    await $('nativeGo').onclick();
  };
  $('rawWindowExport').onclick = () => {
    const w = windowSelected();
    if (w) download(w.id + '_window.json', w.json, 'application/json');
  };

  function clearMaps() {
    maps = null; $('rawMap').replaceChildren(); $('rawMap').disabled = true; $('rawF20A').disabled = true;
    set('rawMapMeta',''); set('rawMapTable','');
  }
  function drawMap() {
    const m = maps?.find(x => String(x.index) === $('rawMap').value);
    if (!m) return;
    const f = m.header_cpu === 'F20A', [rows, cols] = m.shape;
    set('rawMapMeta', [
      'Только чтение · #' + m.index + ' · заголовок CPU ' + m.header_cpu + ' · тело CPU ' + m.body_cpu,
      'Смещение в файле: ' + m.offset + ' · ' + rows + '×' + cols + ' · uint8 · RAW',
      'SHA-256 тела: ' + m.body_sha256,
      'Оси RAW: ' + m.axes.map(x => x.source_reg + ' = ' + x.breakpoints_raw.join(', ')).join(' ; '),
      f ? 'F20A: 42 узла отдельно сверены через RAW Workspace v1.' : 'Структурное описание; назначение и единицы неизвестны.'
    ].join('\n'));
    const a = m.axes[0], b = m.axes[1];
    const mark = x => String(x).padStart(6);
    const header = (a.source_reg + (b ? '/' + b.source_reg : '')).padStart(6) + ' │' +
      (b ? b.breakpoints_raw.map(mark).join('') : mark('RAW'));
    const body = Array.from({length:rows}, (_, i) => mark(a.breakpoints_raw[i]) + ' │' +
      m.cells_raw.slice(i * cols, (i + 1) * cols).map(mark).join(''));
    set('rawMapTable', [header, ...body].join('\n'));
  }
  $('rawMap').onchange = drawMap;
  $('rawF20A').onclick = () => {
    const f = maps?.find(x => x.header_cpu === 'F20A');
    if (f) { $('rawMap').value = String(f.index); drawMap(); }
  };
  $('rawRom').onchange = async () => {
    const ticket = ++romRequest, activeRun = run;
    clearMaps();
    if (!activeRun) return;
    const file = $('rawRom').files[0];
    if (!file) { set('rawRomStatus','Выберите локальный B25 BIN.'); return; }
    if (file.size !== 32768) {
      set('rawRomStatus','Отклонено: нужен точный B25 BIN (32 КиБ).');
      return;
    }
    set('rawRomStatus','Проверка SHA-256 и 99 RAW структур…');
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      const verified = await FullOnlineRaw.bindRom(def.b25, bytes, activeRun, pins, M405.sha);
      if (ticket !== romRequest || run !== activeRun) return;
      maps = verified;
      for (const m of maps) option('rawMap', m.index, '#' + m.index + ' · ' + m.header_cpu + ' · ' + m.shape.join('×'));
      $('rawMap').value = '1'; $('rawMap').disabled = false; $('rawF20A').disabled = false;
      set('rawRomStatus','Совпали SHA-256 B25, 99 структур и все 1565 RAW ячеек. Только чтение.');
      drawMap();
    } catch (e) {
      if (ticket === romRequest && activeRun === run) set('rawRomStatus','Отклонено: ' + e.message);
    }
  };
  function bindArchive(event) {
    ++romRequest;
    run = event.detail === pins ? Object.freeze(FullOnlineRaw.identity(pins)) : null;
    clearMaps(); $('rawRom').value = ''; $('rawRom').disabled = !run;
    set('rawRomStatus','Для чтения таблиц выберите BIN с точным SHA-256 B25 после проверки архива.');
    $('rawWindow').replaceChildren();
    if (run) {
      for (const w of windowArtifacts.values()) {
        if (!FullOnlineRaw.sameProfile(w.data.source, pins)) continue;
        const x = w.data.window;
        option('rawWindow', w.id, x.start_model_cycle + '–' + x.end_model_cycle + ' тактов');
      }
      $('rawWindow').value = 'step_up';
    }
    $('rawWindow').disabled = !run;
    chooseWindow();
    set('rawProfile', run ? 'Закреплённый архив ' + run.run_id + ' · B25 · MODEL_CYCLES. Не новый запуск.'
      : 'Выберите закреплённый архив ADC03 выше. Здесь только один архивный прогон B25; .m405.json и синтетика с ним не связываются.');
  }
  document.addEventListener('m405-native-profile', bindArchive);
  bindArchive({detail:null});

  // All edit controls below use only the synthetic fixture.
  const ws = FullOnlineRaw.demo(def.demo);
  let view = ws.snapshot(), proposal = null;
  for (const m of def.demo.maps) option('rawDemoMap', m.id, m.id);
  $('rawDemoMap').value = def.demo.maps[0].id;
  const demoMap = () => def.demo.maps.find(m => m.id === $('rawDemoMap').value);
  const intText = s => {
    if (!/^-?(0|[1-9][0-9]{0,11})$/.test(s)) throw Error('Нужно целое десятичное RAW / индекс');
    return Number(s);
  };
  function edits() {
    const index = $('rawDemoIndex').value.trim();
    return [{map_id:demoMap().id, index:index ? index.split(',').map(s=>intText(s.trim())) : [],
      raw:intText($('rawDemoValue').value.trim())}];
  }
  function display(changes, why) {
    set('rawDemoStatus',why);
    set('rawDemoDiff',changes.length ? changes.map(c => c.map_id + '[' + c.index.join(',') + ']' +
      '  ' + c.old_raw + ' (' + c.old_hex + ') → ' + c.new_raw + ' (' + c.new_hex + ')').join('\n')
      : 'Нет staged changes относительно синтетического исходника.');
    $('rawDemoStage').disabled = !proposal;
    $('rawDemoUndo').disabled = !view.can_rollback; $('rawDemoRedo').disabled = !view.can_redo;
    $('rawDemoExport').disabled = !view.changes.length;
  }
  function changed(why = 'Введите значение и посмотрите разницу.') {
    proposal = null;
    const m = demoMap();
    set('rawDemoMeta', m.id + ' · ' + (m.shape.join('×') || 'скаляр (индекс пустой)') +
      ' · допустимый RAW ' + m.raw_limits.join('…'));
    display(view.changes,why);
  }
  function error(e) { changed('Отклонено: ' + e.message); }
  $('rawDemoMap').onchange = () => { $('rawDemoIndex').value = demoMap().shape.map(() => 0).join(','); changed(); };
  for (const id of ['rawDemoIndex','rawDemoValue']) $(id).oninput = () => changed();
  $('rawDemoPreview').onclick = () => {
    try {
      const batch = edits(), token = view.token;
      proposal = {batch, token, signature:JSON.stringify(batch)};
      display(ws.preview(batch, token), 'Предпросмотр. Изменения пока не приняты.');
    } catch (e) { error(e); }
  };
  $('rawDemoStage').onclick = () => {
    if (!proposal) return;
    try {
      if (proposal.signature !== JSON.stringify(edits())) throw Error('Предпросмотр устарел');
      view = ws.stage(proposal.batch, proposal.token);
      changed('Изменения приняты только в песочнице.');
    } catch (e) { error(e); }
  };
  $('rawDemoUndo').onclick = () => {
    try { view = ws.rollback(view.token); changed('Последний пакет отменён.'); } catch (e) { error(e); }
  };
  $('rawDemoRedo').onclick = () => {
    try { view = ws.redo(view.token); changed('Пакет восстановлен.'); } catch (e) { error(e); }
  };
  $('rawDemoExport').onclick = () => {
    if (view.changes.length) download('motronic_synthetic_staged.json', ws.manifest(view.token), 'application/json');
  };
  changed();
})();
