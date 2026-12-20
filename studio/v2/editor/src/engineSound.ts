// Synthetic model sound only. Never a recording or an observed ECU output.
import type {Reading} from './plant'

const clamp=(x:number,a:number,b:number)=>Math.max(a,Math.min(b,x))
export function soundParams(f:Reading|null,active:boolean,volume:number) {
 const rpm=f?.rpm??0
 const power=active&&f!==null&&rpm>30&&Number.isFinite(rpm)&&Number.isFinite(volume)
 const firing=!!(power&&f.model.running&&!f.model.fuelCut)
 const cranking=!!(power&&f.model.starter&&!f.model.running)
 const throttle=power?clamp(f.pedal/100,0,1):0
 const torque=power?clamp(f.model.torque/320,0,1):0
 return {
  // Six cylinders, four strokes: three firing events per crank revolution.
  hz:power?Math.max(8,clamp(rpm,0,6800)/20):8,
  exhaust:firing?(.18+.38*throttle+.22*torque):0,
  mechanical:cranking ? .25 : power ? .12+.04*throttle : 0,
  cutoff:cranking?420:240+3.4*clamp(rpm/20,0,340)+950*throttle,
  gain:power ? .026*clamp(volume/100,0,1) : 0
 }
}

export class EngineSound {
 private readonly ctx:AudioContext
 private readonly master:GainNode
 private readonly exhaust:GainNode
 private readonly mechanical:GainNode
 private readonly filter:BiquadFilterNode
 private readonly pulse:OscillatorNode
 private readonly crank:OscillatorNode
 private stopped=false

 constructor(ctx:AudioContext) {
  this.ctx=ctx
  this.master=ctx.createGain(); this.master.gain.value=0
  this.exhaust=ctx.createGain(); this.exhaust.gain.value=0
  this.mechanical=ctx.createGain(); this.mechanical.gain.value=0
  this.filter=ctx.createBiquadFilter(); this.filter.type='lowpass'; this.filter.Q.value=.55
  this.pulse=ctx.createOscillator()
  this.pulse.setPeriodicWave(ctx.createPeriodicWave(new Float32Array(9),new Float32Array([0,1,.63,.43,.29,.21,.12,.08,.04])))
  this.crank=ctx.createOscillator(); this.crank.type='triangle'
  this.pulse.connect(this.exhaust).connect(this.filter); this.crank.connect(this.mechanical).connect(this.filter)
  this.filter.connect(this.master).connect(ctx.destination)
  this.pulse.start(); this.crank.start()
 }
 resume(){return this.ctx.resume()}
 update(frame:Reading|null,active:boolean,volume:number) {
  if(this.stopped)return
  const p=soundParams(frame,active,volume), t=this.ctx.currentTime
  const set=(a:AudioParam,v:number,s=.045)=>{a.cancelScheduledValues(t);a.setTargetAtTime(v,t,s)}
  set(this.pulse.frequency,p.hz);set(this.crank.frequency,Math.max(8,p.hz/3))
  set(this.exhaust.gain,p.exhaust);set(this.mechanical.gain,p.mechanical)
  set(this.filter.frequency,p.cutoff);set(this.master.gain,p.gain,p.gain===0?.015:.05)
 }
 close() {
  if(this.stopped)return
  this.stopped=true;this.pulse.stop();this.crank.stop();void this.ctx.close().catch(()=>{})
 }
}
