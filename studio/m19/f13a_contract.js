'use strict';
// Content proof from sealed M11 baseline/treatment; new execution still separately receipted.
const F13ALessonContract=(()=>{
 const P=__COMPILED_F13A_RUNTIME_PINS__;
 const T=F13ANativeTarget,MODE='FRESH_F13A_VM_LESSON',OLD='ARCHIVED_F13A_QUALIFICATION_CONTROL';
 const ROOT='/api/mvp03/f13a-lesson/',REC='motronic405-f13a-lesson-receipt.v1';
 const IDS=['job_id','run_id','launcher_nonce'];
 const RECEIPT=['schema','mode','recipe_id','profile',...IDS,'request_nonce','manifest_sha256','graph_sha256','export_sha256'];
 const SERIES=['cell','q8','product','published44d4'];
 const FIXED=Object.freeze({schema:'motronic405-f13a-lesson-request.v1',recipe_id:T.recipe,profile:T.profile,
    map_id:'F0FC',row_index:2,column_index:6,expected_old_raw:129,new_raw:130});
 const need=(x,m)=>{if(!x)throw Error(m);};
 const fmt=(v,re)=>typeof v==='string'&&re.test(v);
 const sha64=v=>fmt(v,/^[0-9a-f]{64}$/);
 const same=(a,b,ks)=>!!a&&!!b&&ks.every(k=>Object.hasOwn(a,k)&&a[k]===b[k]);
 const take=(a,ks)=>Object.fromEntries(ks.map(k=>[k,a[k]]));const id=a=>take(a,IDS);
 const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x&&typeof x==='object'?
  '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
 const receiptShape=(o,nonce)=>!!o&&o.schema===REC&&o.mode===MODE&&o.recipe_id===T.recipe&&o.profile===T.profile&&
    o.request_nonce===nonce&&fmt(o.job_id,/^f13ajob-[a-f0-9]{32}$/)&&fmt(o.run_id,/^f13arun-[a-f0-9]{32}$/)&&
    fmt(o.launcher_nonce,/^[a-f0-9]{48}$/)&&[o.manifest_sha256,o.graph_sha256,o.export_sha256].every(sha64);
 function request(nonce){
   need(fmt(nonce,/^[a-f0-9]{32}$/),'F13A: неверный идентификатор запуска.');
   return {...FIXED,request_nonce:nonce};
 }
 async function acceptReceipt(o,req,sha,parse){
   const s=o?.manifest_canonical;
   need(receiptShape(o,req.request_nonce)&&typeof s==='string'&&s.length<=192*1024&&
        await sha(s)===o.manifest_sha256,'F13A: чужая квитанция или неверный nonce.');
   const m=parse(s);
   need(m.schema==='motronic405-f13a-lesson-manifest.v1'&&same(m,o,[...IDS,'mode','recipe_id','profile'])&&
       o.scope===P.scope&&canon(m)===canon(o.manifest)&&canon(m.request)===canon(req)&&
       await sha(canon(req)+'\n')===m.request_sha256&&canon(m.pins)===canon(P.manifest_pins),
       'F13A: не совпали worker, исходное доказательство или манифест.');
   for(const [k,v] of Object.entries(P.scope_flags))
      need(m[k]===v,'F13A: нарушена граница опыта '+k);
   need(m.control_origin===OLD&&canon(m.terminal)===canon(P.terminal)&&
       m.process?.exit===0&&await sha(canon(m.evidence)+'\n')===P.evidence_sha256,
       'F13A: не подтверждены целевой и следующий вызовы.');
   const gf=m.files?.['graph.json'];
   need(gf&&gf.sha256===o.graph_sha256&&Number.isSafeInteger(gf.bytes)&&gf.bytes>0&&gf.bytes<=192*1024,
       'F13A: график не связан с квитанцией.');
   for(const [k,d] of Object.entries(P.treatment_members)){
      need(canon(m.files['observed/'+k])===canon(d),'F13A: источник B не совпал с квалифицированным нативным наблюдением.');
   }
   return {ids:id(o),receipt:take(o,RECEIPT),manifest:m};
 }
 function lane(l,b,a){
   need(l&&l.role===(b?MODE:OLD)&&l.fresh_run===b&&l.lane_id===(b?a.ids.run_id:P.archived_lane)&&
      l.terminal_tick===18470020&&l.record_count===1562&&l.next_record_count===923&&
      Array.isArray(l.markers)&&l.markers.length===(b?2:0)&&
      SERIES.every(k=>Array.isArray(l.series?.[k])&&l.series[k].length===2),
      'F13A: смешаны полосы/вызовы.');
   if(!b)need(l.qualification_zip_sha256===P.qualification_zip_sha256&&
      l.qualification_receipt_sha256===P.qualification_receipt_sha256&&
      l.qualification_library_id===P.qualification_library_id,'F13A: другой архивный A.');
   const x=l.series,v=b?T.target.treatedB:T.target.archivedA;
   for(let i=0;i<2;i++){
      const p=x.cell[i],e=T.target.reads[i];
      need(p.call_id===132&&p.axis_d2===97&&p.pc===e.pc&&p.cycle===e.t&&p.raw===v.raw&&
          p.native_row.cpu_addr==='f13a'&&Number(p.native_row.seq)===e.seq&&
          (!!p.view_read_source)===b,'F13A: другой логический адрес или отдельная загрузка.');
   }
   for(const [k,target,next] of [['q8',v.q8,T.next.q8],['product',v.product,T.next.product],
          ['published44d4',v.word44d4,T.next.word44d4]]){
      need(x[k][0].raw===target&&x[k][0].call_id===132&&x[k][0].axis_d2===97&&
        x[k][1].raw===next&&x[k][1].call_id===133&&x[k][1].axis_d2===12,
        'F13A: подменены ось или разные этапы.');
   }
   need(x.published44d4[1].previous_raw===v.word44d4,'F13A: потеряно прежнее слово при штатной перезаписи.');
   if(b)need(l.markers[0].cycle===T.target.apply_tick&&l.markers[1].cycle===T.target.restore_tick&&
       l.markers[1].pc===T.target.restore_pc&&l.markers[1].cycle<T.target.product_tick,
       'F13A: снятие представления не предшествует результату.');
 }
 async function acceptGraph(o,a,sha,parse){
   const s=o?.graph_canonical;
   need(same(o,a.receipt,RECEIPT)&&typeof s==='string'&&s.length<=192*1024&&
       new TextEncoder().encode(s).byteLength===a.manifest.files['graph.json'].bytes&&
       await sha(s)===a.receipt.graph_sha256,'F13A: график не принадлежит этому запуску.');
   const g=parse(s);
   need(g.schema==='motronic405-f13a-lesson-graph.v1'&&g.profile===T.profile&&g.recipe_id===T.recipe&&same(g,a.ids,IDS)&&
      g.time_basis==='MODEL_CYCLES'&&g.plot_policy==='SEPARATE_RUN_LANES_NO_CROSS_JOIN'&&
      g.physical_measurement===false&&g.whole_state_rollback===false&&g.guest_rom_changed===false&&
      canon(g.series_keys)===canon(SERIES)&&Array.isArray(g.lanes)&&g.lanes.length===2,
      'F13A: неверная область графика.');
   lane(g.lanes[0],false,a);lane(g.lanes[1],true,a);
   // Do not normalize any point, value, role, path or process provenance.
   const scrub={...g,...P.digest_identity,lanes:[g.lanes[0],{...g.lanes[1],lane_id:P.digest_identity.run_id}]};
   need(await sha(canon(scrub)+'\n')===P.graph_payload_sha256,'F13A: точная нативная строка/байтовый источник не совпали.');
   return g;
 }
 return Object.freeze({ROOT,MODE,PROFILE:T.profile,RECIPE:T.recipe,RECEIPT,SERIES,id,request,receiptShape,acceptReceipt,acceptGraph});
})();
