// Optional bounded pre-run plan in the existing stock controls; no other transport.
const ENGINE='engine_multi', ENGINE_SCHEMA='motronic405-engine-abaplan.v1';
const ENGINE_PROFILE='B25_ADC0_ADC2_RPM_BOUNDED_PRELAUNCH_V1', ENGINE_MEMBER='engine_projection.json';
const ENGINE_KEYS=['adc0_sample_raw10','adc2_sample_raw10','rpm_4472_word_raw'];
const ENGINE_LABELS=['A_INITIAL','B_MIDDLE','A_RETURN'], ENGINE_MODES=[1600,2000,2500];
const ENGINE_NAMES=['ADC0 · RAW10','ADC2 · RAW10','4472 · RAW'];
const engineOn=()=>$('enginePlanEnabled').checked===true;
function engineNonce(){
 return Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
}
function engineInput(id,min,max){
 const s=$(id).value;
 need(/^(0|[1-9]\d{0,7})$/.test(s),'Введите целое число: '+id);
 const v=Number(s);need(v>=min&&v<=max,'Допустимо '+min+'–'+max+': '+id);return v;
}
function engineDraft(nonce){
 const rpm={initial:engineInput('engineRpmA',1600,2500),middle:engineInput('engineRpmB',1600,2500),
            middle_group:engineInput('engineRpmBGroup',8,10),return_group:engineInput('engineRpmReturnGroup',16,22)};
 need(ENGINE_MODES.includes(rpm.initial)&&ENGINE_MODES.includes(rpm.middle)&&rpm.initial!==rpm.middle,
      'Выберите разные модельные настройки RPM из списка.');
 need(rpm.return_group-rpm.middle_group>=8,'Среднее плато RPM должно занимать не менее восьми групп.');
 const adc=k=>({initial_raw10:engineInput('engineAdc'+k+'A',256,511),middle_raw10:engineInput('engineAdc'+k+'B',512,767),
   middle_group:engineInput('engineAdc'+k+'BGroup',rpm.middle_group+1,rpm.return_group-2),
   return_group:engineInput('engineAdc'+k+'ReturnGroup',rpm.return_group+1,33)});
 const adc0=adc(0),adc2=adc(2);
 need(new Set([adc0.middle_group,adc0.return_group,adc2.middle_group,adc2.return_group]).size===4,
      'Выберите четыре разные группы изменений ADC.');
 const cfg={schema:ENGINE_SCHEMA,request_nonce:nonce,rpm,adc0,adc2};
 const settings=[rpm.initial,rpm.middle,rpm.initial], groups=[0,rpm.middle_group,rpm.return_group,36],
   half=settings.map(x=>4000000/x), starts=[120000], step=new Map(), out=['0;BOARD;0;32','0;P23;0;1'];
 for(let i=0;i<3;i++)starts.push(starts[i]+(groups[i+1]-groups[i])*120*half[i]);
 const groupNum=k=>k<groups[1]?0:k<groups[2]?1:2;
 const groupStart=k=>{const i=groupNum(k);return starts[i]+(k-groups[i])*120*half[i];};
 const adcs={0:adc0,2:adc2};
 [adc0.initial_raw10,222,adc2.initial_raw10,444,555,666,777,888].forEach((v,k)=>out.push('0;ADC;'+k+';'+v));
 for(const ch of [0,2]){
  const c=adcs[ch];step.set(c.middle_group,[ch,c.middle_raw10]);step.set(c.return_group,[ch,c.initial_raw10]);
 }
 for(let g=0;g<36;g++){
  const at=groupStart(g), h=half[groupNum(g)], local=[];
  if(step.has(g))out.push([at+113,'ADC',...step.get(g)].join(';'));
  for(let k=1;k<=116;k++)local.push([at+h*k,'HSI',1,k%2]);
  if(g%2)local.push([at+3*h,'P23',0,0],[at+11*h/2,'P23',0,1]);
  local.sort((a,b)=>a[0]-b[0]||(a[1]==='HSI'?-1:1));
  out.push(...local.map(r=>r.join(';')));
 }
 need(out.length===4226&&starts[3]>=7000000&&starts[3]<12000000,'Не удалось проверить модельную ленту.');
 return {cfg,tape:out.join('\n')+'\n',settings,groups,half,starts,horizon:starts[3],
   requested:Object.fromEntries([0,2].map(ch=>[ch,[0,groupStart(adcs[ch].middle_group)+113,groupStart(adcs[ch].return_group)+113]]))};
}
function engineArm(on){
 $('enginePlanEnabled').checked=on;
 $('enginePlanControls').hidden=!on;
 if(on){
  try{
   const d=engineDraft('0'.repeat(32));
   txt('enginePlanPreview','RPM '+d.settings.join(' → ')+' · границы '+d.starts.slice(1,3).join(' / ')+
       ' · конец '+d.horizon+'\nADC0 такты изменения '+d.requested[0].slice(1).join(' / ')+
       ' · ADC2 '+d.requested[2].slice(1).join(' / '));
  }catch(e){txt('enginePlanPreview',e.message);}
 }else txt('enginePlanPreview','');
}
function engineGate(on){
 const opt=$('freshEngineSeries');opt.hidden=opt.disabled=!on;
 $('freshEngineSummary').hidden=!on;$('freshEnginePoint').hidden=true;
 if(!on&&$('freshField').value===ENGINE)$('freshField').value='adc0_sample';
}
function engineAccept(m,obj,d,tapeHash){
 const w=m.native_observations?.combined_engine;
 if(!d){need(w===undefined&&!Object.hasOwn(m.files,ENGINE_MEMBER),'Неожиданный профиль двигателя');return null;}
 const same=(a,b)=>stable(a)===stable(b), p=w?.plan, r=w?.rpm;
 need(w?.schema==='motronic405-engine-native-engine-witness.v1'&&w.profile===ENGINE_PROFILE&&
   w.request_nonce===d.cfg.request_nonce&&eq(w,obj,ids)&&w.scenario_sha256===m.scenario_sha256&&
   w.rom_sha256===m.rom_sha256&&w.mask_sha256===m.mask_sha256&&w.worker_sha256===m.worker_sha256&&
   w.input_tape_sha256===tapeHash&&w.terminal_tick===m.terminal.terminal_tick&&
   w.time_basis==='MODEL_CYCLES'&&w.physical_measurement===false&&w.physical_units==='UNKNOWN'&&w.transport==='NONE'&&
   w.runtime_input_updates===false&&w.arbitrary_device_io===false&&w.phase_lock==='NOT_QUALIFIED'&&w.no_forced_guest_ram===true&&
   w.projection?.member===ENGINE_MEMBER&&SHA.test(w.projection.sha256)&&
   w.projection.sha256===m.files[ENGINE_MEMBER]?.sha256&&w.projection.bytes===m.files[ENGINE_MEMBER]?.bytes&&
   w.projection.bytes>0&&w.projection.bytes<=3145728&&p?.horizon===d.horizon&&m.terminal.requested_horizon===d.horizon&&
   p.tape_rows===4226&&m.terminal.input_events_consumed===4226&&m.terminal.input_tape_rows===4226&&
   same(p.rpm_model_values,d.settings)&&same(p.stage_model_ticks,d.starts)&&same(p.stage_group_starts,d.groups)&&
   same(p.half_periods,d.half)&&p.phase_schedule==='ODD_GLOBAL_GROUP_P23_3_TO_5_5'&&
   r?.plateaus?.length===3&&r?.mixed_sectors?.length===2&&Array.isArray(w.joint)&&w.joint.length===3,
   'План двигателя или отдельная квитанция не совпали.');
 for(const ch of [0,2]){
  const c=d.cfg['adc'+ch], stages=w.adc_stages['adc'+ch];
  need(stages?.length===3&&stages.every((x,i)=>x.input?.phase===ENGINE_LABELS[i]&&x.input.channel===ch&&
    x.input.requested_tick===d.requested[ch][i]&&x.input.raw10===(i===1?c.middle_raw10:c.initial_raw10)&&
    Number.isSafeInteger(x.read_count)&&x.read_count>=2&&x.first_read?.high_read?.value_raw===x.input.raw10>>2),
    'Нет нативного подтверждения обоих шагов ADC'+ch+'.');
 }
 need(r.plateaus.every((x,i)=>x.label===ENGINE_LABELS[i]&&x.model_setting===d.settings[i]&&
      x.period_model_ticks===40*d.half[i]&&x.period_derived_t1_ticks===40*d.half[i]/16&&
      x.raw4472===Math.floor(40000000/x.period_derived_t1_ticks)&&x.native_rows>=8)&&
   w.joint.every((x,i)=>x.phase===ENGINE_LABELS[i]&&x.start_tick<x.end_tick_exclusive&&
      [x.adc0_samples,x.adc2_samples,x.rpm_steady_4472].every(v=>Number.isSafeInteger(v)&&v>=2)),
   'Не подтверждены три совместных плато и нативный 4472.');
 return {proof:w,manifest:m,draft:d,view:null};
}
function engineRowsOK(p,a){
 const e=a.engine,w=e.proof,desc=e.manifest.files;
 const member=(r,which)=>r?.source_member===which&&r.source_member_sha256===desc[which]?.sha256&&
   Number.isSafeInteger(r.source_line)&&r.source_line>=2;
 const life='observed/adc_lifecycle.csv',reads='observed/adc_result_reads.csv',speed='observed/speed.csv';
 const ordered=(rows,useSeq)=>rows.every((p,i)=>Number.isSafeInteger(p.cycles)&&p.cycles>=0&&p.cycles<=a.term.terminal_tick&&
   (i===0||p.cycles>rows[i-1].cycles)&&(useSeq?(Number.isSafeInteger(p.seq)&&p.seq>0&&
   p.seq<=a.term.observer_events&&(i===0||p.seq>rows[i-1].seq)):(i===0||p.source_line>rows[i-1].source_line)));
 need(p?.schema==='motronic405-engine-native-projection.v1'&&eq(p,w,[...ids,'request_nonce','profile','rom_sha256','mask_sha256',
   'worker_sha256','scenario_sha256','input_tape_sha256','terminal_tick','time_basis','physical_units','physical_measurement','transport'])&&
   p.interpolation==='NONE'&&stable(Object.keys(p.series).sort())===stable([...ENGINE_KEYS].sort()),'График относится к другому плану.');
 for(let i=0;i<3;i++){
  const k=ENGINE_KEYS[i],rows=p.series[k];
  need(Array.isArray(rows)&&rows.length===p.row_counts?.[k]&&rows.length>0&&rows.length<=2000&&ordered(rows,i<2),
       'Неверный порядок строк графика.');
  if(i<2){
   const ch=2*i,fold=w.adc_stages['adc'+ch];
   need(rows.every(x=>{
    const st=fold[ENGINE_LABELS.indexOf(x.classification)],z=x.high_read;
    if(!st||!z)return false;
    return member(x,life)&&x.native_kind==='S'&&x.channel===ch&&x.pc_hex===(ch===0?'da4e':'dabe')&&
     x.address_hex===(ch===0?'8':'a')&&x.value_raw===st.input.raw10&&x.plot_raw===x.value_raw&&
     x.input_tape_line===st.input.tape_line&&x.input_requested_tick===st.input.requested_tick&&
     stable(x.apply)===stable(st.apply)&&member(x.busy,life)&&x.busy.native_kind==='B'&&
     member(x.complete,life)&&x.complete.native_kind==='C'&&x.complete.value_raw===(x.value_raw<<6|ch)&&
     member(z,reads)&&z.native_kind==='R'&&z.address_hex==='3'&&z.pc_hex===(ch===0?'dabb':'dae4')&&z.value_raw===x.value_raw>>2&&
     x.apply.seq<x.seq&&x.seq<x.busy.seq&&x.busy.seq<x.complete.seq&&x.complete.seq<z.seq;
   })&&fold.reduce((z,r)=>z+r.read_count,0)===rows.length,'ADC: несогласованные исходная строка, канал или эпоха.');
  }else{
   need(rows.length===w.rpm.e05b_rows&&rows.every((x,i)=>{
    const two=[x.cycles,x.pc_hex,x.value_raw,x.cd_raw,x.timer1_raw,x.timer2_raw];
    return member(x,speed)&&x.pc_hex==='e05b'&&x.address_hex==='4472'&&x.source_seq===null&&
      !Object.hasOwn(x,'seq')&&x.post_instruction_tick===x.cycles+16&&x.plot_raw===x.value_raw&&
      x.source_raw_csv===two.join(';')&&x.latest_hsi?.ordinal===x.timer2_raw&&
      (i===0?x.interval===null&&x.classification==='INITIAL_UNPAIRED':
        x.interval?.previous_speed_source_line===rows[i-1].source_line&&x.interval.expected_4472_raw===x.value_raw&&
        x.classification===(x.latest_hsi.phase===rows[i-1].latest_hsi.phase?'STEADY_'+x.latest_hsi.phase:
         'MIXED_'+rows[i-1].latest_hsi.phase+'_TO_'+x.latest_hsi.phase));
   }),'RPM: неподтверждённый сектор, строка или выдуманный seq.');
  }
 }
 return p;
}
async function enginePlot(a,from,to,turn){
 need(a.engine&&0<=from&&from<=to&&to<=a.term.terminal_tick,'Выберите окно текущего модельного прогона.');
 if(!a.engine.view){
  const q=await json('window',{...a.ids,start:0,end:a.term.terminal_tick,series:ENGINE,limit:2000});
  if(active!==a||winGen!==turn)return;
  const e=a.engine.proof.projection;
  need(eq(q,a.receipt,recKeys)&&q.projection_sha256===e.sha256&&typeof q.projection_canonical==='string'&&
    q.projection_canonical.length===e.bytes&&await M405.sha(q.projection_canonical)===e.sha256,
    'SHA-256 графика не совпадает с квитанцией текущего прогона.');
  if(active!==a||winGen!==turn)return;
  a.engine.view=engineRowsOK(M405.parse(q.projection_canonical),a);
 }
 const cv=$('freshGraph'),ctx=cv.getContext('2d'),s=a.engine.view.series;
 const list=$('freshPoints');list.replaceChildren();
 const w=cv.width, dy=cv.height/3, total=[];
 ctx.clearRect(0,0,cv.width,cv.height);selected=[];
 ENGINE_KEYS.forEach((k,n)=>{
  const rows=s[k].filter(r=>from<=r.cycles&&r.cycles<=to), values=rows.map(p=>p.plot_raw);
  const lo=values.length?Math.min(...values):0,hi=values.length?Math.max(...values):0;
  ctx.fillStyle='#333';ctx.fillText(ENGINE_NAMES[n]+(rows.length?' · '+lo+'…'+hi:' · нет наблюдений'),12,n*dy+12);
  for(const p of rows){
   const x=12+(w-24)*(p.cycles-from)/Math.max(1,to-from), y=n*dy+dy-8-(dy-30)*(p.plot_raw-lo)/Math.max(1,hi-lo);
   ctx.fillStyle=p.classification.startsWith('MIXED_')?'#a44f19':p.classification==='INITIAL_UNPAIRED'?'#777':'#145d8c';
   ctx.fillRect(x-2,y-2,4,4);selected.push({x,y,enginePoint:p,engineLane:n});
  }
  const subset=rows.length<8?rows:rows.filter((p,i)=>i===0||i===rows.length-1||p.classification!==rows[i-1].classification);
  for(const p of subset.slice(0,8)){
   const btn=document.createElement('button');btn.type='button';
   btn.textContent=ENGINE_NAMES[n]+' · '+(n===2?'CSV '+p.source_line:'seq '+p.seq)+' · '+p.cycles+' / '+p.plot_raw;
   btn.onclick=()=>{if(active===a&&winGen===turn)return enginePoint(p,n);};
   list.append(btn);
  }
  total.push(rows.length);
 });
 txt('freshInfo','Один прогон '+a.ids.run_id+' · наблюдения '+total.join(' / ')+' (ADC0, ADC2, 4472). Общая ось MODEL_CYCLES, отдельные шкалы RAW, без интерполяции.');
}
function enginePoint(p,lane){
 const a=active;
 if(!a?.engine||$('freshField').value!==ENGINE)return;
 $('freshEnginePoint').hidden=false;
 const label=ENGINE_NAMES[lane]+' '+p.plot_raw+' · '+p.classification+' · t '+p.cycles;
 if(lane===2){
  txt('freshEnginePoint',[label,'4472, PC '+p.pc_hex+' · T1='+p.timer1_raw+' · T2='+p.timer2_raw,
   p.source_member+' : строка '+p.source_line+' · '+p.source_member_sha256,
   'Последний HSI: строка ленты '+p.latest_hsi.tape_line+' · t '+p.latest_hsi.requested_tick,
   p.interval?'Прошлый HSI: строка '+p.interval.previous_hsi.tape_line+' · '+p.interval.derived_t1_ticks+' расчётных T1':'Первый сектор, без пары.',
   'У строки скорости нет ADC seq. RPM не измерен на двигателе.'].join('\n'));return;
 }
 const fmt=(name,w)=>name+' seq '+w.seq+' · PC '+w.pc_hex+' · t '+w.cycles+' · '+w.source_member+':'+w.source_line+' · RAW '+w.value_raw;
 txt('freshEnginePoint',[label,'Входная лента: строка '+p.input_tape_line+' · запрошенный такт '+p.input_requested_tick,
  fmt('Применение',p.apply),fmt('Выборка',p),fmt('Busy',p.busy),fmt('Результат',p.complete),fmt('Чтение старшего байта',p.high_read)].join('\n'));
 return globalThis.MotronicNativeFresh.at(p.seq);
}

