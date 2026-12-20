'use strict';
// Pure UI contract/DOM tests. No guest/driver, and no fixture data is loaded by index.html.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const A=require('./model-ui'),{mount}=require('./controls-panel');
const run='12'.repeat(16),bind={run_id:run,rom_sha256:A.B25,ui_epoch:1,controls:{pedal_permille:0,brake_permille:0,ambient_deci_c:200,starter:false}};
const scope=A.SCOPE;const tick=19680000;
const ready=(over={})=>({scope,run_id:run,closed:false,next_target_tick:tick,next_seq:1,pending:null,host:null,diagnostic_quality:'UNKNOWN',...over});
const ack=x=>({scope,run_id:x.run_id,seq:x.seq,target_tick:x.target_tick,state:'STAGED',native_applied:false});
const hrow=req=>({scope,run_id:req.run_id,state:'HOST_PLANT_STEP',seq:req.seq,target_tick:req.target_tick,host_plant_tick:req.target_tick,
 actual_native_tick:null,native_applied:false,requested:req.controls,slot:0,sample:{slot:0,scheduled_model_input_tick:req.target_tick,
  model_rpm_milli_to_crank:500000,phase_input_enabled:true,reference_phase_clock_fixture:false,
  raw_virtual_analog_inputs:{ADC0:89,ADC2:req.controls.pedal_permille,ADC3:790,ADC6:89,MUX0:600,MUX1:230}}});
