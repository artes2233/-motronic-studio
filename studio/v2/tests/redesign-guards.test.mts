import assert from 'node:assert/strict'
import {test} from 'node:test'
import {changedCells,guardEdit,gridHotkey,readGuards,toggleLock,summarize,alarmState,readPages,readAlarms,applyPatch,defaultPages} from '../editor/src/editGuards.ts'
// Pure rules behind the redesigned editor. Synthetic two-map catalogue, no device.
const maps=[{index:1,tag:'F0FC',dataAddr:10,rows:2,cols:3},{index:2,tag:'F425',dataAddr:20,rows:1,cols:4}]
const image=()=>new Uint8Array(64).fill(100)
test('changed cells list every edited cell with map, row, column and values',()=>{
 const a=image(),b=a.slice();b[14]=105;b[22]=90;b[40]=1 // 40 is outside any map
 const c=changedCells(a,b,maps)
 assert.deepEqual(c,[{map:1,tag:'F0FC',r:1,c:1,address:14,from:100,to:105},{map:2,tag:'F425',r:0,c:2,address:22,from:100,to:90}])
 assert.deepEqual(summarize(c),[{map:1,tag:'F0FC',count:1,maxStep:5},{map:2,tag:'F425',count:1,maxStep:10}])
})
test('map lock refuses any edit of a locked map and nothing else',()=>{
 const a=image(),b=a.slice();b[11]=101
 const g=toggleLock({maxStep:0,locked:[]},1)
 assert.match(guardEdit(a,b,maps,g)!,/F0FC заблокирована/)
 const other=a.slice();other[21]=120
 assert.equal(guardEdit(a,other,maps,g),null)
 assert.deepEqual(toggleLock(g,1).locked,[])
})
test('max step refuses larger jumps, allows the limit exactly, 0 = off',()=>{
 const a=image(),b=a.slice();b[12]=110
 assert.equal(guardEdit(a,b,maps,{maxStep:10,locked:[]}),null)
 b[12]=111;assert.match(guardEdit(a,b,maps,{maxStep:10,locked:[]})!,/11 RAW больше ограничения 10/)
 b[12]=10;assert.match(guardEdit(a,b,maps,{maxStep:10,locked:[]})!,/90 RAW/)
 assert.equal(guardEdit(a,b,maps,{maxStep:0,locked:[]}),null)
})
test('guard settings parse defensively',()=>{
 assert.deepEqual(readGuards(null),{maxStep:0,locked:[]})
 assert.deepEqual(readGuards('{"maxStep":12,"locked":[3,3,1,"x",-1,2000]}'),{maxStep:12,locked:[1,3]})
 assert.deepEqual(readGuards('{"maxStep":999}'),{maxStep:0,locked:[]})
 assert.deepEqual(readGuards('not json'),{maxStep:0,locked:[]})
})
test('TunerStudio hotkeys, Russian layout too; modifiers never trigger',()=>{
 for(const [k,v] of [['+','increase'],['=','increase'],['-','decrease'],['i','interpolate'],['I','interpolate'],['ш','interpolate'],['s','smooth'],['ы','smooth'],['f','follow'],['а','follow']] as const)assert.equal(gridHotkey(k),v)
 assert.equal(gridHotkey('s',{ctrl:true}),null);assert.equal(gridHotkey('z',{ctrl:true}),null);assert.equal(gridHotkey('i',{alt:true}),null);assert.equal(gridHotkey('x'),null)
})
test('alarms: thresholds inclusive, missing values never alarm',()=>{
 assert.equal(alarmState(6500,{lo:null,hi:6500}),'ok');assert.equal(alarmState(6501,{lo:null,hi:6500}),'high')
 assert.equal(alarmState(.7,{lo:.75,hi:1.15}),'low');assert.equal(alarmState(null,{lo:1,hi:2}),'none');assert.equal(alarmState(NaN,{lo:1,hi:2}),'none');assert.equal(alarmState(5,undefined),'ok')
 assert.deepEqual(readAlarms('{"rpm":{"lo":null,"hi":7000},"bogus":{"hi":1},"coolant":{"hi":"x"}}'),{rpm:{lo:null,hi:7000},coolant:{lo:null,hi:null}})
})
test('dashboard pages: validated, bounded, fall back to defaults',()=>{
 assert.equal(readPages(null).length,defaultPages.length)
 const p=readPages(JSON.stringify([{name:' Трасса ',gauges:['rpm','nope','coolant']},{name:'',gauges:[]}]))
 assert.deepEqual(p,[{name:'Трасса',gauges:['rpm','coolant']}])
 assert.equal(readPages('[]').length,defaultPages.length)
 assert.equal(readPages(JSON.stringify(Array.from({length:9},()=>({name:'x',gauges:[]})))).length,defaultPages.length)
})
test('RAM snapshot patch (K-line «project» diff) applies to the stock image without touching it',()=>{
 const stock=image(),b=applyPatch(stock,[[12,7],[0x8000+13,9]])
 assert.equal(b[12],7);assert.equal(b[13],9);assert.equal(stock[12],100)
 assert.throws(()=>applyPatch(stock,[[12,300]]));assert.throws(()=>applyPatch(stock,[[99999,1]]))
})
