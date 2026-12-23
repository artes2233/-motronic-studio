import {balance} from "./energy"
import {calibratedGrossNm, resistanceNm} from "./wot"
// Offline counterpart of host/ApproxM50.cs, warm start, 4 x 10 ms per frame.
// This mode never starts a processor or synthesizes ECU map reads.
export type Gauges={
 mafV:number,tpsV:number,battery:number,o2:number,afr:number,spark:number,injector:number,
 brakeNm:number,holdRpm:number,torque:number,idle:number,dwell:number,fuelCut:boolean,fan:boolean,starter:boolean,running:boolean
}
export type Reading={slot:number;tick:number;rpm:number;ect:number;pedal:number;load:number;air:number;model:Gauges}
const clamp=(v:number,a:number,b:number)=>Math.max(a,Math.min(b,v))
export const keys=['mafV','tpsV','battery','o2','afr','spark','injector','torque','idle','dwell','brakeNm','holdRpm'] as const
export const flags=['fuelCut','fan','starter','running'] as const
// Virtual sensor only; the pedal percentage still drives the mechanical model.
export function throttleVoltage(pedal:number){return .50+(4.80-.50)*(pedal/100)}
export function validReading(f:Reading){
 const m=f.model
 return Number.isSafeInteger(f.slot)&&f.slot>=0&&Number.isFinite(f.rpm)&&f.rpm>=0&&f.rpm<=6800&&Number.isFinite(f.ect)&&f.ect>=0&&f.ect<=122&&
 [f.pedal,f.load,f.air].every((x,i)=>Number.isInteger(x)&&x>=0&&x<=[100,60,50][i])&&!!m&&
 keys.every(k=>Number.isFinite(m[k]))&&m.brakeNm>=0&&m.brakeNm<=320&&Number.isInteger(m.holdRpm)&&(m.holdRpm===0||m.holdRpm>=800&&m.holdRpm<=6400)&&flags.every(k=>typeof m[k]==='boolean')&&Math.abs(m.tpsV-throttleVoltage(f.pedal))<1e-6
}
export type Conditions={coolant?:number,volts?:number,fan?:boolean,leak?:boolean,noLambda?:boolean,retard?:boolean}
export function warmPlant(indicatedCeiling:number|null=null){
 if(indicatedCeiling!==null&&(!Number.isFinite(indicatedCeiling)||indicatedCeiling<=0||indicatedCeiling>1))throw Error('invalid indicated efficiency ceiling')
 let rpm=0,ect=82,airflow=0,battery=12.6,o2=.45,afr=14.7,trim=1,integral=0,time=0,fan=false,slot=0,until=50
 return (pedal:number,load:number,air:number,crank=false,sim:Conditions={},holdRpm=0):Reading=>{
  if(!Number.isInteger(holdRpm)||holdRpm!==0&&(holdRpm<800||holdRpm>6400))throw Error('Цель от 800 до 6400 об/мин')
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
   if(running&&pedal<3){
    const err=target-rpm
    integral=clamp(integral+err*.28*dt,-25,62)
    idle=clamp(base+err*.14+integral+(rpm<680?35:rpm<760?16:0),12,98)
    kick=clamp(err*.045,-4,14)
   }
   const area=.24*(idle/100)+.76*(pedal/100)**1.35
   const effRpm=Math.max(rpm,starter?180:0),ve=.72+.16*Math.min(1,effRpm/4200)-.06*Math.max(0,(effRpm-5200)/1300)
   const goal=.002*effRpm*(.06+.94*area)*ve*16+(sim.leak?1.8:0)
   airflow=running||starter?airflow+(goal-airflow)*dt*10:0
   const mafV=clamp(1.90+.215*airflow**.515,1.90,5.05),tpsV=throttleVoltage(pedal)
   const spark=clamp(9+rpm/6500*24-pedal/100*6+(1-warm)*3+kick-(sim.retard?6:0),4,40)
   const dwell=clamp(2.7+(13.2-battery)*.38,1.8,4.8)
   const fuelCut=(running&&pedal<2&&rpm>1800)||rpm>=6500||(!running&&!starter)
   const airCyl=effRpm>1?airflow/Math.max(effRpm/120*6,1):0
   let injector=0, commandAfr=14.7
   if(fuelCut)afr=running?22:14.7
   else{
    const ratio=14.7/Math.max(.7,(1+.42*(1-warm))*(pedal>75?1.14:1)*trim)
    commandAfr=ratio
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
   const eff=Math.max(.65,1-((spark-24)/45)**2)+(running&&pedal<3&&rpm<target-40?.14:0)
   const gross=fuelCut?0:calibratedGrossNm(Math.min(245,(airflow*5.2+8.5)*eff),rpm,pedal,ect,air)
   const losses=resistanceNm(rpm)
   const power=indicatedCeiling===null?null:balance(airflow,commandAfr,rpm,gross,losses,pedal,ect,fuelCut,indicatedCeiling)
   const torque=power&&power.weight>0?power.indicatedNm:gross
   const drag=load/100*(load<=50?18:58+(load-50)*1.55)*Math.min(1,(rpm/900)**1.2)
   // Absorption only. Limit angular acceleration using the torque balance, as in ApproxM50.cs.
   const drive=(starter&&rpm<550?68:0)+torque-losses
   const brakeNm=holdRpm?clamp(drive-(holdRpm-rpm)*(2*3.14159265/60)*.22/Math.max(.08,dt),0,320):drag
   const omega=rpm*(2*3.14159265/60)+(drive-brakeNm)/.22*dt
   rpm=clamp(omega*(60/(2*3.14159265)),0,6800)
   if(sim.fan||ect>=97)fan=true
   else if(ect<=91)fan=false
   const heat=running?(.18+airflow*.018)*(fuelCut?.6:1):0
   const stat=ect>=88?1:ect<82?.35:.35+.65*(ect-82)/6
   ect=sim.coolant??clamp(ect+(heat-(fan?.028:.0085)*stat*(ect-air))*dt,air,122)
   if(sim.volts===undefined)battery+=((starter&&rpm<450?10.1:rpm>650?14-(fan?.35:0):12.6)-battery)*dt*8
   model={holdRpm,brakeNm,mafV,tpsV,battery,o2,afr,spark,injector,torque,idle,dwell,fan,starter,running,fuelCut}
  }
  return {slot:slot++,tick:slot*320000,rpm:Math.round(rpm*1000)/1000,ect,pedal,load,air,model}
 }
}