function fixture(){
 const html=fs.readFileSync(path.join(__dirname,'index.html'),'utf8');
 class E{constructor(){this.children=[];this.events={};this.attrs={};this.textContent='';this.value='0';}
  append(...nodes){this.children.push(...nodes);}replaceChildren(...nodes){this.children=nodes;}
  setAttribute(k,v){this.attrs[k]=v;}addEventListener(k,v){this.events[k]=v;}run(k,ev){return this.events[k]?.(ev);}
 }
 const n=Object.fromEntries([...html.matchAll(/data-m="([^"]+)"/g)].map(m=>[m[1],new E()]));
 const host={querySelector:q=>n[q.match(/="([^"]+)"/)[1]],ownerDocument:{createElement:()=>new E(),createElementNS:()=>new E()}};
 return {n,host,html};
}
test('no bridge or candidate ROM exposes no commands; only pedal and brake for exact B25',async()=>{
 const {n,host,html}=fixture(),sent=[],m=mount(host,A,async q=>{sent.push(q);return ack(q);});
 assert.equal(n.pedal_amp.disabled,true);assert.equal(m.bind({...bind,rom_sha256:'b'.repeat(64)}),false);
 assert.equal(n.brake_amp.disabled,true);
 assert.ok(m.bind(bind));assert.equal(n.pedal_amp.disabled,true);
 assert.ok(m.poll(ready(),1));
 assert.equal(n.pedal_amp.disabled,false);assert.equal(n.brake_amp.disabled,false);
 assert.equal(await m.request('starter',1),false);assert.equal(await m.request('ambient_deci_c',200),false);
 assert.equal(await m.request('pedal_permille',20.1),false);assert.equal(await m.request('brake_permille',1001),false);
 assert.match(html,/button type="button" disabled>Стартер недоступен/);
 assert.match(html,/button type="button" disabled>Изменение недоступно/);
 assert.equal(sent.length,0);
});
test('DOM slider -> Send -> staged -> real contract host step; no native claim, no startup control',async()=>{
 const {n,host}=fixture(),sent=[],m=mount(host,A,async q=>{sent.push(q);return ack(q);});
 m.bind(bind);m.poll(ready(),1);
 n.pedal_amp.value='210';n.pedal_amp.run('input',{target:n.pedal_amp});assert.equal(n.pedalLabel.textContent,'21%');
 assert.equal(sent.length,0);
 assert.equal(await n.pedal_send.run('click'),true);
 assert.deepEqual(sent[0],{run_id:run,seq:1,target_tick:tick,controls:{...bind.controls,pedal_permille:210}});
 assert.match(n.status.textContent,/Подтверждения APPLIED пока нет/);
 assert.equal(m.state.applied,null);assert.equal(m.state.frame,null);assert.equal(n.brake_send.disabled,true);
 m.poll(ready({host:hrow(sent[0]),next_seq:2,next_target_tick:tick+2000000}),1);
 assert.equal(m.state.phase,'HOST_ONLY');assert.match(n.status.textContent,/Нативное APPLIED и свежий кадр не подтверждены/);
 assert.equal(n.native.children.length,2);assert.equal(n.native.children[1].textContent,'Нет свежего подтверждённого кадра');
 n.brake_amp.value='390';assert.equal(await n.brake_send.run('click'),true);
 assert.deepEqual(sent[1].controls,{...bind.controls,pedal_permille:210,brake_permille:390});
});
test('pending, closed, repeated cursor and wrong ACK fail closed',async()=>{
 const sends=[],m=A.create({send:async q=>{sends.push(q);return {...ack(q),run_id:'ef'.repeat(16)};}});
 m.bind(bind);
 m.poll(ready({pending:{seq:1},next_seq:null}),1);assert.equal(await m.request('pedal_permille',6),false);
 m.poll(ready(),1);assert.equal(await m.request('pedal_permille',6),false);
 assert.equal(m.state.phase,'ERROR');assert.equal(await m.request('pedal_permille',6),false);assert.equal(sends.length,1);
 m.poll(ready({closed:true}),1);assert.equal(m.state.phase,'CLOSED');assert.equal(m.state.requested,null);assert.equal(m.state.frame,null);
});
test('host-only mode cannot be re-labeled live through native-shaped payloads',async()=>{
 let q;
 const m=A.create({send:async p=>{q=p;return ack(p);}});m.bind(bind);m.poll(ready(),1);await m.request('pedal_permille',21);
 m.poll(ready({host:hrow(q),next_seq:2,next_target_tick:tick+2000000}),1);
 const e={run_id:run,ui_epoch:1,kind:'PLANT_APPLIED',scope:A.SAME_NATIVE,seq:1,applied_tick:tick,plant:m.state.host};
 assert.equal(m.applied(e,{}),false);assert.equal(m.frame({...e,kind:'NATIVE_SAMPLE'},{}),false);
 assert.equal(m.state.applied,null);assert.equal(m.state.frame,null);
});
test('test-only native adapter: strict same run, same input/slot, fresh frame beyond APPLIED and valid raw bytes',async()=>{
 const {n,host}=fixture();let q;const token={},m=mount(host,A,async p=>{q=p;return ack(p);});
 m.bind({...bind,native_adapter:token});m.poll(ready(),1);await m.request('pedal_permille',210);
 const e={run_id:run,ui_epoch:1,scope:A.SAME_NATIVE,kind:'PLANT_APPLIED',seq:1,applied_tick:tick+8,wire_epoch:1,evidence_sha256:'a'.repeat(64),source_line:17};
 assert.equal(m.applied(e,token),false);
 m.poll(ready({host:hrow(q),next_seq:2,next_target_tick:tick+2000000}),1);
 assert.equal(m.state.phase,'WAIT_APPLIED');assert.equal(m.state.frame,null);assert.equal(n.brake_send.disabled,true);
 e.plant={...m.state.host,values:{...m.state.host.values}};
 const stale=m.state;stale.host.values.ADC2=41;stale.requested.controls.pedal_permille=41;
 assert.equal(m.state.host.values.ADC2,210);assert.equal(m.state.requested.controls.pedal_permille,210);
 assert.equal(m.applied(e,{}),false);
 for(const x of [{run_id:'ab'.repeat(16)},{ui_epoch:99},{applied_tick:tick+256},{plant:{...e.plant,values:{...e.plant.values,ADC2:1}}}]){
  assert.equal(m.applied({...e,...x},token),false);
 }
 assert.ok(m.applied(e,token));assert.equal(m.state.phase,'WAIT_FRAME');assert.equal(m.state.frame,null);
 const f={...e,kind:'NATIVE_SAMPLE',quality:'FRESH',slot:0,request_tick:20000000,response_tick:20100000,source_line:38,
  channel:'STATUS_DKP_VOLT',raw:210,encoding:'RAW10',frame_hex:'0503fb00d203'};
 for(const x of [{quality:'ARCHIVE'},{wire_epoch:2},{slot:1},{seq:2},{request_tick:tick+8},{response_tick:20000000},
  {response_tick:tick+2000000},{frame_hex:'0503fb00d103'},{raw:209},{frame_hex:'0505fb00d203'}]){
  assert.equal(m.frame({...f,...x},token),false);
 }
 assert.equal(m.state.frame,null);
 assert.ok(m.frame(f,token));assert.equal(m.state.phase,'OBSERVED');
 assert.equal(m.state.frame.raw,210);assert.equal(m.state.frame.tick,20100000);
 assert.match(n.native.children[1].textContent,/210 RAW10/);
 assert.equal(m.frame(f,token),false);assert.match(n.status.textContent,/не является физическим измерением/);
});
test('switching epoch while async stage in progress fences late ACK and resets UI',async()=>{
 let resolve,sent;const m=A.create({send:r=>{sent=r;return new Promise(f=>resolve=f);}});
 m.bind(bind);m.poll(ready(),1);const pending=m.request('brake_permille',390);
 m.bind({...bind,ui_epoch:2});m.poll(ready(),2);
 resolve(ack(sent));assert.equal(await pending,false);assert.equal(m.state.requested,null);assert.equal(m.state.applied,null);
 assert.equal(m.poll(ready(),1),false);assert.equal(m.state.binding.ui_epoch,2);
});
test('standalone contains no external control APIs or synthetic live data',()=>{
 const {html}=fixture();assert.match(html,/connect-src 'none'/);
 assert.deepEqual([...html.matchAll(/(?:src|href)="([^"]+)"/g)].map(m=>m[1]),['./controls.css','./model-ui.js','./controls-panel.js']);
 for(const f of ['model-ui.js','controls-panel.js'])assert.doesNotMatch(fs.readFileSync(path.join(__dirname,f),'utf8'),/fetch\s*\(|WebSocket|XMLHttpRequest|navigator\.(serial|usb|hid)|innerHTML/);
});
module.exports={fixture};
