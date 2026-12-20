'use strict';
const MVP02=(()=>{
const core=typeof module==='object'&&module.exports?require('./core.js'):M405;
const legacyReceipt=typeof module==='object'&&module.exports?require('./receipt.js'):Receipt65;
const profile=typeof module==='object'&&module.exports?require('./profile.js'):MVP02_PROFILE;
const need=(x,m)=>{if(!x)throw Error(m);};
const keys=(o,k)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).sort().join(' ')===k.slice().sort().join(' ');
const integer=(s,min,max)=>{need(/^(?:0|-?[1-9]\d*)$/.test(s)&&Number.isSafeInteger(+s)&&+s>=min&&+s<=max,'Invalid integer');return +s;};
const hex=s=>{need(/^[0-9a-f]{1,4}$/i.test(s),'Invalid PC');return s;};
function csv(s,h){const lines=s.split(/\r?\n/);if(lines.at(-1)==='')lines.pop();need(lines.shift()===h,'Invalid CSV header');const names=h.split(';');return lines.map(l=>{const v=l.split(';');need(v.length===names.length,'Invalid CSV width');return Object.fromEntries(names.map((n,i)=>[n,v[i]]));});}
const enc=new TextEncoder();
async function verify(text){const o=core.parse(text);if(o.schema!=='motronic405-mvp02-archive/v1')return core.verify(text);
 need(keys(o,['schema','archive_sha256','run','inputs_sha256','files'])&&o.archive_sha256===profile.archive_sha256&&Object.hasOwn(profile.runs,o.run),'Unknown MVP02 capture');
 const run=o.run,d=profile.runs[run],f=o.files;need(keys(o.inputs_sha256,Object.keys(profile.inputs_sha256))&&Object.keys(profile.inputs_sha256).every(k=>o.inputs_sha256[k]===profile.inputs_sha256[k]),'Unknown runner/ROM/mask pin');
 need(keys(f,Object.keys(d)),'Missing/extra source member');
 for(const k of Object.keys(d)){need(typeof f[k]==='string'&&enc.encode(f[k]).length===d[k].bytes&&await core.sha(f[k])===d[k].sha256,'Source member pin mismatch: '+k);}
 const c=core.config(core.parse(f['config.json']),true),tape=core.tape(c);need(tape===f['scenario.csv'],'Tape mismatch');
 const sm=Object.create(null);for(const kv of f['summary.txt'].trim().split(/\s+/)){const [k,v,...rest]=kv.split('=');need(k&&v&&!rest.length&&!Object.hasOwn(sm,k),'Invalid summary');sm[k]=v;}
 need(sm.status==='complete'&&sm.ROM_check==='PASS'&&sm.mask==='stock_B25'&&sm.offline_no_uart_client==='1'&&['resets','watchdog','HSI_lost','HSO_overwrite','overruns','collisions'].every(k=>sm[k]==='0'),'Incomplete run');
 const count=tape.split('\n').length-1;need(sm.events===count+'/'+count,'Event mismatch');const end=integer(sm.model_cycles,c.duration_model_cycles,c.duration_model_cycles+128),steps=integer(sm.steps,1,14000000);
 const rows=csv(f['trace.csv'],core.TRACE);need(rows.length===2250,'Unexpected trace count');let prev=null,repeats=0,gaps=0;
 for(const r of rows){integer(r.cycles,0,end);integer(r.step,0,steps);hex(r.pc_hex);for(const [k,v] of Object.entries(r))if(!['cycles','step','pc_hex'].includes(k))integer(v,k==='4114'?-32768:0,65535);if(prev){need(+r.cycles>=+prev.cycles&&+r.step>=+prev.step,'Nonmonotone trace');if(r.cycles===prev.cycles||r.step===prev.step){need(JSON.stringify(r)===JSON.stringify(prev),'Conflicting observation');repeats++;}if(+r.cycles-+prev.cycles>16128)gaps++;}prev=r;}
 need(rows[0].cycles==='0'&&rows[0].step==='0'&&+prev.cycles===end&&+prev.step===steps&&prev['4472']===sm.final_4472_raw&&prev.CD===sm.final_CD_raw,'Final summary mismatch');
 const adc=csv(f['adc_conversions.csv'],'cycle;pc;command;selector;raw10');let last=-1;for(const r of adc){const tick=integer(r.cycle,0,end);need(tick>=last,'ADC order');last=tick;hex(r.pc);integer(r.command,0,255);integer(r.selector,-1,7);integer(r.raw10,0,1023);}
 const samples=c.steps.map((s,i)=>{const next=c.steps.filter(x=>x.adc_channel===s.adc_channel&&x.cycle>s.cycle).map(x=>x.cycle).reduce((a,b)=>Math.min(a,b),end+1);const r=adc.find(r=>+r.cycle>=s.cycle&&+r.cycle<next&&(+r.command&7)===s.adc_channel&&+r.raw10===s.raw10);return {step_index:i,target_tick:s.cycle,requested_raw10:s.raw10,adc_channel:s.adc_channel,first_matching_model_adc_sample:r?{tick:+r.cycle,pc:r.pc,command:+r.command,selector:+r.selector,raw10:+r.raw10}:null,apply_tick:null,publication_tick:null,consumer_tick:null};});
 const sha256=await core.sha(text),scope='ARCHIVED_LINUX_CAPTURE_PINNED; no fresh VM, no Windows receipt, no physical measurement';
 return {sha256,manifest:{source_mode:'mvp02_linux_archive',config:c,inputs_sha256:o.inputs_sha256,scenario_sha256:d['scenario.csv'].sha256,files:d},files:f,original:text,trace:{rows,repeats,gaps},commands:[],audit:[],pubs:[],scenario:tape,scope,run,archive_sha256:profile.archive_sha256,samples,adc_count:adc.length};
}
async function accept(scenarioText,logText){const o=core.parse(logText);if(o.schema!=='motronic405-mvp02-archive/v1')return legacyReceipt.accept(scenarioText,logText);
 const log=await verify(logText),c=core.config(core.parse(scenarioText),true);need(legacyReceipt.canonical(c)===legacyReceipt.canonical(log.manifest.config)&&core.tape(c)===log.scenario,'Scenario mismatch');
 return {schema:'motronic405-mvp02-archive-receipt/v1',status:'MATCHED_PINNED_ARCHIVED_CONTENT_ONLY',run:log.run,scope:log.scope,archive_sha256:log.archive_sha256,scenario_file_sha256:await core.sha(scenarioText),scenario_tape_sha256:log.manifest.scenario_sha256,capture_sha256:log.sha256,trace_sha256:log.manifest.files['trace.csv'].sha256,inputs_sha256:log.manifest.inputs_sha256,observations:log.trace.rows.length,execution_identity:'UNKNOWN',windows_receipt:'NOT_ACCEPTED',physical_measurement:false};}
function selection(log,field,from,to){if(!log.run)return core.selection(log,field,from,to);need(core.TRACE.split(';').slice(3).includes(field)&&Number.isSafeInteger(from)&&Number.isSafeInteger(to)&&from>=0&&to>=from&&to<=80000128,'Invalid range');const h='archive_sha256;run;capture_sha256;trace_sha256;row_index;model_tick;observer_pc;field;raw;observation_kind;actual_access_pc;last_change_tick;scope\n';return h+log.trace.rows.map((r,i)=>({r,i})).filter(({r})=>+r.cycles>=from&&+r.cycles<=to).map(({r,i})=>[log.archive_sha256,log.run,log.sha256,log.manifest.files['trace.csv'].sha256,i,r.cycles,r.pc_hex,field,r[field],'passive_snapshot','UNKNOWN','UNKNOWN','ARCHIVED_LINUX'].join(';')+'\n').join('');}
return {verify,accept,selection};})();
if(typeof module==='object'&&module.exports)module.exports=MVP02;
