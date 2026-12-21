// Hand-written synthetic test series. This is not a road, engine, or dyno recording.
export function mslDemo(){
 const labels=['Time','RPM','MAP','AFR external','WB Valid','Running','Warm','Steady','DFCO','Misfire','EGO active','Ignored channel'];
 const units=['sec','RPM','kPa','AFR','bool','bool','bool','bool','bool','bool','bool',''];
 const rows=[];
 for(let i=0;i<=120;i++){
  const high=i>=62&&i<105,firstSteady=i>=13&&i<59,secondSteady=i>=65&&i<103;
  // The ratio follows the combustion operating cell with 100 ms delay.
  const ratio=i>=63&&i<106?.86:1.06;
  rows.push([(i*.1).toFixed(1),high?2400:1200,high?65:35,(ratio*14.3).toFixed(4),
   Number(i!==26),Number(i>=3),Number(i>=13),Number(firstSteady||secondSteady),
   Number(i>=106),Number(i===51||i===52),Number(i>=92&&i<=95),''].join('\t'));
 }
 return '; MOTRONIC_SYNTHETIC_FIXTURE\r\n'+[labels.join('\t'),units.join('\t'),...rows].join('\r\n')+'\r\n';
}
export function mslDemoContract(logSha256){
 return {schema:'motronic.wideband.msl-contract.v1',logSha256,
  capture:{id:'msl-fixture-01',origin:'SYNTHETIC_FIXTURE',instrument:'Контроллер модели',
   calibrationRef:'Фикстура масштаба 14.3',channelRef:'Синтетический ряд AFR',
   stateRef:'Фикстура бинарных состояний',delayRef:'Фикстура задержки 100 мс'},
  columns:{time:'Time',rpm:'RPM',load:'MAP',signal:'AFR external',valid:'WB Valid',
   running:'Running',warm:'Warm',steady:'Steady',fuelCut:'DFCO',misfire:'Misfire',closedLoop:'EGO active'},
  observed:{unit:'AFR',afrBasis:14.3},loadUnit:'kPa',
  target:{id:'fixture-target',unit:'AFR',afrBasis:14.7,rpmEdges:[800,1800,3200],loadEdges:[20,50,80],values:[[14.7,null],[null,13.23]]},
  timing:{delayMs:100,uncertaintyMs:20,maxGapMs:180,settleMs:300,minSpacingMs:200},
  qualification:{minSamples:4,minCoverageMs:350,maxCorrectionPct:5,maxMadPct:2.5}};
}
