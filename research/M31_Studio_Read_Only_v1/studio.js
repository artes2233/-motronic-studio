/* M31 Studio: finite saved data only. Firmware bytes are never interpreted as code. */
export const BIN_MAX = 2 * 1024 * 1024;
export const SCHEMA_MAX = 64 * 1024;
export const PREVIEW_BYTES = 128;
export const MAX_ROWS = 10000;
export const FIELDS = Object.freeze(["rpm", "load", "aem_30_0300_afr", "ignition_deg", "pw_ms", "tps_pct", "coolant_c", "base_pw_ms", "base_ign_deg"]);
const labels = {rpm:"Обороты",load:"Нагрузка",aem_30_0300_afr:"AEM 30-0300",ignition_deg:"УОЗ из лога",pw_ms:"PW из лога",tps_pct:"ДПДЗ",coolant_c:"ОЖ",base_pw_ms:"Базовый PW",base_ign_deg:"Базовый УОЗ"};
const WORDS = {REV_LIMIT:"ограничение оборотов",DFCO:"отсечка на сбросе",GENERAL_CUT:"причина не передана",
               REV_LIMIT_HEURISTIC:"RPM ≥ порога",DFCO_HEURISTIC:"PW=0 · RPM>1500 · TPS<2%",AMBIGUOUS_HEURISTICS:"оба признака",
               ACTIVE:"флаг: активно", CLEAR:"флаг: неактивно", HEURISTIC:"эвристика", GAP:"пропуск в исходнике",TIME_GAP:"большой интервал"};
const MAP_TYPES = {base_pw_ms:"ms",base_ign_deg:"deg"};
const WIDTHS = {u8:1,i8:1,u16le:2,i16le:2};
const CAUSES = ["REV_LIMIT","DFCO","GENERAL_CUT"];
const finite = Number.isFinite;
const shaRe = /^[0-9a-f]{64}$/i;
const own = (o,k) => Object.hasOwn(o,k);
function requireValue(ok, msg) { if (!ok) throw new Error(msg); }
function integer(v,min,max,what) { requireValue(Number.isSafeInteger(v) && min<=v && v<=max,what+": invalid integer"); return v; }
function number(v,min,max,what) { requireValue(finite(v) && min<=v && v<=max,what+": invalid number"); return v; }
function exactKeys(o, required, optional=[]) {
  requireValue(o !== null && typeof o === "object" && !Array.isArray(o) && required.every(k=>own(o,k)) &&
    Object.keys(o).every(k=>required.includes(k)||optional.includes(k)),"wrong schema object keys");
}
function values(bytes,rule,count) {
  exactKeys(rule,["offset","storage","mult","add"]);
  requireValue(typeof rule.storage==="string"&&own(WIDTHS,rule.storage),"unsupported storage");
  const width=WIDTHS[rule.storage], offset=integer(rule.offset,0,bytes.byteLength-1,"offset");
  requireValue(count>=1&&offset+count*width<=bytes.byteLength,"array exceeds BIN bounds");
  const mult=number(rule.mult,-1e6,1e6,"mult"), add=number(rule.add,-1e7,1e7,"add");
  requireValue(mult!==0,"zero multiplier");
  const dv=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  return Array.from({length:count},(_,i)=>{
    const a=offset+i*width;
    const raw=rule.storage==="u8"?dv.getUint8(a):rule.storage==="i8"?dv.getInt8(a):rule.storage==="u16le"?dv.getUint16(a,true):dv.getInt16(a,true);
    return number(raw*mult+add,-1e8,1e8,"decoded value");
  });
}

/* JSON.parse handles lexical validity; a bounded second pass rejects duplicate keys
   and excessive nesting so browser and server cannot resolve ambiguity differently. */
