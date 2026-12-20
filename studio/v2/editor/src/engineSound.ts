// Synthetic model sound only. Never a recording or an observed ECU output.
import type {Reading} from './plant'

const clamp=(x:number,a:number,b:number)=>Math.max(a,Math.min(b,x))
// One 720° cycle, BMW straight-six firing order. Per-cylinder differences
// are deliberately small timbre choices, not measured manifold transfer data.
export const firingOrder=[1,5,3,6,2,4] as const
const gains=[1,.94,1.04,.97,1.055,.985]
const harmonics=64

export function cycleWave(kind:'exhaust'|'intake') {
 const N=768
 const samples=Float64Array.from({length:N},(_,index)=>{
  const phase=6*index/N
  return firingOrder.reduce((sum,cylinder,i)=>{
   // Open over a few crank degrees, then ring down. Wrap the tail at cycle end.
   const t=(phase-i+(kind==='intake'?.23:0)+6)%6
   if(t>1.25)return sum
   const rise=1-Math.exp(-t/(kind==='exhaust'?.023:.055))
   const decay=Math.exp(-t/(kind==='exhaust'?.21:.26))
   const ringing=kind==='exhaust'
    ? .80+.48*Math.cos(2*Math.PI*2.30*t)-.22*Math.sin(2*Math.PI*1.12*t)
    : .75*Math.sin(2*Math.PI*1.44*t)+.25*Math.sin(2*Math.PI*2.66*t)
   return sum+gains[cylinder-1]*rise*decay*ringing
  },0)
 })
 const real=new Float32Array(harmonics+1),imag=new Float32Array(harmonics+1)
 for(let k=1;k<=harmonics;k++){
  for(let i=0;i<N;i++){
   const w=2*Math.PI*k*i/N
   real[k]+=samples[i]*Math.cos(w)*2/N
   imag[k]+=samples[i]*Math.sin(w)*2/N
  }
 }
 return {real,imag}
}

const norm=(x:number)=>Number.isFinite(x)?clamp(x,0,1):0
const cycleWaves=(()=>{
 let waves:ReturnType<typeof cycleWave>[]|undefined
 return ()=>waves??(waves=[cycleWave('exhaust'),cycleWave('intake')])
})()
export function soundParams(f:Reading|null,active:boolean,volume:number) {
 const rpm=f&&Number.isFinite(f.rpm)?clamp(f.rpm,0,6800):0
 const moving=active&&rpm>30&&Number.isFinite(volume)
 const burning=!!(moving&&f?.model?.running&&!f.model.fuelCut)
 const cranking=!!(moving&&f?.model?.starter&&!f.model.running)
 const overrun=!!(moving&&f?.model?.running&&f.model.fuelCut)
 const throttle=norm((f?.pedal??0)/100)
 const load=norm((f?.model?.torque??0)/245)
 return {
  hz:rpm/20, // six combustion events per 720°, even when we display fuel cut
  cycleHz:rpm/120,
  mechanicalHz:cranking?30+rpm/30:Math.max(1,rpm/60),
  exhaust:burning?.24+.35*throttle+.15*load:0,
  intake:burning?.025+.30*throttle**1.4+.05*load:overrun?.055:cranking?.04:0,
  mechanical:cranking?.25:overrun?.145:moving?.07+.055*throttle:0,
  cutoff:cranking?400:260+rpm*.15+1450*throttle+420*load,
  intakeCutoff:cranking?470:430+rpm*.19+2300*throttle,
  mechanicalCutoff:cranking?650:210+rpm*.11,
  gain:moving?.33*norm(volume/100)*(cranking?.64:overrun?.74:1):0,
 }
}

export class EngineSound {
 private readonly ctx:AudioContext
 private readonly master:GainNode
 private readonly exhaust:GainNode
 private readonly mechanical:GainNode
 private readonly intake:GainNode
 private readonly filter:BiquadFilterNode
 private readonly intakeFilter:BiquadFilterNode
 private readonly mechanicalFilter:BiquadFilterNode
 private readonly pulse:OscillatorNode
 private readonly breathe:OscillatorNode
 private readonly crank:OscillatorNode
 private stopped=false
 private audible=false
 private readonly recording:RecordedEngineSound

