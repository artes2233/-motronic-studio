'use strict';
const M405Share=(()=>{
 const key={'trace.csv':'trace_csv','adc_requests.csv':'audit_csv','mux_publications.csv':'mux_publications_csv'};
 const valid=['stock_vm_batch','stock_vm_paused_adc','stock_vm_paused_mux'];
 function pack(res){
   const m=res.share_manifest;
   if(!m||m.schema!=='motronic405-share/v1'||!valid.includes(m.source_mode)||m.physical_measurement!==false||
      !m.files['trace.csv']||!['complete','sealed'].includes(res.status))throw Error('Нет завершённого проверяемого результата VM.');
   const files={};
   for(const [f,d] of Object.entries(m.files)){
      if(!Object.hasOwn(key,f)||typeof res[key[f]]!=='string'||!/^[0-9a-f]{64}$/.test(d.sha256)||
         new TextEncoder().encode(res[key[f]]).length!==d.bytes)
        throw Error('Не совпадает форма файла результата: '+f);
      files[f]=res[key[f]];
   }
   return JSON.stringify({manifest:m,files},null,2)+'\n';
 }
 return {pack};
})();
if(typeof module==='object'&&module.exports)module.exports=M405Share;
