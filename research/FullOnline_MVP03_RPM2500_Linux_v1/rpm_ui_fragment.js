// Scoped to the existing stock-pane closure, not a separate UI.
const RPM_FIELD='rpm_word4472_raw', RPM_NOMINAL=2500;
const rpmExample=()=>({schema:'motronic405-bench-v1',rpm_nominal:RPM_NOMINAL,
 adc_raw10:[400,222,333,444,555,666,777,888],phase_enabled:true,duration_model_cycles:10123459,steps:[]});
function rpmGate(on){
 const opt=$('freshRpmSeries');opt.hidden=opt.disabled=!on;
 $('freshRpmComparison').hidden=$('freshRpmWitness').hidden=!on;
 if(!on&&$('freshField').value===RPM_FIELD)$('freshField').value='adc0_sample';
 if(!on){txt('freshRpmComparison','');txt('freshRpmWitness','');}
}
function showRpmPoint(point){
 const a=active;
 if(!a?.rpm||$('freshField').value!==RPM_FIELD||point.source_member_sha256!==a.rpm.speed_member_sha256)return;
 txt('freshRpmWitness',[
  'Прогон: '+a.ids.run_id,'4472 RAW '+point.value_raw+' · PC '+point.pc_hex.toUpperCase(),
  'Такт начала инструкции '+point.cycles+' · после '+point.post_instruction_model_cycle+' MODEL_CYCLES',
  'Timer1 RAW '+point.timer1_raw+' · Timer2 RAW '+point.timer2_raw,
  'Источник: '+point.source_member+' : строка '+point.source_line,
  'SHA-256: '+point.source_member_sha256,
  'CSV: '+point.source_raw_csv,
  'Эта запись скорости не имеет ADC seq; физических оборотов и фазы не показывает.'
 ].join('\n'));
}
function rpmPointShape(r,a,from,to){
 const f=[r.cycles,r.pc_hex,r.value_raw,r.cd_raw,r.timer1_raw,r.timer2_raw];
 return r.source_seq===null&&r.stage==='SPEED_POST_INSTRUCTION_SNAPSHOT'&&r.pc_hex==='e05b'&&
   r.address_hex==='4472'&&Number.isSafeInteger(r.source_line)&&r.source_line>=2&&
   r.source_member==='observed/speed.csv'&&r.source_member_sha256===a.rpm.speed_member_sha256&&
   r.time_basis==='MODEL_CYCLES'&&r.units_status==='RAW_ONLY'&&Number.isSafeInteger(r.cycles)&&
   from<=r.cycles&&r.cycles<=to&&r.post_instruction_model_cycle===r.cycles+16&&
   r.value_raw===r.plot_raw&&r.plot_raw===a.rpm.word4472_raw&&
   [r.cd_raw,r.timer1_raw,r.timer2_raw].every(x=>Number.isSafeInteger(x)&&x>=0&&x<=65535)&&
   r.source_raw_csv===f.join(';');
}
function rpmMarker(obj,m,cfg,cfgHash){
 const rpm=obj.qualified_rpm_profile;
 if(stable(cfg)!==stable(rpmExample())){
   need(rpm===undefined,'4472: неожиданный профиль другого сценария');return null;
 }
 need(rpm?.id==='B25_MODEL_RPM2500_FIXED_V1'&&rpm.series===RPM_FIELD&&rpm.rpm_nominal===RPM_NOMINAL&&
    rpm.scenario_sha256===cfgHash&&Number.isSafeInteger(rpm.first_steady_cycle)&&
    0<rpm.first_steady_cycle&&rpm.first_steady_cycle<=m.terminal.terminal_tick&&rpm.word4472_raw===10000&&
    SHA.test(rpm.speed_member_sha256)&&rpm.speed_member_sha256===m.files['observed/speed.csv'].sha256&&
    rpm.reference?.role==='ARCHIVED_2000_NOT_NEW_RUN'&&rpm.reference.rpm_nominal===2000&&
    rpm.reference.word4472_raw===8000&&rpm.reference.run_id!==obj.run_id&&
    rpm.reference.export_sha256==='a465e6430a2e0f63637dcbf03beaaa10f84b03c9d3c7f5f1a303c66a2f97d35d',
    '4472: профиль или отдельный архивный контроль не подтверждены');
 return rpm;
}
