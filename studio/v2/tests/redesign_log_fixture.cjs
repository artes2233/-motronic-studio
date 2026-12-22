'use strict';
// Synthetic Studio VM CSV (MODEL data only) for the Journal layout test and screenshots. Never a real ECU log.
const HEAD='run_id,slot,tick,model_rpm,pedal_pct,manual_load_pct,air_C,model_ect_C,RAM_CD_decimal,RAM_D2_decimal,RAM_D4_decimal,RAM_AE_decimal,RAM_44D8_decimal,RAM_44D9_decimal,RAM_44E2_decimal,RAM_44E3_decimal,model_mafV,model_tpsV,model_battery,model_o2,model_afr,model_spark,model_injector,model_torque,model_idle,model_dwell,model_brakeNm,model_holdRpm,model_fuelCut,model_fan,model_starter,model_running';
function vmCsv(seconds=60,run='5d2c9a41e07b4f3a8c61d2e9b0a7f415'){
 const rows=[HEAD],n=Math.round(seconds/.04);
 for(let s=0;s<n;s++){
  const t=s*.04,cut=(t>10&&t<11.5)||(t>50&&t<54.5)
  const pedal=cut?0:t<10?Math.max(0,(t-6)*12):t<25?8+t*1.1:t<35?40-(t-25)*2.5:t<50?15:5
  const rpm=Math.round(cut?Math.max(820,2600-(t%10)*200):Math.min(5600,850+pedal*60+Math.sin(t/3)*90))
  const load=+(cut?4:Math.min(98,6+pedal*1.4+Math.sin(t*1.7)*1.5)).toFixed(1)
  const o2=cut?.05:+(.45+.38*Math.sin(t*9)).toFixed(3),afr=cut?22:+(14.7+0.25*Math.sin(t*9)).toFixed(2)
  const ect=+(62+Math.min(25,t*.45)).toFixed(1)
  const r8=v=>Math.max(0,Math.min(255,Math.round(v)))
  rows.push([run,s,(s+1)*320000+50,rpm,+pedal.toFixed(1),load,20.5,ect,r8(load*2.2),r8(rpm/40),r8(ect+40),r8(o2*255),r8(110+load),r8(90),r8(rpm/30),r8(12),
   (1+load/40).toFixed(3),(0.5+pedal/25).toFixed(3),13.8,o2,afr,(cut?5:8+load/4).toFixed(1),(cut?0:1.8+load/18).toFixed(2),(cut?-8:load*1.6).toFixed(1),(cut?24:18+Math.max(0,8-pedal)).toFixed(1),3.2,0,0,cut?1:0,0,0,1].join(','))
 }
 return rows.join('\n')+'\n'
}
module.exports={vmCsv}
