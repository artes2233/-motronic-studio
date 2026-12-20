const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const {Journal,Recorder,quality}=require('./journal.js');
const archives=JSON.parse(fs.readFileSync('generated/archive_runs.json'));
const fixture=JSON.parse(fs.readFileSync('generated/fixtures.json'));
let groups=0;
function test(name,f){f();groups++;console.log('PASS '+name);}
test('archive exact repeated frames retained and R8E not a clock',()=>{
 const j=new Journal(archives),r=j.runs.get('archive:compact');
 assert.equal(r.rows.length,32);assert.deepEqual(r.rows.filter(x=>x.repeat==='same_payload').map(x=>x.seq),Array(8).fill('3'));
 assert.deepEqual(r.rows.filter(x=>x.field==='008E').map(x=>x.raw),[4,5,5,0]);
 assert.equal(new Set(r.rows.map(x=>x.seq)).size,4);
 assert.equal(r.rows.filter(x=>x.repeat==='same_payload').length,8);
 assert.equal(j.export(r.id,100000).split('\n').length,34);
});
test('age at observation, boundary, missing, unknown',()=>{
 const r=archives[0].rows[0];assert.equal(quality(r,r.tick,4136).state,'FRESH');
 assert.equal(quality(r,r.tick,4135).state,'STALE');
 assert.equal(quality(r,r.tick,4136).atObservation,4136);
 assert.equal(quality({...r,raw:null,sample:null},r.tick,0).state,'MISSING');
 assert.equal(quality({...r,sample:null},r.tick,0).state,'AGE_UNKNOWN');
 assert.throws(()=>quality(r,r.tick-1,1000));
});
test('archive variants and masks separate run time domains',()=>{
 const j=new Journal(archives);assert.equal(j.runs.size,8);
 assert.equal(j.total,6271);
 for(const v of ['B20','B25','CFAF']){
  const r=j.runs.get('archive:fuel62:'+v);assert(r.rows.every(x=>['A8','A8.6'].includes(x.field)));
  assert.equal(r.rows.filter(x=>x.field==='A8.6').at(-1).raw,1);
  assert(r.rows.filter(x=>x.field==='A8.6').every(x=>[0,1].includes(x.raw)));
 }
 assert.equal([...j.runs.values()].filter(x=>x.id.startsWith('archive:mask:')).flatMap(x=>x.rows).length,615);
});
test('actual archived receipts per variant, age independently calculated',()=>{
 const j=new Journal(archives),r=new Recorder(j);
 let count=0;
 for(const [variant,f] of Object.entries(fixture)){
  for(const [i,s] of f.receipts.entries()){
   const id=r.receipt({session:'fixture:'+variant,profile:'mux',state:s},i===0?'START':'RUN');
   const run=j.runs.get(id);assert.equal(run.now,s.model_cycle);
   const a=run.rows.filter(x=>x.seq===String(s.id)&&x.field==='ADC0 sampled').at(-1);
   assert.equal(a.raw,s.adc[0].sample_raw10);assert.equal(a.sample,s.adc[0].sample_cycle);
   assert.equal(quality(a,run.now,100000).age,a.sample===null?null:s.model_cycle-a.sample);
   assert.equal(run.rows.filter(x=>x.field==='A8.6').at(-1).raw,null);
   count++;
  }
  r.end('sealed');
 }
 assert.equal(count,12);
 const locals=[...j.runs.values()].filter(x=>x.id.startsWith('local:'));assert.equal(locals.length,3);
 assert(locals.every(x=>x.rows[0].tick===0&&x.rows[0].index===1));
 assert(locals.every(x=>x.status==='sealed'));
 assert.equal(locals[0].rows.length,148);
 assert(locals.every(x=>x.rows.filter(y=>y.repeat==='same_sample').length>0));
 console.log('actual receipts='+count+', live rows='+locals.reduce((n,x)=>n+x.rows.length,0));
});
test('same time paused receipt is preserved but not new ADC sample; duplicate id rejected',()=>{
 const j=new Journal(),r=new Recorder(j),s=fixture.B25.receipts[0];
 const envelope=x=>({session:'a',profile:'mux',state:x});
 const id=r.receipt(envelope(s),'START');
 const t=fixture.B25.receipts[1];r.receipt(envelope(t),'RUN');
 const next={...t,id:t.id+1,status:'QUEUED'};r.receipt(envelope(next),'MUXSTEP');
 const run=j.runs.get(id),n=run.rows.length;
 assert(run.rows.some(x=>x.seq===String(next.id)&&x.repeat==='same_sample'));
 assert.throws(()=>r.receipt(envelope(next),'MUXSTEP'));assert.equal(run.rows.length,n);
 assert.throws(()=>r.receipt({session:'other',profile:'mux',state:{...next,id:99}},'RUN'));
 r.end('lost-or-reset');
 assert.throws(()=>r.receipt(envelope({...next,id:99}),'RUN'));
 const id2=r.receipt({session:'b',profile:'mux',state:s},'START');
 assert.notEqual(id,id2);assert.equal(j.runs.get(id2).now,0);
 assert.equal(j.runs.get(id2).rows.find(x=>x.field==='ADC0 sampled').raw,null);
});
test('append rejects future or decreasing timestamp atomically and cap fail closed',()=>{
 const j=new Journal([],2);j.create('a','a','test');
 const base={tick:100,field:'A8',raw:0,sample:99,kind:'test'};
 j.append('a',[base]);
 assert.throws(()=>j.append('a',[{...base,tick:101,sample:102}]));
 assert.throws(()=>j.append('a',[{...base,tick:99}]));
 assert.throws(()=>j.append('a',[base,base]));
 assert.equal(j.total,1);assert.equal(j.runs.get('a').now,100);
 j.close('a','lost');assert.throws(()=>j.append('a',[base]));
});
test('three genuine archived traces preserve all snapshot rows and separate unknown producer age',()=>{
 const j=new Journal(),r=new Recorder(j);let sum=0;
 for(const v of ['B20','B25','CFAF']){
  const id=r.trace(fixture[v].trace,'imported-unverified:'+v),x=j.runs.get(id);
  const n=fixture[v].trace.trimEnd().split(/\r?\n/).length-1;
  assert.equal(x.rows.length,n*9);sum+=n;
  assert.equal(x.rows[0].tick,0);assert(x.rows.every(y=>y.sample===null));
  assert.equal(quality(x.rows[0],x.now,1e9).state,'AGE_UNKNOWN');
  assert.equal(x.rows.filter(y=>y.field==='A8.6').at(-1).raw,1);
 }
 assert.equal(sum,9000);console.log('archived snapshot rows='+sum+'; exported fields='+j.total);
});
test('missing field remains missing and malformed trace not added',()=>{
 const j=new Journal(),r=new Recorder(j);
 let id=r.trace('cycles;CD\n0;17\n20;17\n','imported-unverified');
 assert.equal(j.runs.get(id).rows.filter(x=>x.field==='A8.6'&&x.raw===null).length,2);
 assert.throws(()=>r.trace('cycles;CD\n1;3\n0;4','bad'));
 assert.throws(()=>r.trace('cycles;CD\n1;NaN','bad'));
 assert.equal(j.runs.size,1);
});
test('generated actual frontend compiles all inline scripts and keeps integration points',()=>{
 const html=fs.readFileSync('generated/Motronic405_Local.html','utf8');
 const scripts=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
 assert.equal(scripts.length,4);for(const [i,m] of scripts.entries())new vm.Script(m[1],{filename:'inline'+i+'.js'});
 for(const hook of ["JournalUI.trace(res.trace_csv,'batch-VM')","JournalUI.receipt(res,op)","JournalUI.end('lost-or-reset')","JournalUI.trace(res.trace_csv,'sealed-VM')","JournalUI.trace(imported,'imported-unverified')"])assert(html.includes(hook));
 assert(html.includes("fetch('/api/run'")&&html.includes("fetch('/api/maps'"));
 assert(!/WebSerial|navigator\.serial/.test(html));
});
console.log('PASS groups='+groups);
