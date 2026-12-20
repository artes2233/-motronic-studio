(() => {
  "use strict";
  const by = id => document.getElementById(id);
  const ignition = by("m31-ignition"), on = by("m31-starter-on"), off = by("m31-starter-off");
  const key = document.querySelector('meta[name="m31-starter-key"]').content;
  let rid = null, action = null, busy = false, begun = false, renderedPhase = "NOT_STARTED";
  const labels = {
    NOT_STARTED: "Сеанс не запущен",
    WAIT_NATIVE_ZERO: "Ожидание свежего штатного кадра при неподвижной модели",
    READY_STOPPED: "Свежий нулевой RPM и неподвижная модель подтверждены. Можно нажать стартер.",
    STARTER_STAGE_PENDING: "Запрос передан. Применение моделью ещё не подтверждено.",
    STAGED_NOT_APPLIED: "Запрос ожидает штатного окна модели.",
    WAIT_NATIVE_NONZERO: "Стартер подан. Ожидание новых ненулевых оборотов.",
    READY_RELEASE: "Штатная диагностика вернула ненулевые обороты. Можно отпустить стартер.",
    WAIT_SUSTAINED_RPM: "Стартер отпущен. Ждём следующие штатные кадры.",
    SUSTAINED_AWAIT_CLOSE: "Проверяемый интервал ненулевых оборотов пройден. Ожидание штатного закрытия.",
    NATIVE_CLOSE_PENDING: "Штатный конец, проверка завершения.",
    CLOSED: "Сеанс штатно закрыт. Свежих данных нет.",
    HOLD: "Сеанс остановлен. Свежих подтверждённых данных нет."
  };
  const hex = x => typeof x === "string" && /^[0-9a-f]{32}$/.test(x);
  const exact = x => x && x.run_id === rid && x.epoch === 1;
  function unavailable() {
    action = null; on.disabled = true; off.disabled = true;
    by("m31-rpm").textContent = "UNKNOWN";
    by("m31-sustain").textContent = "—";
  }
  function render(s) {
    if (s.phase === "NOT_STARTED" && !begun) return;
    if (!hex(s.run_id) || s.run_id !== rid || !(s.phase in labels)) {
      unavailable(); by("m31-phase").textContent = labels.HOLD; return;
    }
    renderedPhase = s.phase;
    by("m31-phase").textContent = labels[s.phase];
    by("m31-phase").setAttribute("data-phase",s.phase);
    by("m31-run").textContent = rid;
    const rpm = s.latest;
    const fresh = s.quality === "FRESH" && exact(rpm) && rpm.job === "STATUS_MOTORDREHZAHL" &&
      Number.isSafeInteger(rpm.raw) && rpm.raw >= 0 && rpm.raw <= 255 && Number.isSafeInteger(rpm.response_tick);
    by("m31-rpm").textContent = fresh ? String(s.display) + " об/мин по DME31 · RAW " + rpm.raw + " · такт " + rpm.response_tick : "UNKNOWN";
    const pos = s.phase === "READY_STOPPED" ? true : s.phase === "READY_RELEASE" ? false : null;
    const a = s.action;
    action = pos !== null && exact(a) && a.starter === pos && a.seq === (pos ? 1 : 2) &&
      Number.isSafeInteger(a.target_tick) && fresh && (pos ? rpm.raw === 0 : rpm.raw > 0) ? a : null;
    on.disabled = busy || !action || !action.starter; off.disabled = busy || !action || action.starter;
    by("m31-sustain").textContent = fresh && Number.isSafeInteger(s.sustain_count) ? String(s.sustain_count) : "—";
  }
  const q = async (path, method, body) => {
    const options = {method,headers:{"X-Model-Key":key},cache:"no-store",credentials:"same-origin"};
    if (method === "POST") { options.headers["Content-Type"] = "application/json"; options.body=JSON.stringify(body); }
    const r = await fetch(path, options);
    if (!r.ok) throw new Error("Операция не принята");
    return r.json();
  };
  ignition.addEventListener("click", async () => {
    if (begun || busy) return;
    begun = busy = true; ignition.disabled = true; unavailable();
    try { const s = await q("/start","POST",{}); if (!hex(s.run_id)) throw new Error("нет идентификатора"); rid=s.run_id; render(s); }
    catch { unavailable(); by("m31-phase").textContent = labels.HOLD; }
    finally { busy = false; }
  });
  async function operator(starter) {
    if (!action || busy || action.starter !== starter) return;
    const task = action; busy = true; unavailable();
    try { const r = await q("/starter","POST",task);
      if (r.run_id !== rid || r.seq !== task.seq || r.state !== "SUBMITTED_NOT_APPLIED") throw new Error("чужой ответ");
    } catch { unavailable(); by("m31-phase").textContent = labels.HOLD; } finally { busy = false; }
  }
  on.addEventListener("click",()=>operator(true));off.addEventListener("click",()=>operator(false));
  const poll = async () => {
    if (begun && rid && !busy && renderedPhase !== "CLOSED" && renderedPhase !== "HOLD") {
      try { const status = await q("/status","GET"); render(status); }
      catch { unavailable(); }
    }
    setTimeout(poll,125);
  };
  setTimeout(poll,125);
})();