export function decodeSchemaText(input) {
  const v=typeof input==="string"?input:new TextDecoder("utf-8",{fatal:true}).decode(input);
  const text=v.replace(/^\uFEFF/,"");
  requireValue(new TextEncoder().encode(v).byteLength<=SCHEMA_MAX,"schema exceeds size limit");
  const token=/"(?:\\.|[^"\\])*"|[{}\[\],:]|true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/y;
  const trailing=/[ \t\r\n]*/y;
  const o=JSON.parse(text);
  let at=0;
  function get() { trailing.lastIndex=at; trailing.exec(text); token.lastIndex=trailing.lastIndex;
    const m=token.exec(text); requireValue(m,"invalid JSON token"); at=token.lastIndex; return m[0]; }
  function peek() { trailing.lastIndex=at; trailing.exec(text); return text[trailing.lastIndex]; }
  function walk(d) {
    requireValue(d<=20,"schema nesting too deep");
    const t=get();
    if (t==="{") {
      const seen=new Set();
      if (peek()==="}") { get(); return; }
      for (;;) {
        const k=JSON.parse(get());
        requireValue(!seen.has(k),"duplicate schema key"); seen.add(k);
        get(); walk(d+1); if (get()==="}") return;
      }
    }
    if (t==="[") {
      if (peek()==="]") { get(); return; }
      for (;;) { walk(d+1); if (get()==="]") return; }
    }
  }
  walk(0);
  requireValue(o!==null&&typeof o==="object"&&!Array.isArray(o),"schema must be a JSON object");
  return o;
}
export function normalizeSchema(bytes, exactSha, spec) {
  exactKeys(spec,["schema","rom_sha256","rom_size","tables"],["rev_limit"]);
  requireValue(spec.schema==="m31-studio-map-schema.v1","wrong schema version");
  requireValue(typeof spec.rom_sha256==="string"&&shaRe.test(spec.rom_sha256)&&spec.rom_sha256.toLowerCase()===exactSha,"schema ROM SHA-256 mismatch");
  requireValue(integer(spec.rom_size,1,BIN_MAX,"rom_size")===bytes.length,"schema ROM size mismatch");
  requireValue(Array.isArray(spec.tables)&&spec.tables.length<=8,"too many tables");
  const ids=new Set(),channels=new Set();
  const axis=(a,k)=>{
    exactKeys(a,["channel","unit","count","data"]);
    requireValue(a.channel===k&&(k==="rpm"?a.unit==="rpm":["%","RAW"].includes(a.unit)),"unsupported axis/unit");
    const out=values(bytes,a.data,integer(a.count,2,32,"axis length"));
    requireValue(out.every((n,i)=>i===0||out[i-1]<n),"axis is not strictly increasing");
    requireValue(a.unit!=="%"||(out[0]>=0&&out.at(-1)<=100),"percent axis outside 0–100");
    requireValue(k!=="rpm"||(out[0]>=0&&out.at(-1)<=30000),"RPM axis outside numeric domain");
    return {channel:k,unit:a.unit,values:out};
  };
  const maps=spec.tables.map(t=>{
    exactKeys(t,["id","channel","unit","rows","cols","data"],["tolerance"]);
    requireValue(typeof t.id==="string"&&/^[A-Za-z][A-Za-z0-9_-]{0,31}$/.test(t.id)&&!ids.has(t.id),"bad or duplicate table ID");
    requireValue(typeof t.channel==="string"&&own(MAP_TYPES,t.channel)&&MAP_TYPES[t.channel]===t.unit&&!channels.has(t.channel),
      "table must match a distinct, same-unit base channel");
    ids.add(t.id); channels.add(t.channel);
    const rows=axis(t.rows,"rpm"),cols=axis(t.cols,"load");
    const data=values(bytes,t.data,rows.values.length*cols.values.length);
    const tol=own(t,"tolerance")?number(t.tolerance,0,1e6,"tolerance"):null;
    return {id:t.id,channel:t.channel,unit:t.unit,rows,cols,values:data,tolerance:tol};
  });
  let rev_limit=null;
  if (own(spec,"rev_limit")) {
    exactKeys(spec.rev_limit,["unit","data"]);
    requireValue(spec.rev_limit.unit==="rpm","rev limit must declare rpm");
    rev_limit={rpm:number(values(bytes,spec.rev_limit.data,1)[0],100,30000,"rev limit"),source:"SHA_BOUND_SCHEMA"};
  }
  return {maps,rev_limit};
}
const hex=arr=>Array.from(arr,b=>b.toString(16).padStart(2,"0")).join("");
export async function inspectBin(raw, spec=null, specError=null) {
  requireValue(raw instanceof Uint8Array&&raw.length>0&&raw.length<=BIN_MAX,"BIN: expected 1–2097152 bytes");
  requireValue(globalThis.crypto?.subtle,"Browser SHA-256 requires the local HTTP origin with Web Crypto");
  const sha256=hex(new Uint8Array(await globalThis.crypto.subtle.digest("SHA-256",raw)));
  const preview=raw.subarray(0,PREVIEW_BYTES);
  const bare={identity:{sha256,bytes:raw.length,hex_preview:(hex(preview).match(/../g)||[]).join(" ").toUpperCase(),preview_bytes:preview.length},
    status:"RAW_ONLY_UNKNOWN_SCHEMA",source:"LOCAL_BROWSER_FILE",verification_reason:"Без схемы: проверены только байты и SHA-256.",maps:[],rev_limit:null};
  if (specError) return {...bare,status:"SCHEMA_REJECTED",verification_reason:String(specError).slice(0,180)};
  if (spec===null) return bare;
  try { return {...bare,...normalizeSchema(raw,sha256,spec),status:"SCHEMA_VERIFIED",
    verification_reason:"Размер, SHA-256, размеры осей, единицы и границы проверены; не запуск."}; }
  catch(e) { return {...bare,status:"SCHEMA_REJECTED",verification_reason:String(e.message).slice(0,180)}; }
}
function upper(a,v,f) {
  let lo=0, hi=a.length;
  while (lo<hi) { const m=(lo+hi)>>>1; if (f(a[m])<=v) lo=m+1; else hi=m; }
  return lo;
}
const gapView=(t,why)=>({t,kind:"GAP",view:"UNKNOWN",why,...Object.fromEntries(FIELDS.map(k=>[k,null])),ecu_cut_flag:null,ecu_cut_cause:null});
export function interpolateAt(rows,t,maxGap) {
  if (!finite(t)||!rows.length||t<rows[0].t||t>rows.at(-1).t) return gapView(t,"NO_FRAME");
  const cut=upper(rows,t,r=>r.t), left=rows[cut-1];
  if (left.t===t) return left.kind==="GAP"?gapView(t,"SAVED_GAP"):{...left,view:"SAVED"};
  const right=rows[cut];
  if (left.kind==="GAP"||right.kind==="GAP") return gapView(t,"SAVED_GAP");
  if (right.t-left.t>maxGap+1e-9) return gapView(t,"TIME_GAP");
  const u=(t-left.t)/(right.t-left.t);
  return {t,kind:"FRAME",view:"CALCULATED",from:[left.t,right.t],
    ...Object.fromEntries(FIELDS.map(k=>[k,finite(left[k])&&finite(right[k])?left[k]+(right[k]-left[k])*u:null])),
    ecu_cut_flag:null,ecu_cut_cause:null};
}
export function nextSavedIndex(rows,t,dir) {
  if (!rows.length) return -1;
  const i=upper(rows,t,r=>r.t);
  if (dir===1) return Math.min(i,rows.length-1);
  return Math.max(0,i-1-(i>0&&rows[i-1].t===t?1:0));
}
export function sameProfile(session, bin) {
  return bin?.status==="SCHEMA_VERIFIED" && typeof session?.rom_sha256==="string" &&
    shaRe.test(session.rom_sha256) && bin.identity?.sha256===session.rom_sha256;
}
export function effectiveLimit(session,bin) {
  if (sameProfile(session,bin)&&bin.rev_limit) return bin.rev_limit;
  return session.kind==="SYNTHETIC"?{rpm:6500,source:"SYNTHETIC_DEMO"}:null;
}
export function classifyCut(r, limit, synthetic=false) {
  if (!r||r.kind!=="FRAME") return {state:"UNKNOWN",source:"GAP_OR_NO_FRAME",reason:null,hints:[]};
  if (r.view==="CALCULATED") return {state:"UNKNOWN",source:"INTERPOLATED_NO_FLAG",reason:null,hints:[]};
  const hints=[];
  if (finite(limit?.rpm)&&finite(r.rpm)&&r.rpm>=limit.rpm) hints.push("REV_LIMIT_HEURISTIC");
  if (r.pw_ms===0&&finite(r.rpm)&&r.rpm>1500&&finite(r.tps_pct)&&r.tps_pct<2) hints.push("DFCO_HEURISTIC");
  if (r.ecu_cut_flag===0||r.ecu_cut_flag===1) {
    return {state:r.ecu_cut_flag?"ACTIVE":"CLEAR",source:synthetic?"SYNTHETIC_FLAG":"ECU_FLAG_REPORTED",
      reason:r.ecu_cut_flag?(CAUSES.includes(r.ecu_cut_cause)?r.ecu_cut_cause:"GENERAL_CUT"):null,hints};
  }
  if (hints.length) return {state:"HEURISTIC",source:"HEURISTIC",reason:hints.length===1?hints[0]:"AMBIGUOUS_HEURISTICS",hints};
  return {state:"UNKNOWN",source:"NO_CONFIRMED_FLAG",reason:null,hints};
}
export function buildMarkers(rows,limit,maxGap,synthetic) {
  const a=[]; let prior=null,prev=null;
  for (const r of rows) {
    if (prev && r.t-prev.t>maxGap+1e-9 && r.kind==="FRAME" && prior!=="GAP") {
      a.push({t:prev.t,kind:"TIME_GAP",until:r.t,source:"TIME_GAP"}); prior=null;
    }
    if (r.kind==="GAP") {
      if (prior!=="GAP") a.push({t:r.t,kind:"GAP",source:"SAVED_GAP"});
      prior="GAP";
    } else {
      const c=classifyCut(r,limit,synthetic), key=[c.state,c.source,c.reason].join("|");
      if (prior!==key&&c.state!=="UNKNOWN") a.push({t:r.t,kind:c.state,source:c.source,reason:c.reason,hints:c.hints});
      prior=key;
    }
    prev=r;
  }
  return a;
}
function bracket(a,v) {
  if (!finite(v)||v<a[0]||v>a.at(-1)) return null;
  const i=Math.min(a.length-2,upper(a,v,x=>x)-1);
  return [i,(v-a[i])/(a[i+1]-a[i])];
}
export function bilinear(m,rpm,load) {
  const a=bracket(m.rows.values,rpm), b=bracket(m.cols.values,load);
  if (!a||!b) return null;
  const [i,u]=a,[j,v]=b, n=m.cols.values.length, q=m.values;
  return (q[i*n+j]*(1-v)+q[i*n+j+1]*v)*(1-u)+(q[(i+1)*n+j]*(1-v)+q[(i+1)*n+j+1]*v)*u;
}
export function compareBase(r,m,session,bin) {
  if (!r||r.kind!=="FRAME") return {status:"SKIP_GAP"};
  if (r.view==="CALCULATED") return {status:"SKIP_INTERPOLATED"};
  if (!sameProfile(session,bin)) return {status:"SKIP_PROFILE"};
  if (session.load_unit!==m.cols.unit) return {status:"SKIP_UNIT"};
  if (!finite(r[m.channel])) return {status:"SKIP_MISSING_BASE"};
  const expected=bilinear(m,r.rpm,r.load);
  if (expected===null) return {status:"SKIP_DOMAIN"};
  const observed=r[m.channel], delta=observed-expected;
  return {status:m.tolerance===null?"DELTA_ONLY":Math.abs(delta)>m.tolerance+1e-9?"BASE_DIFFERENCE":"BASE_MATCH",
    expected,observed,delta,unit:m.unit};
}
export function validateSession(s) {
  requireValue(s?.schema==="m31-studio-session.v1" && /^[0-9a-f]{24}$/.test(s.session_id) &&
    typeof s.source_sha256==="string"&&shaRe.test(s.source_sha256) && ["SYNTHETIC","SAVED_CSV"].includes(s.kind) &&
    (s.rom_sha256===null||(typeof s.rom_sha256==="string"&&shaRe.test(s.rom_sha256))) &&
    [null,"%","RAW"].includes(s.load_unit) && s.archive_only===true && s.no_ecu_transport===true &&
    s.units&&s.units.load===s.load_unit,"archive session including its source is invalid");
  integer(s.row_count,1,MAX_ROWS,"row count");integer(s.frame_count,1,s.row_count,"frame count");
  number(s.time_start_s,0,86400,"start"); number(s.time_end_s,s.time_start_s,86400,"end"); number(s.max_gap_s,.001,60,"max gap");
  return s;
}
export function validateRows(all,s) {
  requireValue(Array.isArray(all)&&all.length===s.row_count,"incomplete archive length");
  let prev=-1, frames=0;
  for (const r of all) {
    requireValue(r&&finite(r.t)&&prev<r.t&&[ "FRAME","GAP"].includes(r.kind),"invalid archive row/order");
    requireValue(FIELDS.every(k=>r[k]===null||(r.kind==="FRAME"&&finite(r[k])&&Math.abs(r[k])<=1e8)),"archive values invalid");
    requireValue(r.ecu_cut_flag===null||(r.kind==="FRAME"&&[0,1].includes(r.ecu_cut_flag)),"archive flag invalid");
    requireValue(r.ecu_cut_cause===null||(r.ecu_cut_flag===1&&CAUSES.includes(r.ecu_cut_cause)),"archive cause invalid");
    prev=r.t; if(r.kind==="FRAME") frames++;
  }
  requireValue(all[0].t===s.time_start_s&&prev===s.time_end_s&&frames===s.frame_count,"archive envelope mismatch");
  return all;
}
function validateReport(a) {
  requireValue(a&&typeof a.same_profile==="boolean"&&Array.isArray(a.markers)&&Array.isArray(a.base_differences_first_500),"invalid analysis");
  return a;
}
function validateServerBin(b) {
  requireValue(b&&["NO_BIN","RAW_ONLY_UNKNOWN_SCHEMA","SCHEMA_REJECTED","SCHEMA_VERIFIED"].includes(b.status)&&Array.isArray(b.maps)
    &&b.maps.length<=8, "invalid BIN metadata");
  requireValue(b.status==="SCHEMA_VERIFIED"||b.maps.length===0,"map data supplied without a valid schema");
  requireValue(b.identity===null ? b.status==="NO_BIN" : typeof b.identity?.sha256==="string"&&shaRe.test(b.identity.sha256)
    &&Number.isSafeInteger(b.identity.bytes)&&b.identity.bytes>0&&b.identity.bytes<=BIN_MAX
    &&Number.isSafeInteger(b.identity.preview_bytes)&&b.identity.preview_bytes===Math.min(PREVIEW_BYTES,b.identity.bytes)
    &&typeof b.identity.hex_preview==="string"&&b.identity.hex_preview.length===3*b.identity.preview_bytes-1
    &&/^[0-9A-F]{2}( [0-9A-F]{2})*$/.test(b.identity.hex_preview),"invalid BIN identity");
  return b;
}
export function makeArchiveAssembler(expected) {
  const wanted=validateSession(expected);
  let stage=0, rows=[], bin, analysis, poisoned=false;
  const read=(m)=>{
    requireValue(m&&typeof m.type==="string"&&stage<5,"unexpected WS message");
    if (stage===0) {
      requireValue(m.type==="session","first WS event must be session");
      const s=validateSession(m.session);
      for (const k of ["session_id","source_sha256","rom_sha256","kind","load_unit","row_count","frame_count","time_start_s","time_end_s","max_gap_s"]) {
        requireValue(s[k]===wanted[k],"different WS archive");
      }
      stage=1; return;
    }
    requireValue(m.session_id===wanted.session_id,"mixed WS session");
    if (stage===1&&m.type==="rows") {
      requireValue(Number.isSafeInteger(m.start)&&m.start===rows.length&&Array.isArray(m.rows)&&m.rows.length>0&&m.rows.length<=128&&
        rows.length+m.rows.length<=wanted.row_count,"missing/duplicated/reordered WS rows");
      rows.push(...m.rows); return;
    }
    if (stage===1&&m.type==="verification") {
      validateRows(rows,wanted);requireValue(m.runtime==="NOT_RUN","unexpected runtime claim");
      bin=validateServerBin(m.bin);stage=2;return;
    }
    if (stage===2&&m.type==="analysis") { analysis=validateReport(m.analysis); stage=3;return; }
    if (stage===3&&m.type==="end") { requireValue(m.row_count===rows.length,"invalid end count"); stage=5;return; }
    throw new Error("out-of-order WS message");
  };
  return {
    accept(m) { requireValue(!poisoned,"archive assembler aborted");try { read(m); } catch(e) { poisoned=true; throw e; } },
    finish(closeCode) {
      requireValue(!poisoned&&stage===5&&closeCode===1000,"WS ended without a complete archive");
      return {session:wanted,rows,bin,analysis};
    }
  };
}
const fetchJson=async(url)=>{
  const res=await fetch(url,{cache:"no-store",credentials:"same-origin"});
  requireValue(res.ok&&res.headers.get("content-type")?.startsWith("application/json"),"HTTP archive data unavailable");
  return res.json();
};
function fetchWS(expected,host) {
  return new Promise((resolve,reject)=>{
    const acc=makeArchiveAssembler(expected);
    const ws=new WebSocket("ws://"+host+"/ws/archive");
    const timeout=setTimeout(()=>fail(new Error("WS timed out")),7000);
    let done=false;
    function fail(e) {
      if(done)return; done=true;clearTimeout(timeout);
      if(ws.readyState<=1) ws.close();
      reject(e);
    }
    ws.addEventListener("message",event=>{try{acc.accept(JSON.parse(event.data));}catch(e){fail(e);}});
    ws.addEventListener("error",()=>fail(new Error("WS connection error")));
    ws.addEventListener("close",event=>{
      if(done)return;
      try{const bundle=acc.finish(event.code);done=true;clearTimeout(timeout);resolve(bundle);}catch(e){fail(e);}
    });
  });
}
export async function loadArchive() {
  const session=validateSession(await fetchJson("/api/session"));
  try {
    const already=await fetchWS(session,globalThis.location.host);
    return {...already,route:"WS"};
  } catch (_) {
    const [tel,v,a]=await Promise.all(["/api/telemetry","/api/verification","/api/anomalies"].map(fetchJson));
    requireValue([tel,v,a].every(x=>x.session_id===session.session_id)&&v.runtime==="NOT_RUN","HTTP mixes different archives");
    return {session,rows:validateRows(tel.rows,session),bin:validateServerBin(v.bin),analysis:validateReport(a),route:"HTTP"};
  }
}

