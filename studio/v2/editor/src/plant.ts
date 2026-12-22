import type {advanceTorque} from './torqueBalance'
// Offline counterpart of host/ApproxM50.cs, warm start, 4 x 10 ms per frame.
// This mode never starts a processor or synthesizes ECU map reads.
export type Gauges={
 mafV:number,tpsV:number,battery:number,o2:number,afr:number,spark:number,injector:number,
 brakeNm:number,holdRpm:number,torque:number,idle:number,dwell:number,fuelCut:boolean,fan:boolean,starter:boolean,running:boolean,
 v3AirFilm?:unknown,coupling?:unknown,balance?:ReturnType<typeof advanceTorque>,throttleAirGs?:number,iacAirGs?:number,airGs?:number,idleControl?:'MODEL_LEGACY'|'MODEL_FALLBACK'|'MODEL_FIXTURE'|'VM_LOGIC_EXPERIMENT'
}
export type Reading={slot:number;tick:number;rpm:number;ect:number;pedal:number;load:number;air:number;model:Gauges}
const clamp=(v:number,a:number,b:number)=>Math.max(a,Math.min(b,v))
export const keys=['mafV','tpsV','battery','o2','afr','spark','injector','torque','idle','dwell','brakeNm','holdRpm'] as const
export const flags=['fuelCut','fan','starter','running'] as const
// Virtual sensor only; the pedal percentage still drives the mechanical model.
export function throttleVoltage(pedal:number){return .50+(4.80-.50)*(pedal/100)}
export function validReading(f:Reading,frostLabIntake?:-20|20){
 const frostLab=frostLabIntake===-20||frostLabIntake===20
 const m=f.model
 return Number.isSafeInteger(f.slot)&&f.slot>=0&&Number.isFinite(f.rpm)&&f.rpm>=0&&f.rpm<=6800&&Number.isFinite(f.ect)&&f.ect>=(frostLab?-20:0)&&f.ect<=122&&
 [f.pedal,f.load].every((x,i)=>Number.isInteger(x)&&x>=0&&x<=[100,60][i])&&
 (frostLab?f.air===frostLabIntake:Number.isInteger(f.air)&&f.air>=0&&f.air<=50)&&!!m&&
 keys.every(k=>Number.isFinite(m[k]))&&m.brakeNm>=0&&m.brakeNm<=320&&Number.isInteger(m.holdRpm)&&(m.holdRpm===0||m.holdRpm>=800&&m.holdRpm<=6400)&&flags.every(k=>typeof m[k]==='boolean')&&Math.abs(m.tpsV-throttleVoltage(f.pedal))<1e-6
}
export type Conditions={outsideC?:number,fuelScale?:number,coolant?:number,volts?:number,fan?:boolean,leak?:boolean,noLambda?:boolean,retard?:boolean,
 balanceStep?:typeof advanceTorque,actuation?:{source:'VM_RATIO_MODEL_ANCHOR';fuelGs:number;sparkDeg:number|null},cutFuel?:boolean,cutSpark?:boolean,
 iacFixture?:{hso2High:number,hso3High:number,sign:1|-1}}
