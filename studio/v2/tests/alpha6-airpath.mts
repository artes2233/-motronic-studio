import assert from 'node:assert/strict'
import {warmPlant, validReading} from '../editor/src/plant.ts'
import {mafAdcFromModelVolts} from '../editor/src/mafLut.ts'
// Paired software-plant tests. These are not native ECU receipts.
const at=(hso2High:number,hso3High:number,sign:1|-1=1)=>({iacFixture:{hso2High,hso3High,sign}})
const neutral=at(.3552,.6448), open=at(.15,.85), reverse=at(.15,.85,-1)
const rigs=[warmPlant(),warmPlant(),warmPlant()]
for(let i=0;i<160;i++)for(const rig of rigs)rig(0,11,20,false,neutral)
let view=rigs.map((rig,i)=>rig(0,11,20,false,[neutral,open,reverse][i]))
for(let n=0;n<11;n++)view=rigs.map((rig,i)=>rig(0,11,20,false,[neutral,open,reverse][i]))
const [control,b,r]=view
const adc=(f:typeof b)=>mafAdcFromModelVolts(f.model.mafV)!
for(const x of view){
 assert.ok(validReading(x))
 assert.equal(x.pedal,0)
 assert.equal(x.model.tpsV,.5)
 assert.equal(x.model.holdRpm,0)
 assert.equal(x.model.airGs,x.model.throttleAirGs!+x.model.iacAirGs!)
 assert.equal(x.model.idleControl,'MODEL_FIXTURE')
}
assert.ok(b.model.iacAirGs!>control.model.iacAirGs!&&control.model.iacAirGs!>r.model.iacAirGs!)
assert.ok(adc(b)>adc(control)&&adc(control)>adc(r))
assert.ok(b.rpm>control.rpm&&control.rpm>r.rpm)
const sham=warmPlant(), loaded=warmPlant()
let baseline=sham(0,11,20,false,neutral),pre=loaded(0,11,20,false,neutral)
for(let i=1;i<180;i++){baseline=sham(0,11,20,false,neutral);pre=loaded(0,11,20,false,neutral)}
assert.deepEqual(pre,baseline)
let step=pre
for(let i=0;i<20;i++){
 baseline=sham(0,11,20,false,neutral)
 step=loaded(0,28,20,false,neutral)
}
assert.ok(step.rpm<pre.rpm&&step.rpm<baseline.rpm)
assert.ok(step.model.brakeNm>baseline.model.brakeNm)
assert.equal(step.model.holdRpm,0)
let after=step
for(let i=0;i<30;i++)after=loaded(0,11,20,false,neutral)
assert.ok(after.rpm>step.rpm)
assert.throws(()=>loaded(0,11,20,false,neutral,840))
assert.throws(()=>loaded(0,11,20,false,at(2,.2)))
const cold=warmPlant()(0,11,20,false,{...neutral,coolant:20})
assert.equal(cold.model.idleControl,'MODEL_FALLBACK')
assert.equal(warmPlant()(0,11,20).model.idleControl,'MODEL_LEGACY')
console.log(JSON.stringify({source:'MODEL_FIXTURE',fixedPedal:{controlRpm:control.rpm,openRpm:b.rpm,reverseRpm:r.rpm,controlIacGs:control.model.iacAirGs,openIacGs:b.model.iacAirGs,reverseIacGs:r.model.iacAirGs,controlAdc:adc(control),openAdc:adc(b),reverseAdc:adc(r)},loadStep:{beforeRpm:pre.rpm,loadedRpm:step.rpm,shamRpm:baseline.rpm,afterReleaseRpm:after.rpm,targetRpm:step.model.holdRpm}}))
