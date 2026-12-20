/* P01 Journal61. Pure offline model + UI glue. No transport or writer. */
const Journal61=(()=>{
 const nat=x=>Number.isSafeInteger(x)&&x>=0;
 const val=x=>Number.isSafeInteger(x);
 const assert=(ok,msg)=>{if(!ok)throw Error(msg)};
 const csvCell=x=>'"'+String(x??'').replace(/"/g,'""')+'"';
 function quality(r,now,budget){
  assert(nat(now)&&nat(budget)&&now>=r.tick,'invalid age reference');
  if(r.raw===null)return {age:null,atObservation:null,state:'MISSING'};
  if(r.sample===null)return {age:null,atObservation:null,state:'AGE_UNKNOWN'};
  const age=now-r.sample;
  return {age,atObservation:r.tick-r.sample,state:age>budget?'STALE':'FRESH'};
 }
 class Journal{
  constructor(archives=[],cap=240000){
   this.runs=new Map();this.counter=0;this.total=0;this.cap=cap;
   for(const a of archives){this.create(a.id,a.label,a.source);this.append(a.id,a.rows);this.close(a.id,'archive');}
  }
  create(id,label,source){
   assert(typeof id==='string'&&!this.runs.has(id),'run collision');
   const r={id,label,source,rows:[],now:0,status:'open'};this.runs.set(id,r);return r;
  }
  fresh(label,source){return this.create('local:'+ ++this.counter,label,source);}
  append(id,rows){
   const r=this.runs.get(id);assert(r&&r.status==='open','closed or unknown run');
   assert(Array.isArray(rows)&&this.total+rows.length<=this.cap,'journal full; export/reload');
   let t=r.now;
   for(const x of rows){
    assert(nat(x.tick)&&x.tick>=t,'backward time');
    assert(x.raw===null||val(x.raw),'invalid RAW');
    assert(x.sample===null||(nat(x.sample)&&x.sample<=x.tick),'future sample');
    assert(typeof x.field==='string'&&typeof x.kind==='string','bad field');
    t=x.tick;
   }
   for(const x of rows)r.rows.push({...x,index:r.rows.length+1});
   this.total+=rows.length;r.now=t;
  }
  close(id,status){const r=this.runs.get(id);if(r&&r.status==='open')r.status=status;}
  export(id,budget){
   const r=this.runs.get(id);assert(r&&nat(budget),'bad export');
   const header=['run_id','source','run_status','index','seq','kind','field','raw','tick','sample_tick','age_at_observation','age_at_run_end','quality_at_run_end','repeat','detail','age_budget','units'];
   const lines=[header.map(csvCell).join(',')];
   for(const x of r.rows){
    const q=quality(x,r.now,budget);
    lines.push([r.id,r.source,r.status,x.index,x.seq,x.kind,x.field,x.raw,x.tick,x.sample,q.atObservation,q.age,q.state,x.repeat,x.detail,budget,'RAW; model ticks'].map(csvCell).join(','));
   }
   return lines.join('\n')+'\n';
  }
 }
 const row=(tick,field,raw,sample,kind,seq,detail='',repeat='')=>({tick,field,raw,sample,kind,seq:String(seq),detail,repeat});
 class Recorder{
  constructor(j){this.j=j;this.active=null;this.session=null;this.samples=new Map();this.lastReceipt=0;}
  end(status){if(this.active)this.j.close(this.active,status);this.active=null;this.session=null;this.samples.clear();this.lastReceipt=0;}
  receipt(res,op){
   assert(res&&typeof res.session==='string'&&res.state&&['adc','mux'].includes(res.profile),'bad receipt');
   const s=res.state;assert(nat(s.model_cycle)&&nat(s.id)&&s.id>0,'bad receipt time/id');
   const fresh=op==='START';
   if(fresh)assert(!this.active,'previous run open');
   else assert(this.active&&res.session===this.session&&s.id>this.lastReceipt,'receipt outside active run or repeated response id');
   const rows=[],t=s.model_cycle,seq=s.id;
   const pending=new Map(fresh?[]:this.samples);
   for(const [prefix,arr,key] of [['ADC',s.adc,'channel'],['MUX',s.mux||[],'slot']]){
    assert(Array.isArray(arr),'missing channels');
    for(const a of arr){
     assert(nat(a[key])&&a[key]<8&&nat(a.external_raw10)&&a.external_raw10<=1023,'bad channel');
     assert((a.sample_raw10===null&&a.sample_cycle===null)||(nat(a.sample_raw10)&&a.sample_raw10<=1023&&nat(a.sample_cycle)&&a.sample_cycle<=t),'bad sample');
     const field=prefix+a[key],old=pending.get(field);
     assert(!old||a.sample_cycle!==null&&a.sample_cycle>=old[0],'sample regressed');
     if(old&&old[0]===a.sample_cycle)assert(old[1]===a.sample_raw10,'same sample tick with different value');
     rows.push(row(t,field+' external',a.external_raw10,null,'receipt_input',seq,'Заданное значение; не результат измерения'));
     rows.push(row(t,field+' sampled',a.sample_raw10,a.sample_cycle,'receipt_sample',seq,'Последняя выборка VM',old&&old[0]===a.sample_cycle?'same_sample':''));
     if(a.sample_cycle!==null)pending.set(field,[a.sample_cycle,a.sample_raw10]);
    }
   }
   for(const [key,field] of [['rpm_word_4472_raw','4472'],['maf_457c_raw','457C'],['effective_r8c_raw','R8C'],['final_44d8_raw','44D8']]){
    rows.push(row(t,field,s[key]??null,null,'receipt_snapshot',seq,'Снимок состояния; момент публикации неизвестен'));
   }
   rows.push(row(t,'A8.6',null,null,'receipt_snapshot',seq,'Нет поля A8 в ответе paused VM; не переносить архивную фазу'));
   if(fresh){assert(this.j.total+rows.length<=this.j.cap,'journal full');this.active=this.j.fresh('Текущий VM '+res.profile,'local-VM-receipts').id;this.session=res.session;}
   this.j.append(this.active,rows);this.samples=pending;this.lastReceipt=s.id;
   return this.active;
  }
  trace(text,source){
   assert(typeof text==='string','bad trace');
   const lines=text.trimEnd().split(/\r?\n/),h=lines.shift().split(';');
   const ix=h.indexOf('cycles');assert(ix>=0&&new Set(h).size===h.length,'bad trace header');
   const fields=['CD','D2','4472','457C','44D8','D0','D4','A8'];
   const rows=[];let prev=-1;
   const number=s=>{assert(/^-?\d+$/.test(s),'noninteger trace');const n=Number(s);assert(val(n),'bad trace number');return n};
   for(let i=0;i<lines.length;i++){
    const p=lines[i].split(';');assert(p.length===h.length,'trace width');
    const t=number(p[ix]);assert(nat(t)&&t>=prev,'trace order');prev=t;
    for(const field of fields){
     const j=h.indexOf(field),raw=j<0?null:number(p[j]);
     rows.push(row(t,field,raw,null,'trace_snapshot',i+1,'Снимок; возраст публикации неизвестен'));
     if(field==='A8'){
      assert(raw===null||raw>=0&&raw<=255,'A8 outside byte');
      rows.push(row(t,'A8.6',raw===null?null:Number(Boolean(raw&64)),null,'trace_snapshot',i+1,'Цифровой признак A8; не физическая фаза'));
     }
    }
   }
   assert(rows.length&&this.j.total+rows.length<=this.j.cap,'empty trace or journal full');
   const r=this.j.fresh('Трасса '+source,source);this.j.append(r.id,rows);this.j.close(r.id,'complete');return r.id;
  }
 }
 return {Journal,Recorder,quality};
})();
if(typeof module==='object'&&module.exports)module.exports=Journal61;
function makeJournalUI(archives){
 const j=new Journal61.Journal(archives),rec=new Journal61.Recorder(j);
 const e=id=>document.getElementById(id);
 const run=e('j61_run'),field=e('j61_field'),budget=e('j61_budget');
 const option=(v,l)=>new Option(l,v);
 const threshold=()=>{const n=Number(budget.value);if(budget.value===''||!Number.isSafeInteger(n)||n<0||n>1e9)throw Error('Некорректный порог');return n;};
 function paint(select){
  const previous=select||run.value;
  run.replaceChildren(...Array.from(j.runs.values(),r=>option(r.id,r.label)));
  if(j.runs.has(previous))run.value=previous;
  const r=j.runs.get(run.value);if(!r)return;
  const old=field.value,keys=Array.from(new Set(r.rows.map(x=>x.field)));
  field.replaceChildren(option('*','Все поля'),...keys.map(k=>option(k,k)));
  if(keys.includes(old))field.value=old;
  const n=threshold(),shown=r.rows.filter(x=>field.value==='*'||x.field===field.value);
  const body=e('j61_rows');body.replaceChildren();
  for(const x of shown.slice(-300)){
   const q=Journal61.quality(x,r.now,n),tr=body.insertRow();
   for(const z of [x.index,x.tick,x.field,x.raw,x.sample,(q.atObservation??'—')+' / '+(q.age??'—'),q.state,x.repeat||'—',x.detail])
    tr.insertCell().textContent=z??'—';
  }
  e('j61_info').textContent=r.source+' · '+r.status+' · '+r.rows.length+' строк · конец шкалы '+r.now+' · порог '+n+' · одинаковых полей '+r.rows.filter(x=>x.repeat==='same_payload').length+' (кадры сохраняются)';
 }
 const safe=fn=>{try{return fn()}catch(ex){e('j61_info').textContent='Журнал: '+ex.message+'; исходный интерфейс VM не изменён.';}};
 run.onchange=field.onchange=budget.onchange=()=>safe(()=>paint());
 e('j61_export').onclick=()=>safe(()=>{
  const blob=new Blob([j.export(run.value,threshold())],{type:'text/csv;charset=utf-8'});
  const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='motronic-journal.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
 paint('archive:compact');
 return {receipt:(r,op)=>safe(()=>paint(rec.receipt(r,op))),end:status=>safe(()=>{rec.end(status);paint();}),trace:(s,source)=>safe(()=>paint(rec.trace(s,source)))};
}