 constructor(ctx:AudioContext) {
  this.ctx=ctx
  this.recording=new RecordedEngineSound(ctx,ctx.destination)
  this.master=ctx.createGain(); this.master.gain.value=0
  this.exhaust=ctx.createGain(); this.exhaust.gain.value=0
  this.mechanical=ctx.createGain(); this.mechanical.gain.value=0
  this.intake=ctx.createGain(); this.intake.gain.value=0
  this.filter=ctx.createBiquadFilter(); this.filter.type='lowpass'; this.filter.Q.value=.74
  this.intakeFilter=ctx.createBiquadFilter(); this.intakeFilter.type='lowpass'; this.intakeFilter.Q.value=.62
  this.mechanicalFilter=ctx.createBiquadFilter(); this.mechanicalFilter.type='lowpass'; this.mechanicalFilter.Q.value=.50
  const [exhaustWave,intakeWave]=cycleWaves()
  this.pulse=ctx.createOscillator()
  this.pulse.setPeriodicWave(ctx.createPeriodicWave(exhaustWave.real,exhaustWave.imag))
  this.breathe=ctx.createOscillator()
  this.breathe.setPeriodicWave(ctx.createPeriodicWave(intakeWave.real,intakeWave.imag))
  this.crank=ctx.createOscillator(); this.crank.type='sawtooth'
  this.pulse.frequency.value=0;this.breathe.frequency.value=0;this.crank.frequency.value=0
  this.pulse.connect(this.filter).connect(this.exhaust).connect(this.master)
  this.breathe.connect(this.intakeFilter).connect(this.intake).connect(this.master)
  this.crank.connect(this.mechanicalFilter).connect(this.mechanical).connect(this.master)
  this.master.connect(ctx.destination)
  const start=ctx.currentTime
  this.pulse.start(start); this.breathe.start(start); this.crank.start(start)
 }
 resume(){return this.ctx.resume()}
 async decode(data:ArrayBuffer){
  if(this.stopped||data.byteLength<32||data.byteLength>20*1024*1024)throw Error('Нужен аудиофайл размером до 20 МБ')
  const b=await this.ctx.decodeAudioData(data)
  if(b.duration<.2||b.duration>240||b.numberOfChannels<1||b.numberOfChannels>8)throw Error('Выбери аудио от 0,2 с до 4 минут')
  return b
 }
 useRecording(source:AudioBuffer,start:number,length:number,rpm:number){
  const trim=loopSpec(source.duration,start,length,rpm)
  const offset=Math.round(trim.start*source.sampleRate),frames=Math.min(source.length-offset,Math.round(trim.length*source.sampleRate))
  const fade=Math.min(Math.round(.035*source.sampleRate),Math.floor(frames/5))
  const output=this.ctx.createBuffer(1,frames-fade,source.sampleRate)
  const mono=new Float32Array(frames)
  for(let c=0;c<source.numberOfChannels;c++){
   const channel=source.getChannelData(c)
   for(let i=0;i<frames;i++)mono[i]+=channel[offset+i]/source.numberOfChannels
  }
  output.copyToChannel(smoothLoop(mono,fade),0)
  this.recording.select(output,trim.referenceRpm)
 }
 resetRecording(){this.recording.clear()}
 update(frame:Reading|null,active:boolean,volume:number) {
  if(this.stopped)return
  this.recording.update(frame,active,volume)
  const p=soundParams(frame,active&&!this.recording.active,volume), t=this.ctx.currentTime
  const set=(a:AudioParam,v:number,s=.045)=>{a.cancelScheduledValues(t);a.setTargetAtTime(v,t,s)}
  const pitch=(a:AudioParam,v:number)=>{
   if(p.gain>0&&!this.audible){a.cancelScheduledValues(t);a.value=v}
   else if(p.gain>0)set(a,v)
  }
  pitch(this.pulse.frequency,p.cycleHz);pitch(this.breathe.frequency,p.cycleHz)
  pitch(this.crank.frequency,p.mechanicalHz)
  this.audible=p.gain>0
  set(this.exhaust.gain,p.exhaust,p.exhaust===0?.021:.037)
  set(this.intake.gain,p.intake);set(this.mechanical.gain,p.mechanical)
  set(this.filter.frequency,p.cutoff);set(this.intakeFilter.frequency,p.intakeCutoff)
  set(this.mechanicalFilter.frequency,p.mechanicalCutoff);set(this.master.gain,p.gain,p.gain===0?.012:.045)
 }
 close() {
  if(this.stopped)return
  this.stopped=true;this.recording.clear();this.pulse.stop();this.breathe.stop();this.crank.stop();void this.ctx.close().catch(()=>{})
 }
}

