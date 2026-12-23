import a from 'node:assert/strict'
import {test} from 'node:test'
import {qualify} from './starter-gate.mjs'
const rows=Array.from({length:28},(_,i)=>({starter:i===25||i===26,rpm:i>=25?225000:0}))
const r={status:'CLEAN_OFF',windows:28,mapIds:[1,29]}
const dat=d4=>rows.map((x,i)=>['S',i,0,0,0,x.rpm,0,0,0,d4[i]??0,0,0,0,0,0].join(' ')).join('\n')
test('strict predicate without RAW as output',()=>{
 const x=qualify(rows,dat({25:237,26:238,27:237}),r,237)
 a.equal(x.qualifiedCrankWindows,2);a.equal(x.crankWindowsAboveRequiredD4,1)
 a.equal(x.laterWindowsAboveRequiredD4,0);a.deepEqual(x.positiveControls,[1,29])
 a.ok(!JSON.stringify(x).includes('238'))
})
test('gate cannot qualify a failed or wrong run',()=>{
 a.throws(()=>qualify(rows,dat({}),{...r,status:'EXCLUDED_NO_CLEAN_OFF'},237),/No qualified/)
 a.throws(()=>qualify(rows,dat({}).replace('225000','240000'),r,237),/Wrong named/)
})
