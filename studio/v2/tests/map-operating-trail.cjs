const assert=require('node:assert/strict')
const {fractionalAxis,operatingPosition,advanceOperatingTrail,operatingSegments}=require('../editor/src/mapTrail.ts')
assert.equal(fractionalAxis([10,30,50],20),.5)
assert.equal(fractionalAxis([50,30,10],20),1.5)
assert.equal(fractionalAxis([10,30,50],0),0)
assert.equal(fractionalAxis([10,30,50],255),2)
assert.equal(fractionalAxis([10,30,30],20),null)
assert.equal(fractionalAxis([10,50,30],20),null)
assert.equal(fractionalAxis([10,30,50],NaN),null)
const m={index:27,cols:3,rows:2,xAxis:{varId:0xd2,raw:[10,30,60]},yAxis:{varId:0xcd,raw:[5,25]}}
const tt=slot=>(slot+1)*480000
const point=(slot,cd,d2)=>operatingPosition(m,[cd,d2,0,0,0,0,0,0],slot,tt(slot))
assert.deepEqual(point(25,15,20),{x:.5,y:.5,slot:25,tick:tt(25)})
assert.equal(operatingPosition(m,[15,20],25,tt(25)),null)
assert.equal(operatingPosition(m,[15,20,0,0,0,0,0,0],25,25*480000),null)
assert.equal(operatingPosition({...m,xAxis:{...m.xAxis,varId:0xd4}},[15,20,0,0,0,0,0,0],25,tt(25)),null)
assert.equal(operatingPosition({...m,cols:1,xAxis:{varId:null,raw:[]}},[15,20,0,0,0,0,0,0],25,tt(25)).x,0)
const key='runA:27'
let state=null
for(const [i,[cd,d2]] of [[20,40],[9,20],[20,40],[9,60],[20,40]].entries()){
 state=advanceOperatingTrail(state,key,point(25+i,cd,d2))
}
const seg=operatingSegments(state.points,3)
assert.deepEqual(seg.map(v=>[Math.sign(v.to.x-v.from.x),Math.sign(v.to.y-v.from.y)]),[[-1,-1],[1,1],[1,-1],[-1,1]])
assert.ok(seg[3].alpha>seg[0].alpha&&seg[3].width>seg[0].width)
assert.equal(advanceOperatingTrail(state,key,point(28,23,30)),null)
assert.strictEqual(advanceOperatingTrail(state,key,point(29,20,40)),state)
for(const changed of ['runB:27','runA:58']){
 assert.equal(advanceOperatingTrail(state,changed,point(30,15,20)).points.length,1)
}
assert.equal(advanceOperatingTrail(state,key,null),null)
assert.equal(advanceOperatingTrail(state,key,point(34,20,40)).points.length,1)
let many=null
for(let i=30;i<500;i++)many=advanceOperatingTrail(many,key,point(i,10+i%10,20+i%10))
assert.equal(many.points.length,126)
const clipped=operatingSegments([point(31,5,10),point(32,25,30)],.020)[0]
assert.deepEqual(clipped.from,{x:.5,y:.5})
console.log('PASS fractional CD/D2, ascending/descending knots, all diagonals, fading/clip, stale frame, independent map/run/gap and bounded memory')

