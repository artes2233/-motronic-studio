import {registerHooks} from 'node:module'
import assert from 'node:assert/strict'
import {test} from 'node:test'
// Editor packages extensionless imports. Node test resolver maps them to the same source modules.
registerHooks({resolve(specifier,context,next){
 return next(/^(\.\/)(torqueBalance|dynoPlant|plant)$/.test(specifier)?specifier+'.ts':specifier,context)
}})
const {advanceDyno,dynoExample}=await import('../editor/src/dynoPlant.ts')
const {newDynoRun,dynoCsv}=await import('../editor/src/dynoRun.ts')
const q={rpm:1600,dt:.04,airGs:12,fuelGs:.75,sparkDeg:20,starterNm:0,brakeNm:0,frictionNm:14,pumpingNm:3,fuelEnabled:true,sparkEnabled:true}
const base={rollerBrakeNm:30,alternatorW:900,acW:1800}
const go=(p:Partial<typeof dynoExample>,profile:(i:number)=>number,c:(i:number)=>Partial<typeof base>=()=>({}))=>{
 const run=newDynoRun({...dynoExample,...p}),out=[]
 for(let i=0;i<200;i++)out.push(run(profile(i),{rollerBrakeNm:0,alternatorW:0,acW:0,...c(i)}))
 return out
}
const settle=(i:number)=>i<55?4:36
test('neutral ignores gear train and roller; at rest both model powers are zero',()=>{
 const n=advanceDyno(q,{...dynoExample,connection:'neutral',mode:'loaded'},base)
 assert.equal(n.rollerNm,0);assert.equal(n.rollerKw,0);assert.equal(n.rollerRpm,0);assert.equal(n.speedKmh,0);assert.equal(n.totalInertia,.22)
 const zero=advanceDyno({...q,rpm:0},{...dynoExample,mode:'loaded'},base)
 assert.equal(zero.rpm,0);assert.equal(zero.rollerKw,0);assert.equal(zero.rollerNm,0);assert.equal(Math.abs(zero.engineKw),0);assert.equal(zero.speedKmh,0)
 assert.equal(zero.energy.brakeJ,0);assert.equal(zero.energy.acJ,0)
})
test('speed, torque, power and reflected inertia follow ratio without fabricated power',()=>{
 const x=advanceDyno(q,dynoExample,base)
 const fmt=(a:number,b:number)=>assert(Math.abs(a-b)<1e-10)
 const speed=x.rpm*(Math.PI/30)/(dynoExample.gearRatio*dynoExample.finalRatio)*dynoExample.wheelRadiusM
 fmt(x.speedKmh,speed*3.6)
 fmt(x.rollerRpm,(speed/dynoExample.rollerRadiusM)*30/Math.PI)
 fmt(x.engineKw,x.engineShaftNm*x.rpm*Math.PI/30000)
 fmt(x.rollerKw,x.rollerNm*x.rollerRpm*Math.PI/30000)
 assert(Math.abs(x.energy.residualJ)<1e-9)
 assert(x.energy.alternatorJ>0&&x.energy.acJ>0)
 assert.equal(x.energy.brakeJ,0)
})
test('holdout A: same pedal on two gears and separate inertia control, free acceleration',()=>{
 const a=go({gearRatio:3.05,rollerInertia:23},settle),b=go({gearRatio:1.77,rollerInertia:23},settle),c=go({gearRatio:3.05,rollerInertia:51},settle)
 for(let i=0;i<a.length;i++)assert(a[i].pedal===b[i].pedal&&a[i].pedal===c[i].pedal)
 const gain=(s:typeof a)=>s[124].rpm-s[54].rpm
 assert(gain(a)>gain(b)+100);assert(gain(a)>gain(c)+100)
 assert(a[124].speedKmh>0&&b[124].speedKmh>0)
 for(const r of [a,b,c].flat())assert(r.residualMax<1e-8&&r.crankWorkJ<=r.fuelEnergyJ*.32+1e-8)
 console.log('holdout A',JSON.stringify([a,b,c].map(s=>({rpm:s[124].rpm,gain:gain(s),speed:s[124].speedKmh,reflectedPlusEngine:s[124].totalInertia,residual:s[124].residualMax}))))
})
test('holdout B: controlled accessory and load step in one gear, separate energy ledger',()=>{
 const profile={mode:'loaded' as const,gearRatio:2.33,rollerInertia:19,airDragNPerMps2:.24}
 const a=go(profile,()=>22),b=go(profile,()=>22,i=>i>=125?{rollerBrakeNm:80,alternatorW:600,acW:1200}:{})
 const g=go(profile,()=>22,i=>i>=125?{alternatorW:600}:{}),ac=go(profile,()=>22,i=>i>=125?{acW:1200}:{})
 assert.equal(a[124].rpm,b[124].rpm)
 assert(b[175].rpm<a[175].rpm-150);assert(ac[175].rpm<a[175].rpm);assert(g[175].rpm<a[175].rpm)
 for(const r of b.slice(125))assert(r.acJ>=0&&r.alternatorJ>=0&&r.brakeJ>=0&&r.residualMax<1e-8)
 assert.equal(g[175].acJ,0);assert.equal(ac[175].alternatorJ,0)
 assert(b[175].roadJ>0&&b[175].rollerLossJ>0)
 assert(dynoCsv(b).includes('rollerContactJ')&&dynoCsv(b).trim().split('\n').length===201)
 console.log('holdout B',JSON.stringify({initial:a[124].rpm,sham:a[175].rpm,loaded:b[175].rpm,generator:g[175].rpm,aircon:ac[175].rpm,residual:b[175].residualMax}))
})
test('bad ratio, negative inertia or incompatible manual brake fail closed',()=>{
 assert.throws(()=>advanceDyno(q,{...dynoExample,gearRatio:0},base))
 assert.throws(()=>advanceDyno(q,{...dynoExample,rollerInertia:-1},base))
 assert.throws(()=>advanceDyno({...q,brakeNm:1},dynoExample,base))
 assert.throws(()=>advanceDyno(q,dynoExample,{...base,acW:-5}))
})
