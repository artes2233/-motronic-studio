// Reproducible synthetic virtual-run data. Not OEM calibration or an observed engine log.
export function scenario() {
  const runId="demo-virtual-1";
  const w=(startMs,endMs,cell,state={})=>({runId,startMs,endMs,cell,
    running:true,warm:true,steady:true,fuelCut:false,misfire:false,closedLoop:false,...state});
  const m=(startMs,value,extra={})=>({runId,startMs,endMs:startMs+100,value,
    source:"SYNTHETIC_WIDEBAND",quality:"VALID",unit:"lambda",...extra});
  const group=(s,value)=>Array.from({length:6},(_,i)=>m(s+i*220,value));
  return {mode:"OFFLINE_VIRTUAL",timeUnit:"ms",runId,stoichAfr:14.7,
    targets:{mapId:"demo-m50-reference-v1",label:"Контрольная карта · демонстрация",unit:"lambda",cells:{"1800/low":1,"2800/mid":.90,"3400/high":.92}},
    options:{delayMs:100,settleMs:150,minSpacingMs:200,minCoverageMs:300,
      minSamples:3,maxCorrectionPct:5,maxSpreadPct:3},
    operatingWindows:[w(0,600,"1800/low",{running:false}),w(600,1400,"1800/low",{warm:false}),
      w(1400,3500,"1800/low"),w(3500,3900,"2800/mid",{steady:false}),
      w(3900,6300,"2800/mid"),w(6300,7200,"3400/high",{fuelCut:true}),
      w(7200,8000,"3400/high",{misfire:true}),w(8000,9000,"3400/high")],
    measurements:[m(200,1.2),m(900,1.1),...group(1900,1.05),m(3700,1.22),
      ...group(4300,.86),m(6600,1.28),m(7600,1.25),m(8300,.98),
      m(8600,.6,{source:"OEM_NARROWBAND",unit:"V"})]};
}
