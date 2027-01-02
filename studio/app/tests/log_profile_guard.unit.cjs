// Deterministic direct test of the shipped log controller. DOM and API are stubs; no engine, transport or file write.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path')
const input=process.argv[2]||path.join(__dirname,'../ui/log.js'),src=fs.readFileSync(input,'utf8')
const button=()=>({classList:{contains:()=>false,toggle:()=>{}},replaceChildren(){},addEventListener(){},setAttribute(){},children:[],value:'',dataset:{}})
const nodes=new Map,$=id=>{if(!nodes.has(id))nodes.set(id,button());return nodes.get(id)}
const messages=[],calls=[],maps=[{id:1,title:'Топливо: обычная езда',main:true,scale:{k:1},axes:[{raw:[2000,2200],text:'Обороты'},{raw:[3,4],text:'Нагрузка'}],rows:2,cols:2}]
const CH=[['Обороты','об/мин',1,0],['Нагрузка','мс',2,2]],block={id:'7951'},context={document:{querySelectorAll:()=>[]},window:{},store:{get:(_,x)=>x,set(){}},$,CH,maps,block,logNew:false,wasRec:false,logPick:false,logTick:null,mass:()=>false,old17:()=>false,cells:m=>m.rows*m.cols,ax:a=>({t:a.text,f:x=>x}),el:(tag)=>({...button(),cloneNode:()=>button()}),act:fn=>async(...a)=>{try{await fn(...a)}catch(e){messages.push(e.message)}},api:async n=>{assert.equal(n,'logs');return[]},toast:s=>messages.push(s),addEventListener(){},pick:m=>calls.push(['pick',m.id]),go:s=>calls.push(['go',s]),setSel:(y,x)=>calls.push(['cell',y,x]),V:{R:2,C:2,idx:(y,x)=>y*2+x}}
vm.createContext(context);vm.runInContext(src,context,{filename:input})
const j=context.window.journal
const file=(id,unit,name=id+'.csv')=>({name,size:100,text:async()=>['source=VIRTUAL_12MHZ_'+id,'Time_s,RPM,Load_'+unit+',AFR_model,Spark_deg,TPS_pct,Coolant_C,Torque_model_Nm,Battery_V','0,2200,4,14.1,24,30,82,30,13.8','1,2200,4,14.1,24,30,82,30,13.8'].join('\n')})
;(async()=>{
 await j.open(file('7951','ms'));assert.equal(j.usable().length,1);j.showCell(maps[0],3);assert.equal(calls.length,3)
 console.log('PASS matched profile exposes and opens its map cell')
 await j.open(file('ms40_0','mg'));assert.equal(j.data().length,2);assert.equal(j.usable().length,0,'foreign ECU log exposes current calibration maps')
 j.showCell(maps[0],3);assert.equal(calls.length,3,'foreign CSV must not select a map')
 assert.equal(j.channels().find(x=>x[2]===2)[1],'мг/ход')
 console.log('PASS foreign chart data retained, load unit preserved, map access disabled')
 await j.open(file('7951','mg'));assert.equal(j.usable().length,0,'same profile with wrong unit');assert.ok(j.mapMismatch().includes('единицы'))
 await j.open(file('7951','ms'));assert.equal(j.usable().length,1);assert.equal(j.mapMismatch(),'')
 // Use actual file input handler; second file with different units is retained for separate viewing, not overlaid.
 const e={target:{files:[file('ms40_0','mg','second.csv')],value:'import'}}
 await $('logFile').onchange(e);assert.equal(j.get().block,'7951');assert.ok(messages.some(x=>x.includes('разные единицы нагрузки')));assert.equal($('logB').value,'')
 assert.equal(j.channels().find(x=>x[2]===2)[1],'мс')
 console.log('PASS wrong units are refused for map and overlay; compatible profile restored')
 block.id='402_7098_b25';await j.open(file(block.id,'ms'));assert.equal(j.usable().length,0);assert.ok(j.mapMismatch().includes('402'))
 assert.equal(j.data().length,2);j.showCell(maps[0],3);assert.equal(calls.length,3)
 console.log('PASS 402 matching log remains viewable but unqualified tracking stays disabled')
 block.id='ms43_430064_cal64';block.calibrationOnly=true;await j.open(file(block.id,'ms'))
 assert.equal(j.usable().length,0);assert.ok(j.mapMismatch().includes('калибровки'));assert.equal(j.data().length,2)
 console.log('PASS calibration-only profile cannot create tracking from imported rows')
 block.id='ms45_4570lg23_ref';block.calibrationOnly=false;await j.open(file(block.id,'mg'));assert.equal(j.usable().length,0);assert.ok(j.mapMismatch().includes('LG23'))
 console.log('PASS exact reference LG23 has no inferred tracking')


})().catch(e=>{console.error('FAIL',e);process.exit(1)})
