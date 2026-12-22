import {stepV3Air,stepV3Film,v3ManualBrakeNm} from '../editor/src/v3AirFilm.ts'
// Runs only the pinned read-only Linux B25 observer. No transport other than its existing stdin frames.
import {spawn} from 'node:child_process'
import {createHash} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {createInterface} from 'node:readline'
import {resolve,join} from 'node:path'
import assert from 'node:assert/strict'
import {advanceTorque,illustrativeTorque} from '../editor/src/torqueBalance.ts'
import {prepareThermal,stepThermalEnergy} from '../editor/src/thermalCore.ts'

const PINS={
 observer:'7ec20ef43bd1aac06dc7a4dcc3084c33cea2815dab81b5a80d578fd26fa402d3',
 '7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'stand_zero.boot.csv':'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83',
 'normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60'
}
const HZ=12000000,SLOT=480000,STOP=220
const finite=(n)=>Number.isFinite(n), clamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v))
function sentFrame(slot,rpmMilli,adc){return {slot,rpmMilli,adc}}
function field(s){assert(/^\d{1,16}$/.test(s));const n=Number(s);assert(Number.isSafeInteger(n)&&n>=0);return n}
function matching(q,slot,start,end){return q[0]===slot&&q[1]===start&&q[2]===end}
function chan(t,span,prior){
 const [initial,final,high,ar,af,dr,df]=t;
 assert(initial<=1&&final<=1&&high<=span&&ar<=65535&&af<=65535&&dr<=65535&&df<=65535)
 assert.equal(ar+dr-af-df,final-initial)
 if(ar+af+dr+df===0)assert.equal(high,initial*span)
 if(prior!==undefined)assert.equal(initial,prior)
 return {ending:final,ratio:high/span}
}
function validate(run,sent,prev,j1,j2,s,hits){
 const [n,start,end,steps,rpm,h,...ram]=s
 assert.equal(n,sent.slot);assert.equal(start,prev?.end??0)
 assert(end>start&&end>=(n+1)*SLOT&&end<(n+1)*SLOT+200&&steps>(prev?.steps??0))
 assert.equal(rpm,sent.rpmMilli);assert.equal(h,hits);assert(h<=99&&ram.length===8&&ram.every(x=>x<=255))
 assert(j1?.length===17&&j2?.length===20&&matching(j1,n,start,end)&&matching(j2,n,start,end))
 const a=chan(j1.slice(3,10),end-start,prev?.a.ending),b=chan(j1.slice(10,17),end-start,prev?.b.ending)
 const [, , ,accepted,at,due,latch,p0,p1,p2,p3,p4,writes,writeAt,writeByte,rise,fall,edgeAt,timer,level]=j2
 assert(accepted<=65535&&writes<=65535&&rise<=65535&&fall<=65535&&[p0,p1,p2,p3,p4,writeByte].every(x=>x<=255))
 if(accepted)assert(start<=at&&at<=end&&latch+32===due&&due<=at)
 else assert(j2.slice(4,12).every(x=>x===0))
 if(writes)assert(start<=writeAt&&writeAt<=end)
 else assert(writeAt===0&&writeByte===0)
 if(rise+fall)assert(start<=edgeAt&&edgeAt<=end&&[1,2].includes(timer)&&level<=1&&(level?rise:fall)>0)
 else assert(edgeAt===0&&timer===0&&level===0)
 return {run,slot:n,start,end,steps,rpm,sentAdc:sent.adc,a,b,fuel:accepted?256*p4+p3:null,
  acceptedAt:accepted?at:null,fall,angleCode:ram[3],cd:ram[0],maps:h}
}
function qualify(state,observed,run,slot,expectedStart,air,geometric=false,strictV3=false,requireCompleteAnchor=false){
 if(!observed||observed.run!==run||observed.slot!==slot-1||observed.end!==expectedStart||
    observed.start>=observed.end||observed.end-observed.start>SLOT+199||observed.slot<=state.consumed)
  return {state:'NO_CONTIGUOUS_WINDOW',source:null,fuelGs:null,spark:null}
 state.consumed=observed.slot
 const source=observed,raw=observed.fuel
 if(raw===null||!Number.isInteger(observed.acceptedAt)||observed.acceptedAt<observed.start||observed.acceptedAt>observed.end)
  return {state:'FUEL_UNOBSERVED',source,fuelGs:null,spark:null}
 if(strictV3)return {state:'CALIBRATION_REQUIRED',source,fuelGs:null,spark:null}
 const phase=78-.75*observed.angleCode;
 const canAnchor=observed.fall>0&&finite(phase)&&phase>=-25&&phase<=55;
 if(!state.anchor&&requireCompleteAnchor&&!canAnchor)
  return {state:observed.fall?'ANGLE_OUTSIDE_MODEL':'SPARK_HYPOTHESIS_UNAVAILABLE',source,fuelGs:null,spark:null}
 const hz=observed.rpm/1000*6/120
 if(!state.anchor&&raw>0&&air>=.3&&air<300&&(!geometric||hz>0))state.anchor={word:raw,gs:.84*air/14.7,perCycleG:geometric?.84*air/(14.7*hz):null}
 if(!state.anchor)return {state:'NO_FUEL_ANCHOR',source,fuelGs:null,spark:null}
 const ratio=raw/state.anchor.word
 if(ratio>4)return {state:'FUEL_RATIO_OUTSIDE_MODEL',source,fuelGs:null,spark:null}
 const gramsPerCycle=state.anchor.perCycleG===null?null:state.anchor.perCycleG*ratio
 const fuelGs=gramsPerCycle===null?state.anchor.gs*ratio:gramsPerCycle*hz,spark=78-.75*observed.angleCode
 if(!observed.fall)return {state:'SPARK_HYPOTHESIS_UNAVAILABLE',source,fuelGs,spark:null}
 if(!finite(spark)||spark< -25||spark>55)return {state:'ANGLE_OUTSIDE_MODEL',source,fuelGs,spark:null}
 return {state:'ACTIVE_HYPOTHESIS',source,fuelGs,spark,gramsPerCycle}
}
// Mirror the a8bf99f3 application plant; one A/B candidate changes only airflow/AFR integration.
// Desktop binary/Windows transport are not invoked here.
const geometricMode=(m)=>['geometry','v3-lg1','v3-strict'].includes(m)
const AIR=Object.freeze({pA:101325,R:287.05,gamma:1.4,plenumM3:.003,displacementM3:.002494,ve:.68,cd:.65,seatDiameterM:.060,
 throttleClosedMM2:10,bypassFixedMM2:4,bypassVariableMM2:24})
