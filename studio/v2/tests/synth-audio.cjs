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
const {anchors,makeBed,firingOrder,soundParams}=box.window.loadForTest('src/engineSound')
assert.deepEqual(Array.from(firingOrder),[1,5,3,6,2,4])
assert.equal(anchors.length,5)
for(const rpm of anchors){
 const b=makeBed(rpm),n=b.layers[0].length
 assert.ok(Math.abs(b.rpm-rpm)<.1)
 assert.equal(b.layers.length,3)
 assert.ok(Math.abs(b.cycles*6*24000/n-b.rpm/20)<1e-6)
 for(const layer of b.layers){
  assert.ok(layer.every(v=>Number.isFinite(v)&&Math.abs(v)<=1))
  const power=layer.reduce((a,v)=>a+v*v,0)/n
  assert.ok(power>.01&&power<.25)
  assert.ok(Math.abs(layer.at(-1)-layer[0])<.98)
 }
}
assert.equal(soundParams({rpm:3000,pedal:55,model:{running:true,fuelCut:true}},true,70).exhaust,0)
console.log('PASS 15 PCM layers, 5 RPM anchors, firing order, pulse rate, power and overrun')
