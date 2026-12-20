// Validate the shipped Studio.html coefficients and sound regimes, without an audio device.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const html = fs.readFileSync(process.argv[2] || path.join(__dirname, '..', 'Studio.html'), 'utf8')
const tag = html.indexOf('<script>'), end = html.lastIndexOf('</script>')
assert.ok(tag >= 0 && end > tag)
const script = html.slice(tag + 8, end)
const boot = "load('src/App')})();"
assert.equal(script.split(boot).length, 2)
const box = {window: {}}
vm.runInNewContext(script.replace(boot, 'window.loadForTest=load})();'), box)
const {cycleWave, soundParams, firingOrder, EngineSound} = box.window.loadForTest('src/engineSound')
assert.deepEqual(Array.from(firingOrder),[1,5,3,6,2,4])
const waves = ['exhaust','intake'].map(kind => {
 const {real,imag} = cycleWave(kind)
 assert.equal(real[0],0); assert.equal(imag[0],0)
 assert.ok(real.every(Number.isFinite) && imag.every(Number.isFinite))
 const amp=k=>Math.hypot(real[k],imag[k])
 assert.ok(amp(6)>.1 && amp(12)>.08 && amp(18)>.06)
 assert.ok(amp(1)>0 && amp(1)<amp(6)/10, 'subtle per-cylinder texture')
 const n=768, samples=Array.from({length:n},(_,i)=>real.reduce((s,r,k)=>
  s+r*Math.cos(2*Math.PI*i*k/n)+imag[k]*Math.sin(2*Math.PI*i*k/n),0))
 const peaks=Array.from({length:6},(_,i)=>Math.max(...samples.slice(i*128,(i+1)*128)))
 const offsets=peaks.map((peak,i)=>samples.slice(i*128,(i+1)*128).indexOf(peak))
 assert.ok(Math.max(...offsets)-Math.min(...offsets)<=2, 'six evenly spaced pulses per cycle')
 assert.ok(Math.min(...peaks)>.35)
 assert.ok(Math.max(...peaks)-Math.min(...peaks)>.012, 'avoid cloned pulses')
 return samples
})
assert.notDeepEqual(waves[0],waves[1], 'intake and exhaust use different pulse shapes')
const f=(rpm,pedal,opts={})=>({rpm,pedal,model:{running:true,starter:false,torque:110,fuelCut:false,...opts}})
const idle=soundParams(f(840,0),true,100),load=soundParams(f(3600,100,{torque:245}),true,100)
assert.equal(idle.cycleHz,7);assert.equal(idle.hz,42)
assert.equal(load.cycleHz,30);assert.equal(load.hz,180)
assert.ok(load.exhaust>idle.exhaust&&load.intake>idle.intake&&load.cutoff>idle.cutoff)
const overrun=soundParams(f(3600,0,{fuelCut:true,torque:0}),true,100)
assert.equal(overrun.hz,load.hz)
assert.equal(overrun.exhaust,0);assert.ok(overrun.mechanical>0&&overrun.gain<load.gain)
const crank=soundParams(f(230,0,{running:false,starter:true,torque:0}),true,100)
assert.equal(crank.exhaust,0);assert.ok(crank.mechanical>overrun.mechanical)
for(const [frame,active,volume] of [[null,true,100],[f(0,0),true,100],[f(840,0),false,100],[f(840,0),true,0],[f(NaN,0),true,100]])assert.equal(soundParams(frame,active,volume).gain,0)
// The three normalized dry sources combined remain below half scale at max volume,
// leaving margin for the separately filtered output. Not a device loudness measurement.
for(let rpm=60;rpm<=6800;rpm+=100)for(const pedal of [0,25,50,75,100]){
 const p=soundParams(f(rpm,pedal,{torque:245}),true,100)
 assert.ok((p.exhaust+p.intake+p.mechanical)*p.gain<.5)
}
const a=()=>({value:0,cancelScheduledValues(){},setTargetAtTime(x){this.value=x}})
const nodes=[],osc=[]
const node=()=>{const n={connect(dst){this.destination=dst;return dst},frequency:a(),Q:a(),gain:a(),start(){this.started=true},setPeriodicWave(){},stop(){this.stopped=true}};nodes.push(n);return n}
const ctx={destination:{},currentTime:0,createGain:node,createBiquadFilter:node,createOscillator(){const n=node();osc.push(n);return n},createPeriodicWave(){return{}},close(){return Promise.resolve()}}
const modelSound=new EngineSound(ctx)
modelSound.update(f(1800,50),true,80)
assert.deepEqual(osc.map(n=>n.frequency.value),[15,15,30])
const master=nodes.find(n=>n.destination===ctx.destination&&n.type===undefined)
assert.ok(master.gain.value>0)
modelSound.update(f(1800,50),false,80);assert.equal(master.gain.value,0)
modelSound.close();modelSound.close();assert.ok(osc.every(n=>n.started&&n.stopped))
console.log('PASS Studio.html R6: 720° harmonics and PCM pulse spacing, load/overrun/crank, dry headroom, mute and oscillator lifecycle')
