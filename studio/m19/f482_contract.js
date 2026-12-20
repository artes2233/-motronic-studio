'use strict';
// Fourth fixed model-view recipe in the one existing experiment selector.
const F482LessonContract=(()=>{
 const P=__PINNED_F482_M16_BINDINGS__;
 const PROFILE='B25_7951_F425_F482_CD66_D2_30_PRIVATE_VIEW_ONLY', RECIPE='F425_F482_CD66_D2_30_READ_VIEW_V1';
 const MODE='FRESH_F482_VM_LESSON',OLD='ARCHIVED_F482_QUALIFICATION_CONTROL';
 const ROOT='/api/mvp03/f482-lesson/', REC='motronic405-f482-lesson-receipt.v1';
 const IDS=['job_id','run_id','launcher_nonce'], RECEIPT=['schema','mode','recipe_id','profile',...IDS,
  'request_nonce','manifest_sha256','graph_sha256','export_sha256'];
 const SERIES=['cell','q8','r20','publishedAD','consumedAD'],COUNTS=[3,2,5,2,1];
 const FIXED=Object.freeze({schema:'motronic405-f482-lesson-request.v1',recipe_id:RECIPE,profile:PROFILE,
    map_id:'F425',row_index:5,column_index:1,expected_old_raw:66,new_raw:67});
 const need=(x,e)=>{if(!x)throw Error(e);};
 const pat=(x,p)=>typeof x==='string'&&p.test(x);
 const s64=x=>pat(x,/^[a-f0-9]{64}$/);
 const int=(x,lo,hi)=>Number.isSafeInteger(x)&&lo<=x&&x<=hi;
 const same=(a,b,k)=>!!a&&!!b&&k.every(n=>Object.hasOwn(a,n)&&a[n]===b[n]);
 const pick=(a,k)=>Object.fromEntries(k.map(n=>[n,a[n]]));
 const id=a=>pick(a,IDS);
 const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x&&typeof x==='object'?
   '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
 function receiptShape(o,nonce){
   return !!o&&o.schema===REC&&o.mode===MODE&&o.recipe_id===RECIPE&&o.profile===PROFILE&&
    o.request_nonce===nonce&&pat(o.job_id,/^f482job-[a-f0-9]{32}$/)&&pat(o.run_id,/^f482lessonrun-[a-f0-9]{32}$/)&&
    pat(o.launcher_nonce,/^[a-f0-9]{48}$/)&&[o.manifest_sha256,o.graph_sha256,o.export_sha256].every(s64);
 }
 function request(nonce){
   need(pat(nonce,/^[a-f0-9]{32}$/),'F482: неверный идентификатор запроса.');
   return {...FIXED,request_nonce:nonce};
 }
 async function acceptReceipt(o,req,sha,parse){
   const s=o?.manifest_canonical;
   need(receiptShape(o,req.request_nonce)&&typeof s==='string'&&s.length<=128*1024&&
      await sha(s)===o.manifest_sha256,'F482: чужая квитанция или неверный nonce.');
   const m=parse(s);
   need(m.schema==='motronic405-f482-lesson-manifest.v1'&&same(m,o,[...IDS,'mode','recipe_id','profile'])&&
     o.scope===P.scope&&canon(m)===canon(o.manifest)&&canon(m.request)===canon(req)&&
     await sha(canon(req)+'\n')===m.request_sha256&&canon(m.pins)===canon(P.manifest_pins),
     'F482: не совпали worker, исходный профиль или манифест.');
   for(const [k,v] of Object.entries(P.scope_flags))
     need(m[k]===v,'F482: нарушена граница опыта '+k);
   need(m.control_origin===OLD&&m.file_roles?.archived_control_exported===false&&m.file_roles?.fresh_native_prefix==='observed/'&&
     canon(m.terminal)===canon(P.terminal)&&await sha(canon(m.evidence)+'\n')===P.evidence_sha,
     'F482: подменён нативный эксперимент или последующий штатный вызов.');
   const rec=m.process,body=m.files['graph.json'];
   need(rec&&int(rec.pid,1,Number.MAX_SAFE_INTEGER)&&rec.exit===0&&int(rec.elapsed_monotonic_ns,1,18000000000)&&
     typeof rec.start_utc==='string'&&typeof rec.end_utc==='string'&&Number.isFinite(Date.parse(rec.start_utc))&&
     Date.parse(rec.end_utc)>=Date.parse(rec.start_utc)&&rec.stdout_sha256===m.files['observed/summary.txt']?.sha256&&
     rec.stdout_sha256===m.files['worker.stdout']?.sha256,
     'F482: отсутствует квитанция завершения этого процесса.');
   need(body&&body.sha256===o.graph_sha256&&int(body.bytes,1,256*1024)&&
     canon(Object.keys(m.files).sort())===canon(P.manifest_roles),'F482: нарушен состав источников.');
   for(const [n,v] of Object.entries(P.treatment_members)){
     need(canon(m.files['observed/'+n])===canon(v),'F482: исходный B CSV не совпал с квалификацией.');
   }
   return {ids:id(o),receipt:pick(o,RECEIPT),manifest:m};
 }
 function lane(l,live,a){
   need(l&&l.role===(live?MODE:OLD)&&l.fresh_run===live&&l.lane_id===(live?a.ids.run_id:P.archived_lane)&&
    l.terminal_tick===7200020&&l.record_count===3322&&l.next_record_count===1876&&
    Array.isArray(l.markers)&&l.markers.length===(live?2:0)&&
    SERIES.every((k,i)=>Array.isArray(l.series?.[k])&&l.series[k].length===COUNTS[i]),
    'F482: смешаны архивная и свежая полосы.');
   if(!live)need(same(l,P.archive_header,Object.keys(P.archive_header)),'F482: подменён архивный контроль.');
   const v=l.series;
   need(v.cell[0].pc==='36F0'&&v.cell[0].cycle===5516150&&v.cell[0].call_id===1&&v.cell[0].axis_d2===30&&
     v.cell[0].raw===(live?67:66)&&v.cell[0].native_row.cpu_addr==='f482'&&v.cell[0].native_row.seq==='449'&&
     (live?!!v.cell[0].view_read_source:v.cell[0].view_read_source===null)&&
     v.cell.slice(1).every((x,i)=>x.pc===['3703','3722'][i]&&x.raw===66&&x.call_id===2&&x.axis_d2===38&&
        x.native_row.cpu_addr==='f482'&&x.native_row.seq===['2210','2233'][i]&&x.view_read_source===null),
     'F482: ожидалось одно чтение под представлением и два настоящих поздних чтения RAW66.');
   need(v.q8[0].raw===(live?17501:17314)&&v.q8[1].raw===17314&&v.r20[0].raw===(live?32834:32835)&&
     v.r20[2].previous_raw===(live?32828:32829)&&v.r20[2].raw===3480&&v.publishedAD[0].raw===(live?60:61)&&
     v.consumedAD[0].pc==='E597'&&v.consumedAD[0].raw===v.publishedAD[0].raw&&v.consumedAD[0].branch_effect_observed===false,
     'F482: отличались Q8.8, R20 или конкретный операнд AD; ветвление не утверждается.');
   if(live)need(l.markers[0].role==='APPLY'&&l.markers[1].role==='RESTORE'&&
     l.markers[0].cycle===5516150&&l.markers[1].cycle===5516162&&l.markers[1].cycle<v.q8[0].cycle,
     'F482: источник снятия представления не совпал.');
 }
 async function acceptGraph(o,a,sha,parse){
   const s=o?.graph_canonical;
   need(same(o,a.receipt,RECEIPT)&&typeof s==='string'&&s.length<=256*1024&&
     new TextEncoder().encode(s).byteLength===a.manifest.files['graph.json'].bytes&&await sha(s)===a.receipt.graph_sha256,
     'F482: чужой или переписанный график.');
   const g=parse(s);
   need(g.schema==='motronic405-f482-lesson-graph.v1'&&g.profile===PROFILE&&g.recipe_id===RECIPE&&same(g,a.ids,IDS)&&
     g.time_basis==='MODEL_CYCLES'&&g.plot_policy==='SEPARATE_RUN_LANES_NO_CROSS_JOIN'&&
     g.physical_measurement===false&&g.whole_state_rollback===false&&g.guest_rom_changed===false&&
     g.same_cell_later_stock_reread_observed===true&&g.observed_E597_AF_PSW_or_branch_change===false&&
     canon(g.series_keys)===canon(SERIES)&&Array.isArray(g.lanes)&&g.lanes.length===2,'F482: неверная область графика.');
   lane(g.lanes[0],false,a);lane(g.lanes[1],true,a);
   const bound={...g,...P.digest_ids,lanes:[g.lanes[0],{...g.lanes[1],lane_id:P.digest_ids.run_id}]};
   need(await sha(canon(bound)+'\n')===P.graph_payload_sha256,
     'F482: точная строка/байтовый источник наблюдения не совпали.');
   return g;
 }
 function archive(){
  const a=P.archive_header;
  return ['АРХИВ M14 · сохранённое доказательство, не новый запуск.',
   'F425 #58 · F445 · слот F942 · одна ячейка F482 [5,1] (с нуля).',
   'Цель: CD=66 / D2=30 · вызов 1 · PC 36F0 · seq 449. A: RAW66; квалификационный B: RAW67.',
   'Восстановление в архивном B: t5516162. Поздний вызов 2 D2=38: PC 3703 и 3722 оба читают тот же F482 RAW66.',
   'Q8.8 17314→17501; A386 публикует AD 61→60, E597 читает это значение. Изменения AF, PSW или ветвления в E597 не наблюдалось.',
   'Перезапись R20 позже не является откатом всей VM. Физические единицы UNKNOWN.',
   'Архивный A: '+P.archived_lane+' · сырой ZIP SHA-256 '+a.qualification_raw_capture_sha256,
   'ZIP отчёта M14 SHA-256 '+a.qualification_zip_sha256,
   'Квитанция квалификации SHA-256 '+a.qualification_receipt_sha256].join('\n');
 }
 return Object.freeze({ROOT,MODE,PROFILE,RECIPE,IDS,RECEIPT,SERIES,id,request,receiptShape,acceptReceipt,acceptGraph,archive});
})();

