import a from 'node:assert/strict'
import {test} from 'node:test'
import {brief,tape,validate} from './proof.mjs'
const t=480000,n=26,rom=Buffer.alloc(32768)
const map=new Map([[27,{lo:0xf11c,hi:0xf1dc}]])
rom[0xf123-32768]=70
const rows=Array.from({length:n},(_,k)=>({name:k===25?'LOAD':'STOP',rpm:k===25?850000:0,ect:82,pedal:20,load:11,air:20,hold:0,starter:false,cut:false}))
const frames=rows.map((r,i)=>`S ${i} ${i*t} ${(i+1)*t} ${(i+1)*40100} ${r.rpm} ${i===25?1:0} ${i===25?21:0} 30 1 2 3 4 5 6`)
const hit=`H 27 6 ${25*t+134} ${0x36f0} ${0xf123} 70`
const off='OFF 26 '+26*t,good=[...frames.slice(0,25),hit,frames[25],off].join('\n')
const check=(out,err='',code=0)=>validate(out,err,code,rows,map,rom)
test('direct body, fresh PC/tick, clean OFF, and no exported byte',()=>{
 const r=check(good);a.equal(r.status,'CLEAN_OFF');a.deepEqual(r.mapIds,[27]);a.equal(r.controls[0].address,'F123');a.ok(!Object.hasOwn(r.controls[0],'value'))
})
test('exclude reset even after partial hits',()=>{
 const r=check(good.replace(off,''),'VM_FAULT cycle=12480100 pc=0xbd7e reset=1 watchdog=0 drops=0 overruns=0 collisions=0\n',3)
 a.equal(r.status,'EXCLUDED_NO_CLEAN_OFF');a.ok(!Object.hasOwn(r,'mapIds'));a.equal(r.fault.pc,'BD7E')
})
for(const [name,bad] of [
 ['header',good.replace(''+0xf123,''+0xf0fc)],['wrong byte',good.replace(' 70\n',' 71\n')],
 ['stale hit',good.replace(''+(25*t+134),''+(24*t+134))],['duplicate',good.replace(hit,hit+'\n'+hit)],
 ['clock',good.replace('0 480000 40100','0 320000 40100')],['echo',good.replace('850000 1 21','650000 1 21')],
 ['missing PC',good.replace(''+0x36f0,'0')],['OFF index',good.replace('OFF 26','OFF 25')],
 ['extra output',good+'\n'+frames[25]],
])test('reject '+name,()=>a.throws(()=>check(bad)))
test('normal controls, separate intake/ECT and no forced cold substitute',()=>{
 const ntc=Array.from({length:1024},(_,i)=>i-500)
 const x={name:'START',seconds:1,pedal:0,load:11,air:0,hold:0,crank:false},r=tape([x],ntc)
 a.deepEqual(r[0].raw.slice(-2),[500,582]);a.equal(r[41].starter,false);a.equal(r[42].starter,true)
 a.throws(()=>tape([{...x,air:-20}],ntc))
})
test('upcoming hot starter absent from completed prefix',()=>{
 const r=[{...rows[0],starter:true},{...rows[1],starter:false},{...rows[2],starter:true,ect:93.5}]
 a.equal(brief(r).modelStarterWindows.length,2);a.equal(brief(r.slice(0,2)).modelStarterWindows.length,1)
})
