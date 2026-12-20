// Scoped to the existing stock-pane closure. No new route or live setter.
const ABA_FIELD='rpm_aba_word4472_raw';
const ABA_CONFIG=__COMPILED_ABA_CONFIG__;
const ABA_TAPE='4a4f47c374f1c64c5b9a7c352be159e7417fcd6fc03bbef0c631297e6240fd5c';
const ABA_BOUNDS=[2040000,4440000];
const ABA_STEADY=Object.freeze({STEADY_A_INITIAL:8000,STEADY_B_1600:6400,STEADY_A_RETURN:8000});
const ABA_CLASS=Object.freeze({
 INITIAL_UNPAIRED:'начальный E05B без предыдущего интервала',
 STEADY_A_INITIAL:'плато A · 2000 model RPM',
 STEADY_B_1600:'плато B · 1600 model RPM',
 STEADY_A_RETURN:'возврат A · 2000 model RPM',
 MIXED_A_INITIAL_TO_B_1600:'переходный сектор A→B',
 MIXED_B_1600_TO_A_RETURN:'переходный сектор B→A'
});
let abaArmed=false;
function armAba(on){
 abaArmed=on;$('freshRpmAbaPending').hidden=!on;
}
function abaGate(on){
 const opt=$('freshRpmAbaSeries');opt.hidden=opt.disabled=!on;
 $('freshRpmAbaSummary').hidden=$('freshRpmAbaWitness').hidden=!on;
 if(!on&&$('freshField').value===ABA_FIELD)$('freshField').value='adc0_sample';
 if(!on){txt('freshRpmAbaSummary','');txt('freshRpmAbaWitness','');}
}
function abaMarker(o,m,cfgHash,tapeHash,isAba){
 const p=o.qualified_rpm_aba_profile;
 if(!isAba){need(p===undefined,'RPM A/B/A: профиль другого сценария');return null;}
 need(p?.id===ABA_CONFIG.profile&&p.series===ABA_FIELD&&p.scenario_sha256===cfgHash&&
      p.input_tape_sha256===tapeHash&&tapeHash===ABA_TAPE&&
      stable(p.boundary_model_ticks)===stable(ABA_BOUNDS)&&
      stable(p.nominal_model_settings)===stable([2000,1600,2000])&&
      stable(p.steady_raw_codes)===stable([8000,6400,8000])&&
      SHA.test(p.speed_member_sha256)&&p.speed_member_sha256===m.files['observed/speed.csv'].sha256&&
      p.graph_scope==='MODEL_ONLY; KEEP_MIXED_SECTORS_SEPARATE'&&
      Number.isSafeInteger(p.first_steady_cycle)&&Number.isSafeInteger(p.last_steady_cycle)&&
      p.first_steady_cycle<ABA_BOUNDS[0]&&ABA_BOUNDS[1]<p.last_steady_cycle&&
      p.last_steady_cycle<p.first_steady_cycle+4_900_000,
      'RPM A/B/A: точный профиль/лента/плато не подтверждены');
 return p;
}
function abaEdge(e){
 if(!e||e.kind!=='HSI1'||!['A_INITIAL','B_1600','A_RETURN'].includes(e.phase))return false;
 const j=e.group, k=e.position_in_group, band=(j<8?0:j<16?1:2);
 const t=[120000,2040000,4440000][band], g=[0,8,16][band], h=[2000,2500,2000][band];
 return Number.isInteger(j)&&0<=j&&j<40&&Number.isInteger(k)&&1<=k&&k<=116&&
   e.nominal_slot===120*j+k&&e.ordinal===116*j+k&&Number.isInteger(e.tape_line)&&e.tape_line>e.ordinal&&
   e.level===(k&1)&&e.requested_tick===t+((j-g)*120+k)*h&&e.phase===['A_INITIAL','B_1600','A_RETURN'][band];
}
function abaShape(r,a,from,to){
 const f=[r.cycles,r.pc_hex,r.plot_raw,r.cd_raw,r.timer1_raw,r.timer2_raw],e=r.latest_hsi;
 if(!a.aba||!abaEdge(e)||!Object.hasOwn(ABA_CLASS,r.classification)||
    r.source_seq!==null||r.units_status!=='RAW_ONLY'||r.time_basis!=='MODEL_CYCLES'||
    r.stage!=='SPEED_POST_INSTRUCTION_SNAPSHOT'||r.pc_hex!=='e05b'||r.address_hex!=='4472'||
    !Number.isSafeInteger(r.source_line)||r.source_line<2||
    r.source_member!=='observed/speed.csv'||r.source_member_sha256!==a.aba.speed_member_sha256||
    r.input_tape_sha256!==ABA_TAPE||!Number.isSafeInteger(r.cycles)||r.cycles<from||r.cycles>to||
    r.post_instruction_model_cycle!==r.cycles+16||r.timer2_raw!==e.ordinal||
    r.timer1_raw!==(Math.floor(r.post_instruction_model_cycle/16)&65535)||
    e.requested_tick>r.post_instruction_model_cycle||
    !Number.isSafeInteger(r.plot_raw)||r.value_raw!==r.plot_raw||r.raw!==r.plot_raw||r.source_raw_csv!==f.join(';'))return false;
 if(r.classification==='INITIAL_UNPAIRED')return r.interval===null;
 const i=r.interval,b=i?.previous_hsi;
 if(!abaEdge(b)||i.nominal_positions!==40||e.nominal_slot-b.nominal_slot!==40||
    i.elapsed_model_ticks!==e.requested_tick-b.requested_tick||
    i.actual_hsi_edges!==e.ordinal-b.ordinal||![36,40].includes(i.actual_hsi_edges)||
    i.derived_t1_delta!==Math.floor(e.requested_tick/16)-Math.floor(b.requested_tick/16)||
    i.expected_raw_from_tape_period!==Math.floor(40000000/i.derived_t1_delta)||
    i.raw_equals_period_prediction!==(r.raw===i.expected_raw_from_tape_period))return false;
 const label=e.phase===b.phase?'STEADY_'+e.phase:'MIXED_'+b.phase+'_TO_'+e.phase;
 return r.classification===label&&(!Object.hasOwn(ABA_STEADY,label)||r.raw===ABA_STEADY[label]);
}
function showAbaPoint(r){
 const a=active;
 if(!a?.aba||$('freshField').value!==ABA_FIELD||r.source_member_sha256!==a.aba.speed_member_sha256)return;
 const e=r.latest_hsi,i=r.interval;
 txt('freshRpmAbaWitness',[
   'Прогон: '+a.ids.run_id+' · '+ABA_CLASS[r.classification],
   'PC E05B · такт '+r.cycles+' → после инструкции '+r.post_instruction_model_cycle+
     ' MODEL_CYCLES · 4472 RAW '+r.raw+' · T1 RAW '+r.timer1_raw+' · T2 RAW '+r.timer2_raw,
   'observed/speed.csv : строка '+r.source_line+' · SHA '+r.source_member_sha256,
   r.source_raw_csv,
   'input_tape.csv : строка '+e.tape_line+' · HSI1 №'+e.ordinal+' · такт запроса '+e.requested_tick+' · угловая позиция '+e.nominal_slot,
   ...(i?['Предыдущая опора: строка ленты '+i.previous_hsi.tape_line+' · HSI1 №'+i.previous_hsi.ordinal+
     ' · период '+i.elapsed_model_ticks+' модельных тактов / '+i.derived_t1_delta+' T1 по ленте.']:[]),
   'Точка скорости не имеет ADC seq. Физические обороты и фазовый lock не измерялись.'
 ].join('\n'));
}
