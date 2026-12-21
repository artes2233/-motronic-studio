// Alpha 6-inspired two-output actuator. All quantities are model-only.
export type IdleMode='fixed'|'hso3-opens'|'hso2-opens'
export type IdleState={
 source:'MODEL_IDLE_LOOP';mode:IdleMode;enabled:boolean;targetRpm:number|null
 errorIntegral:number;speedFiltered:number;opening:number;hso2High:number;hso3High:number;
 throttleGs:number;bypassGs:number;meteredGs:number;mafSensedGs:number;mafV:number;accessoryNm:number;
}
const neutral=.2896 // rest difference used by 120990b5; not a physical RXX measurement
const clip=(x:number,a:number,b:number)=>Math.max(a,Math.min(b,x))
export const modelIdleTarget=(ct:number)=>660+300*clip((80-ct)/100,0,1)
function windings(command:number){
 const difference=neutral+.53*clip(command,-1,1)
 return {hso2High:(1-difference)/2,hso3High:(1+difference)/2}
}
export function prepareIdle():IdleState{
 return {source:'MODEL_IDLE_LOOP',mode:'fixed',enabled:false,targetRpm:null,errorIntegral:0,speedFiltered:0,
  opening:.5,...windings(0),throttleGs:0,bypassGs:0,meteredGs:0,mafSensedGs:0,mafV:1.9,accessoryNm:0}
}
export function stepIdle(prev:Readonly<IdleState>,mode:IdleMode,rpm:number,coolantC:number,intakeC:number,eligible:boolean,accessoryNm:number,dt:number):IdleState{
 if(mode!=='fixed'&&mode!=='hso3-opens'&&mode!=='hso2-opens')throw Error('Неизвестный режим РХХ')
 const enabled=eligible&&mode!=='fixed'
 const targetRpm=enabled?modelIdleTarget(coolantC):null
 const speedFiltered=!prev.enabled||mode!==prev.mode?rpm:prev.speedFiltered+(rpm-prev.speedFiltered)*(-Math.expm1(-dt/.09))
 let errorIntegral=enabled&&prev.enabled&&mode===prev.mode?prev.errorIntegral:0
 const error=enabled?(targetRpm!-speedFiltered)/400:0
 // Integral anti-windup. In the reverse-sign test the command acts on the
 // hypothesized opposite coil, not on the RPM variable.
 const demand=.9*error+errorIntegral
 if(enabled&&((demand>-1&&demand<1)||(demand>=1&&error<0)||(demand<=-1&&error>0))){
  errorIntegral=clip(errorIntegral+2.0*error*dt,-1,1)
 }
 const {hso2High,hso3High}=windings(enabled?.9*error+errorIntegral:0)
 const sign=mode==='hso2-opens'?-1:1
 const desired=clip(.5+sign*.85*(hso3High-hso2High-neutral),0,1)
 const opening=clip(prev.opening+(desired-prev.opening)*(-Math.expm1(-dt/.18)),0,1)
 // The two restrictions lie downstream of the same meter, in parallel.
 // No RPM target, voltage offset, or feedback gain is added directly to torque.
 const flow=293.15/(273.15+intakeC)*clip(rpm/150,0,1)
 const throttleGs=.45*flow,bypassGs=5.25*opening*flow,meteredGs=throttleGs+bypassGs
 const mafSensedGs=prev.mafSensedGs+(meteredGs-prev.mafSensedGs)*(-Math.expm1(-dt/.08))
 const mafV=clip(1.90+.215*mafSensedGs**.515,1.90,5.05)
 return {source:'MODEL_IDLE_LOOP',mode,enabled,targetRpm,errorIntegral,speedFiltered,opening,hso2High,hso3High,throttleGs,bypassGs,meteredGs,mafSensedGs,mafV,accessoryNm}
}
export function accessoryTorque(input:number){
 if(!Number.isFinite(input)||input<0||input>12)throw Error('Нагрузка генератора модели вне 0…12 Н·м')
 return input
}
