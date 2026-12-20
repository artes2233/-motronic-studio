'use strict';
const M405Compare=(()=>{
const core=typeof module==='object'&&module.exports?require('./core.js'):M405;
const fields=core.TRACE.split(';').filter(x=>!['step','cycles','pc_hex'].includes(x));
const assert=(x,m)=>{if(!x)throw new Error(m);};
async function load(a,b){const [A,B]=await Promise.all([core.verify(a),core.verify(b)]);const am=A.manifest,bm=B.manifest;
assert(am.source_mode===bm.source_mode&&['rom','mask','runner'].every(k=>am.inputs_sha256[k]===bm.inputs_sha256[k]),'Несопоставимые профили ROM/mask/runner');
const configs=['rpm_nominal','adc_raw10','phase_enabled','duration_model_cycles','steps'].map(k=>({key:k,a:am.config[k],b:bm.config[k]})).filter(x=>JSON.stringify(x.a)!==JSON.stringify(x.b));
return {A,B,configs,sameCapture:A.sha256===B.sha256,sameTrace:am.files['trace.csv'].sha256===bm.files['trace.csv'].sha256};}
function compare(pair,field){assert(fields.includes(field),'Неизвестное поле');const {A,B}=pair;let a=A.trace.rows,b=B.trace.rows,i=0,j=0,rows=[];let counts={equal:0,changed:0,only_a:0,only_b:0,ambiguous_a:0,ambiguous_b:0};
function emit(t,ai,bi,status){const x=ai===null?null:a[ai],y=bi===null?null:b[bi];rows.push({tick:t,a_index:ai,b_index:bi,a_step:x?Number(x.step):null,b_step:y?Number(y.step):null,a_pc:x?x.pc_hex:null,b_pc:y?y.pc_hex:null,a_raw:x?Number(x[field]):null,b_raw:y?Number(y[field]):null,delta:x&&y?Number(y[field])-Number(x[field]):null,status});counts[status]++;}
while(i<a.length||j<b.length){const t=Math.min(i<a.length?+a[i].cycles:Infinity,j<b.length?+b[j].cycles:Infinity);let ai=i,bj=j;while(i<a.length&&+a[i].cycles===t)i++;while(j<b.length&&+b[j].cycles===t)j++;const na=i-ai,nb=j-bj;if(na===1&&nb===1){emit(t,ai,bj,a[ai][field]===b[bj][field]?'equal':'changed');}else{for(let k=ai;k<i;k++)emit(t,k,null,nb?'ambiguous_a':'only_a');for(let k=bj;k<j;k++)emit(t,null,k,na?'ambiguous_b':'only_b');}}
return {rows,counts,field};}
function csv(pair,result){let h=['capture_a_sha256','capture_b_sha256','trace_a_sha256','trace_b_sha256','rom_sha256','mask_sha256','runner_sha256','source_mode','field','relative_model_tick','a_index','b_index','a_step','b_step','a_pc','b_pc','a_raw','b_raw','delta_b_minus_a','status','observation_kind'];const a=pair.A,b=pair.B,m=a.manifest;return h.join(';')+'\n'+result.rows.map(r=>[a.sha256,b.sha256,m.files['trace.csv'].sha256,b.manifest.files['trace.csv'].sha256,m.inputs_sha256.rom,m.inputs_sha256.mask,m.inputs_sha256.runner,m.source_mode,result.field,r.tick,r.a_index,r.b_index,r.a_step,r.b_step,r.a_pc,r.b_pc,r.a_raw,r.b_raw,r.delta,r.status,'passive_snapshot'].map(v=>v===null?'':v).join(';')).join('\n')+'\n';}
return {load,compare,csv,fields};})();
if(typeof module==='object'&&module.exports)module.exports=M405Compare;
