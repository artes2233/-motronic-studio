'use strict';
const Receipt65=(()=>{
 const core=typeof module==='object'&&module.exports?require('./accepted_core.js'):M405;
 const need=(c,m)=>{if(!c)throw Error(m);};
 const encoder=new TextEncoder();
 // Object order is immaterial; array order is intentionally preserved.
 const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
 async function accept(scenarioText,logText){
   need(typeof scenarioText==='string'&&encoder.encode(scenarioText).length<=65536,'Scenario exceeds 64 KiB');
   const c=core.config(core.parse(scenarioText),true);
   const log=await core.verify(logText); // existing accepted SHA pin set, no new runner acceptance
   const m=log.manifest;
   need(m.source_mode==='stock_vm_batch','Only pre-run batch scenario is comparable; paused actions are separate');
   const [inputFileHash,canonicalHash,tapeHash]=await Promise.all([core.sha(scenarioText),core.sha(canonical(c)),core.sha(core.tape(c))]);
   need(tapeHash===m.scenario_sha256,'Scenario tape mismatch');
   need(canonical(c)===canonical(m.config),'Scenario config mismatch despite same tape');
   const last=log.trace.rows.at(-1);
   return {schema:'motronic405-scenario-receipt/v1',status:'MATCHED_ACCEPTED_PROFILE_CONTENT_ONLY',
     provenance:'UNAUTHENTICATED',execution_identity:'UNKNOWN',physical_measurement:false,
     scenario_file_sha256:inputFileHash,scenario_canonical_sha256:canonicalHash,scenario_tape_sha256:tapeHash,
     capture_sha256:log.sha256,trace_sha256:m.files['trace.csv'].sha256,inputs_sha256:m.inputs_sha256,
     source_mode:m.source_mode,observations:log.trace.rows.length,repeat_observations:log.trace.repeats,
     final_passive_observation:{model_tick:Number(last.cycles),observer_pc:last.pc_hex,raw:Object.fromEntries(['4472','CD','457C','R8C','44D8'].map(k=>[k,Number(last[k])])),actual_access_pc:null,last_change_tick:null},
     limitations:['Matching configuration and event tape do not prove execution identity or authorship.','Historical accepted runner pin set only; Windows bounded runner not accepted.','PC is passive observer PC, not actual read or producer.','RAW, model ticks only; no physical units.']};
 }
 return {accept,canonical};
})();
if(typeof module==='object'&&module.exports)module.exports=Receipt65;
