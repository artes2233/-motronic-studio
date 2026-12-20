// Run against the built portable entry point: node tests/dyno-transitions.cjs
// Optional first argument: path to the exact Studio.html under test.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const html = fs.readFileSync(process.argv[2] || path.join(__dirname, '..', 'Studio.html'), 'utf8')
const start = html.indexOf('<script>'), end = html.lastIndexOf('</script>')
assert.ok(start >= 0 && end > start, 'Studio bundle script missing')
const script = html.slice(start + '<script>'.length, end)
const boot = "load('src/App')})();"
assert.equal(script.split(boot).length, 2, 'unexpected Studio entry point')
// Use the bundled plant without mounting UI, Web Audio, or the VM bridge.
const box = {window: {}}
vm.runInNewContext(script.replace(boot, 'window.loadForTest=load})();'), box)
const {warmPlant, validReading} = box.window.loadForTest('src/plant')

const TICKS_PER_FRAME = 320000, TICKS_PER_SECOND = 8000000
const BRAKE_LIMIT = 320, GAS = 100, LOAD = 11, AIR = 20, TOLERANCE = 2
function rig() {
 const advance = warmPlant()
 let slot = 0
 return (target, count = 1) => Array.from({length:count}, () => {
  const f = advance(GAS, LOAD, AIR, false, {}, target)
  assert.ok(validReading(f), 'invalid local model frame')
  assert.equal(f.slot, slot++)
  assert.equal(f.tick, slot * TICKS_PER_FRAME)
  assert.equal(f.pedal, GAS, 'holding changes brake torque, not commanded throttle')
  assert.equal(f.model.tpsV, 4.8)
  assert.equal(f.load, LOAD)
  assert.equal(f.air, AIR)
  assert.equal(f.model.holdRpm, target, 'applied target must follow current input')
  assert.ok(f.model.brakeNm >= 0 && f.model.brakeNm <= BRAKE_LIMIT)
  for(const field of ['run', 'hits', 'cpu', 'ecuRpm']) {
   assert.ok(!Object.hasOwn(f, field), 'offline model cannot supply ECU '+field)
  }
  return f
 })
}

const step = rig()
const high = step(6400, 350)
assert.ok(high.every(f => f.rpm <= 6400))
assert.ok(high.slice(-20).every(f => Math.abs(f.rpm - 6400) <= TOLERANCE))
const low = step(800, 100)
assert.ok(low[0].rpm > 800 + TOLERANCE && low[0].rpm < high.at(-1).rpm,
 'lowered target must decelerate the existing state, not teleport to the new number')
const saturated = low.filter(f => f.model.brakeNm === BRAKE_LIMIT)
assert.ok(saturated.length > 1 && saturated.every(f => f.rpm > 800 + TOLERANCE))
const settled = low.findIndex(f => Math.abs(f.rpm - 800) <= TOLERANCE)
assert.ok(settled > saturated.length && settled < 50, 'brake must converge within two model seconds')
assert.ok(low.slice(settled).every(f => Math.abs(f.rpm - 800) <= TOLERANCE &&
 f.model.brakeNm > 0 && f.model.brakeNm < BRAKE_LIMIT))

// Raising a target from below it should not stall at the previous ceiling.
const upFromBelow = step(2200, 120)
assert.ok(upFromBelow[0].rpm > 800 && upFromBelow[0].rpm < 2200)
assert.equal(upFromBelow[0].model.brakeNm, 0)
assert.ok(upFromBelow.every(f => f.rpm <= 2200))
assert.ok(upFromBelow.slice(-20).every(f => Math.abs(f.rpm - 2200) <= TOLERANCE && f.model.brakeNm > 0))

// Raising the control target while RPM is still above it must continue braking.
const duringDescent = rig()
duringDescent(6400, 350)
const [above] = duringDescent(800)
const upWhileAbove = duringDescent(1400, 120)
assert.ok(upWhileAbove[0].rpm > 1400 && upWhileAbove[0].rpm < above.rpm)
assert.equal(upWhileAbove[0].model.brakeNm, BRAKE_LIMIT)
assert.ok(upWhileAbove.slice(-20).every(f => Math.abs(f.rpm - 1400) <= TOLERANCE))

const steady = upFromBelow.at(-1)
const manual = step(0, 8)
assert.ok(manual[0].rpm > steady.rpm)
assert.ok(manual.every(f => Math.abs(f.model.brakeNm - LOAD / 100 * 18) < 1e-9))
assert.ok(manual[0].model.brakeNm < steady.model.brakeNm)
console.log('PASS Studio.html dyno transitions | local model only (no ECU, UI, or audio)')
console.log(`6400→800 at 100% pedal: ${saturated.length} capped frames, first within ±${TOLERANCE} RPM at ${((low[settled].tick-high.at(-1).tick)/TICKS_PER_SECOND).toFixed(2)} model seconds`)
console.log('PASS rising target from both sides, consecutive 40 ms frames, throttle unchanged, manual brake restored')

const throttleTest = warmPlant()
let previous = 99
for (let pedal = 0; pedal <= 100; pedal++) {
 const f = throttleTest(pedal, LOAD, AIR, false, {}, 0)
 assert.equal(f.pedal, pedal)
 assert.ok(validReading(f))
 const raw = Math.round(f.model.tpsV / .005)
 assert.ok(raw > previous && (raw >> 2) >= 10 && (raw >> 2) <= 246)
 previous = raw
}
const closed = throttleTest(0, LOAD, AIR, false, {}, 0)
assert.equal(closed.model.tpsV, .5)
assert.equal(previous, 960)
assert.equal(validReading({...closed, model:{...closed.model,tpsV:0}}), false)
console.log('PASS closed TPS RAW100, monotonic 0..100% sweep, safe high endpoint, release, and invalid model zero')
