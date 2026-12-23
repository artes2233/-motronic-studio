// V3 MODEL_ONLY, no OEM conversion or command provider. Mirror of host/V3AirFilm.cs for Linux tests.
export const V3_MODEL='MODEL_ONLY_V3_AIR_FILM'
export const V3_LG1_MODEL='MODEL_ONLY_V3_WITH_LG1_ACTUATION'
export type AirV3={massKg:number;pressurePa:number;throttleGs:number;iacGs:number;cylinderGs:number;freshGs:number;mafGs:number;residualG:number}
const P0=101325,R=287.05,G=1.4,V=.0042,D=.002494,critical=P0*(2/(G+1))**(G/(G-1))
const clamp=(v:number,a:number,b:number)=>Math.max(a,Math.min(b,v))
const valid=(v:number,a:number,b:number)=>Number.isFinite(v)&&v>=a&&v<=b
// V3-only model of the bench brake. Original 0..50% and 100% settings retained.
export function v3ManualBrakeNm(percent:number,rpm:number){
 if(!valid(percent,0,100)||!valid(rpm,0,6800))throw Error('V3_BRAKE_OUTSIDE_MODEL')
 const halfGain=18,fullGain=58+50*1.55
 return percent/100*(halfGain+(fullGain-halfGain)*Math.max(0,(percent-50)/50))*Math.min(1,(rpm/900)**1.2)
}
function flux(p:number,t:number){
 if(p>=P0)return 0
 const z=Math.max(critical,p)/P0
 return P0*Math.sqrt(Math.max(0,2*G/((G-1)*R*t)*(z**(2/G)-z**((G+1)/G))))
}
function cylinder(p:number,rpm:number,rt:number){
 const shape=.78+.18*Math.exp(-.5*((rpm-4700)/1950)**2)-.05*Math.max(0,(rpm-5800)/1700)**1.4
 return D*rpm/120*p/rt*clamp(shape*(.8+.2*clamp(p/P0,.15,1.05)),.42,.96)
}
export function stepV3Air(old:AirV3|null,rpm:number,pedal:number,valve:number,ambient:number,ect:number,dt:number):AirV3{
 if(!valid(rpm,0,6800)||!valid(pedal,0,100)||!valid(valve,0,100)||!valid(ambient,-30,100)||!valid(ect,-40,125)||!valid(dt,1e-6,.05))throw Error('V3_AIR_OUTSIDE_MODEL')
 if(old!==null&&(!Number.isFinite(old.massKg)||old.massKg<=0||!Number.isFinite(old.mafGs)||old.mafGs<0))throw Error('V3_AIR_INVALID_HISTORY')
 const t=ambient+273.15,rt=R*(t+.22*Math.max(0,ect-ambient)),q=pedal/100
 const a=1.6e-6+2.45e-3*(.24*q+.76*q**2.1),b=1.4e-6+3.8e-5*(valve/100)**1.15
 const initial=old?.massKg??P0*V/rt;let mass=initial,maf=old?.mafGs??0,ia=0,ib=0,ic=0,pressure=0
 const n=Math.ceil(dt/.001),h=dt/n
 for(let i=0;i<n;i++){
  const equalMass=P0*V/rt
  if(rpm===0&&mass>=equalMass){
   pressure=mass===equalMass?P0:mass*rt/V
   maf*=Math.exp(-h/.025);continue
  }
  let lo=0,hi=Math.max(P0,mass*rt/V)
  for(let j=0;j<42;j++){
   const p=(lo+hi)/2
   if(p*V/rt-mass-h*((a+b)*flux(p,t)-cylinder(p,rpm,rt))>0)hi=p;else lo=p
  }
  pressure=(lo+hi)/2;const f=flux(pressure,t),th=a*f,bp=b*f,cy=cylinder(pressure,rpm,rt)
  mass=pressure*V/rt;ia+=th*h;ib+=bp*h;ic+=cy*h;maf+=(1000*(th+bp)-maf)*(1-Math.exp(-h/.025))
 }
 const throttleGs=ia*1000/dt,iacGs=ib*1000/dt
 return {massKg:mass,pressurePa:pressure,throttleGs,iacGs,cylinderGs:ic*1000/dt,freshGs:throttleGs+iacGs,mafGs:maf,residualG:1000*((mass-initial)-(ia+ib-ic))}
}
export function stepV3Film(old:number,delivered:number|null,currentSpark:number|null,ect:number,inducted:boolean,dt:number){
 if(!Number.isFinite(old)||old<0||(delivered!==null&&(!Number.isFinite(delivered)||delivered<0))||
  (currentSpark!==null&&!Number.isFinite(currentSpark))||!valid(ect,-40,125)||!valid(dt,1e-6,.05))throw Error('V3_FILM_OUTSIDE_MODEL')
 const x=clamp(.48-.0028*ect,.14,.56),tau=clamp(1.15*Math.exp(-.028*(ect+10)),.14,1.40)
 const input=(delivered??0)*dt,dep=(inducted?x:1)*input,m=Math.exp(-dt/tau)
 const storedG=inducted?old*m+(dep/dt)*tau*(1-m):old+dep
 const releasedG=old+dep-storedG,charge=input-dep+releasedG
 return {storedG,deliveredGs:delivered??0,releasedG,cylinderGs:charge/dt,residualG:input-charge-(storedG-old),
  sparkDeg:delivered===null?null:currentSpark}
}
