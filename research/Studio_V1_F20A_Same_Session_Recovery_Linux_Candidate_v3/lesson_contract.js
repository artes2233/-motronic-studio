'use strict';
// Fixed F22C lesson protocol. These archived-source pins are compiled into START_RU.
const F20ALessonContract = (() => {
  const P = __COMPILED_F20A_PINS__;
  const PROFILE='B25_7951_F20A_CALL33_VM_ONLY', MODE='FRESH_F20A_VM_LESSON';
  const ARCHIVE='ARCHIVED_F20A_QUALIFICATION_CONTROL';
  const REC='motronic405-f20a-lesson-receipt.v1';
  const ROOT='/api/mvp03/f20a-lesson/';
  const IDs=['job_id','run_id','launcher_nonce'];
  const RECEIPT=['schema','mode','profile',...IDs,'request_nonce','manifest_sha256','graph_sha256','export_sha256'];
  const SERIES=['cell','q8','4663','44cc','fallback','r8c'];
  const FIXED=Object.freeze({schema:'motronic405-f20a-lesson-request.v1',profile:PROFILE,map_id:'F20A',
                             row_index:2,column_index:3,expected_old_raw:85,new_raw:86});
  const shaMatch=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
  const count=x=>Number.isSafeInteger(x)&&x>=0;
  const need=(x,msg)=>{if(!x)throw Error(msg);};
  function canonical(v){
    return Array.isArray(v)?'['+v.map(canonical).join(',')+']':v&&typeof v==='object'?
      '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
  }
  const same=(a,b,fields)=>!!a&&!!b&&fields.every(k=>Object.hasOwn(a,k)&&a[k]===b[k]);
  const take=(x,fields)=>Object.fromEntries(fields.map(k=>[k,x[k]]));
  const id=(x)=>take(x,IDs);
  const exactIDs=(o)=>!!o&&/^f20ajob-[a-f0-9]{32}$/.test(o.job_id||'')&&
    /^f20arun-[a-f0-9]{32}$/.test(o.run_id||'')&&/^[a-f0-9]{48}$/.test(o.launcher_nonce||'');
  const receiptShape=(x,nonce)=>exactIDs(x)&&x.schema===REC&&x.mode===MODE&&x.profile===PROFILE&&
    x.request_nonce===nonce&&['manifest_sha256','graph_sha256','export_sha256'].every(k=>shaMatch(x[k]));
  function request(nonce){
    need(/^[a-f0-9]{32}$/.test(nonce||''),'Неверный одноразовый идентификатор.');
    return {...FIXED,request_nonce:nonce};
  }
  const validateExactResult=(r,target)=>{
    need(r&&r.call_id===target.call&&r.cd===45&&r.cb===35&&
     r.observed_raw_q8===target.q&&r.observed_raw_4663===target.byte&&
     (target.fb===null||r.observed_raw_44cc===target.fb),
     'Не подтверждён точный результат выбранного опыта.');
  };
  async function acceptReceipt(o, req, sha, parse){
    need(receiptShape(o,req.request_nonce)&&typeof o.manifest_canonical==='string'&&
     o.manifest_canonical.length<=128*1024&&await sha(o.manifest_canonical)===o.manifest_sha256,
     'Квитанция нового урока не совпадает с запросом.');
    const m=parse(o.manifest_canonical);
    need(m.schema==='motronic405-f20a-lesson-manifest.v1'&&same(m,o,[...IDs,'mode','profile'])&&
     o.scope==='ONE_STAGED_PRIVATE_VM_CELL; NO_ECU; NEVER_EXPORT_ROM'&&
     canonical(m)===canonical(o.manifest)&&canonical(m.request)===canonical(req)&&
     await sha(canonical(req)+'\n')===m.request_sha256&&same(m.pins,P.manifestPins,Object.keys(P.manifestPins)),
     'Чужой манифест, сценарий или профиль.');
    need(m.physical_measurement===false&&m.transport==='NONE'&&m.one_cell_temporarily_changed===true&&
     m.original_files_verified_unchanged_after===true&&m.export_contains_rom===false&&m.whole_state_rollback===false&&
     m.control_origin===ARCHIVE&&m.native_post_restore_rom_check==='PASS',
     'Не подтверждены ограничения опыта.');
    const graphFile=m.files?.['graph.json'], t=m.terminal;
    need(graphFile&&graphFile.sha256===o.graph_sha256&&count(graphFile.bytes)&&graphFile.bytes>0&&graphFile.bytes<=128*1024&&
     t?.input_events===3542&&t.map_calls===98&&t.stock_ROM_check==='PASS'&&count(t.observer_events)&&
     count(t.requested_tick)&&count(t.terminal_tick)&&count(t.overshoot_ticks)&&
     t.requested_tick===8164539&&t.terminal_tick-t.requested_tick===t.overshoot_ticks,
     'Не подтверждены график, счётчики или восстановленный ROM.');
    validateExactResult(m.comparison_target,{call:33,q:22688,byte:88,fb:519});
    validateExactResult(m.matched_input_after_restore,{call:35,q:22456,byte:87,fb:null});
    return {ids:id(o),receipt:take(o,RECEIPT),manifest:m};
  }
  function source(lane,p,key,m){
    const member={cell:'map_reads.csv',q8:'map_calls.csv','4663':'map_calls.csv','44cc':'map_calls.csv',
                  fallback:'fallback_io.csv',r8c:'adc_ram_access.csv',marks:'vm_transactions.csv'}[key];
    const file='observed/'+member;
    return p.source_member===file &&
      p.source_sha256===(lane.role===ARCHIVE ? P.archiveMembers[member].sha256 : m.files[file].sha256);
  }
  function field(p, name, expect, lane, m){
    const row=p?.native_row;
    need(p&&row&&p.units==='RAW'&&count(p.cycle)&&p.cycle<=lane.terminal_tick&&count(p.raw)&&p.raw===expect.raw&&
     typeof p.pc==='string'&&p.pc===expect.pc&&row.pc?.toUpperCase()===p.pc&&
     Number(row.tick??row.cycle)===p.cycle&&count(p.source_line)&&p.source_line>=2&&shaMatch(p.source_sha256)&&
     source(lane,p,name,m), 'Точка не совпадает с исходным событием.');
    need(p.role===expect.role,'Чужая роль точки.');
    if(expect.cid)need((row.call_id??row.source_call_id)===expect.cid,'Неверный вызов в источнике.');
    if(expect.addr)need((row.cpu_addr??row.address_hex)===expect.addr,'Неверный RAW-адрес точки.');
    if(expect.low){
      const hi=p.partner_native_row, v=expect.v;
      need(hi&&hi.pc===row.pc&&(hi.cpu_addr??hi.address_hex)===expect.high&&
        Number(hi.tick??hi.cycle)===p.cycle&&Number(row[v])+256*Number(hi[v])===p.raw&&
        count(p.partner_source_line)&&p.partner_source_line===p.source_line+1&&p.pair_atomicity==='UNKNOWN'&&
        hi.kind===row.kind&&row.kind===expect.kind,'Неверные байты слова, источник или порядок.');
    }
    if(expect.v&&!expect.low)need(Number(row[expect.v])===p.raw,'RAW не совпадает со строкой.');
    if(expect.delta!==undefined)need(count(p.before_raw)&&p.before_raw===expect.before&&p.after_raw===p.raw&&
      p.rom_delta_bytes===expect.delta&&Number(row.before)===p.before_raw&&Number(row.after)===p.raw&&
      Number(row.rom_delta_bytes)===expect.delta&&row.phase===expect.role&&p.cycle===expect.at,
      'Маркер не доказывает изменение или возврат байта.');
    return p;
  }
  function checkLane(l,m,live){
    need(l&&l.role===(live?MODE:ARCHIVE)&&l.lane_id===(live?m.run_id:P.archiveLane)&&
     l.record_count===2402&&count(l.terminal_tick)&&l.terminal_tick===(live?m.terminal.terminal_tick:P.archiveEnd),
     'Смешаны архивный и новый прогоны.');
    if(!live)need(l.qualification_zip_sha256===P.manifestPins.qualification_zip_sha256&&
      l.qualification_receipt_sha256===P.archiveReceiptSha&&l.qualification_library_id===P.archiveLibrary,
      'Подменён архивный контроль.');
    const k=l.series;
    need(k&&Object.keys(k).length===SERIES.length&&SERIES.every(x=>Array.isArray(k[x]))&&
       k.cell.length===4&&k.q8.length===2&&['4663','44cc','fallback','r8c'].every(x=>k[x].length===1)&&
       Array.isArray(l.markers)&&l.markers.length===(live?2:0),'Неверный состав точек.');
    const expected=live?22688:22456, f=live?519:515, a=live?86:85;
    const c=(pc,raw,cid)=>({pc,raw,cid,role:'NATIVE_READ_F22C',addr:'f22c',v:'raw'});
    const q=(raw,cid,role)=>({pc:'C319',raw,cid,role,v:'q8_8'});
    [c('3703',a,'33'),c('3722',a,'33'),c('3703',85,'35'),c('3722',85,'35')]
      .forEach((x,i)=>field(k.cell[i],'cell',x,l,m));
    field(k.q8[0],'q8',q(expected,'33','F20A_Q8_8'),l,m);
    field(k.q8[1],'q8',q(22456,'35',live?'SAME_INPUT_AFTER_RESTORE':'ARCHIVED_SAME_INPUT_REFERENCE'),l,m);
    field(k['4663'][0],'4663',{pc:'C319',raw:live?88:87,cid:'33',role:'STORE_4663',v:'ram4663'},l,m);
    field(k['44cc'][0],'44cc',{pc:'C356',raw:f,cid:'33',role:'STORE_44CC',v:'ram44cc'},l,m);
    field(k.fallback[0],'fallback',{pc:'E0B6',raw:f,cid:'33',role:'READ_44CC_E0B6',low:true,
      addr:'44cc',high:'44cd',v:'raw',kind:'r'},l,m);
    field(k.r8c[0],'r8c',{pc:'E0C1',raw:f,role:'STORE_R8C_E0C1',low:true,
      addr:'8c',high:'8d',v:'value',kind:'w'},l,m);
    if(live){
      field(l.markers[0],'marks',{pc:'C316',raw:86,role:'APPLY_PRIVATE_VM',cid:'33',addr:'f22c',
        before:85,delta:1,at:2907092},l,m);
      field(l.markers[1],'marks',{pc:'C31E',raw:85,role:'RESTORE_PRIVATE_VM',cid:'33',addr:'f22c',
        before:86,delta:0,at:2908758},l,m);
      need(l.markers[0].cycle<k.cell[0].cycle&&k.cell[1].cycle<k.q8[0].cycle&&
       k.q8[0].cycle<l.markers[1].cycle&&l.markers[1].cycle<k.cell[2].cycle&&
       k.cell[3].cycle<k.q8[1].cycle&&k.q8[1].cycle===m.matched_input_after_restore.store_4663_tick&&
       k.q8[0].cycle===m.comparison_target.store_4663_tick&&
       k['44cc'][0].cycle===m.comparison_target.store_44cc_tick,
       'Не доказан порядок изменения, чтения и восстановления.');
    }
  }
  async function acceptGraph(o,a,sha,parse){
    const bytes=o?.graph_canonical;
    need(same(o,a.receipt,RECEIPT)&&typeof bytes==='string'&&bytes.length<=128*1024&&
     new TextEncoder().encode(bytes).byteLength===a.manifest.files['graph.json'].bytes&&
     await sha(bytes)===a.receipt.graph_sha256,'Ответ графика не принадлежит этому уроку.');
    const g=parse(bytes);
    need(g.schema==='motronic405-f20a-lesson-graph.v1'&&g.profile===PROFILE&&same(g,a.ids,IDs)&&
     g.time_basis==='MODEL_CYCLES'&&g.physical_measurement===false&&g.whole_state_rollback===false&&
     g.plot_policy==='TWO_SEPARATE_RUN_LANES; NO_INTERPOLATION; NO_CROSS_RUN_JOIN'&&
     canonical(g.series_keys)===canonical(SERIES)&&Array.isArray(g.lanes)&&g.lanes.length===2,
     'График не соблюдает область опыта.');
    checkLane(g.lanes[0],a.manifest,false);checkLane(g.lanes[1],a.manifest,true);
    return g;
  }
  return {ROOT,MODE,ARCHIVE,PROFILE,RECEIPT,SERIES,id,request,receiptShape,acceptReceipt,acceptGraph};
})();
if(typeof module==='object'&&module.exports)module.exports=F20ALessonContract;
