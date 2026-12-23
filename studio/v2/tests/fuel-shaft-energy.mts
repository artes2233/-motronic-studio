// Only the V3 film and lumped shaft: no readers, worker, transport, ECU or OE parameters.
import assert from 'node:assert/strict'
import {test} from 'node:test'
import {advanceTorque,illustrativeTorque as p} from '../editor/src/torqueBalance.ts'
import {stepV3Film} from '../editor/src/v3AirFilm.ts'
const rad=Math.PI/30
const q={rpm:850,dt:.01,airGs:4,fuelGs:.25,sparkDeg:20 as number|null,fuelEnabled:true,sparkEnabled:true,starterNm:0,brakeNm:0,frictionNm:10,pumpingNm:4}
const near=(v:number,w:number,eps:number=1e-8)=>assert(Math.abs(v-w)<=eps,`${v} ≠ ${w} (tol ${eps})`)
function shaft(i:typeof q){
 const r=advanceTorque(i)
 near(r.shaftDeltaJ,r.combustionJ+r.starterJ-r.lossJ-r.brakeJ)
 assert(r.combustionJ>=0&&r.starterJ>=0&&r.lossJ>=0&&r.brakeJ>=0)
 assert(r.combustionJ<=r.chemicalJ*p.eta+1e-8)
 return r
}
test('wet wall, lost command vs confirmed zero dose vs no cylinder charge',()=>{
 const gap=stepV3Film(.01,null,20,82,true,q.dt)
 const closed=stepV3Film(.01,0,20,82,true,q.dt)
 near(gap.releasedG,closed.releasedG);near(gap.releasedG,.0006893722029597728)
 assert.equal(closed.deliveredGs,0);assert.equal(gap.sparkDeg,null);assert.equal(closed.sparkDeg,20)
 const lost=shaft({...q,fuelGs:gap.cylinderGs,sparkDeg:gap.sparkDeg})
 const known=shaft({...q,fuelGs:closed.cylinderGs,sparkDeg:closed.sparkDeg})
 const dry=shaft({...q,fuelGs:0}),noAir=shaft({...q,airGs:0})
 assert.equal(lost.combustionJ,0);assert(known.combustionJ>0)
 near(lost.chemicalJ,gap.releasedG*p.lhvJg)
 assert.equal(dry.combustionJ,0);assert.equal(dry.chemicalJ,0);assert.equal(noAir.combustionJ,0)
 assert.equal(shaft({...q,sparkEnabled:false}).combustionJ,0)
 console.log('MODEL wet-gap chemical J / combustion J',lost.chemicalJ,lost.combustionJ)
})
test('analytic coast to exact rest, frame remainder cannot dissipate or accumulate work at rest',()=>{
 let rpm=850,t=0,lastMoving=0,loss=0,brake=0
 const rpm0=rpm,fNm=10,pNm=4,bNm=11,T=fNm+pNm+bNm,dt=.01
 while(rpm>0&&t<5){
  const r=shaft({...q,rpm,dt,fuelGs:0,sparkDeg:null,brakeNm:bNm})
  if(r.rpm===0)lastMoving=r.displacementRad/(.5*rpm*rad)
  assert(r.rpm<rpm);loss+=r.lossJ;brake+=r.brakeJ;rpm=r.rpm;t+=dt
 }
 const stopS=t-dt+lastMoving
 assert.equal(rpm,0);near(stopS,p.inertia*rpm0*rad/T)
 near(loss+brake,.5*p.inertia*(rpm0*rad)**2)
 const stopped=shaft({...q,rpm:0,brakeNm:bNm})
 assert.equal(stopped.combustionJ,0);assert.equal(stopped.displacementRad,0);assert.equal(stopped.brakeJ+stopped.lossJ,0)
 const spin=shaft({...q,rpm:0,fuelGs:0,sparkDeg:null,starterNm:68})
 assert(spin.rpm>0);assert.equal(spin.combustionJ,0);near(spin.shaftDeltaJ,spin.starterJ-spin.lossJ)
 console.log('MODEL coast seconds / kinetic J; starter J / kinetic J',stopS,loss+brake,spin.starterJ,spin.shaftDeltaJ)
})
// Exact same rectangular pulse over 20 ms at two time resolutions. Compare real endpoints, not nearest frames.
function pulse(h:number,flow:number,ect:number){
 let stored=0,input=0,charge=0,rpm=850,comb=0,loss=0,chem=0,peak=0
 for(let n=0;n<Math.round(.1/h);n++){
  const supplied=n<Math.round(.02/h)?flow:0, film=stepV3Film(stored,supplied,20,ect,true,h)
  const s=shaft({...q,rpm,dt:h,fuelGs:film.cylinderGs,sparkDeg:film.sparkDeg})
  input+=supplied*h;charge+=film.cylinderGs*h;near(input,charge+film.storedG,1e-12)
  assert(s.combustionNm>=0);peak=Math.max(peak,s.combustionNm)
  stored=film.storedG;rpm=s.rpm;comb+=s.combustionJ;loss+=s.lossJ;chem+=s.chemicalJ
 }
 near(.5*p.inertia*((rpm*rad)**2-(850*rad)**2),comb-loss)
 near(input*p.lhvJg,chem+stored*p.lhvJg,1e-9)
 return {inputG:input,storedG:stored,chargeG:charge,chemicalJ:chem,workJ:comb,rpm,peakNm:peak}
}
test('conserved pulse and continuous dose response; frozen air, synthetic inputs only',()=>{
 for(const ect of [-20,82]){
  const a=pulse(.01,.25,ect), b=pulse(.005,.25,ect), lead=pulse(.005,.25-1e-6,ect),trail=pulse(.005,.25+1e-6,ect)
  near(a.inputG,.005);near(a.storedG,b.storedG,1e-12);near(a.chargeG,b.chargeG,1e-12);near(a.workJ,b.workJ)
  assert(lead.workJ<b.workJ&&b.workJ<trail.workJ);assert(trail.workJ-lead.workJ<.001)
  console.log('MODEL 5-mg pulse @ ECT',ect,b)
 }
})
test('physical bounds: air-limited equilibrium, inhibited ignition, no restart on loss of external drive',()=>{
 const rich=shaft({...q,fuelGs:2}),rich2=shaft({...q,fuelGs:3})
 near(rich.combustionJ,rich2.combustionJ);assert(rich2.chemicalJ>rich.chemicalJ)
 const blocked=shaft({...q,rpm:0,starterNm:10,frictionNm:14});assert.equal(blocked.rpm,0);assert.equal(blocked.starterJ,0)
 const heavy=shaft({...q,rpm:12,brakeNm:1000,dt:.04,fuelGs:0});assert.equal(heavy.rpm,0);assert(heavy.brakeJ>0)
 for(const sparkDeg of [null,0,20]){
  const s=shaft({...q,sparkDeg,fuelEnabled:false});assert.equal(s.combustionJ,0)
 }
})