function geometry(previousPa,rpm,ambientC,pedal,valve,dt){
 const {pA,R,gamma,plenumM3,displacementM3,ve,cd,seatDiameterM,throttleClosedMM2,bypassFixedMM2,bypassVariableMM2}=AIR
 const t=ambientC+273.15,rt=R*t,a=(throttleClosedMM2*1e-6+Math.PI*seatDiameterM**2/4*(pedal/100)**1.6),
  bypass=(bypassFixedMM2+bypassVariableMM2*valve/100)*1e-6;
 const critical=(2/(gamma+1))**(gamma/(gamma-1)),chokedPressure=critical*pA
 const flux=p=>{
  const beta=Math.max(p,chokedPressure)/pA
  return cd*pA*Math.sqrt(Math.max(0,2*gamma/((gamma-1)*rt)*(beta**(2/gamma)-beta**((gamma+1)/gamma))))
 }
 const cylRate=p=>ve*displacementM3*rpm/120*p/rt
 const old=previousPa??pA, factor=dt*rt/plenumM3
 let lo=0,hi=pA
 for(let i=0;i<48;i++){const mid=(lo+hi)/2;if(mid-old-factor*((a+bypass)*flux(mid)-cylRate(mid))>0)hi=mid;else lo=mid}
 const pressure=(lo+hi)/2,f=flux(pressure),cyl=cylRate(pressure),fresh=(a+bypass)*f
 return {pressure,throttleGs:1000*a*f,bypassGs:1000*bypass*f,cylinderGs:cyl*1000,
  massResidualG:1000*((pressure-old)*plenumM3/rt-dt*(fresh-cyl))}
}
const even=(x)=>Math.trunc(x)%2===0&&x-Math.trunc(x)===.5?Math.trunc(x):Math.round(x)
function analog(s,ntc){
 const quant=(volts,div,offset=0)=>clamp(even((volts-offset)/div),0,1023)
 const temp=v=>ntc.reduce((best,t,i)=>Math.abs(t-even(v))<Math.abs(ntc[best]-even(v))?i:best,0)
 const flow=s.v3Air?.mafGs??(s.throttleGs+s.bypassGs),v=flow>0?clamp(1.90+.215*flow**.515,1.90,5.05):1.90
 return [quant(v,.003175,1.899),quant(.5+4.3*s.pedal/100,.005),quant(s.battery,.017025),quant(s.lambdaV,.00125),temp(s.intake),temp(s.ect)]
}
function initial(pedal,intake,noLoad){return {rpm:0,valve:75,throttleGs:0,bypassGs:0,lambdaV:.45,battery:12.6,ect:82,afr:14.7,fan:false,
 pedal,intake,load:noLoad?0:11,time:0}}
