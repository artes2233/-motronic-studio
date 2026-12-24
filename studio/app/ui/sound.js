'use strict'
// Synthetic straight-six, ported from studio/v2/editor/src/engineSound.ts. Not a recording and not an ECU output.
// Pitch follows the live crankshaft, timbre the throttle and torque; when the 7951 cuts fuel, combustion pulses stop.
const EngineSound=(()=>{
  const clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),unit=x=>Number.isFinite(x)?clamp(x,0,1):0
  const ORDER=[1,5,3,6,2,4],CYL=[1,.94,1.04,.97,1.055,.985],ANCHORS=[850,1650,2900,4450,6100],RATE=24000
  function params(f,volume){
    const rpm=f&&Number.isFinite(f.rpm)?clamp(f.rpm,0,6800):0,moving=rpm>30&&volume>0
    const crank=moving&&(f.cranking||rpm<400),cut=moving&&!crank&&(f.cut||!(f.nm>1)),burn=moving&&!crank&&!cut
    const th=unit((f?.tps??0)/100),load=unit((f?.nm??0)/245)
    return{rpm,exhaust:burn?.24+.35*th+.15*load:0,intake:burn?.025+.3*th**1.4+.05*load:cut?.055:crank?.04:0,mechanical:crank?.25:cut?.145:moving?.07+.055*th:0,
      cut:[crank?400:260+rpm*.15+1450*th+420*load,crank?470:430+rpm*.19+2300*th,(crank?650:210+rpm*.11)+500],
      gain:moving?.78*unit(volume)*(crank?.64:cut?.74:1):0}
  }
  // Whole four-stroke cycles, so the loop seam keeps crank phase.
  function bed(rpm){
    const cycles=Math.max(12,Math.round(1.8*rpm/120)),n=Math.round(cycles*120*RATE/rpm),out=[0,1,2].map(()=>new Float32Array(n)),high=rpm/6700
    let seed=97+rpm;const noise=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/2147483648-1}
    for(let beat=0;beat<cycles*6;beat++){
      const cyl=ORDER[beat%6]-1,bank=cyl>2?1:0,start=Math.round(n*beat/(cycles*6)+RATE*((.00023-.00018*high)*noise()+.00047*bank+.00012*(cyl%3)))
      const gain=CYL[cyl]*(1+noise()*(.11-.07*high)),f=88+bank*9+high*58;let wind=0
      for(let j=0;j<RATE*.084;j++){
        const t=j/RATE,i=(start+j+n)%n,b=2*Math.PI*t,env=(1-Math.exp(-t*1800))*gain;wind+=.31*(noise()-wind)
        const pulse=env*(Math.sin(b*(f+29*Math.exp(-t*190)))*Math.exp(-t*64)+(.62*Math.sin(b*(241+high*170))+.31*Math.sin(b*(486+bank*37))+.44*wind)*Math.exp(-t*156))
        out[0][i]+=pulse;out[0][(i+Math.round(RATE*(.0057+.0004*bank)))%n]-=.29*pulse;out[0][(i+Math.round(RATE*.0124))%n]+=.17*pulse
        out[1][(i+Math.round(n/(cycles*4)))%n]+=env*Math.exp(-t*91)*(.72*Math.sin(b*(326+high*97))+.35*Math.sin(b*680)+wind*1.45)
        out[2][i]+=env*Math.exp(-t*330)*(.55*Math.sin(b*720)+.3*Math.sin(b*1120)+noise()*.9)
      }
    }
    for(const a of out){let dc=0,e=0;for(const v of a)dc+=v/n;for(const v of a)e+=(v-dc)**2/n;const k=.42/Math.sqrt(e||1);for(let i=0;i<n;i++)a[i]=Math.tanh((a[i]-dc)*k)}
    return{rpm:120*RATE*cycles/n,out}
  }
  return class{
    static params=params
    constructor(ctx){
      this.ctx=ctx;this.on=false;this.master=ctx.createGain();this.master.gain.value=0
      const bass=ctx.createBiquadFilter();bass.type='highpass';bass.frequency.value=30;this.master.connect(bass).connect(ctx.destination)
      this.filters=[0,1,2].map(()=>{const a=ctx.createBiquadFilter();a.type='lowpass';a.Q.value=.61;a.connect(this.master);return a})
      this.banks=ANCHORS.map(r=>{const{rpm,out}=bed(r);return{rpm,voices:out.map((pcm,j)=>{const src=ctx.createBufferSource(),vol=ctx.createGain(),buf=ctx.createBuffer(1,pcm.length,RATE);buf.copyToChannel(pcm,0);src.buffer=buf;src.loop=true;vol.gain.value=0;src.connect(vol).connect(this.filters[j]);src.start();return{src,vol}})}})
    }
    update(f,volume){
      const p=params(f,volume),t=this.ctx.currentTime,set=(a,v,s=.045)=>{a.cancelScheduledValues(t);a.setTargetAtTime(v,t,s)}
      const hi=ANCHORS.findIndex(v=>v>=p.rpm),r=hi<0?ANCHORS.length-1:Math.max(1,hi),mix=unit((p.rpm-ANCHORS[r-1])/(ANCHORS[r]-ANCHORS[r-1])),lv=[p.exhaust,p.intake,p.mechanical]
      this.banks.forEach((b,i)=>{const w=i===r?Math.sin(mix*Math.PI/2):i===r-1?Math.cos(mix*Math.PI/2):0
        b.voices.forEach(({src,vol},j)=>{const rate=clamp(p.rpm/b.rpm,.005,8.2);if(p.gain&&!this.on){src.playbackRate.cancelScheduledValues(t);src.playbackRate.setValueAtTime(rate,t)}else if(p.gain)set(src.playbackRate,rate,.034);set(vol.gain,lv[j]*w,j===0&&!p.exhaust?.012:.036)})})
      this.on=p.gain>0;p.cut.forEach((v,j)=>set(this.filters[j].frequency,v));set(this.master.gain,p.gain,p.gain?.045:.012)
    }
  }
})()
