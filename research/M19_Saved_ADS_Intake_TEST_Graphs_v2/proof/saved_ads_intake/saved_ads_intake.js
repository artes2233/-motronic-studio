/* motronic405.saved-ads-intake.v1: independent, no transport or VM references. */
(function () {
'use strict';
const SCHEMA='motronic405.saved-ads-intake.v1';
const fixture=Object.freeze({
 session_id:'test-ads-001',source_kind:'synthetic_fixture',
 original_basename:'test-ads-001.csv',ecu_bosch:'0261200405',diagnostics:'ADS',
 lines:Object.freeze(['K','L']),tool_name:'TEST',tool_version:'1',adapter_model:'TEST',
 identity_evidence_ref:'synthetic-only',field_mapping_evidence_ref:'fixture-schema',
 clock:'elapsed_ms',original_sha256:'4a8a52caab843b50e0b434b4394d845f35a574efbb200e604a9b7490d2ffdb97'
});
const PINNED_OBS='50a5e4fc06100e56cb93ab81f852614a44f34c64c32c91df09f64475fb27f00f';
const SOURCE_HEADER='elapsed_ms,diagnostic_field,value,unit,quality';
const OBS_HEADER='session_id,source_kind,seq,t_elapsed_ms,channel,value,unit,quality';
const FIELDS=Object.freeze([
 Object.freeze({external:'RPM',channel:'engine_rpm',unit:'rpm',title:'Обороты'}),
 Object.freeze({external:'COOLANT_TEMP',channel:'coolant_temp',unit:'degC',title:'Температура ОЖ'})
]);
const FIELD=x=>FIELDS.find(f=>f.external===x);
const CHANNEL=x=>FIELDS.find(f=>f.channel===x);
const CAP=65536;
const START='Выберите тестовый CSV или оба файла сохранённой выгрузки.';
const errors=Object.freeze({
 FILE:'Выберите точный тестовый CSV или пару observations.csv + report.json.',
 SIZE:'Недопустимый размер файла.',FORMAT:'Нужен UTF-8 с переводами LF и финальным LF.',
 HEADER:'Неизвестный набор столбцов.',PROFILE:'Не совпадает тестовый профиль ADS K+L.',
 ORIGIN:'Этот источник не относится к закреплённой TEST-фикстуре.',
 DIGEST:'SHA-256 исходного CSV не совпал.',CRYPTO:'Браузер не предоставляет проверку SHA-256.',
 UNIT:'Единица не соответствует тестовому полю.',FIELD:'Неизвестное тестовое поле.',
 QUALITY:'Пропуск должен быть пустым, значение с отметкой sampled — заполненным.',
 VALUE:'Не числовое или неконечное значение.',TIME:'Время должно быть целым и не убывать.',
 REPORT:'Структура или реквизиты отчёта не совпали.',COUNT:'Счётчики строк не совпали.',
 SOURCE_KIND:'Источник в отчёте или строке не совпал с TEST.',
 OBSERVATIONS_DIGEST:'SHA-256 таблицы observations.csv не совпал.'
});
function need(ok,code){if(!ok)throw new Error(code);}
function bytesOK(b){
 need(ArrayBuffer.isView(b)&&b.byteLength>0&&b.byteLength<=CAP,'SIZE');
 return b;
}
function decode(b){
 let s;
 bytesOK(b);
 try{s=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(b);}
 catch(_){throw new Error('FORMAT');}
 need(s.endsWith('\n')&&!s.startsWith('\uFEFF')&&!/[\r\0]/u.test(s),'FORMAT');
 return s;
}
const encode=s=>new TextEncoder().encode(s);
async function digest(b){
 let out;
 need(!!globalThis.crypto?.subtle,'CRYPTO');
 try{out=await globalThis.crypto.subtle.digest('SHA-256',b);}
 catch(_){throw new Error('CRYPTO');}
 return Array.from(new Uint8Array(out),n=>n.toString(16).padStart(2,'0')).join('');
}
function profile(p){
 need(p&&p.source_kind===fixture.source_kind,'ORIGIN');
 for(const k of Object.keys(fixture)){
  if(k!=='lines'&&k!=='original_sha256')need(p[k]===fixture[k],'PROFILE');
 }
 need(Array.isArray(p.lines)&&p.lines.length===2&&p.lines[0]==='K'&&p.lines[1]==='L','PROFILE');
 need(typeof p.original_sha256==='string'&&/^[a-f0-9]{64}$/u.test(p.original_sha256),'DIGEST');
}
function lines(b,h){
 const data=decode(b).slice(0,-1).split('\n');
 need(data.shift()===h,'HEADER');
 need(data.length>0&&data.length<=4096,'COUNT');
 return data;
}
function row(field,t,v,u,q,previous,seq){
 need(field,'FIELD');
 need(u===field.unit,'UNIT');
 need((q==='sampled'&&v!=='')||(q==='missing'&&v===''),'QUALITY');
 if(q==='sampled')need(v.length<=80&&/^-?(0|[1-9]\d*)(\.\d+)?$/u.test(v)&&Number.isFinite(Number(v)),'VALUE');
 const time=Number(t);
 need(/^(0|[1-9]\d*)$/u.test(t)&&Number.isSafeInteger(time)&&time>=previous,'TIME');
 return Object.freeze({seq,time,channel:field.channel,value:v,unit:u,quality:q});
}
function counts(rows){
 const sampled=rows.filter(r=>r.quality==='sampled').length;
 return {row_count:rows.length,sampled_count:sampled,missing_count:rows.length-sampled};
}
function makeReport(sha,rows,p){
 return {...Object.fromEntries(Object.keys(fixture).map(k=>[k,p[k]])),observations_sha256:sha,...counts(rows)};
}
const reportBytes=report=>encode(JSON.stringify(report,null,2)+'\n');
async function normalise(original,p=fixture){
 profile(p);
 need(await digest(bytesOK(original))===p.original_sha256,'DIGEST');
 let previous=-1;
 const rows=lines(original,SOURCE_HEADER).map((l,i)=>{
  const f=l.split(',');
  need(f.length===5,'FORMAT');
  const item=row(FIELD(f[1]),f[0],f[2],f[3],f[4],previous,i);
  previous=item.time;
  return item;
 });
 const observations=encode(OBS_HEADER+'\n'+rows.map(x=>[
   p.session_id,p.source_kind,x.seq,x.time,x.channel,x.value,x.unit,x.quality
 ].join(',')).join('\n')+'\n');
 return {rows,observations,report:makeReport(await digest(observations),rows,p)};
}
async function reopen(observations,reportFile){
 let report;
 const body=decode(reportFile);
 try{report=JSON.parse(body);}catch(_){throw new Error('REPORT');}
 need(report&&typeof report==='object'&&!Array.isArray(report),'REPORT');
 need(report.source_kind===fixture.source_kind,'SOURCE_KIND');
 for(const k of Object.keys(fixture)){
  if(k==='lines')need(Array.isArray(report.lines)&&report.lines.length===2&&report.lines.every((x,i)=>x===fixture.lines[i]),'PROFILE');
  else need(report[k]===fixture[k],k==='original_sha256'?'DIGEST':'REPORT');
 }
 need(await digest(bytesOK(observations))===report.observations_sha256&&report.observations_sha256===PINNED_OBS,'OBSERVATIONS_DIGEST');
 let previous=-1;
 const rows=lines(observations,OBS_HEADER).map((l,i)=>{
  const f=l.split(',');
  need(f.length===8,'FORMAT');
  need(f[0]===fixture.session_id&&f[1]===fixture.source_kind,'SOURCE_KIND');
  need(f[2]===String(i),'REPORT');
  const item=row(CHANNEL(f[4]),f[3],f[5],f[6],f[7],previous,i);
  previous=item.time;
  return item;
 });
 const actual=makeReport(PINNED_OBS,rows,fixture), keys=Object.keys(actual);
 for(const [k,v] of Object.entries(counts(rows)))need(report[k]===v,'COUNT');
 need(Object.keys(report).length===keys.length&&keys.every(k=>Object.hasOwn(report,k)),'REPORT');
 // Only the exact archive report format exported by this entry point is accepted.
 need(body===new TextDecoder().decode(reportBytes(actual)),'REPORT');
 return {rows,observations,report:actual};
}

function plot(doc,field,all,values){
 const NS='http://www.w3.org/2000/svg';
 const W=690,H=198,L=68,R=660,T=18,B=152;
 const xs=all.map(r=>r.time);
 const x0=Math.min(...xs),x1=Math.max(...xs),xspan=Math.max(1,x1-x0);
 const sampled=values.filter(r=>r.quality==='sampled');
 const numbers=sampled.map(r=>Number(r.value));
 const a=Math.min(...numbers),b=Math.max(...numbers);
 const pad=a===b?Math.max(1,Math.abs(a)/20):0;
 const ymin=a-pad,ymax=b+pad;
 const round=n=>Math.round(n*1000)/1000;
 const x=t=>round(L+(R-L)*(t-x0)/xspan);
 const y=v=>round(B-(B-T)*(Number(v)-ymin)/(ymax-ymin));
 const svg=(tag,attrs={},value)=>{
  const e=doc.createElementNS(NS,tag);
  for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));
  if(value!==undefined)e.textContent=String(value);
  return e;
 };
 const text=(xx,yy,content,attrs={})=>svg('text',{
  x:xx,y:yy,fill:'#172c3a','font-size':12,...attrs
 },content);
 const line=(x1,y1,x2,y2,attrs={})=>svg('line',{x1,y1,x2,y2,stroke:'#738896',...attrs});
 const graph=svg('svg',{xmlns:NS,viewBox:'0 0 '+W+' '+H,width:'100%',height:H,
  role:'img','aria-label':field.title+' ('+field.unit+'), время в мс, архив TEST',
  'data-channel':field.channel,'data-x-unit':'elapsed_ms',
  'data-x-min':x0,'data-x-max':x1});
 graph.append(svg('title',{},field.title+' · TEST, сохранённый CSV'));
 graph.append(svg('rect',{x:L,y:T,width:R-L,height:B-T,fill:'#f3f8fa'}));
 if(!sampled.length){
  graph.append(text((L+R)/2,(T+B)/2,'Нет отсчётов',{'text-anchor':'middle'}));
  return graph;
 }
 for(const yy of [ymin,ymax]){
  graph.append(line(L,y(yy),R,y(yy),{stroke:'#c2d0d9'}));
  graph.append(text(L-8,y(yy)+4,String(yy),{'text-anchor':'end'}));
 }
 graph.append(line(L,T,L,B),line(L,B,R,B));
 graph.append(text(L+6,T+14,field.unit+' · TEST'));
 const ticks=Array.from(new Set(xs)).sort((x,y)=>x-y);
 const chosen=ticks.length<=6?ticks:[ticks[0],ticks[Math.floor(ticks.length/3)],
  ticks[Math.floor(ticks.length*2/3)],ticks.at(-1)];
 for(const t of chosen){
  graph.append(line(x(t),B,x(t),B+4),text(x(t),B+17,String(t),{'text-anchor':'middle'}));
 }
 graph.append(text((L+R)/2,H-7,'Время от начала записи, мс',{'text-anchor':'middle'}));
 const groups=[];
 let section=[];
 for(const rec of values){
  if(rec.quality==='missing'){
   if(section.length){groups.push(section);section=[];}
   graph.append(line(x(rec.time),T,x(rec.time),B,{stroke:'#a15111','stroke-dasharray':'4 4',
    'data-role':'missing','data-seq':rec.seq,'data-t':rec.time}));
  }else{
   section.push(rec);
  }
 }
 if(section.length)groups.push(section);
 for(const g of groups){
  const points=g.map((rec,i)=>(i?'L':'M')+x(rec.time)+' '+y(rec.value)).join(' ');
  graph.append(svg('path',{d:points,stroke:'#006a8f','stroke-width':2,fill:'none',
   'data-role':'sample-segment','data-seqs':g.map(r=>r.seq).join(',')}));
 }
 const overlaps=new Map();
 for(const rec of sampled){
  const cx=x(rec.time),cy=y(rec.value);
  const point=svg('circle',{cx,cy,r:4,fill:'#006a8f',stroke:'#fff','stroke-width':1,
   'data-role':'sample','data-seq':rec.seq,'data-t':rec.time,'data-value':rec.value});
  point.append(svg('title',{},'№'+rec.seq+' · '+rec.time+' мс · '+rec.value+' '+field.unit+' · TEST'));
  graph.append(point);
  const k=String(rec.time)+'/'+rec.value;
  if(!overlaps.has(k))overlaps.set(k,{cx,cy,count:0});
  overlaps.get(k).count++;
 }
 for(const points of overlaps.values())if(points.count>1){
  graph.append(text(Math.min(points.cx+8,R-1),Math.max(T+12,points.cy-7),
   '×'+points.count,{'data-role':'duplicate-count'}));
 }
 return graph;
}
function attach(doc){
 const $=id=>doc.getElementById(id);
 const source=$('savedAdsSourceFile'), replay=$('savedAdsReplayFiles');
 const status=$('savedAdsStatus'), output=$('savedAdsResult');
 const csv=$('savedAdsCsv'), report=$('savedAdsReport'), clear=$('savedAdsClear');
 let current=null, generation=0;
 function element(name,text){
  const e=doc.createElement(name);
  if(text!==undefined)e.textContent=text;
  return e;
 }
 function show(item,label){
  const summary=element('p','АРХИВ · TEST · '+item.rows.length+' строк: '+item.report.sampled_count+
    ' значений, '+item.report.missing_count+' пропуск. Время от начала записи, мс.');
  const views=FIELDS.map(f=>{
   const group=element('div');
   const table=element('table');
   const head=element('thead'), header=element('tr');
   header.append(...['№','Время, мс','Значение','Качество'].map(c=>element('th',c)));
   head.append(header);
   const body=element('tbody');
   const samples=item.rows.filter(x=>x.channel===f.channel);
   for(const r of samples){
    const tr=element('tr');
    tr.append(...[r.seq,r.time,r.quality==='missing'?'—':r.value,r.quality].map(c=>element('td',c)));
    body.append(tr);
   }
   table.append(head,body);
   group.append(element('h3',f.title+' ('+f.channel+', '+f.unit+')'),plot(doc,f,item.rows,samples),table);
   return group;
  });
  output.replaceChildren(summary,element('p','Точки — сохранённые отсчёты. Пунктир отмечает пропуск, ×N — совпавшие записи.'),...views);
  output.hidden=false;
  current=item;
  csv.disabled=report.disabled=clear.disabled=false;
  status.textContent=label+' Это сохранённый тестовый журнал.';
 }
 function reset(message){
  ++generation;
  current=null;
  output.replaceChildren();
  output.hidden=true;
  csv.disabled=report.disabled=clear.disabled=true;
  status.textContent=message;
 }
 async function read(f){
  need(f&&Number.isSafeInteger(f.size)&&f.size>0&&f.size<=CAP&&typeof f.arrayBuffer==='function','SIZE');
  const b=new Uint8Array(await f.arrayBuffer());
  need(b.byteLength===f.size,'SIZE');
  return b;
 }
 async function select(mode,input){
  const fs=Array.from(input.files||[]);
  input.value='';
  reset(fs.length?'Проверяю файл…':START);
  if(!fs.length)return;
  const gen=generation;
  clear.disabled=false;
  try{
   let data;
   if(mode==='source'){
    need(fs.length===1&&fs[0].name===fixture.original_basename,'FILE');
    data=await normalise(await read(fs[0]));
    need(data.report.observations_sha256===PINNED_OBS,'OBSERVATIONS_DIGEST');
   }else{
    const obs=fs.find(f=>f.name==='observations.csv'),rep=fs.find(f=>f.name==='report.json');
    need(fs.length===2&&obs&&rep,'FILE');
    data=await reopen(...await Promise.all([read(obs),read(rep)]));
   }
   if(gen===generation)show(data,mode==='source'?'Импорт проверен.':'Выгрузка открыта повторно.');
  }catch(e){
   if(gen===generation){
    const code=Object.hasOwn(errors,e?.message)?e.message:'FORMAT';
    reset('Отклонено ['+code+']: '+errors[code]);
   }
  }
 }
 function save(b,name,type){
  const a=element('a');
  const url=URL.createObjectURL(new Blob([b],{type}));
  a.href=url;
  a.download=name;
  a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
 }
 source.onchange=()=>select('source',source);
 replay.onchange=()=>select('replay',replay);
 clear.onclick=()=>{source.value='';replay.value='';reset(START);};
 csv.onclick=()=>{if(current)save(current.observations,'observations.csv','text/csv;charset=utf-8');};
 report.onclick=()=>{if(current)save(reportBytes(current.report),'report.json','application/json;charset=utf-8');};
}
if(typeof module!=='undefined'&&module.exports)module.exports={SCHEMA,fixture,normalise,reopen,reportBytes};
if(typeof document!=='undefined'&&document.getElementById('savedAdsIntake'))attach(document);
})();
