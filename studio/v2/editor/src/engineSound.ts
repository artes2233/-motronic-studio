// Synthetic model sound only. Never a recording or an observed ECU output.
import type {Reading} from './plant'

const clamp=(x:number,a:number,b:number)=>Math.max(a,Math.min(b,x))
// One 720° cycle, BMW straight-six firing order. Per-cylinder differences
// are deliberately small timbre choices, not measured manifold transfer data.
export const firingOrder=[1,5,3,6,2,4] as const
const gains=[1,.94,1.04,.97,1.055,.985]
const norm=(x:number)=>Number.isFinite(x)?clamp(x,0,1):0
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
  gain:moving?.78*norm(volume/100)*(cranking?.64:overrun?.74:1):0,
 }
}

// Integer counts of four-stroke cycles keep the seam phase coherent.
// Two pulse trains share crank phase and differ in path length, shell and airflow.
export const anchors=[850,1650,2900,4450,6100]
export function makeBed(rpm:number,rate=24000){
 const cycles=Math.max(12,Math.round(1.8*rpm/120)),n=Math.round(cycles*120*rate/rpm)
 const out=new Float32Array(n),inlet=new Float32Array(n),gear=new Float32Array(n)
 let seed=97+rpm
 const noise=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/2147483648-1}
 const high=rpm/6700
 for(let beat=0;beat<cycles*6;beat++){
  const cyl=firingOrder[beat%6]-1,bank=cyl>2?1:0
  const jitter=(.00023-.00018*high)*noise()
  const start=Math.round(n*beat/(cycles*6)+rate*(jitter+.00047*bank+.00012*(cyl%3)))
  const gain=gains[cyl]*(1+noise()*(.11-.07*high)),f=88+bank*9+high*58
  let wind=0
  for(let j=0;j<rate*.084;j++){
   const t=j/rate,i=(start+j+n)%n
   wind+=.31*(noise()-wind)
   const b=2*Math.PI*t,env=(1-Math.exp(-t*1800))*gain
   const shell=Math.sin(b*(f+29*Math.exp(-t*190)))*Math.exp(-t*64)
   const crack=(.62*Math.sin(b*(241+high*170))+.31*Math.sin(b*(486+bank*37))+.44*wind)*Math.exp(-t*156)
   const pulse=env*(shell+crack)
   out[i]+=pulse
   out[(i+Math.round(rate*(.0057+.0004*bank)))%n]-=.29*pulse
   out[(i+Math.round(rate*.0124))%n]+=.17*pulse
   inlet[(i+Math.round(n/(cycles*4)))%n]+=env*Math.exp(-t*91)*(.72*Math.sin(b*(326+high*97))+.35*Math.sin(b*680)+wind*1.45)
   gear[i]+=env*Math.exp(-t*330)*(.55*Math.sin(b*720)+.3*Math.sin(b*1120)+noise()*.9)
  }
 }
 for(const a of [out,inlet,gear]){
  let dc=0,energy=0
  for(const v of a)dc+=v/n
  for(const v of a)energy+=(v-dc)**2/n
  const k=.42/Math.sqrt(energy||1)
  for(let i=0;i<n;i++)a[i]=Math.tanh((a[i]-dc)*k)
 }
 return {rpm:120*rate*cycles/n,cycles,layers:[out,inlet,gear]}
}
export class EngineSound {
 private stopped=false
 private audible=false
 private recording:RecordedEngineSound
 private master:GainNode
 private filters:BiquadFilterNode[]
 private banks:{rpm:number;voices:{src:AudioBufferSourceNode,vol:GainNode}[]}[]
 constructor(private ctx:AudioContext){
  this.recording=new RecordedEngineSound(ctx,ctx.destination)
  this.master=ctx.createGain();this.master.gain.value=0
  const bass=ctx.createBiquadFilter();bass.type='highpass';bass.frequency.value=30;bass.Q.value=.65
  this.master.connect(bass).connect(ctx.destination)
  this.filters=[0,1,2].map(()=>{const a=ctx.createBiquadFilter();a.type='lowpass';a.Q.value=.61;a.connect(this.master);return a})
  this.banks=anchors.map(anchor=>{
   const {rpm,layers}=makeBed(anchor)
   const voices=layers.map((pcm,j)=>{
    const src=ctx.createBufferSource(),vol=ctx.createGain()
    vol.gain.value=0;src.loop=true;src.buffer=ctx.createBuffer(1,pcm.length,24000)
    src.buffer.getChannelData(0).set(pcm);src.connect(vol).connect(this.filters[j])
    return {src,vol}
   })
   return {rpm,voices}
  })
  const t=ctx.currentTime+.015
  for(const b of this.banks)for(const v of b.voices)v.src.start(t)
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
  const rpm=p.cycleHz*120
  const hi=anchors.findIndex(v=>v>=rpm),right=hi<0?anchors.length-1:Math.max(1,hi)
  const blend=norm((rpm-anchors[right-1])/(anchors[right]-anchors[right-1]))
  const levels=[p.exhaust,p.intake,p.mechanical]
  this.banks.forEach((b,i)=>{
   const weight=i===right?Math.sin(blend*Math.PI/2):i===right-1?Math.cos(blend*Math.PI/2):0
   b.voices.forEach(({src,vol},j)=>{
    const rate=clamp(rpm/b.rpm,.005,8.2)
    if(p.gain&&!this.audible){src.playbackRate.cancelScheduledValues(t);src.playbackRate.setValueAtTime(rate,t)}
    else if(p.gain)set(src.playbackRate,rate,.034)
    set(vol.gain,levels[j]*weight,j===0&&!p.exhaust?.012:.036)
   })
  })
  this.audible=p.gain>0
  ;[p.cutoff,p.intakeCutoff,p.mechanicalCutoff+500].forEach((v,j)=>set(this.filters[j].frequency,v))
  set(this.master.gain,p.gain,p.gain===0?.012:.045)
 }
 close(){
  if(this.stopped)return
  this.stopped=true;this.recording.clear()
  for(const b of this.banks)for(const v of b.voices)v.src.stop()
  void this.ctx.close().catch(()=>{})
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
