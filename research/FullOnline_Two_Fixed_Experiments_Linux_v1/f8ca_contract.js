'use strict';
// Exact M8 F8CA recipe. Source/pin constants are compiled by the pinned installer.
const F8CALessonContract=(()=>{
 const P=__COMPILED_F8CA_RUNTIME_PINS__;
 const PROFILE='B25_7951_F8CA_CALL3_READ_VIEW_VM_ONLY', RECIPE='F8CA_C9_3_READ_VIEW_V1';
 const MODE='FRESH_F8CA_VM_LESSON', OLD='ARCHIVED_F8CA_QUALIFICATION_CONTROL';
 const ROOT='/api/mvp03/f8ca-lesson/', REC='motronic405-f8ca-lesson-receipt.v1';
 const IDS=['job_id','run_id','launcher_nonce'];
 const RECEIPT=['schema','recipe_id','profile','mode',...IDS,'request_nonce','manifest_sha256','graph_sha256','export_sha256'];
 const SERIES=['cell','q8','filter_input','filter_out'];
 const FIXED=Object.freeze({schema:'motronic405-f8ca-lesson-request.v1',recipe_id:RECIPE,profile:PROFILE,
    map_id:'F8C4',cell_index:0,expected_old_raw:37,new_raw:38});
 const need=(x,e)=>{if(!x)throw Error(e);};
 const s64=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
 const n=x=>Number.isSafeInteger(x)&&x>=0;
 const same=(a,b,keys)=>!!a&&!!b&&keys.every(k=>Object.hasOwn(a,k)&&a[k]===b[k]);
 const take=(a,keys)=>Object.fromEntries(keys.map(k=>[k,a[k]]));
 const id=x=>take(x,IDS);
 const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x&&typeof x==='object'
   ?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
 const shape=(x,p)=>!!x&&typeof x==='string'&&p.test(x);
 const identifiers=x=>!!x&&shape(x.job_id,/^f8cajob-[a-f0-9]{32}$/)&&shape(x.run_id,/^f8carun-[a-f0-9]{32}$/)&&
   shape(x.launcher_nonce,/^[a-f0-9]{48}$/);
 const receiptShape=(o,nonce)=>identifiers(o)&&o.schema===REC&&o.mode===MODE&&o.recipe_id===RECIPE&&
    o.profile===PROFILE&&o.request_nonce===nonce&&['manifest_sha256','graph_sha256','export_sha256'].every(k=>s64(o[k]));
 function request(nonce){
  need(shape(nonce,/^[a-f0-9]{32}$/),'F8CA: неверный nonce.');
  return {...FIXED,request_nonce:nonce};
 }
 const target=[[[37,9472,4178842,6257908],[37,9472,6257908,10395112]],
               [[38,9728,4178842,6313716],[37,9472,6313716,10450702]]];
 const summary=(q,norm,x,y)=>({axis_c9_raw:3,q8_8:q,filter_normalized_q8:norm,filter_in_raw_u32:x,filter_out_raw_u32:y});
 const exactEvidence={
   map_id:'F8C4',cell_index:0,cpu_addr_hex:'F8CA',axis_c9_raw:3,target_call_id:3,old_new_restored_effective_raw:[37,38,37],
   archived_A_target:summary(9472,9600,4178842,6257908),fresh_B_target:summary(9728,9856,4178842,6313716),
   q8_delta:256,filter_out_delta:55808,after_restore_call_id:4,
   archived_A_after_restore_reference:summary(9472,9600,6257908,10395112),
   fresh_B_after_restore:summary(9472,9600,6313716,10450702),retained_filter_history_delta:55590
 };
 async function acceptReceipt(o,req,sha,parse){
  need(receiptShape(o,req.request_nonce)&&typeof o.manifest_canonical==='string'&&
   o.manifest_canonical.length<=192*1024&&await sha(o.manifest_canonical)===o.manifest_sha256,
   'F8CA: квитанция не принадлежит этому запросу.');
  const m=parse(o.manifest_canonical);
  need(m.schema==='motronic405-f8ca-lesson-manifest.v1'&&same(m,o,[...IDS,'mode','profile','recipe_id'])&&
   o.scope==='ONE_FIXED_PRIVATE_DATA_READ_VIEW; NO_ECU; NEVER_EXPORT_ROM'&&
   canon(m)===canon(o.manifest)&&canon(m.request)===canon(req)&&await sha(canon(req)+'\n')===m.request_sha256&&
   canon(m.pins)===canon(P.manifest_pins),'F8CA: профиль, worker или манифест не совпали.');
  need(m.fresh_run===true&&m.worker_executions===1&&m.control_origin===OLD&&
    m.physical_measurement===false&&m.physical_units==='UNKNOWN'&&m.transport==='NONE'&&
    ['guest_rom_changed','guest_mask_changed','export_contains_rom','whole_state_rollback','allowed_device_write',
      'catalog_editable'].every(k=>m[k]===false)&&m.original_files_verified_unchanged_after===true&&
    m.treatment_kind==='ONE_FIXED_PRIVATE_DATA_READ_VIEW'&&m.source_qualification_matched_by_hash_only===true&&
    m.file_roles?.archived_control_exported===false&&m.file_roles?.fresh_native_prefix==='observed/'&&
    m.process?.exit===0,'F8CA: не подтверждена область эксперимента.');
  const t=m.terminal,g=m.files?.['graph.json'];
  need(t?.model_tick===2654328&&t.requested_model_tick===2654321&&t.overshoot===7&&
    t.instruction_steps===201459&&t.input_tape_events_consumed===1346&&
    t.native_csv_row_counts?.['f8c4_access.csv']===919&&m.files['graph.json']?.sha256===o.graph_sha256&&
    g&&n(g.bytes)&&0<g.bytes&&g.bytes<=192*1024&&canon(m.evidence)===canon(exactEvidence),
    'F8CA: контроль/опыт/возврат не подтверждены.');
  for(const k of Object.keys(P.treatment_members)){
    const d=m.files?.['observed/'+k];
    need(canon(d)===canon(P.treatment_members[k]),'F8CA: исходный CSV B отличается от квалификации.');
  }
  return {ids:id(o),receipt:take(o,RECEIPT),manifest:m};
 }
 function boundSource(p,k,live,manifest){
  const name=(live?'observed/':'capture/A/')+k;
  const desc=live?manifest.files[name]:P.archived_members[k];
  return desc&&p.source_member===name&&p.source_sha256===desc.sha256&&n(p.source_line)&&p.source_line>=2;
 }
 function bytes(p,series,live,manifest,c){
  const z=p.native_byte_sources;
  const addresses=series==='q8'?['54','55']:['4526','4527','4528','4529'];
  const pcs={q8:['935e','935e'],filter_input:['9361','9361','9366','9366'],
    filter_out:['9378','9378','937d','937d']}[series];
  need(Array.isArray(z)&&z.length===addresses.length&&p.multi_byte_atomicity==='NOT_CLAIMED',
      'F8CA: неполное доказательство байтов или неподдержанная атомарность.');
  const times=[],by=[];
  let lastSeq=0;
  for(let i=0;i<z.length;i++){
    const w=z[i],r=w?.native_row;
    need(w&&r&&boundSource(w,'f8c4_access.csv',live,manifest)&&w.source_line===1+Number(r.seq)&&
      n(Number(r.seq))&&Number(r.seq)>lastSeq&&Number(r.call_id)===c&&r.cpu_addr===addresses[i]&&r.pc===pcs[i]&&
      r.kind===(series==='filter_input'?'R':'W')&&n(Number(r.effective_raw))&&Number(r.effective_raw)<=255,
      'F8CA: неверная строка байта.');
    lastSeq=Number(r.seq);times.push(Number(r.cycle));by.push(Number(r.effective_raw));
  }
  need(times.every(n)&&times[0]===times[1]&&
    (series==='q8'?times[0]===p.cycle:times[1]<times[2]&&times[2]===times[3]&&
      (series==='filter_input'?times[3]<p.cycle:times[3]===p.cycle))
    &&by.reduce((a,b,i)=>a+b*(256**i),0)===p.raw,'F8CA: порядок или little-endian RAW байты не совпадают.');
 }
 function point(p,key,ix,lane,live,m){
  const c=ix+3, r=p?.native_row, at=key==='cell'?'f8c4_access.csv':'f8c4_phases.csv';
  const role={cell:'NATIVE_CELL_F8CA',q8:'PUBLISH_R54',filter_input:'FILTER_CALL',filter_out:'PUBLISH_FILTER_HIGH'}[key];
  const pc={cell:'36F0',q8:'935E',filter_input:'9375',filter_out:'937D'}[key];
  const desired=target[live?1:0][ix][SERIES.indexOf(key)];
  need(p&&r&&p.units==='RAW'&&p.source_role===lane.role&&p.call_id===c&&Number(r.call_id)===c&&
    p.raw===desired&&p.pc===pc&&r.pc?.toUpperCase()===pc&&p.role===role&&boundSource(p,at,live,m)&&
    n(p.cycle)&&p.cycle<=lane.terminal_tick&&Number(r.tick_before??r.cycle)===p.cycle,
    'F8CA: точка другого опыта или неверного RAW источника.');
  if(key==='cell'){
    need(r.kind==='R'&&r.cpu_addr==='f8ca'&&r.stock_raw==='37'&&Number(r.effective_raw)===p.raw&&
      r.active_view===(live&&c===3?'1':'0')&&Number(r.seq)===(ix?149:104)&&p.source_line===1+Number(r.seq)&&
      p.cycle===(ix?728290:571830),'F8CA: точный адрес, seq или границы представления нарушены.');
   }else{
    need(Number(r[key==='q8'?'r54':'filter_before_or_after'])===p.raw&&r.phase===role&&r.c9==='3',
      'F8CA: фаза/RAW прочтения не совпала.');
    bytes(p,key,live,m,c);
  }
 }
 function marker(p,i,m){
  const r=p?.native_row,role=i?'RESTORE_PRIVATE_DATA_READ_VIEW':'APPLY_PRIVATE_DATA_READ_VIEW';
  const at=i?578348:571280,old=i?38:37,to=i?37:38;
  need(p&&r&&p.source_role===MODE&&p.units==='RAW'&&p.role===role&&p.cycle===at&&p.call_id===3&&
    p.raw===to&&p.before_raw===old&&p.after_raw===to&&p.guest_rom_differences===0&&
    p.effective_view_differences===(i?0:1)&&p.pc===(i?'9361':'935B')&&
    boundSource(p,'f8c4_view.csv',true,m)&&p.source_line===i+2&&
    r.event===role&&r.cpu_addr==='f8ca'&&r.stock_raw==='37'&&r.call_id==='3'&&r.pc.toUpperCase()===p.pc&&
    Number(r.cycle)===at&&Number(r.old_effective)===old&&Number(r.new_effective)===to&&r.guest_rom_differences==='0'&&
    Number(r.effective_view_differences)===p.effective_view_differences,'F8CA: ложный маркер установки или снятия.');
 }
 function lane(l,live,a){
  need(l&&l.role===(live?MODE:OLD)&&l.fresh_run===live&&l.lane_id===(live?a.ids.run_id:P.archived_lane)&&
    l.terminal_tick===2654328&&l.record_count===919,'F8CA: смешаны архивная и свежая полосы.');
  if(!live)need(l.qualification_zip_sha256===P.manifest_pins.qualification_zip_sha256&&
    l.qualification_receipt_sha256===P.manifest_pins.qualification_receipt_sha256&&
    l.qualification_library_id===P.archived_library_id,'F8CA: неверная квалификация A.');
  const keys=Object.keys(l.series||{}).sort();
  need(canon(keys)===canon([...SERIES].sort())&&Array.isArray(l.markers)&&l.markers.length===(live?2:0),
    'F8CA: неверный состав графика.');
  for(const k of SERIES){
    need(Array.isArray(l.series[k])&&l.series[k].length===2,'F8CA: требуется контрольный и последующий вызов.');
    l.series[k].forEach((p,i)=>point(p,k,i,l,live,a.manifest));
  }
  if(live){
    l.markers.forEach((p,i)=>marker(p,i,a.manifest));
    const x=l.series;
    need(l.markers[0].cycle<x.cell[0].cycle&&x.cell[0].cycle<x.q8[0].cycle&&
      x.q8[0].cycle<l.markers[1].cycle&&l.markers[1].cycle<x.filter_input[0].cycle&&
      x.filter_input[0].cycle<x.filter_out[0].cycle&&x.filter_out[0].cycle<x.cell[1].cycle,
      'F8CA: нарушен порядок применения, чтения и снятия.');
  }
 }
 async function acceptGraph(o,a,sha,parse){
  const s=o?.graph_canonical;
  need(same(o,a.receipt,RECEIPT)&&typeof s==='string'&&s.length<=192*1024&&
    new TextEncoder().encode(s).byteLength===a.manifest.files['graph.json'].bytes&&await sha(s)===a.receipt.graph_sha256,
    'F8CA: ответ графика чужого запуска.');
  const g=parse(s);
  need(g.schema==='motronic405-f8ca-lesson-graph.v1'&&g.plot_policy==='SEPARATE_RUN_LANES_NO_CROSS_JOIN'&&
    g.profile===PROFILE&&g.recipe_id===RECIPE&&same(g,a.ids,IDS)&&g.time_basis==='MODEL_CYCLES'&&
    g.physical_measurement===false&&g.whole_state_rollback===false&&g.guest_rom_changed===false&&
    canon(g.series_keys)===canon(SERIES)&&Array.isArray(g.lanes)&&g.lanes.length===2,'F8CA: неверный график.');
  lane(g.lanes[0],false,a);lane(g.lanes[1],true,a);return g;
 }
 return Object.freeze({ROOT,MODE,PROFILE,RECIPE,RECEIPT,SERIES,request,id,receiptShape,acceptReceipt,acceptGraph});
})();
