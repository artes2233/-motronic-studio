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
 private readonly recording:RecordedEngineSound

 constructor(ctx:AudioContext) {
  this.ctx=ctx
  this.recording=new RecordedEngineSound(ctx,ctx.destination)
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
  set(this.pulse.frequency,p.hz);set(this.crank.frequency,Math.max(8,p.hz/3))
  set(this.exhaust.gain,p.exhaust);set(this.mechanical.gain,p.mechanical)
  set(this.filter.frequency,p.cutoff);set(this.master.gain,p.gain,p.gain===0?.015:.05)
 }
 close() {
  if(this.stopped)return
  this.stopped=true;this.recording.clear();this.pulse.stop();this.crank.stop();void this.ctx.close().catch(()=>{})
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
