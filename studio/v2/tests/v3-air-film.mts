import {test} from 'node:test'
import assert from 'node:assert/strict'
import {stepV3Air,stepV3Film,v3ManualBrakeNm} from '../editor/src/v3AirFilm.ts'
import {v3Window} from '../editor/src/stockVmObservations.ts'
import {startOperation} from '../editor/src/b25Prestart.ts'
test('mass and MAF lag at standstill, crank and pedal changes',()=>{
 let q=null
 for(let i=0;i<130;i++){
  q=stepV3Air(q,i<5?0:840,i>45&&i<90?26:0,37,20,82,.01)
  assert.equal(q.freshGs,q.throttleGs+q.iacGs)
  assert(Math.abs(q.residualG)<1e-7)
  if(i===0)assert.equal(q.cylinderGs,0)
 }
 const tip=stepV3Air(q,840,100,40,20,82,.01)
 assert(tip.mafGs<tip.freshGs)
})
test('mass conserved in V3 film, loss of command cannot authorize prior spark',()=>{
 let film=0,previousMass=0
 for(let i=0;i<300;i++){
  const cut=i>140, x=stepV3Film(film,cut?null:.24,19,82,true,.01)
  assert(Math.abs(x.residualG)<1e-12);previousMass=film;film=x.storedG
  if(cut){assert.equal(x.deliveredGs,0);assert.equal(x.sparkDeg,null);assert(film<previousMass);assert(x.cylinderGs>0)}
 }
 const noSpin=stepV3Film(film,null,null,82,false,.01)
 assert.equal(noSpin.storedG,film);assert.equal(noSpin.cylinderGs,0)
})
test('separate operation names remain opt-in and do not alter the default start',()=>{
 assert.equal(startOperation('start').path,'start')
 assert.equal(startOperation('startcoupledgeo').path,'startcoupledgeo')
 assert.equal(startOperation('startcoupledv3').path,'startcoupledv3')
 assert.equal(startOperation('startcoupledv3experiment').path,'startcoupledv3experiment')
})
test('V3 profile validates fresh same-run attached fields; OFF/new run and strict fuel never leak',()=>{
 const run='a'.repeat(32),slot=5,start=2400000,end=2880000,nativeHz=12000000
 const s={run,slot,nativeStart:start,nativeEnd:end,nativeHz}
 const coupling={...s,schema:'studio-v2-engine-coupling/v1',source:'PARAMETERIZED_B25_VIRTUAL_PLANT',calibration:'MODEL_ONLY_V3_AIR_FILM',
  consumedSlot:4,nativeSourceStart:1920000,nativeInputTick:start,rawFuel:100,acceptedNativeTick:2399000,assumedFuelGs:null,
  anchorRaw:null,angleRaw:null,assumedAngleDeg:null,state:'CALIBRATION_REQUIRED',modelRpmMilli:550000,modelAdc:[0,100,740,360,728,240]}
 const model={mafV:1.899,coupling,v3AirFilm:{source:'MODEL_ONLY_V3_AIR_FILM',fuelCalibration:'UNAVAILABLE',combustionAuthorized:false,
  pressureKPa:34,throttleGs:.2,iacGs:.6,airInGs:.8,mafFilteredGs:.6,cylinderGs:.7,
  filmStoredG:0,cylinderFuelGs:0,modelDeliveredFuelGs:0,filmMassResidualG:0,airMassResidualG:0}}
 const f={slot,nativeTick:end,rpm:550,model}
 const v={source:'B25_VM',done:false,run,frame:f,
  mapEvidence:{...s,schema:'studio-v2-map-evidence/v1',kind:'window',epoch:1,semantics:'last-read-per-map-per-slot',hits:[]},
  logicalIoEvidence:{...s,schema:'studio-v2-b25-logical-io/v1',source:'STOCK_B25_VM_IO',hso0:{rise:0,fall:0},fuel6040:{accepted:0,lastRaw:null,lastNativeTick:null},ignition6041:{writes:0}}}
 assert(v3Window(v))
 assert.equal(v3Window({...v,done:true}),null);assert.equal(v3Window({...v,frame:null}),null);assert.equal(v3Window({...v,run:'b'.repeat(32)}),null)
 assert.equal(v3Window({...v,frame:{...f,model:{...model,v3AirFilm:{...model.v3AirFilm,cylinderFuelGs:.3}}}}),null)
 assert.equal(v3Window({...v,frame:{...f,model:{...model,v3AirFilm:{...model.v3AirFilm,airInGs:.1}}}}),null)
})

test('continuous manual V3 load preserves the 0..50% range and full endpoint at all shaft speeds',()=>{
 for(const rpm of [0,50,280,500,900,1500,6800]){
  const k=Math.min(1,(rpm/900)**1.2)
  for(let pct=0;pct<=50;pct++)assert.equal(v3ManualBrakeNm(pct,rpm),pct/100*18*k)
  assert.equal(v3ManualBrakeNm(100,rpm),135.5*k)
  assert(Math.abs(v3ManualBrakeNm(50+1e-6,rpm)-v3ManualBrakeNm(50,rpm))<1e-5)
  for(let pct=1;pct<=100;pct++)assert(v3ManualBrakeNm(pct,rpm)>=v3ManualBrakeNm(pct-1,rpm))
 }
 for(const [p,r] of [[NaN,500],[25,Infinity],[-1,700],[101,700],[25,-1],[25,6801]])assert.throws(()=>v3ManualBrakeNm(p,r))
})

test('stopped shaft: no phantom pedal flow at equilibrium; sensor tail and manifold refill remain',()=>{
 for(const [iat,ect] of [[20,82],[-20,-20],[20,-20]]){
  let x=null
  for(const pedal of [0,5,100,0])for(const valve of [0,100,0]){
   x=stepV3Air(x,0,pedal,valve,iat,ect,.01)
   assert.equal(x.pressurePa,101325);assert.equal(x.throttleGs,0);assert.equal(x.iacGs,0);assert.equal(x.mafGs,0)
  }
  const tail=stepV3Air({...x,mafGs:4},0,100,100,iat,ect,.01)
  assert(Math.abs(tail.mafGs-4*Math.exp(-.01/.025))<1e-12);assert.equal(tail.freshGs,0)
  const pumped=stepV3Air(x,600,0,60,iat,ect,.04)
  const stopped=stepV3Air(pumped,0,0,60,iat,ect,.01)
  assert(stopped.massKg>pumped.massKg&&stopped.freshGs>0&&stopped.cylinderGs===0)
  assert(Math.abs(stopped.residualG)<1e-7)
 }
})