export function loopSpec(duration:number,start:number,length:number,referenceRpm:number) {
 if(![duration,start,length,referenceRpm].every(Number.isFinite)||duration<=0||start<0||length<.2||length>4||start+length>duration+1e-6||referenceRpm<400||referenceRpm>7000)
  throw new Error('Укажи фрагмент 0,2–4 с внутри записи и его обороты 400–7000')
 return {start,length,referenceRpm}
}
export function smoothLoop(input:Float32Array,fadeSamples:number) {
 if(!Number.isInteger(fadeSamples)||fadeSamples<2||2*fadeSamples>=input.length)throw Error('Короткий фрагмент')
 const out=new Float32Array(input.length-fadeSamples)
 out.set(input.subarray(fadeSamples,input.length-fadeSamples))
 const end=input.length-2*fadeSamples
 for(let j=0;j<fadeSamples;j++){
  const blend=j/(fadeSamples-1)
  out[end+j]=input[input.length-fadeSamples+j]*(1-blend)+input[j]*blend
 }
 let peak=0;for(let i=0;i<out.length;i++)peak=Math.max(peak,Math.abs(out[i]))
 if(!Number.isFinite(peak)||peak<.0005)throw Error('В выбранном фрагменте нет слышимого звука')
 const amp=Math.min(8,.7/peak)
 for(let i=0;i<out.length;i++)out[i]*=amp
 return out
}
export function sampleParams(f:Reading|null,active:boolean,volume:number,referenceRpm:number){
 const valid=active&&f!==null&&Number.isFinite(f.rpm)&&f.rpm>=50&&Number.isFinite(volume)&&referenceRpm>=400&&referenceRpm<=7000
 if(!valid||!f||!f.model.running)return {rate:1,gain:0,cutoff:320}
 const pedal=clamp(f.pedal/100,0,1),load=clamp(f.model.torque/320,0,1)
 return {rate:clamp(f.rpm/referenceRpm,.24,4),gain:.20*clamp(volume/100,0,1)*(f.model.fuelCut ? .25 : .50+.38*pedal+.12*load),
  cutoff:f.model.fuelCut?820:900+1700*pedal+2200*load}
}
export class RecordedEngineSound {
 private source:AudioBufferSourceNode|null=null
 private gain:GainNode
 private filter:BiquadFilterNode
 private ref=850
 constructor(private ctx:AudioContext,output:AudioNode){
  this.gain=ctx.createGain();this.gain.gain.value=0
  this.filter=ctx.createBiquadFilter();this.filter.type='lowpass';this.filter.Q.value=.45
  this.gain.connect(this.filter).connect(output)
 }
 setReference(rpm:number){if(Number.isFinite(rpm)&&rpm>=400&&rpm<=7000)this.ref=rpm}
 select(buffer:AudioBuffer,referenceRpm:number){
  this.clear();this.ref=referenceRpm
  const s=this.ctx.createBufferSource();s.loop=true;s.buffer=buffer;s.connect(this.gain);s.start();this.source=s
 }
 clear(){
  this.gain.gain.cancelScheduledValues(this.ctx.currentTime);this.gain.gain.value=0
  if(this.source){this.source.stop();this.source.disconnect();this.source=null}
 }
 get active(){return this.source!==null}
 update(f:Reading|null,active:boolean,volume:number){
  if(!this.source)return
  const p=sampleParams(f,active,volume,this.ref),t=this.ctx.currentTime
  const set=(a:AudioParam,v:number,tau=.04)=>{a.cancelScheduledValues(t);a.setTargetAtTime(v,t,tau)}
  set(this.source.playbackRate,p.rate);set(this.filter.frequency,p.cutoff);set(this.gain.gain,p.gain,p.gain===0?.012:.05)
 }
}