// Synthetic model test input; never decoded or displayed as a native output.
export function warmPlant(){
 let rpm=0,ect=82,airflow=0,throttleAirGs=0,iacAirGs=0,idlePosition=75,battery=12.6,o2=.45,afr=14.7,trim=1,integral=0,time=0,fan=false,slot=0,until=50
 return (pedal:number,load:number,air:number,crank=false,sim:Conditions={},holdRpm=0):Reading=>{
  if(!Number.isInteger(holdRpm)||holdRpm!==0&&(holdRpm<800||holdRpm>6400))throw Error('Цель от 800 до 6400 об/мин')
  if(sim.fuelScale!==undefined&&!(sim.fuelScale>=.8&&sim.fuelScale<=1.2))throw Error("Диапазон топлива")
  if(sim.balanceStep&&holdRpm)throw Error('Для баланса момента отключите удержание оборотов')
  if(sim.actuation&&(!sim.balanceStep||sim.actuation.source!=='VM_RATIO_MODEL_ANCHOR'||!Number.isFinite(sim.actuation.fuelGs)||sim.actuation.fuelGs<0||
    !(sim.actuation.sparkDeg===null||Number.isFinite(sim.actuation.sparkDeg))))throw Error('Неквалифицированный вход виртуального исполнительного устройства')
  const iac=sim.iacFixture
  if(iac&&!([iac.hso2High,iac.hso3High].every(x=>x>=0&&x<=1)&&(iac.sign===1||iac.sign===-1)&&holdRpm===0))throw Error('Проверка РХХ требует корректных долей и свободных оборотов')
  const outsideC=sim.outsideC??20 // Surroundings, not IAT. WarmPlant is a non-frost fixture.
  if(!Number.isFinite(outsideC)||outsideC<0||outsideC>50)throw Error('Вне области внешней температуры тёплого стенда')
  if(sim.coolant!==undefined)ect=sim.coolant
  if(sim.volts!==undefined)battery=sim.volts
  if(crank&&rpm<500)until=slot+50
  if(rpm>650)until=0
  const starter=slot<until,dt=.01
  let model!:Gauges
  for(let i=0;i<4;i++){
   time+=dt
   const running=rpm>350,warm=clamp((ect-10)/60,0,1),target=1150*(1-warm)+850*warm,base=68*(1-warm)+28*warm
   let idle=clamp(base+(pedal>25?12:0),12,98),kick=0
   const useIac=!!iac&&running&&pedal<3&&ect>=75&&ect<=95
   if(useIac){
    const desired=100*clamp(.5+iac.sign*.85*(iac.hso3High-iac.hso2High-.2896),0,1)
    idle=idlePosition+(desired-idlePosition)*(1-Math.exp(-dt/.18))
   } else if(!sim.balanceStep&&running&&pedal<3){
    const err=target-rpm
    integral=clamp(integral+err*.28*dt,-25,62)
    idle=clamp(base+err*.14+integral+(rpm<680?35:rpm<760?16:0),12,98)
    kick=clamp(err*.045,-4,14)
   }
   idlePosition=idle
   const effRpm=Math.max(rpm,starter?180:0),ve=.72+.16*Math.min(1,effRpm/4200)-.06*Math.max(0,(effRpm-5200)/1300)
   const factor=.002*effRpm*ve*16
   throttleAirGs=running||starter?throttleAirGs+(factor*(.06+.94*.76*(pedal/100)**1.35)-throttleAirGs)*dt*10:0
   iacAirGs=running||starter?iacAirGs+(factor*.94*.24*(idle/100)-iacAirGs)*dt*10:0
   const airGs=throttleAirGs+iacAirGs
   // The offline fault represents unmetered post-MAF air. Do not feed it to the meter.
   airflow=airGs+(running||starter?(sim.leak?1.8:0):0)
   const mafV=clamp(1.90+.215*airGs**.515,1.90,5.05),tpsV=throttleVoltage(pedal)
   const spark=clamp(9+rpm/6500*24-pedal/100*6+(1-warm)*3+kick-(sim.retard?6:0),4,40)
   const dwell=clamp(2.7+(13.2-battery)*.38,1.8,4.8)
   const fuelCut=!!(sim.balanceStep&&sim.cutFuel)||(running&&pedal<2&&rpm>1800)||rpm>=6500||(!running&&!starter)
   const airCyl=effRpm>1?airflow/Math.max(effRpm/120*6,1):0
   let injector=0
   if(fuelCut)afr=running?22:14.7
   else{
    const ratio=14.7/Math.max(.7,(1+.42*(1-warm))*(pedal>75?1.14:1)*trim)/(sim.fuelScale??1)
    injector=clamp(airCyl/ratio/(190.2*.745/60)*1000+.72+(13.8-battery)*.08,1.2,24)
    afr+=(clamp(ratio,11,18.5)-afr)*dt*6
   }
   const loop=!sim.noLambda&&running&&!fuelCut&&ect>50&&pedal<75
   let voltage=fuelCut?.07:pedal>=75&&running?.88:running?(afr<14.2?.72:.52):.45
   if(loop){
    const hz=clamp(.55+(rpm-800)/3000,.55,2)
    voltage=.49+.39*Math.tanh((14.7-(afr+.28*Math.sin(2*Math.PI*hz*time)))*5.8)
    trim=clamp(trim+(.45-o2)*.04*dt,.85,1.15)
   }
   if(sim.noLambda)voltage=.45
   o2+=(voltage-o2)*dt*(loop||fuelCut?12:6)
   const eff=Math.max(.65,1-((spark-24)/45)**2)+(!useIac&&running&&pedal<3&&rpm<target-40?.14:0)
   let torque=fuelCut?0:Math.min(245,(airflow*5.2+8.5)*eff)
   if(sim.fuelScale!==undefined&&running&&!fuelCut){
    const energy=.45*43000*(airflow/Math.max(afr,1))/Math.max(1,rpm*Math.PI/30)
    torque=Math.min(energy,torque*clamp(1-.014*(afr-12.65)**2,.45,1))
   }
   const drag=load/100*(load<=50?18:58+(load-50)*1.55)*Math.min(1,(rpm/900)**1.2)
   // Absorption only. Limit angular acceleration using the torque balance, as in ApproxM50.cs.
   const drive=(starter&&rpm<550?68:0)+torque-(8+.016*rpm)
   const brakeNm=holdRpm?clamp(drive-(holdRpm-rpm)*(2*3.14159265/60)*.22/Math.max(.08,dt),0,320):drag
   const omega=rpm*(2*3.14159265/60)+(drive-brakeNm)/.22*dt
   // The estimated injector quantity is determined by the simulated command, not by the lambda display.
   // 190.2 cc/min, .745 g/cc and the battery offset are *illustrative* existing plant parameters.
   const deadMs=.72+(13.8-battery)*.08
   const fuelGs=sim.actuation?sim.actuation.fuelGs:fuelCut?0:(effRpm/120*6)*Math.max(0,injector-deadMs)/1000*(190.2*.745/60)
   const balance=sim.balanceStep?.({rpm,dt,airGs:airflow,fuelGs,sparkDeg:sim.actuation?sim.actuation.sparkDeg:spark,
    fuelEnabled:!sim.cutFuel&&(sim.actuation?true:!fuelCut),sparkEnabled:!sim.cutSpark,starterNm:starter&&rpm<550?68:0,brakeNm,
    frictionNm:6+.013*rpm,pumpingNm:(2+.003*rpm)*(1-.7*pedal/100)})
   if(balance){rpm=balance.rpm;torque=balance.combustionNm}
   else rpm=clamp(omega*(60/(2*3.14159265)),0,6800)
   if(sim.fan||ect>=97)fan=true
   else if(ect<=91)fan=false
   const heat=(balance?balance.combustionJ>0:running&&!fuelCut&&torque>0)?.18+airflow*.018:0
   const stat=ect>=88?1:ect<82?.35:.35+.65*(ect-82)/6
   ect=sim.coolant??clamp(ect+(heat-(fan?.028:.0085)*stat*(ect-outsideC))*dt,0,122)
   if(sim.volts===undefined)battery+=((starter&&rpm<450?10.1:rpm>650?14-(fan?.35:0):12.6)-battery)*dt*8
   model={balance,holdRpm,brakeNm,mafV,tpsV,battery,o2,afr,spark,injector,torque,idle,dwell,fan,starter,running,fuelCut,
     throttleAirGs,iacAirGs,airGs,idleControl:useIac?'MODEL_FIXTURE':iac?'MODEL_FALLBACK':'MODEL_LEGACY'}
  }
  return {slot:slot++,tick:slot*320000,rpm:Math.round(rpm*1000)/1000,ect,pedal,load,air,model}
 }
}
