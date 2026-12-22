// Runs only the pinned read-only Linux B25 observer. No transport other than its existing stdin frames.
import {spawn} from 'node:child_process'
import {createHash} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {createInterface} from 'node:readline'
import {resolve,join} from 'node:path'
import assert from 'node:assert/strict'
import {advanceTorque} from '../editor/src/torqueBalance.ts'

const PINS={
 observer:'7ec20ef43bd1aac06dc7a4dcc3084c33cea2815dab81b5a80d578fd26fa402d3',
 '7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'stand_zero.boot.csv':'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83',
 'normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60'
}
const HZ=12000000,SLOT=480000,BOOT=120,STOP=220,STEP_ON=145,STEP_OFF=183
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
function qualify(state,observed,run,slot,expectedStart,air){
 if(!observed||observed.run!==run||observed.slot!==slot-1||observed.end!==expectedStart||
    observed.start>=observed.end||observed.end-observed.start>SLOT+199||observed.slot<=state.consumed)
  return {state:'NO_CONTIGUOUS_WINDOW',source:null,fuelGs:null,spark:null}
 state.consumed=observed.slot
 const source=observed,raw=observed.fuel
 if(raw===null||!Number.isInteger(observed.acceptedAt)||observed.acceptedAt<observed.start||observed.acceptedAt>observed.end)
  return {state:'FUEL_UNOBSERVED',source,fuelGs:null,spark:null}
 if(!state.anchor&&raw>0&&air>=.3&&air<300)state.anchor={word:raw,gs:.84*air/14.7}
 if(!state.anchor)return {state:'NO_FUEL_ANCHOR',source,fuelGs:null,spark:null}
 const ratio=raw/state.anchor.word
 if(ratio>4)return {state:'FUEL_RATIO_OUTSIDE_MODEL',source,fuelGs:null,spark:null}
 const fuelGs=state.anchor.gs*ratio,spark=78-.75*observed.angleCode
 if(!observed.fall)return {state:'SPARK_HYPOTHESIS_UNAVAILABLE',source,fuelGs,spark:null}
 if(!finite(spark)||spark< -25||spark>55)return {state:'ANGLE_OUTSIDE_MODEL',source,fuelGs,spark:null}
 return {state:'ACTIVE_HYPOTHESIS',source,fuelGs,spark}
}
function analog(s,ntc){
 const quant=(volts,div,offset=0)=>clamp(Math.round((volts-offset)/div),0,1023)
 const temp=v=>ntc.reduce((best,t,i)=>Math.abs(t-Math.round(v))<Math.abs(ntc[best]-Math.round(v))?i:best,0)
 const v=clamp(1.90+.215*(s.throttleGs+s.bypassGs)**.515,1.90,5.05)
 return [quant(v,.003175,1.899),quant(.5,.005),quant(s.battery,.017025),quant(s.lambdaV,.00125),temp(20),temp(82)]
}
function plant(initial,load,cmd,feedback,ntc){
 const s={...initial};let torque=0,work=0,maxResidual=0,pumpingNm=0,brakeNm=0
 for(let i=0;i<4;i++){
  const rpm=s.rpm,dt=.01
  const vmIdle=feedback&&cmd.source&&rpm>350
  if(vmIdle){
   const desired=clamp(.5+.85*(cmd.source.b.ratio-cmd.source.a.ratio-.2896),0,1)*100
   s.valve+=(desired-s.valve)*(1-Math.exp(-dt/.18))
  }else s.valve=28
  const vEff=.72+.16*Math.min(1,rpm/4200)-.06*Math.max(0,(rpm-5200)/1300)
  const factor=rpm>350?.002*rpm*vEff*16:0
  s.throttleGs+=(factor*.06-s.throttleGs)*.1;s.bypassGs+=(factor*.94*.24*s.valve/100-s.bypassGs)*.1
  const air=s.throttleGs+s.bypassGs
  // The unfed control uses the same mechanical model but supplies its own hypothesis for fuel and angle.
  const fuel=feedback?(cmd.fuelGs??0):.84*air/14.7,angle=feedback?cmd.spark:20
  const active=feedback?cmd.state==='ACTIVE_HYPOTHESIS':rpm>350
  brakeNm=load*Math.min(1,(rpm/900)**1.2)
  pumpingNm=2+.003*rpm
  const x=advanceTorque({rpm,dt,airGs:air,fuelGs:fuel,sparkDeg:angle,
   fuelEnabled:fuel>0,sparkEnabled:active,starterNm:0,brakeNm,frictionNm:6+.013*rpm,pumpingNm})
  const mixture=active&&fuel>0?clamp(.49+.39*Math.tanh((14.7-air/fuel)*2.7),.07,.88):.07
  s.lambdaV+=(mixture-s.lambdaV)*.06;s.battery+=((rpm>650?14:12.6)-s.battery)*.08
  s.rpm=x.rpm;torque=x.combustionNm;work+=x.combustionJ;maxResidual=Math.max(maxResidual,Math.abs(x.residualJ))
 }
 return {s,torque,work,maxResidual,brakeNm,adc:analog(s,ntc)}
}
async function execute(mode,exe,dir,ntc,bootstrapAir){
 const id=mode+'-native';let prev=null,bootDigest=createHash('sha256'),off=false,contextFault=null
 const encoder=new TextEncoder()
 const obs=spawn(exe,['stand_zero.boot.csv'],{cwd:dir,stdio:['pipe','pipe','pipe']})
 obs.stdin.on('error',()=>{})
 const completion=new Promise((ok,bad)=>{obs.once('error',bad);obs.once('close',ok)})
 const reader=createInterface({input:obs.stdout,crlfDelay:Infinity})[Symbol.asyncIterator]()
 let stdErr='';obs.stderr.on('data',b=>{if(stdErr.length<500)stdErr+=b.toString().slice(0,500)})
 const guard=setTimeout(()=>obs.kill(),45000)
 let s={rpm:840,valve:28,throttleGs:bootstrapAir*.48,bypassGs:bootstrapAir*.52,lambdaV:.45,battery:13.8}
 const feedback=mode==='feedback',gate={consumed:-1,anchor:null};let first=null;const uniqueWords=new Set(),uniqueAngles=new Set()
 const stats={states:{},feedbackFrames:0,positiveCombustionFrames:0,activeNativeWindows:0,matchedRpmEchoFrames:0,lastMacroSlot:null,
  maxObservationToApplicationMs:0,maxObservationToConfirmationMs:0,frozenFuelRpmEffectFrames:0,frozenAngleRpmEffectFrames:0,maxFrozenFuelDeltaRpm:0,maxFrozenAngleDeltaRpm:0,fuelDifferenceWitness:null,modelRpmEffectFrames:0,mafAdcEffectFrames:0,lambdaAdcEffectFrames:0,actuationOffRpmEffectFrames:0,
  idleAirEffectAdcFrames:0,maxResidualJ:0,mapHitSum:0,guestRpmSampleCount:0,guestRpmRange:[Infinity,0],stages:{},samples:[]}
 try{
  for(let slot=0;slot<STOP;slot++){
   const beforeLoad=slot<STEP_ON, load=beforeLoad||slot>=STEP_OFF?0:13
   const seed=slot<BOOT
   const cmd=seed?null:qualify(gate,prev,id,slot,prev.end,s.throttleGs+s.bypassGs)
   const dyn=seed?null:plant(s,load,cmd,feedback,ntc)
   const rpm=seed?(slot<50?0:slot<80?230000:840000):Math.round(dyn.s.rpm*1000)
   const adc=seed?[126,100,811,360,728,240]:dyn.adc
   assert(rpm>=0&&rpm<=6800000)
   const sent=sentFrame(slot,rpm,adc)
   obs.stdin.write('1 '+[rpm,...adc].join(' ')+'\n')
   let j1=null,j2=null,snap=null,hits=0
   for(let i=0;i<103;i++){
    const q=await reader.next()
    if(q.done){contextFault={slot,phase:seed?'SAME_BOOTSTRAP':'POWER_BALANCE',lastConfirmedSlot:prev?.slot??null,faultClass:stdErr.match(/^(VM_FAULT|INVALID_IAC_WINDOW|INVALID_LOGICAL_IO_WINDOW)/)?.[1]??'UNKNOWN'};break;}
    const [kind,...v]=q.value.split(' '),row=v.map(field)
    if(kind==='J1'){assert(!j1);j1=row}
    else if(kind==='J2'){assert(!j2);j2=row}
    else if(kind==='H'){assert(row.length===6);hits++}
    else if(kind==='S'){snap=validate(id,sent,prev,j1,j2,row,hits);break}
    else throw new Error('Unexpected observer frame')
   }
   if(contextFault)break
   assert(snap)
   stats.matchedRpmEchoFrames++;
   if(seed){bootDigest.update(encoder.encode(JSON.stringify({...snap,run:'shared-bootstrap'})+'\n'))}
   else{
    stats.lastMacroSlot=slot;const status=feedback?cmd.state:'CONTROL_NATIVE_OUTPUT_IGNORED';stats.states[status]=(stats.states[status]??0)+1;
    stats.mapHitSum+=snap.maps
    if(snap.cd>0){stats.guestRpmSampleCount++;stats.guestRpmRange[0]=Math.min(stats.guestRpmRange[0],snap.cd*40);stats.guestRpmRange[1]=Math.max(stats.guestRpmRange[1],snap.cd*40)}
    if(dyn.work>0)stats.positiveCombustionFrames++
    stats.maxResidualJ=Math.max(stats.maxResidualJ,dyn.maxResidual)
    if(feedback){
     if(cmd.source)stats.feedbackFrames++
     if(cmd.state==='ACTIVE_HYPOTHESIS'){
      stats.activeNativeWindows++;
      stats.maxObservationToApplicationMs=Math.max(stats.maxObservationToApplicationMs,(snap.start-cmd.source.acceptedAt)*1000/HZ)
      stats.maxObservationToConfirmationMs=Math.max(stats.maxObservationToConfirmationMs,(snap.end-cmd.source.acceptedAt)*1000/HZ)
      uniqueWords.add(cmd.source.fuel);uniqueAngles.add(cmd.source.angleCode)
      if(!first)first={fuelGs:cmd.fuelGs,spark:cmd.spark}
      const frozenFuel=plant(s,load,{...cmd,fuelGs:first.fuelGs},true,ntc)
      const frozenAngle=plant(s,load,{...cmd,spark:first.spark},true,ntc)
      const fuelDelta=Math.abs(Math.round(frozenFuel.s.rpm*1000)-rpm)/1000
      const angleDelta=Math.abs(Math.round(frozenAngle.s.rpm*1000)-rpm)/1000
      if(fuelDelta>0){
       stats.frozenFuelRpmEffectFrames++
       if(fuelDelta>stats.maxFrozenFuelDeltaRpm){
        stats.maxFrozenFuelDeltaRpm=fuelDelta
        stats.fuelDifferenceWitness={slot,sourceSlot:cmd.source.slot,rpm:rpm/1000,counterfactualRpm:Math.round(frozenFuel.s.rpm*1000)/1000}
       }
      }
      if(angleDelta>0)stats.frozenAngleRpmEffectFrames++
      stats.maxFrozenAngleDeltaRpm=Math.max(stats.maxFrozenAngleDeltaRpm,angleDelta)
      // Counterfactuals are not sent to the guest; change exactly one link at identical initial state.
      const gateOff=plant(s,load,{...cmd,state:'SPARK_HYPOTHESIS_UNAVAILABLE',spark:null},true,ntc)
      const nominal=plant(s,load,cmd,false,ntc)
      const fixedIac=plant(s,load,{...cmd,source:null},true,ntc)
      if(Math.round(gateOff.s.rpm*1000)!==rpm)stats.actuationOffRpmEffectFrames++
      if(Math.round(nominal.s.rpm*1000)!==rpm)stats.modelRpmEffectFrames++
      if(nominal.adc[0]!==adc[0])stats.mafAdcEffectFrames++
      if(nominal.adc[3]!==adc[3])stats.lambdaAdcEffectFrames++
      if(fixedIac.adc[0]!==adc[0])stats.idleAirEffectAdcFrames++
     }else assert.equal(dyn.work,0,'Never invent combustion on an unqualified slot')
    }
    const stage=beforeLoad?'preload':slot<STEP_OFF?'loaded':'released';
    const recap=stats.stages[stage]??{frames:0,rpmMin:Infinity,rpmMax:0,lastRpm:0}
    recap.frames++;recap.rpmMin=Math.min(recap.rpmMin,rpm/1000);recap.rpmMax=Math.max(recap.rpmMax,rpm/1000);recap.lastRpm=rpm/1000;stats.stages[stage]=recap
    if([BOOT,STEP_ON-1,STEP_ON,STEP_OFF-1,STEP_OFF,STOP-1].includes(slot))stats.samples.push({slot,
      consumedSlot:feedback?cmd.source?.slot??null:null,status:feedback?cmd.state:'MODEL_ONLY_NO_VM_FEEDBACK',
      rpm:rpm/1000,guestCdRpm:40*snap.cd,modelMafAdc:adc[0],modelLambdaAdc:adc[3],brakeNm:+dyn.brakeNm.toFixed(4),
      modelCombustionNm:+dyn.torque.toFixed(4)})
    s=dyn.s
   }
   prev=snap
  }
  if(!contextFault){
   obs.stdin.end('0 0 0 0 0 0 0 0\n')
   const last=await reader.next();assert(!last.done);assert.equal(last.value,'OFF '+STOP+' '+prev.end)
   const eof=await reader.next();assert(eof.done);off=true
  }
  const code=await completion;
  assert(contextFault?code!==0:code===0)
  return {mode,status:off?'CLEAN_OFF':'VM_TERMINATED',clockHz:HZ,forcedBootstrapFrames:BOOT,
   completedNativeFrames:stats.matchedRpmEchoFrames,dynamicFrames:Math.max(0,stats.matchedRpmEchoFrames-BOOT),nativeExitCode:code,
   receiptComparisonHash:bootDigest.digest('hex'),cleanOff:off,contextFault,distinctQualifiedFuelWords:uniqueWords.size,distinctQualifiedAngleCodes:uniqueAngles.size,...stats}
 }finally{clearTimeout(guard);if(obs.exitCode===null)obs.kill();}
}
function selftest(){
 const r={run:'a',slot:2,start:960000,end:1440000,fuel:100,acceptedAt:1439900,angleCode:78,fall:1};
 const g={consumed:-1,anchor:null}
 assert.equal(qualify(g,r,'b',3,1440000,4).state,'NO_CONTIGUOUS_WINDOW')
 assert.equal(qualify(g,r,'a',4,1920000,4).state,'NO_CONTIGUOUS_WINDOW')
 assert.equal(qualify(g,r,'a',3,1440000,4).state,'ACTIVE_HYPOTHESIS')
 assert.equal(qualify(g,r,'a',3,1440000,4).state,'NO_CONTIGUOUS_WINDOW')
 const n={...r,slot:3,start:1440000,end:1920000,acceptedAt:1919998,fall:0}
 const b=qualify(g,n,'a',4,1920000,4);assert.equal(b.state,'SPARK_HYPOTHESIS_UNAVAILABLE')
 assert.equal(plant({rpm:840,valve:28,throttleGs:2,bypassGs:2,lambdaV:.45,battery:13.8},0,{...b,source:null},true,[0]).work,0)
 assert.equal(qualify(g,{...n,slot:4,start:1920000,end:2400000,fuel:null},'a',5,2400000,4).state,'FUEL_UNOBSERVED')
}
selftest()
if(process.argv[2]==='--selftest'){console.log('PASS: closed-loop qualification rejects wrong run, gap, duplicate and unsupported ignition');process.exit(0)}
assert.equal(process.platform,'linux');assert.equal(process.arch,'x64')
assert.equal(process.argv.length,4,'Usage: node linux-engine-feedback-witness.mts EXACT_LINUX_WORKER PRIVATE_RUNTIME_DIR')
const [exe,dir]=process.argv.slice(2).map(x=>resolve(x))
function pins(){
 for(const [key,expected] of Object.entries(PINS)){
  const path=key==='observer'?exe:join(dir,key);
  assert.equal(createHash('sha256').update(readFileSync(path)).digest('hex'),expected,'Mismatch: '+key)
 }
}
pins()
const profile=JSON.parse(readFileSync(join(dir,'normal_dme31.json'),'utf8'))
assert(Array.isArray(profile.ntc)&&profile.ntc.length===1024&&profile.ntc.every(finite))
const control=await execute('control',exe,dir,profile.ntc,4.2)
const feedback=await execute('feedback',exe,dir,profile.ntc,4.2)
pins()
assert.equal(control.receiptComparisonHash,feedback.receiptComparisonHash,'Bootstrap unlike control')
console.log(JSON.stringify({schema:'native-linux-b25-feedback-witness/v1',status:control.cleanOff&&feedback.cleanOff&&feedback.activeNativeWindows>0&&feedback.actuationOffRpmEffectFrames>0&&feedback.frozenFuelRpmEffectFrames>0?
 'CLOSED_LOOP_HYPOTHESIS_WITNESSED':'BOUNDARY_ONLY',platform:'Linux x86-64, not Windows/AppContainer',clockHz:HZ,
 unchangedRuntime:true,applicationPin:'787af83f113aef4e3b09f7346b75f846a802b275',loadPlan:{stepOnSlot:STEP_ON,stepOffSlot:STEP_OFF,requestedNm:13},pins:PINS,
 sourceClaims:{rpm:'S echoes RPM; guest CD separately',adc:'sent model values, not echoed by guest',combustion:'parameterized simulated shaft, not a physical measurement'},
 control,feedback},null,2))