function step(s,starter,cmd,mode,ntc,legacyV3Brake=false,frostThermal=false){
 const stock=mode==='stock', geom=geometricMode(mode), v3=mode.startsWith('v3-'), fixed=geom||mode==='candidate', states=[]
 for(let i=0;i<4;i++){
  const rpm=s.rpm,dt=.01,pedal=s.pedal,load=s.load
  s.time+=dt
  const running=rpm>350,warm=clamp((s.ect-10)/60,0,1),target=1150*(1-warm)+850*warm,base=68*(1-warm)+28*warm
  let kick=0
  const driven=!!(!stock&&cmd?.source&&running&&pedal<3&&s.ect>=75&&s.ect<=95)
  if(!stock&&s.iacCommand&&running&&!starter&&s.ect>=-30&&s.ect<75&&pedal<3){
   s.valve+=(s.iacCommand.opening-s.valve)*(1-Math.exp(-dt/.18))
  }else if(driven){
   const desired=cmd.controlValvePct??100*clamp(.5+(s.windingSign??1)*.85*(cmd.source.b.ratio-cmd.source.a.ratio-.2896),0,1)
   s.valve+=(desired-s.valve)*(1-Math.exp(-dt/.18))
  }else if(stock&&running&&pedal<3){
   const err=target-rpm;s.integral=clamp((s.integral??0)+err*.28*dt,-25,62);
   const anti=rpm<680?35:rpm<760?16:0
   s.valve=clamp(base+err*.14+s.integral+anti,12,98);kick=clamp(err*.045,-4,14)
  }else s.valve=clamp(base+(pedal>25?12:0),12,98)
  const r=fixed?rpm:Math.max(rpm,starter?180:0)
  const ve=.72+.16*Math.min(1,r/4200)-.06*Math.max(0,(r-5200)/1300),factor=.002*r*ve*16
  let massResidualG=0
  if(v3){
   const x=stepV3Air(s.v3Air??null,rpm,pedal,s.valve,s.intake,s.ect,dt);s.v3Air=x;s.manifoldPa=x.pressurePa;
   s.throttleGs=x.throttleGs;s.bypassGs=x.iacGs;s.cylinderGs=x.cylinderGs;massResidualG=x.residualG;
  }else if(geom){
   const x=geometry(s.manifoldPa,rpm,s.intake,pedal,s.valve,dt)
   s.manifoldPa=x.pressure;s.throttleGs=x.throttleGs;s.bypassGs=x.bypassGs;s.cylinderGs=x.cylinderGs;massResidualG=x.massResidualG
  }else if(fixed||running||starter){
   s.throttleGs+=(factor*(.06+.94*.76*(pedal/100)**1.35)-s.throttleGs)*.1
   s.bypassGs+=(factor*.94*.24*s.valve/100-s.bypassGs)*.1
  }else s.throttleGs=s.bypassGs=0
  const air=geom?s.cylinderGs:s.throttleGs+s.bypassGs
  const cut=(running&&pedal<2&&rpm>1800)||rpm>=6500||(!running&&!starter)
  if(!fixed){
   if(cut)s.afr=running?22:14.7
   else s.afr+=(clamp(14.7/Math.max(.7,(1+.42*(1-warm))*(pedal>75?1.14:1)*(s.trim??1)),11,18.5)-s.afr)*.06
  }
  const deliver=geom&&cmd?.gramsPerCycle!=null?cmd.gramsPerCycle*rpm*6/120:cmd?.fuelGs??null
  const f=v3?stepV3Film(s.film?.storedG??0,deliver,cmd?.state==='ACTIVE_HYPOTHESIS'?cmd.spark:null,s.ect,air>0,dt):null
  if(f)s.film=f
  const fuel=f?.cylinderGs??deliver??0
  if(!stock)s.afr+=(clamp(fuel>0?air/fuel:24,8,24)-s.afr)*.06
  const canBurn=cmd?.state==='ACTIVE_HYPOTHESIS'&&(!f||f.sparkDeg!==null)
  const regulate=stock&&running&&!cut&&s.ect>50&&pedal<75
  let o2Target=!stock?(canBurn&&fuel>0?clamp(.49+.39*Math.tanh((14.7-s.afr)*2.7),.07,.88):.07):
   cut?.07:pedal>=75&&running?.88:running?(s.afr<14.2?.72:.52):.45
  if(v3&&!canBurn)o2Target=.45
  if(regulate){
   const hz=clamp(.55+(rpm-800)/3000,.55,2),dither=.28*Math.sin(2*Math.PI*hz*s.time)
   o2Target=.49+.39*Math.tanh((14.7-s.afr-dither)*5.8)
   s.trim=clamp((s.trim??1)+(.45-s.lambdaV)*.04*dt,.85,1.15)
  }
  // Legacy FuelCut is used only as the lambda filter timing input by the coupled desktop profile.
  s.lambdaV+=(o2Target-s.lambdaV)*dt*(regulate||cut?12:6)
  const starterNm=starter&&rpm<550?68:0
  const brakeNm=v3&&!legacyV3Brake?v3ManualBrakeNm(load,rpm):load/100*(load<=50?18:58+(load-50)*1.55)*Math.min(1,(rpm/900)**1.2)
  let combustionNm,work,residual=0,loss,airLimited=false
  if(stock){
   const spark=clamp(9+rpm/6500*24-pedal/100*6+(1-warm)*3+kick,4,40)
   const eff=Math.max(.65,1-((spark-24)/45)**2)+(running&&pedal<3&&rpm<target-40?.14:0)
   combustionNm=cut?0:Math.min(245,(air*5.2+8.5)*eff);loss=8+.016*rpm+brakeNm
   s.rpm=clamp(rpm+(starterNm+combustionNm-loss)/.22*dt*30/Math.PI,0,6800);work=combustionNm*(rpm+s.rpm)/2*Math.PI/30*dt
  }else{
   const frictionNm=6+.013*rpm,pumpingNm=(2+.003*rpm)*(1-.7*pedal/100)
   const x=advanceTorque({rpm,dt,airGs:air,fuelGs:fuel,sparkDeg:canBurn?cmd.spark:null,fuelEnabled:fuel>0,sparkEnabled:canBurn,
    starterNm,brakeNm,frictionNm,pumpingNm})
   s.rpm=x.rpm;combustionNm=x.combustionNm;work=x.combustionJ;residual=x.residualJ;loss=frictionNm+pumpingNm+brakeNm
   if(s.heatModel){
    const chem=Math.min(fuel,air/illustrativeTorque.stoich)*illustrativeTorque.lhvJg*dt
    s.heatModel=stepThermalEnergy(s.heatModel,{rpm:x.rpm,availableChemicalJ:chem,combustionWorkJ:x.combustionJ,frictionWorkJ:frictionNm*x.displacementRad},dt)
    assert(Math.abs(s.heatModel.balanceErrorJ)<1e-3)
   }
   airLimited=canBurn&&air/14.7<fuel
  }
  if(s.heatModel){s.ect=s.heatModel.coolantC;s.fan=s.heatModel.fan}
  else {
  if(s.ect>=97)s.fan=true;else if(s.ect<=91)s.fan=false
  let heat=running?(.18+air*.018)*(cut?.6:1):0
  if(!stock&&combustionNm<=0)heat=0
  const tstat=s.ect>=88?1:s.ect<82?.35:.35+.65*(s.ect-82)/6
  s.ect=clamp(s.ect+(heat-(s.fan?.028:.0085)*tstat*(s.ect-s.intake))*dt,frostThermal?-20:s.intake,122)
  }
  const volts=starter&&s.rpm<450?10.1:s.rpm>650?14-(s.fan?.35:0):12.6
  s.battery+=(volts-s.battery)*.08
  states.push({air,driven,brakeNm,massResidualG,filmResidualG:f?.residualG??0,loss,combustionNm,work,residual,airLimited,starterNm,shaftNm:starterNm+combustionNm-loss})
 }
 return {adc:analog(s,ntc),states}
}
function coldIacNext(state,sign,run,slot,inputStart,j,eligible,aperture){
 function clear(){state.samples=[];state.reference=null}
 if(!j||j.run!==run||slot<1||j.slot!==slot-1||j.slot<=state.last||j.end!==inputStart||j.end<=j.start||j.end-j.start>SLOT+199){
  clear();return null
 }
 if(state.last>=0&&j.slot!==state.last+1)clear()
 state.last=j.slot
 if(!eligible){clear();return null}
 const high2=j.a.ratio,high3=j.b.ratio,difference=high3-high2
 if(!state.reference){
  state.samples.push(difference);if(state.samples.length>15)state.samples.shift()
  if(state.samples.length<15||Math.max(...state.samples)-Math.min(...state.samples)>.05)return null
  state.reference={difference:state.samples.reduce((sum,x)=>sum+x,0)/15,aperture}
 }
 return {sourceSlot:j.slot,high2,high3,opening:clamp(state.reference.aperture+sign*85*(difference-state.reference.difference),0,100),
  referenceDifference:state.reference.difference,referenceAperture:state.reference.aperture}
}
function aggregate(m,k){
 const q=m[k];if(!q)return;
 for(const name of ['rpm','guest','air','nm','loss','net','work','ect','filmStoredG','airInGs'])q[name]=Math.round(q[name]*10000)/10000
}
async function execute(mode,exe,dir,ntc,cfg){
 const id=mode+'-native',obs=spawn(exe,['stand_zero.boot.csv'],{cwd:dir,stdio:['pipe','pipe','pipe']})
 obs.stdin.on('error',()=>{})
 const completion=new Promise((ok,bad)=>{obs.once('error',bad);obs.once('close',ok)})
 const reader=createInterface({input:obs.stdout,crlfDelay:Infinity})[Symbol.asyncIterator]()
 let stdErr='';obs.stderr.on('data',b=>{if(stdErr.length<400)stdErr+=b.toString().slice(0,400)})
 const guard=setTimeout(()=>obs.kill(),50000)
 const coldIac={last:-1,samples:[],reference:null}
 const gate={consumed:-1,anchor:null},s=initial(cfg.pedal,cfg.intake,cfg.load===0);s.ect=cfg.ect;s.windingSign=cfg.windingSign??1;assert([1,-1].includes(s.windingSign))
 if(mode==='v3-lg1')s.heatModel=prepareThermal(s.ect,cfg.outsideC??(cfg.ect===-20?-20:20))
 const trace=cfg.capture?[]:null
 let previous=null,frozenOpening=null,cleanOff=false,released=null,starterStop=50,terminal=null
 const recap={initialRpm:s.rpm,firstAdc:null,firstWork:null,nearCatch:null,beforeLoad:null,maxStarterTorqueAfterReleaseNm:0,coldIdleSource:null,states:{},afterReleaseStates:{},afterReleaseFrames:0,positiveWorkWindows:0,afterReleasePositiveWorkWindows:0,afterReleaseNetPositiveWindows:0,
  afterReleaseWorkJ:0,afterReleaseAirLimitedWindows:0,maxRpm:0,maxGuestRpm:0,maxAbsResidualJ:0,maxManifoldMassResidualG:0,maxFilmMassResidualG:0,maxFilmG:0,acceptedNativeFrames:0,freePositiveCombustionFrames:0,postStarterLowest:Infinity,postStarterCountdown:0,postStarterContinuousFrames:0,lastDuringHoldout:null,lastAfterHoldout:null,lastConfirmed:null,samples:[]}
 const slots=cfg.slots??STOP
 try{
  for(let slot=0;slot<slots;slot++){
   s.load=cfg.loadStep!==false&&slot>=100&&slot<(cfg.loadEnd??145)?(cfg.stepLoad??cfg.loadStepPct??30):cfg.load;
   if(s.rpm>650)starterStop=0
   const starter=slot<starterStop
   if(!starter&&released===null)released=slot
   let cmd=mode==='stock'?null:qualify(gate,previous,id,slot,previous?.end??0,geometricMode(mode)?s.cylinderGs??0:s.throttleGs+s.bypassGs,
    geometricMode(mode),mode==='v3-strict',mode==='v3-lg1'&&cfg.anchorComplete!==false)
   // Negative controls inhibit only the model's use of input; all native observations still pass the same validator.
   if(cfg.cut==='fuel')cmd={...cmd,fuelGs:null,gramsPerCycle:null,spark:null,state:'CONTROL_FUEL_DISABLED'}
   if(cfg.cut==='spark')cmd={...cmd,spark:null,state:'CONTROL_SPARK_DISABLED'}
   if(cfg.iacSign)s.iacCommand=coldIacNext(coldIac,cfg.iacSign,id,slot,previous?.end??0,previous,
    !starter&&s.rpm>350&&s.rpm<=6800&&s.ect>=-30&&s.ect<75&&s.pedal<3&&s.hadWork,s.valve)
   if(cfg.freezeValveDuringLoad&&slot>=100&&slot<(cfg.loadEnd??145)){
    frozenOpening??=s.valve
    cmd={...cmd,controlValvePct:frozenOpening}
   }
   const dyn=step(s,starter,cmd,mode,ntc,cfg.legacyV3Brake===true,cfg.frostThermal===true), rpm=even(s.rpm*1000),adc=dyn.adc
   const w=dyn.states.at(-1),work=dyn.states.reduce((a,b)=>a+b.work,0);
   s.hadWork=w.work>0
   assert(rpm>=0&&rpm<=6800000)
   const sent=sentFrame(slot,rpm,adc)
   const m={slot,sourceSlot:cmd?.source?.slot??null,status:cmd?.state??'MODEL_STOCK',rpm:rpm/1000,guest:0,air:w.air,loss:w.loss,nm:w.combustionNm,
    net:w.shaftNm,work,filmStoredG:s.film?.storedG??0,airInGs:(s.throttleGs+s.bypassGs),mafFilteredGs:s.v3Air?.mafGs??null,ect:s.ect,starter,manifoldKPa:s.manifoldPa?Math.round(s.manifoldPa/100)/10:null,load:s.load,mafAdc:adc[0],lambdaAdc:adc[3]}
   if(cfg.allSamples){
    Object.assign(m,{aperture:s.valve,iacGs:s.bypassGs,iac:s.iacCommand??null,
     observedPreviousHigh2:previous?.a.ratio??null,observedPreviousHigh3:previous?.b.ratio??null})
   }
   obs.stdin.write('1 '+[rpm,...adc].join(' ')+'\n')
   let j1=null,j2=null,snap=null,hits=0
   for(let i=0;i<103;i++){
    const q=await reader.next()
    if(q.done){
     // stdout can close before the final bounded stderr event. Do not infer or erase a reset.
     await completion
     // Published only as a bounded fault classification; no raw log or caller path.
     const fault=stdErr.match(/^VM_FAULT cycle=(\d+) pc=0x([0-9a-f]+) reset=(\d+) watchdog=(\d+) drops=(\d+) overruns=(\d+) collisions=(\d+)/i)
     terminal={slot,requestedRpm:rpm/1000,cause:fault?'VM_REPORTED_FAULT':'TERMINATED_BEFORE_S',
      pc:fault?.[2]?.toUpperCase()??null,reset:fault?Number(fault[3]):null,otherCounters:fault?fault.slice(4).map(Number):null};
     break;
    }
    const [kind,...v]=q.value.split(' '),row=v.map(field)
    if(kind==='J1'){assert(!j1);j1=row}
    else if(kind==='J2'){assert(!j2);j2=row}
    else if(kind==='H'){assert(row.length===6);hits++}
    else if(kind==='S'){snap=validate(id,sent,previous,j1,j2,row,hits);break}
    else throw Error('unexpected output')
   }
   if(terminal)break
   assert(snap);previous=snap;recap.acceptedNativeFrames++;
   if(trace)trace.push({slot,modelRpm:m.rpm,guestRpm:snap.cd*40,load:s.load,brakeNm:w.brakeNm,ect:s.ect,iat:s.intake,ectAdc:adc[5],iatAdc:adc[4],
    starter,priorJ1:cmd?.source?.slot??null,hso2Prev:cmd?.source?.a.ratio??null,hso3Prev:cmd?.source?.b.ratio??null,
    driven:w.driven&&cmd?.controlValvePct==null,valve:s.valve,th:s.throttleGs,bp:s.bypassGs,inlet:m.airInGs,maf:m.mafFilteredGs,adc:adc[0]})
   if(slot===0)recap.firstAdc={maf:adc[0],iat:adc[4],ect:adc[5]}
   if(slot===99)recap.beforeLoad={rpm:rpm/1000,guest:snap.cd*40}
   if(work>0&&!recap.firstWork)recap.firstWork={slot,sourceSlot:cmd?.source?.slot,priorFuelWord:cmd?.source?.fuel,
    priorHsoFall:cmd?.source?.fall,modelAngle:cmd?.spark,modelRpm:rpm/1000,modelWorkJ:work,modelStarterNm:w.starterNm}
   if(slot===6)recap.nearCatch={slot,sourceSlot:cmd?.source?.slot,priorFuelWord:cmd?.source?.fuel,priorHsoFall:cmd?.source?.fall,phaseState:cmd?.state,
    nextObservedWord:snap.fuel,nextHsoFall:snap.fall,priorMafAdc:cmd?.source?.sentAdc[0],mafAdc:adc[0],modelAirGs:w.air}
   recap.states[m.status]=(recap.states[m.status]??0)+1
   recap.maxRpm=Math.max(recap.maxRpm,m.rpm);recap.maxGuestRpm=Math.max(recap.maxGuestRpm,m.guest=snap.cd*40)
   recap.maxAbsResidualJ=Math.max(recap.maxAbsResidualJ,...dyn.states.map(x=>Math.abs(x.residual)))
   if(work>0)recap.positiveWorkWindows++
   recap.maxFilmG=Math.max(recap.maxFilmG,s.film?.storedG??0);recap.maxFilmMassResidualG=Math.max(recap.maxFilmMassResidualG,...dyn.states.map(x=>Math.abs(x.filmResidualG)))
   recap.maxManifoldMassResidualG=Math.max(recap.maxManifoldMassResidualG,...dyn.states.map(x=>Math.abs(x.massResidualG)))
   if(!starter){
    recap.maxStarterTorqueAfterReleaseNm=Math.max(recap.maxStarterTorqueAfterReleaseNm,...dyn.states.map(x=>x.starterNm))
    if(recap.coldIdleSource===null&&s.ect<75&&mode==='v3-lg1')recap.coldIdleSource='MODEL_FALLBACK'
    recap.postStarterLowest=Math.min(recap.postStarterLowest,m.rpm);
    if(m.rpm>350){recap.postStarterCountdown++;recap.postStarterContinuousFrames=Math.max(recap.postStarterContinuousFrames,recap.postStarterCountdown)}else recap.postStarterCountdown=0;
    if(work>0&&m.rpm>350)recap.freePositiveCombustionFrames++;
    recap.afterReleaseFrames++;recap.afterReleaseStates[m.status]=(recap.afterReleaseStates[m.status]??0)+1
    if(work>0)recap.afterReleasePositiveWorkWindows++
    if(w.shaftNm>0)recap.afterReleaseNetPositiveWindows++
    if(dyn.states.some(x=>x.airLimited))recap.afterReleaseAirLimitedWindows++
    recap.afterReleaseWorkJ+=work
   }
   if(cfg.allSamples||[0,1,6,7,24,30,48,49,50,51,54,60,65,70,80,90,99,100,110,120,140,160,170,174,175,190,219].includes(slot)||slot===released)
    recap.samples.push(m)
   if(slot===144)recap.lastDuringHoldout=m;if(slot===219)recap.lastAfterHoldout=m;
   if(s.heatModel){const t=s.heatModel;m.thermal={source:t.profile,meaning:'PARAMETERIZED_MODEL_NOT_ECU',coolantC:t.coolantC,iatC:s.intake,outsideC:t.ambientC,
    metalC:t.metalC,radiatorC:t.radiatorC,releasedFuelJ:t.releasedFuelJ,shaftCombustionJ:t.shaftCombustionJ,
    combustionHeatJ:t.combustionHeatJ,frictionHeatJ:t.frictionHeatJ,balanceErrorJ:t.balanceErrorJ,
    idleOpeningPct:s.valve,idleSource:w.driven?'VM_LOGIC_EXPERIMENT':'MODEL_FALLBACK',rpmSource:'MODEL_SHAFT',guestRpmSource:'VM_CD_X40'}}
   recap.lastConfirmed=m
  }
  if(!terminal){
   obs.stdin.end('0 0 0 0 0 0 0 0\n')
   const last=await reader.next();assert(!last.done);assert.equal(last.value,'OFF '+slots+' '+previous.end)
   assert((await reader.next()).done);cleanOff=true
  }
  const code=await completion;
  assert(terminal?code!==0:code===0)
  for(const v of recap.samples)aggregate({v},'v');aggregate(recap,'lastConfirmed')
  return {mode,cleanOff,code,terminal,...(trace?{trace}:{}),firstStarterOffSlot:released,modelFuelAnchorWord:gate.anchor?.word??null,modelFuelAnchorGs:gate.anchor?.gs??null,modelFuelAnchorGPerCycle:gate.anchor?.perCycleG??null,...recap}
 }finally{clearTimeout(guard);if(obs.exitCode===null)obs.kill()}
}
function selftest(){
 const iac={last:-1,samples:[],reference:null};
 for(let k=0;k<16;k++){
  const j={run:'R',slot:k,start:k*SLOT,end:(k+1)*SLOT,a:{ratio:k===15?.68:.72},b:{ratio:k===15?.32:.28}};
  const c=coldIacNext(iac,1,'R',k+1,j.end,j,true,68);
  if(k<14)assert.equal(c,null);else assert(Math.abs(c.opening-(k===14?68:74.8))<1e-9)
 }
 assert.equal(coldIacNext(iac,1,'R',17,17*SLOT,null,true,68),null)
 const stationary=geometry(null,0,20,0,50,.01);assert(stationary.cylinderGs===0&&stationary.pressure>101324.999);
 const narrow=geometry(60000,550,20,0,0,.01),wide=geometry(60000,550,20,0,100,.01);
 assert(wide.bypassGs>narrow.bypassGs&&wide.cylinderGs>narrow.cylinderGs&&Math.abs(wide.massResidualG)<1e-10);

 const cold={consumed:-1,anchor:null},r={run:'cold',slot:0,start:0,end:SLOT,rpm:540000,fuel:500,acceptedAt:400000,fall:0,angleCode:100};
 assert.equal(qualify(cold,r,'cold',1,SLOT,10,true,false,true).state,'SPARK_HYPOTHESIS_UNAVAILABLE');
 assert.equal(cold.anchor,null);
 const c=qualify(cold,{...r,slot:1,start:SLOT,end:2*SLOT,acceptedAt:800000,fall:2,fuel:12624},'cold',2,2*SLOT,10,true,false,true)
 assert(c.state==='ACTIVE_HYPOTHESIS'&&cold.anchor.word===12624&&Math.abs(c.fuelGs-.84*10/14.7)<1e-12)
 const g={consumed:-1,anchor:null},v={run:'a',slot:0,start:0,end:SLOT,fuel:100,acceptedAt:400000,fall:1,angleCode:75,a:{ratio:.4},b:{ratio:.7}}
 assert.equal(qualify(g,v,'b',1,SLOT,3).state,'NO_CONTIGUOUS_WINDOW')
 const cmd=qualify(g,v,'a',1,SLOT,3);assert.equal(cmd.state,'ACTIVE_HYPOTHESIS')
 assert.equal(qualify(g,v,'a',1,SLOT,3).state,'NO_CONTIGUOUS_WINDOW')
 let a=Object.assign(initial(0,20,false),{rpm:300,throttleGs:.77,bypassGs:.82}),b={...a}
 const cr={state:'FUEL_UNOBSERVED',source:null,fuelGs:null,spark:null},ntc=[0]
 const x=step(a,false,cr,'baseline',ntc),y=step(b,false,cr,'candidate',ntc)
 assert.equal(x.states.at(-1).air,0);assert(y.states.at(-1).air>0);assert.equal(y.states.at(-1).work,0)
 assert(a.rpm<300&&b.rpm<300);assert.equal(x.states.at(-1).starterNm,0);assert.equal(y.states.at(-1).starterNm,0)
}
selftest()
if(process.argv[2]==='--selftest'){console.log('PASS: candidate pumps during unpowered rotation without crank torque, fabricated combustion or stale VM data');process.exit(0)}
assert.equal(process.platform,'linux');assert.equal(process.arch,'x64')
assert(process.argv.length===4||process.argv.length===5,'Usage: node linux-engine-v3-ab.mts EXACT_LINUX_WORKER PRIVATE_RUNTIME_DIR [pedalPct | --cold-catch | --load-air | --compare-iac-sign | --cold-iac]')
const [exe,dir]=process.argv.slice(2,4).map(x=>resolve(x))
const coldIacRun=process.argv[4]==='--cold-iac';const signStudy=process.argv[4]==='--compare-iac-sign',loadStudy=signStudy||process.argv[4]==='--load-air',coldCatch=process.argv[4]==='--cold-catch';const pedal=Number(coldCatch||loadStudy||coldIacRun?'0':process.argv[4]??'0');assert(Number.isInteger(pedal)&&pedal>=0&&pedal<=100)
function pins(){
 for(const [key,expected] of Object.entries(PINS)){
  const path=key==='observer'?exe:join(dir,key)
  assert.equal(createHash('sha256').update(readFileSync(path)).digest('hex'),expected,'Mismatch: '+key)
 }
}
pins();const profile=JSON.parse(readFileSync(join(dir,'normal_dme31.json'),'utf8'))
assert(Array.isArray(profile.ntc)&&profile.ntc.length===1024&&profile.ntc.every(finite))
const cfg={pedal,load:11,intake:20,ect:82,crankLimitS:2,crankMaxMotorRpm:550,earlyReleaseRpm:650}
if(loadStudy){
 const results=[]
 const round=(n,d)=>Number(n.toFixed(d))
 const scenarios=signStudy?[[82,20,64,false,false,1],[82,20,64,false,false,-1],[-20,-20,64,false,false,1],[-20,-20,64,false,false,-1]]:[[82,20,30,true],[82,20,30,false],[82,20,50,false],[82,20,51,true],[82,20,51,false],[82,20,64,true],[82,20,64,false],[82,20,64,false,true],[82,20,68,false],[-20,-20,51,false],[-20,20,51,false]]
 for(const [ect,iat,stepLoad,legacy,frozen=false,windingSign=1] of scenarios){
  const run=await execute('v3-lg1',exe,dir,profile.ntc,{...cfg,ect,intake:iat,windingSign,stepLoad,loadEnd:160,legacyV3Brake:legacy,capture:true,frostThermal:true,freezeValveDuringLoad:frozen})
  const trace=run.trace, at=n=>trace.find(x=>x.slot===n)
  function summarize(x){
   if(!x)return null
   return {slot:x.slot,tSec:round((x.slot+1)*.04,2),brakeNm:round(x.brakeNm,3),rpm:round(x.modelRpm,1),guestRpm:x.guestRpm,
    prevJ1slot:x.priorJ1,high2:x.hso2Prev==null?null:round(x.hso2Prev,4),high3:x.hso3Prev==null?null:round(x.hso3Prev,4),opening:round(x.valve,2),vmIacEligible:x.driven,
    throttleGs:round(x.th,4),bypassGs:round(x.bp,4),sumInletGs:round(x.inlet,4),filteredMafGs:round(x.maf,4),mafAdc:x.adc}
  }
  for(const x of trace){
   assert.equal(x.inlet,x.th+x.bp);assert(x.maf>=0&&x.adc>=0&&x.adc<=1023)
   if(x.driven)assert.equal(x.priorJ1,x.slot-1)
  }
  assert.equal(trace[0].iatAdc,profile.ntc.findIndex(t=>t===iat));assert.equal(trace[0].ectAdc,profile.ntc.findIndex(t=>t===ect))
  assert(trace.every(x=>x.slot<100||!x.starter))
  const low=trace.filter(x=>x.slot>=100&&x.slot<160).reduce((a,b)=>a==null||a.modelRpm>b.modelRpm?b:a,null)
  const r={ect,iat,stepLoad,legacy,frozen,windingSign,windows:trace.length,cleanOff:run.cleanOff,terminal:run.terminal,observedMin:summarize(low),
   points:[99,100,107,120,139,159,160,180,219].map(n=>summarize(at(n))),firstEctAdc:trace[0].ectAdc,firstIatAdc:trace[0].iatAdc,
   maxAirMassResidualG:run.maxManifoldMassResidualG}
  results.push(r);console.error('DONE',ect,iat,stepLoad,legacy,r.windows,r.cleanOff,r.observedMin?.rpm)
 }
 if(signStudy){
  const [pos,neg,coldPos,coldNeg]=results
  assert.deepEqual(coldPos.points,coldNeg.points);assert.equal(coldPos.cleanOff,coldNeg.cleanOff)
  assert(coldPos.points.every(p=>!p||!p.vmIacEligible))
  assert(pos.cleanOff&&pos.points[0].vmIacEligible&&neg.points[0]?.vmIacEligible)
  assert.notDeepEqual(pos.points,neg.points)
 }else{
 const warm=results.filter(x=>x.ect===82)
 assert.deepEqual(warm[0].points,warm[1].points)
 const driven64=warm.find(x=>x.stepLoad===64&&!x.frozen&&!x.legacy),frozen64=warm.find(x=>x.frozen)
 assert(driven64.cleanOff&&frozen64.cleanOff&&driven64.observedMin.vmIacEligible)
 assert(driven64.observedMin.rpm<frozen64.observedMin.rpm)
 assert.equal(frozen64.observedMin.opening,frozen64.points[0].opening)
 assert(driven64.observedMin.opening<driven64.points[0].opening)
 for(const r of warm)assert.deepEqual(r.points[0],warm[0].points[0])
 for(const r of results.filter(r=>r.cleanOff)){assert.equal(r.windows,220);assert(r.points.at(-1).rpm>r.observedMin.rpm)}
 assert(results.some(r=>r.cleanOff&&r.stepLoad>50&&r.ect===82&&!r.legacy&&r.observedMin.rpm>=440&&r.observedMin.rpm<=560))
 }
 pins()
 console.log(JSON.stringify({schema:'v3-load-air/v1',nativeHz:HZ,windowMs:40,source:'Linux observer with Studio plant mirror, 7951; all physical quantities are model hypotheses except guest values and previous-window logic fractions',inputSchedule:'zero RPM startup, closed throttle, no hold; external load 11% / step at slot 100 / 11% at 160',results},null,2));process.exit(0)
}
if(coldIacRun){
 const specs=[]
 for(const iacSign of [0,1,-1]){
  for(const loadStepPct of [11,30,50])specs.push({t:-20,iacSign,loadStepPct,slots:iacSign>=0&&loadStepPct!==50?525:220})
 }
 for(const t of [0,20])for(const iacSign of [0,1])specs.push({t,iacSign,loadStepPct:30,slots:220})
 const rows=[]
 for(let i=0;i<specs.length;i+=5){
  const results=await Promise.all(specs.slice(i,i+5).map(async spec=>({
   spec, result:await execute('v3-lg1',exe,dir,profile.ntc,{...cfg,intake:spec.t,ect:spec.t,iacSign:spec.iacSign,
    loadStep:spec.loadStepPct!==11,loadStepPct:spec.loadStepPct,slots:spec.slots,allSamples:true})
  })));rows.push(...results)
 }
 pins();
 const at=(m,slot)=>m.samples.find(s=>s.slot===slot);
 const get=(t,sign,pct)=>rows.find(x=>x.spec.t===t&&x.spec.iacSign===sign&&x.spec.loadStepPct===pct).result
 for(const {spec,result:m} of rows){
  assert(m.cleanOff&&m.acceptedNativeFrames===spec.slots&&m.maxStarterTorqueAfterReleaseNm===0&&m.firstWork,
   'short cold IAC trial failed or was not a verified clean OFF')
  const active=m.samples.filter(q=>q.iac)
  if(spec.iacSign){
   assert(active.length>0&&active.every(x=>x.iac.sourceSlot===x.slot-1&&x.iac.high2===x.observedPreviousHigh2&&
    x.iac.high3===x.observedPreviousHigh3&&x.iac.opening>=0&&x.iac.opening<=100&&!x.starter))
   assert(m.initialRpm===0&&m.firstStarterOffSlot===get(spec.t,0,spec.loadStepPct).firstStarterOffSlot)
  }else assert.equal(active.length,0)
 }
 const responseAt=(sign,pct)=>at(get(-20,sign,11),144).rpm-at(get(-20,sign,pct),144).rpm
 for(const pct of [30,50]){
  assert(responseAt(1,pct)<responseAt(0,pct)&&responseAt(-1,pct)>responseAt(0,pct));
  const open=at(get(-20,1,pct),144),control=at(get(-20,1,11),144)
  assert(open.iac.opening>control.iac.opening&&open.aperture>control.aperture&&open.iacGs>control.iacGs)
 }
 const point=x=>x==null?null:({slot:x.slot,rpm:x.rpm,cdRpm:x.guest,commandOpening:x.iac?.opening??null,
  sourceSlot:x.iac?.sourceSlot??null,hso2High:x.observedPreviousHigh2,hso3High:x.observedPreviousHigh3,
  modelAperture:x.aperture,modelIacGs:x.iacGs,mafAdc:x.mafAdc,load:x.load})
 const mean=(m,sec)=>{
  const start=m.firstStarterOffSlot+sec*25,x=m.samples.filter(q=>q.slot>=start&&q.slot<start+25);
  if(x.length!==25)return null;
  const avg=k=>Number((x.reduce((sum,q)=>sum+q[k],0)/x.length).toFixed(3));
  return {windows:x.length,modelRpm:avg('rpm'),cdRpm:avg('guest'),modelAperture:avg('aperture'),modelIacGs:avg('iacGs')};
 }
 const brief=({spec,result:m})=>({spec,nativeWindows:m.acceptedNativeFrames,cleanOff:m.cleanOff,firstAdc:m.firstAdc,
  starterOffSlot:m.firstStarterOffSlot,activeColdWindows:m.samples.filter(x=>x.iac).length,firstActive:point(m.samples.find(x=>x.iac)),maxModelRpm:m.maxRpm,
  first1sPeakRpm:Math.max(...m.samples.filter(q=>q.slot>=m.firstStarterOffSlot&&q.slot<m.firstStarterOffSlot+25).map(q=>q.rpm)),
  beforeLoad:point(at(m,99)),endLoad:point(at(m,144)),afterUnload:point(at(m,175)),
  mean5To6s:mean(m,5),mean8To9s:mean(m,8),mean19To20s:mean(m,19)})
 console.log(JSON.stringify({schema:'v3-native-cold-iac/v1',status:'RELATIVE_COLD_IAC_HYPOTHESIS_ONLY',clockHz:HZ,
  noRpmTarget:true,hardwarePolarity:'UNKNOWN',sameSessionPreviousJ1:true,
  droopRelativeToOwnNoStep:{p30:[0,1,-1].map(sign=>responseAt(sign,30)),p50:[0,1,-1].map(sign=>responseAt(sign,50))},
  runs:rows.map(brief)},null,2));process.exit(0)
}
if(coldCatch){
 const coldCfg={...cfg,intake:-20,ect:-20}
 assert.equal(profile.ntc.findIndex(x=>x===-20),960)
 const run=(options={})=>execute('v3-lg1',exe,dir,profile.ntc,{...coldCfg,...options})
 const zero=await run({ect:0,intake:0,outsideC:0})
 const before=await run({anchorComplete:false}),cold=await run(),noLoadStep=await run({loadStep:false})
 const noFuel=await run({cut:'fuel'}),noSpark=await run({cut:'spark'})
 const warm=await run({ect:82,intake:20}),mixedBoundary=await run({intake:20}),coldIat=await run({ect:82})
 pins()
 const sustained=m=>m.cleanOff&&m.code===0&&m.terminal===null&&m.initialRpm===0&&m.firstWork?.sourceSlot===m.firstWork?.slot-1&&
   m.firstWork?.priorHsoFall>0&&m.maxStarterTorqueAfterReleaseNm===0&&m.postStarterContinuousFrames>=125&&m.afterReleasePositiveWorkWindows>=125
 assert.deepEqual([cold.firstAdc.ect,cold.firstAdc.iat],[960,960])
 const zeroAdc=profile.ntc.findIndex(x=>x===0);assert(zeroAdc>=0)
 assert.deepEqual([zero.firstAdc.ect,zero.firstAdc.iat],[zeroAdc,zeroAdc])
 assert.equal(zero.lastConfirmed.thermal.outsideC,0);assert.equal(zero.lastConfirmed.thermal.iatC,0)
 assert(zero.samples.every(p=>p.thermal.idleSource==='MODEL_FALLBACK'))
 // The integrated experimental ledger preserves the cold coolant with warm intake.
 assert.deepEqual([mixedBoundary.firstAdc.ect,mixedBoundary.firstAdc.iat],[cold.firstAdc.ect,warm.firstAdc.iat])
 assert.equal(coldIat.firstAdc.ect,warm.firstAdc.ect);assert.equal(coldIat.firstAdc.iat,960)
 assert.equal(before.nearCatch.priorHsoFall,0);assert.equal(before.beforeLoad,null)
 assert.equal(cold.nearCatch.priorFuelWord,500);assert.equal(cold.modelFuelAnchorWord,cold.nearCatch.nextObservedWord)
 assert.equal(before.states.FUEL_RATIO_OUTSIDE_MODEL>0,true)
 for(const bad of [before,noFuel,noSpark]){
  assert(bad.acceptedNativeFrames>0&&bad.firstStarterOffSlot>0&&bad.firstWork===null&&bad.positiveWorkWindows===0&&
    bad.afterReleasePositiveWorkWindows===0&&bad.maxStarterTorqueAfterReleaseNm===0&&!bad.cleanOff&&bad.terminal?.pc==='BD7E')
 }
 for(const ok of [cold,noLoadStep,warm,coldIat,mixedBoundary])assert(sustained(ok))
 for(const bad of [noFuel,noSpark])assert.equal(bad.lastConfirmed.thermal.combustionHeatJ,0)
 assert(cold.lastConfirmed.thermal.coolantC>-20&&cold.lastConfirmed.thermal.coolantC<0)
 assert.equal(mixedBoundary.lastConfirmed.thermal.outsideC,-20);assert.equal(mixedBoundary.lastConfirmed.thermal.iatC,20)
 assert(cold.lastConfirmed.thermal.combustionHeatJ>0&&cold.lastConfirmed.thermal.frictionHeatJ>0)
 assert.deepEqual(cold.beforeLoad,noLoadStep.beforeLoad)
 assert(cold.lastDuringHoldout.rpm<noLoadStep.lastDuringHoldout.rpm&&cold.lastConfirmed.rpm>cold.lastDuringHoldout.rpm)
 assert(noFuel.maxFilmG===0&&noSpark.maxFilmG>0)
 const bounded=m=>({thermalEnd:m.lastConfirmed.thermal,thermalSamples:m.samples.filter(p=>[0,6,7,24,49,99,100,140,219].includes(p.slot)).map(p=>({slot:p.slot,tSec:Number(((p.slot+1)*.04).toFixed(2)),starter:p.starter,idleOpeningPct:p.thermal.idleOpeningPct,modelRpm:p.rpm,guestRpm:p.guest,coolantC:p.thermal.coolantC,iatC:p.thermal.iatC,idleSource:p.thermal.idleSource})),nativeWindows:m.acceptedNativeFrames,cleanOff:m.cleanOff,terminal:m.terminal,initialRpm:m.initialRpm,firstAdc:m.firstAdc,firstWork:m.firstWork,
  afterOffWindows:m.afterReleaseFrames,positiveWorkAfterOff:m.afterReleasePositiveWorkWindows,continuousAbove350:m.postStarterContinuousFrames,
  starterOffSlot:m.firstStarterOffSlot,maxStarterTorqueAfterReleaseNm:m.maxStarterTorqueAfterReleaseNm,maxRpm:m.maxRpm,maxGuestRpm:m.maxGuestRpm,
  lastRpm:m.lastConfirmed.rpm,coldIdleSource:m.coldIdleSource,firstQualifiedFuelAnchorWord:m.modelFuelAnchorWord,statesAfterOff:m.afterReleaseStates,
  beforeLoad:m.beforeLoad,loadEndRpm:m.lastDuringHoldout?.rpm??null,maxFilmG:m.maxFilmG,maxManifoldResidualG:m.maxManifoldMassResidualG,maxFilmResidualG:m.maxFilmMassResidualG})
 console.log(JSON.stringify({schema:'v3-native-cold-catch/v2',status:'MODEL_COLD_CATCH_PASS',scopeThermal:'EXPERIMENTAL_MODEL_3NODE',historicalHarnessBase:'d32ba946e32abf9cef553c08240908fa7b8e6c8d',clockHz:HZ,
  scope:'Linux x86-64 exact pinned 7951 worker; Studio physics and framing mirror; no desktop GUI, user PC, or physical ECU',unchangedRuntime:true,
  noSeedsNoGovernor:true,injectionIgnition:'Existing dimensionless LG1 hypothesis; not injector duration, electrical edge, or calibrated angle',
  inputSchedule:{...coldCfg,externalPedal:0,load30From:100,load11From:145},nearCatch:cold.nearCatch,
  zeroC:bounded(zero),before:bounded(before),cold:bounded(cold),noLoadStep:bounded(noLoadStep),noFuel:bounded(noFuel),noSpark:bounded(noSpark),
  warm:bounded(warm),coldIat:bounded(coldIat),mixedTemperatureBoundary:{requestedEctC:-20,requestedIatC:20,
   firstAdc:mixedBoundary.firstAdc,status:'SEPARATE_COLD_COOLANT_WARM_INTAKE',end:bounded(mixedBoundary).thermalEnd}},null,2))
 process.exit(0)
}
const lg1=await execute('geometry',exe,dir,profile.ntc,cfg)
const v3=await execute('v3-lg1',exe,dir,profile.ntc,cfg)
const strict=await execute('v3-strict',exe,dir,profile.ntc,cfg)
pins()
const pass=(m)=>m.cleanOff&&m.postStarterContinuousFrames>=125&&m.freePositiveCombustionFrames>=100
const negative=(m)=>m.afterReleasePositiveWorkWindows===0&&m.postStarterContinuousFrames<125
console.log(JSON.stringify({schema:'v3-native-warm-ab/v1',applicationPin:'7a3697eae5e3a7c70e277535b89a8f84dbbe5bca',status:pass(lg1)&&pass(v3)&&negative(strict)?'MODEL_V3_WARM_PASS':'BOUNDARY_ONLY',inputSchedule:{load30From:100,load11From:145,pedal:0},
 platform:'Linux x86-64, isolated application model port with exact unchanged worker; not Windows/AppContainer',clockHz:HZ,cfg,
 unchangedRuntime:true,lg1,v3,strict},null,2))
