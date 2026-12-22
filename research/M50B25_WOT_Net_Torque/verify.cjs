const assert=require('node:assert/strict'),fs=require('node:fs')
const {warmPlant:old}=require('./js/plant.base'),{warmPlant:changed}=require('./js/plant'),p=require('./js/wot')
const close=(a,b,tol=1e-6)=>assert.ok(Math.abs(a-b)<=tol,`${a} vs ${b}, tolerance ${tol}`)
const base=p.warmNetReferenceNm
let peakT=[0,0],peakP=[0,0]
for(let rpm=0;rpm<=6500;rpm++){
 const t=base(rpm),w=p.netPowerKw(rpm,t)
 assert.ok(t>=0 && t<=245+1e-8)
 if(t>peakT[1])peakT=[rpm,t]
 if(w>peakP[1])peakP=[rpm,w]
 if(rpm>0)assert.ok(Math.abs(t-base(rpm-1))<.2,'discontinuity')
}
assert.deepEqual(peakT,[4700,245]); assert.equal(peakP[0],5900);close(peakP[1],141)
for(const pedal of [0,40,75]){
 const a=old(),b=changed()
 for(let i=0;i<350;i++) assert.deepEqual(a(i<40?0:pedal,11,20,i<35,{},0),b(i<40?0:pedal,11,20,i<35,{},0))
}
for(const rpm of [900,1500,4700,5900])close(p.calibratedGrossNm(155,rpm,100,20,20),155)
function testDy(warmPlant,set){
 const model=warmPlant(),arr=[]
 for(let i=0;i<900;i++){
  const f=model(i<80?0:100,11,20,i<25,{coolant:82},i<80?0:set)
  if(i>=800)arr.push(f)
 }
 const av=f=>arr.reduce((s,x)=>s+f(x),0)/arr.length
 const v={rpm:av(x=>x.rpm),net:av(x=>x.model.brakeNm),gross:av(x=>x.model.torque),loss:av(x=>p.resistanceNm(x.rpm))}
 v.kw=p.netPowerKw(v.rpm,v.net)
 close(v.rpm,set,.5);close(v.gross-v.loss,v.net,.6)
 return Object.fromEntries(Object.entries(v).map(([k,x])=>[k,Math.round(x*100)/100]))
}
const table=[1500,2200,3300,4000,4700,5300,5900,6300,6400].map(n=>({target:n,prior:testDy(old,n),candidate:testDy(changed,n),scope:[4700,5900].includes(n)?'BMW_anchor_not_independent_validation':'engineering_interpolation_or_estimate'}))
close(table.find(x=>x.target===4700).candidate.net,245,.6)
close(table.find(x=>x.target===5900).candidate.kw,141,.6)
fs.writeFileSync('dyno.json',JSON.stringify({peakT,peakP,table},null,2)+'\n')
console.log(JSON.stringify(table))
console.log('PASS swept 6501 RPM; not exceeding reference net torque & power peaks; unchanged non-WOT plant; two anchored dyno points, interface loss balance')
