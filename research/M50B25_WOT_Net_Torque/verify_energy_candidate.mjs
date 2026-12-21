import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { registerHooks } from 'node:module';

const hook=registerHooks({resolve(specifier,context,nextResolve){
 if(context.parentURL===new URL('./plant.ts',import.meta.url).href&&['./wot','./energy'].includes(specifier))return nextResolve(specifier+'.ts',context);
 return nextResolve(specifier,context);
}});
const {warmPlant}=await import('./plant.ts');
const {resistanceNm}=await import('./wot.ts');
const {balance}=await import('./energy.ts');
hook.deregister();
if(!process.argv[2])throw Error('Pass exact baseline plant.ts from commit e6e6a2a.');
const pinned=readFileSync(process.argv[2]);
assert.equal(createHash('sha256').update(pinned).digest('hex'),'de2cb9a728644d166d8c808dfe14aa3ebbfd8d2a4559c61513b687fcb51da19d');
const {stripTypeScriptTypes}=await import('node:module');
const asUrl=s=>'data:text/javascript;base64,'+Buffer.from(stripTypeScriptTypes(s)).toString('base64');
const w=asUrl(readFileSync(new URL('./wot.ts',import.meta.url),'utf8'));
const {warmPlant:baseline}=await import(asUrl(pinned.toString().replace('"./wot"',JSON.stringify(w))));

function steady(factory,rpm,pedal){
 const advance=factory();let f;
 for(let i=0;i<1500;i++)f=advance(pedal,0,20,false,{coolant:82},rpm);
 const omega=f.rpm*Math.PI/30;
 const shaft=(f.model.torque-resistanceNm(f.rpm))*omega/1000;
 return {rpm:f.rpm,shaft,brake:f.model.brakeNm*omega/1000};
}
function held(f,rpm,pedal){
 const s=steady(f,rpm,pedal);
 assert(Math.abs(s.rpm-rpm)<.5);
 assert(Math.abs(s.shaft-s.brake)<.02);return s.shaft;
}
const test=()=>warmPlant(.45);
for(const [pedal,coolant] of [[0,82],[40,0],[40,55]]){
 const a=baseline(),b=test();for(let i=0;i<350;i++) assert.deepEqual(a(pedal,0,20,false,{coolant}),b(pedal,0,20,false,{coolant}));
}
for(const [pedal,coolant] of [[0,82],[25,82],[65,82],[100,82],[60,0],[70,55]]){
 const a=baseline(),b=warmPlant();for(let i=0;i<350;i++) assert.deepEqual(a(pedal,0,20,false,{coolant}),b(pedal,0,20,false,{coolant}));
}
for(const rpm of [1600,2200,3000,3300,4000,4700,5200,5900,6300,6400])assert(Math.abs(held(baseline,rpm,100)-held(test,rpm,100))<.001);
assert(Math.abs(held(test,4700,100)-245*4700*Math.PI/30000)<.02);
assert(Math.abs(held(test,5900,100)-141)<.02);
const grid={};
for(const rpm of [3000,4700,5900]){
 const values=[40,50,60,70,75,80,90,100].map(p=>held(test,rpm,p));assert(values.slice(1).every((v,i)=>v>values[i]));grid[rpm]=values;
}
const checkpoints=[4700,5900].map(rpm=>[rpm,held(baseline,rpm,40),held(test,rpm,40)]);
for(const [,before,after] of checkpoints)assert(after>0&&after<before);
const unattainable=steady(test,5900,30);assert(unattainable.rpm<5850&&Math.abs(unattainable.brake)<.01);
const result=balance(50,14.7,4700,245,resistanceNm(4700),40,82,false,.45);
assert.equal(result.weight,1);assert(Math.abs(result.indicatedKw/result.fuelKw-.45)<1e-12);
const cut=balance(50,14.7,4700,245,resistanceNm(4700),40,82,true,.45);
assert.equal(cut.fuelGs,0);assert.equal(cut.indicatedKw,0);assert.equal(cut.shaftKw,-cut.frictionKw);
const sensitivity=[.40,.45,.50].map(cap=>balance(50,14.7,4700,245,resistanceNm(4700),40,82,false,cap).shaftKw);
assert(sensitivity[0]<sensitivity[1]&&sensitivity[1]<sensitivity[2]);
assert(Math.abs(sensitivity[2]-sensitivity[0]-.1*result.fuelKw)<1e-10);
assert.throws(()=>warmPlant(NaN),/invalid/);
console.log(JSON.stringify({scope:'MODEL_ONLY',grid,checkpoints,unattainable,sensitivity}));
console.log('PASS pinned baseline, 3150 parity frames, 10 WOT and 24 part-throttle points, sensitivity, fuel cut');