const fmt=n=>finite(n)?Number(n.toFixed(3)).toLocaleString("ru",{maximumFractionDigits:3}):"—";
const RGB={blue:"#2F80ED",green:"#27AE60",red:"#EB5757",fg:"#D2DEEB",muted:"#A9B8C6",line:"#39434F",fill:"#151A20"};
const SOURCES={SYNTHETIC_FLAG:"учебный флаг",ECU_FLAG_REPORTED:"флаг, записанный в исходном CSV",HEURISTIC:"эвристика, не признак из ЭБУ",
  GAP_OR_NO_FRAME:"пропуск или нет данных",NO_CONFIRMED_FLAG:"достоверного признака нет",INTERPOLATED_NO_FLAG:"между кадрами флаг неизвестен"};
const cmpWords={SKIP_GAP:"нет кадра",SKIP_INTERPOLATED:"только на сохранённой точке",SKIP_PROFILE:"нет совпадения SHA профиля и архива",
  SKIP_UNIT:"единицы нагрузки не совпадают",SKIP_MISSING_BASE:"одноимённый базовый канал отсутствует",
  SKIP_DOMAIN:"за границами карты или ось неизвестна",BASE_DIFFERENCE:"различие базовых значений, не неисправность",
  DELTA_ONLY:"порог различия не задан",BASE_MATCH:"в пределах порога схемы"};
function mount(d) {
  const $=id=>d.getElementById(id), write=(id,s)=>{$(id).textContent=s;};
  const metricRefs=new Map();
  for(const k of FIELDS){
    const tile=d.createElement("article"), label=d.createElement("small"), value=d.createElement("strong");
    label.textContent=labels[k]; value.textContent="UNKNOWN"; tile.append(label,value); $("metrics").append(tile); metricRefs.set(k,value);
    const opt=d.createElement("option");opt.value=k;opt.textContent=labels[k];$("channel").append(opt);
  }
  let archive=null, image=null, t=0, play=false, last=null, animation=0, speed=1, revision=0, map=null, scopeLayer=null;
  let activeLimit=null, markerSet=[];
  const redc=e=>WORDS[e.reason]||"";
  function seek(n){
    if(!archive) return;
    t=Math.max(archive.session.time_start_s,Math.min(archive.session.time_end_s,n));
    $("seek").value=String(t);paint();
  }
  function setPlay(v){
    if(!archive)return;
    if(animation)globalThis.cancelAnimationFrame(animation);
    animation=0; play=v; last=null;
    $("play").setAttribute("aria-pressed",String(play));
    write("play",play?"Пауза":"Воспроизвести");
    if(play)animation=globalThis.requestAnimationFrame(step);
  }
  function step(now){
    animation=0;
    if(!play)return;
    if(last!==null)seek(t+Math.min((now-last)/1000,.25)*speed);
    last=now;
    if(t>=archive.session.time_end_s){setPlay(false);return;}
    animation=globalThis.requestAnimationFrame(step);
  }
  function dimensions(c){
    const ratio=Math.min(2,globalThis.devicePixelRatio||1);
    const cw=Math.round(c.clientWidth*ratio),ch=Math.round(c.clientHeight*ratio);
    if(cw>=120&&ch>=120&&(c.width!==cw||c.height!==ch)){c.width=cw;c.height=ch;}
    return {w:c.width,h:c.height,ratio};
  }
  function chart(r){
    const c=$("scope"), ctx=c.getContext("2d");
    if(!ctx||!archive)return;
    const {w,h,ratio}=dimensions(c), k=$("channel").value, {rows,session:s}=archive;
    const x0=58*ratio,x1=w-14*ratio,y0=21*ratio,y1=h-34*ratio;
    const timeX=q=>s.time_start_s===s.time_end_s?(x0+x1)/2:x0+(q-s.time_start_s)/(s.time_end_s-s.time_start_s)*(x1-x0);
    if(!scopeLayer||scopeLayer.k!==k||scopeLayer.c.width!==w||scopeLayer.c.height!==h) {
      const layer=d.createElement("canvas");layer.width=w;layer.height=h;
      const b=layer.getContext("2d");
      if(!b)return;
      b.fillStyle=RGB.fill;b.fillRect(0,0,w,h);
      b.font=(12*ratio)+"px ui-monospace,monospace";b.fillStyle=RGB.fg;
      b.fillText(labels[k]+" · "+(s.units[k]||"единицы неизвестны"),x0,15*ratio);
      const usable=rows.filter(x=>x.kind==="FRAME"&&finite(x[k])).map(x=>x[k]);
      let lo=0,hi=1;
      if(usable.length){
        lo=Math.min(...usable);hi=Math.max(...usable);const pad=hi===lo?Math.max(Math.abs(lo)*.04,1):((hi-lo)*.04);
        lo-=pad;hi+=pad;
      }
      const y=v=>y1-(v-lo)/(hi-lo)*(y1-y0);
      for(let j=0;j<=4;j++){
        const yy=y1-(y1-y0)*j/4;b.strokeStyle=RGB.line;b.beginPath();b.moveTo(x0,yy);b.lineTo(x1,yy);b.stroke();
        b.fillStyle=RGB.muted;b.fillText(fmt(lo+(hi-lo)*j/4),4*ratio,yy+4*ratio);
      }
      b.fillStyle=RGB.muted;b.fillText(fmt(s.time_start_s)+" с",x0,h-9*ratio);
      b.textAlign="right";b.fillText(fmt(s.time_end_s)+" с",x1,h-9*ratio);b.textAlign="left";
      let prev=null;b.strokeStyle=RGB.blue;b.lineWidth=1.5*ratio;b.beginPath();
      for(const z of rows){
        if(z.kind!=="FRAME"||!finite(z[k])){prev=null;continue;}
        const xx=timeX(z.t), yy=y(z[k]);
        if(prev&&z.t-prev.t<=s.max_gap_s+1e-9)b.lineTo(xx,yy);else b.moveTo(xx,yy);
        prev=z;
      }
      b.stroke();
      if(usable.length<=1&&usable.length){const z=rows.find(a=>a.kind==="FRAME"&&finite(a[k]));b.fillStyle=RGB.blue;
        b.beginPath();b.arc(timeX(z.t),y(z[k]),3*ratio,0,Math.PI*2);b.fill();}
      if(!usable.length){b.fillStyle=RGB.muted;b.fillText("UNKNOWN · нет канала в архиве",x0+8*ratio,(y1+y0)/2);}
      scopeLayer={k,c:layer,y};
    }
    ctx.clearRect(0,0,w,h);ctx.drawImage(scopeLayer.c,0,0);
    const xx=timeX(t);
    ctx.strokeStyle=RGB.fg;ctx.lineWidth=ratio;ctx.beginPath();ctx.moveTo(xx,y0);ctx.lineTo(xx,y1);ctx.stroke();
    if(finite(r[k])){ctx.fillStyle=r.view==="SAVED"?RGB.green:RGB.fg;ctx.beginPath();ctx.arc(xx,scopeLayer.y(r[k]),3*ratio,0,2*Math.PI);ctx.fill();}
  }
  function drawMap(r){
    const c=$("heatmap"),ctx=c.getContext("2d");
    if(!ctx)return;
    const {w,h,ratio}=dimensions(c);
    ctx.fillStyle=RGB.fill;ctx.fillRect(0,0,w,h);
    ctx.fillStyle=RGB.fg;ctx.font=(12*ratio)+"px ui-monospace,monospace";
    if(!map){ctx.fillText("UNKNOWN · нет проверенной схемы карты",14*ratio,30*ratio);return;}
    const m=map, a=m.rows.values,b=m.cols.values;
    const x=59*ratio,y=31*ratio,gx=(w-x-12*ratio)/b.length,gy=(h-y-41*ratio)/a.length;
    const lo=Math.min(...m.values),hi=Math.max(...m.values);
    ctx.fillText(m.id+" · "+m.unit+" · ось нагрузки "+m.cols.unit,11*ratio,18*ratio);
    for(let i=0;i<a.length;i++){
      const yy=y+(a.length-1-i)*gy;
      if(a.length<=12 || i%Math.ceil(a.length/8)===0||i===a.length-1){ctx.fillStyle=RGB.muted;ctx.fillText(fmt(a[i]),6*ratio,yy+Math.min(gy*.65,16*ratio));}
      for(let j=0;j<b.length;j++){
        const xx=x+j*gx,v=m.values[i*b.length+j];
        const mix=hi===lo?.5:(v-lo)/(hi-lo);
        ctx.fillStyle="rgb("+Math.round(35+177*mix)+","+Math.round(104-25*mix)+","+Math.round(184-120*mix)+")";
        ctx.fillRect(xx,yy,Math.max(1,gx-ratio),Math.max(1,gy-ratio));
        if(gx>53*ratio&&gy>17*ratio){ctx.fillStyle="#FFFFFF";ctx.fillText(fmt(v),xx+3*ratio,yy+Math.min(gy*.65,14*ratio));}
      }
    }
    b.forEach((v,i)=>{if(b.length<=8||i%Math.ceil(b.length/8)===0||i===b.length-1){
      ctx.save();ctx.fillStyle=RGB.muted;ctx.translate(x+i*gx+2*ratio,h-22*ratio);ctx.fillText(fmt(v),0,0,Math.max(9*ratio,gx-1));ctx.restore();}});
    const s=archive?.session;
    const ar=bracket(a,r?.rpm),bc=bracket(b,r?.load);
    if(s&&ar&&bc&&sameProfile(s,image)&&s.load_unit===m.cols.unit&&r.kind==="FRAME"){
      const px=x+(bc[0]+bc[1]+.5)*gx,py=y+(a.length-1-ar[0]-ar[1]+.5)*gy;
      ctx.lineWidth=2.2*ratio;ctx.strokeStyle="#111317";ctx.beginPath();ctx.arc(px,py,6*ratio,0,2*Math.PI);ctx.stroke();
      ctx.lineWidth=1.4*ratio;ctx.strokeStyle="#F5F8FA";ctx.beginPath();ctx.arc(px,py,5*ratio,0,2*Math.PI);ctx.stroke();
    }
  }
  function paint(){
    if(!archive){drawMap(null);return;}
    const s=archive.session, r=interpolateAt(archive.rows,t,s.max_gap_s);
    const f=classifyCut(r,activeLimit,s.kind==="SYNTHETIC");
    $("cutBadge").dataset.state=f.state;
    write("cutBadge",f.state==="ACTIVE"?"ОТСЕЧКА · "+(redc(f)||"АКТИВНА"):f.state==="CLEAR"?"ФЛАГ · НЕАКТИВЕН":f.state==="HEURISTIC"?"ЭВРИСТИКА · "+redc(f):"UNKNOWN");
    write("cutOrigin",(SOURCES[f.source]||f.source)+(activeLimit?" · порог "+fmt(activeLimit.rpm)+" RPM · "+(s.kind==="SYNTHETIC"?"синтетика":"SHA-схема"):" · порог RPM не задан"));
    for(const k of FIELDS)metricRefs.get(k).textContent=finite(r[k])?(fmt(r[k])+(s.units[k]?" "+s.units[k]:"")):"UNKNOWN";
    write("clock",fmt(t)+" с · "+(r.view==="SAVED"?"сохранённый кадр":r.view==="CALCULATED"?"между кадрами · расчёт":"UNKNOWN"));
    $("prev").disabled=t<=s.time_start_s;$("next").disabled=t>=s.time_end_s;
    chart(r);drawMap(r);
    if(map){
      write("mapNote","Точка на карте расчётная по осям, а не чтение ячейки ЭБУ. Сравнение только с базовым каналом и тем же ROM.");
      const c=compareBase(r,map,s,image);
      write("comparison",finite(c.delta)?(map.channel+": лог "+fmt(c.observed)+" / карта "+fmt(c.expected)+" "+c.unit+" · Δ "+fmt(c.delta)+" · "+cmpWords[c.status]):
        "Без сравнения: "+(cmpWords[c.status]||c.status));
    }else{write("mapNote","Без подходящей SHA-схемы карты не декодируются.");write("comparison","—");}
  }
  function renderMarkers(){
    if(!archive)return;
    const s=archive.session;
    activeLimit=effectiveLimit(s,image);
    markerSet=buildMarkers(archive.rows,activeLimit,s.max_gap_s,s.kind==="SYNTHETIC");
    $("markers").replaceChildren(); const span=s.time_end_s-s.time_start_s;
    // Large logs keep the full marker list in /api/anomalies. The strip is a sampled guide.
    const factor=Math.max(1,Math.ceil(markerSet.length/180));
    for(const [i,m] of markerSet.entries()){
      if(factor>1&&i%factor!==0&&i!==markerSet.length-1)continue;
      const dest=m.kind==="TIME_GAP"?(m.t+m.until)/2:m.t;
      const b=d.createElement("button");b.type="button";b.dataset.kind=m.kind;
      b.style.left=(span?100*(dest-s.time_start_s)/span:50)+"%";
      b.title=fmt(dest)+" с · "+(WORDS[m.kind]||m.kind)+" "+redc(m);
      b.setAttribute("aria-label",b.title);b.addEventListener("click",()=>{setPlay(false);seek(dest);});
      $("markers").append(b);
    }
    write("timelineNote",markerSet.length+" событий: флаг, эвристика, пропуск. "+
      (factor>1?"На полосе прорежены; курсор доступен на всём интервале.":"Нажмите маркер, чтобы перейти к событию."));
  }
  function setImage(v,localName=""){
    image=v;
    $("mapSelect").replaceChildren();
    for(const m of v?.maps||[]){const o=d.createElement("option");o.value=m.id;o.textContent=m.id+" · "+m.unit;$("mapSelect").append(o);}
    map=v?.maps?.[0]||null;$("mapSelect").disabled=!map;
    const r=v?.identity;
    write("binIdentity",r?r.bytes+" Б · SHA-256 "+r.sha256:"—");
    write("binPreview",r?(r.preview_bytes+" / "+r.bytes+" Б\n"+r.hex_preview):"—");
    const src=v?.source==="SYNTHETIC_BYTES_NOT_FIRMWARE"?"Синтетические байты, не прошивка":v?.source==="LOCAL_BROWSER_FILE"?
      ("Локальный файл, не передан серверу"+(localName?": "+localName:"")):v?.source==="LOCAL_CLI_FILE"?"Локальный файл CLI":"BIN не выбран";
    const states={SCHEMA_VERIFIED:"Схема прошла валидацию данных (запуск не проверялся)",SCHEMA_REJECTED:"Схема отклонена",
      RAW_ONLY_UNKNOWN_SCHEMA:"Неизвестный профиль · только SHA/HEX",NO_BIN:"Только телеметрия"};
    write("binNotice",src+" · "+(states[v?.status]||"UNKNOWN")+(v?.status==="SCHEMA_REJECTED"?" · "+v.verification_reason:""));
    renderMarkers();paint();
  }
  async function localFiles() {
    const rev=++revision,file=$("binFile").files[0],sfile=$("schemaFile").files[0];
    if(!file){setImage(archive?.bin);if(sfile)write("binNotice","Выберите BIN для этой схемы. Карты этой схемы не использованы.");return;}
    setImage(null);write("binNotice","Чтение локального BIN…");
    try{
      requireValue(file.size>0&&file.size<=BIN_MAX,"BIN: нужен обычный файл от 1 байта до 2 МиБ.");
      let spec=null, issue=null;
      if(sfile) {
        try{requireValue(sfile.size>0&&sfile.size<=SCHEMA_MAX,"Схема: нужен JSON до 64 КиБ.");
          spec=decodeSchemaText(new Uint8Array(await sfile.arrayBuffer()));}catch(e){issue=e.message;}
      }
      const found=await inspectBin(new Uint8Array(await file.arrayBuffer()),spec,issue);
      if(revision===rev)setImage(found,file.name);
    }catch(e){if(revision===rev){setImage(null);write("binNotice",e.message);}}
  }
  $("binFile").addEventListener("change",localFiles);
  $("schemaFile").addEventListener("change",localFiles);
  $("useServer").addEventListener("click",()=>{revision++;$("binFile").value="";$("schemaFile").value="";setImage(archive?.bin);});
  $("mapSelect").addEventListener("change",()=>{map=image?.maps.find(m=>m.id===$("mapSelect").value)||null;paint();});
  $("channel").addEventListener("change",paint);
  $("seek").addEventListener("input",()=>{setPlay(false);seek(Number($("seek").value));});
  $("speed").addEventListener("change",()=>{const v=Number($("speed").value);if([.25,.5,1,1.5,2].includes(v))speed=v;});
  $("play").addEventListener("click",()=>{
    if(!play&&t>=archive.session.time_end_s)seek(archive.session.time_start_s);
    setPlay(!play);
  });
  for (const [id,dir] of [["prev",-1],["next",1]]) $(""+id).addEventListener("click",()=>{
    if(archive){setPlay(false);seek(archive.rows[nextSavedIndex(archive.rows,t,dir)].t);}
  });
  if(typeof globalThis.ResizeObserver!=="undefined"){
    const ro=new globalThis.ResizeObserver(()=>{if(archive)paint();});ro.observe($("scope"));ro.observe($("heatmap"));
  }
  loadArchive().then(result=>{
    archive=result; const s=result.session;
    $("transport").dataset.state="READY";
    write("transport",(s.kind==="SYNTHETIC"?"СИНТЕТИКА":"СОХРАНЁННЫЙ CSV")+" · локальный "+result.route+" · не Live");
    write("sourceLabel",s.frame_count+" кадров / "+s.row_count+" записей · источник "+s.source_sha256.slice(0,12)+"… · "+(s.rom_sha256?"ROM "+s.rom_sha256.slice(0,12)+"…":"ROM не привязан"));
    t=s.time_start_s;$("seek").min=String(t);$("seek").max=String(s.time_end_s);$("seek").value=String(t);
    $("seek").disabled=t===s.time_end_s;$("play").disabled=t===s.time_end_s;
    if(revision===0)setImage(result.bin); else {renderMarkers();paint();}
  }).catch(e=>{
    $("transport").dataset.state="UNKNOWN";write("transport","UNKNOWN · архив не загружен");
    write("sourceLabel","Не получен целый локальный архив. "+String(e.message).slice(0,140));
    write("cutOrigin","Нет кадров; значения не подставляются.");
  });
}
if (typeof document!=="undefined") mount(document);
