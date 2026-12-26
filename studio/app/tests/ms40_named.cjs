'use strict';
const assert=require('node:assert/strict'), N=require('../ui/ms40_named.js');
let passed=0;const check=(name,fn)=>{fn();passed++;console.log('PASS',name)};
const NOW=Date.parse('2026-12-26T17:40:00.000Z');
const context={blockId:'ms40_1',source:'VIRTUAL_FACTORY_NAMED',ownerId:'owner-1',runId:'run-1'};
function frame(seq=1,at=NOW-100) {
  const frameId='frame-'+seq;
  const values={mafV:{value:1.8,unit:'V',frameId},mafKgh:{value:25,unit:'kg/h',frameId},
    rpm:{value:720,unit:'rpm',frameId},ectC:{value:80,unit:'°C',frameId}};
  return {...context,frameId,sequence:seq,observedAtUtc:new Date(at).toISOString(),values};
}
check('catalog applicability and units',()=>{
  assert(N.profile('ms40_1').some(r=>r.key==='vanosAdvanceMs'));
  assert(!N.profile('ms40_0').some(r=>r.key==='vanosAdvanceMs'));
  assert(N.profile('ms40_0').every(r=>r.variantEvidence==='CANDIDATE_MS40_0'));
  assert(N.profile('ms40_1').find(r=>r.key==='mafKgh').unit==='kg/h');
  assert(N.profile('7951').length===0);
});
check('same frame, named units, complete MAF pair',()=>{
  const q=N.qualify(frame(),context,NOW);
  assert.equal(q.status,'READ');assert.equal(q.pair.mafV,1.8);assert.equal(q.pair.mafKgh,25);
  assert.equal(q.rows.find(r=>r.key==='iatC').status,'UNAVAILABLE');
});
check('missing, wrong unit, wrong frame, nonnumeric and invalid signals',()=>{
  for(const alter of [
    f=>delete f.values.mafV,
    f=>f.values.mafV.unit='mV',
    f=>f.values.mafV.value='1.8',
    f=>f.values.mafV.value=Infinity,
    f=>f.values.mafV.value=-1,
    f=>f.values.mafKgh.frameId='different',
    f=>f.values.mafKgh.value=-25
  ]){const f=frame();alter(f);assert.equal(N.qualify(f,context,NOW).pair,null)}
});
check('unconfirmed scale is unavailable even when supplied',()=>{
  const f=frame();f.values.trimAdd={value:1,unit:'%',frameId:f.frameId};
  assert.equal(N.qualify(f,context,NOW).rows.find(r=>r.key==='trimAdd').status,'UNAVAILABLE');
});
check('source, owner, run, block identity mismatch',()=>{
  for(const d of [{ownerId:'other'},{runId:'other'},{blockId:'ms40_0'},{source:'MODEL'},{source:'CAR_FACTORY_NAMED'}]){
    const q=N.qualify({...frame(),...d},context,NOW);assert.equal(q.reason,'SOURCE_OR_IDENTITY');assert.equal(q.pair,null);
  }
});
check('timestamp required, stale and future rejected',()=>{
  for(const at of [NOW-1001,NOW+1]) assert.equal(N.qualify(frame(1,at),context,NOW).reason,'STALE_OR_FUTURE');
  assert.equal(N.qualify({...frame(),observedAtUtc:'not-a-date'},context,NOW).status,'UNAVAILABLE');
});
check('sequence monotonic, duplicate idempotent, changed duplicate rejected',()=>{
  const r=new N.PairRecorder();r.accept(frame(),context,NOW);r.accept(frame(),context,NOW);
  assert.equal(r.rows.length,1);
  const changed=frame();changed.values.mafV.value=2;assert.equal(r.accept(changed,context,NOW).reason,'DUPLICATE_CHANGED');
  assert.equal(r.rows.length,1);r.accept(frame(2,NOW-80),context,NOW);assert.equal(r.rows.length,2);
  assert.equal(r.accept(frame(),context,NOW).reason,'OUT_OF_ORDER');
  assert.equal(r.rows.length,2);
  const oldId=frame(3,NOW-20);oldId.frameId='frame-1';for(const v of Object.values(oldId.values))v.frameId='frame-1';
  assert.equal(r.accept(oldId,context,NOW).reason,'OUT_OF_ORDER');
});
check('incomplete rows never create pairs even across consecutive frames',()=>{
  const r=new N.PairRecorder(),a=frame(),b=frame(2,NOW-80);delete a.values.mafV;delete b.values.mafKgh;
  r.accept(a,context,NOW);r.accept(b,context,NOW);assert.equal(r.csv(),'');
});
check('bounded export only coherent pairs and no cross-session accumulation',()=>{
  const r=new N.PairRecorder(2);r.accept(frame(),context,NOW);r.accept(frame(2,NOW-80),context,NOW);r.accept(frame(3,NOW-40),context,NOW);
  const csv=r.csv();assert(csv.startsWith('Block,Source,Owner,Run,Frame,Sequence,Observed_UTC,MAF_V,MAF_kg_h\n'));
  assert.equal(csv.trim().split('\n').length,3);assert(!csv.includes('frame-1,'));
  assert(csv.includes('frame-3,3,2026-12-26T17:39:59.960Z,1.8,25'));
  const c={...context,runId:'run-2'};r.accept({...frame(),runId:c.runId},c,NOW);
  assert.equal(r.rows.length,1);assert(!r.csv().includes('run-1'));
  r.accept(frame(),null,NOW);assert.equal(r.csv(),'');
});
const s={source:'virtual',run:'run-1',seq:1,file:{block:{id:'ms40_1'}},frame:{rpm:720,airGs:4,tps:3,ect:80,iat:20,ign:12,vbat:13.5,adc:[250]}};
check('existing virtual app frame, explicitly preview only, no invented MAF voltage',()=>{
  const p=N.appPreview(s);assert(p.find(v=>v.key==='rpm').value===720);assert.equal(p.find(v=>v.key==='mafKgh').value,14.4);
  assert(!p.some(v=>v.key==='mafV'));assert(p.every(v=>v.status==='VIRTUAL_BENCH_PREVIEW'));
  assert.equal(N.getContext(s),null);
  assert(!N.appPreview({...s,source:'replay'}).length);
  assert.equal(N.getContext({...s,run:'other',ms40NamedContext:context}),null);
});
check('render entrypoint on actual app state shape, unavailable UI, disconnect clears',()=>{
  class Element {constructor(){this.children=[];this.hidden=false;this.disabled=false;this.textContent='';this.classes=new Set();this.classList={toggle:(name,on)=>on?this.classes.add(name):this.classes.delete(name)};}
    append(...v){this.children.push(...v)}replaceChildren(...v){this.children=v}}
  const ids=['log','ms40Named','ms40NamedState','ms40NamedRows','ms40NamedPreview','ms40NamedCsv'];
  const d={nodes:Object.fromEntries(ids.map(id=>[id,new Element()])),getElementById(id){return this.nodes[id]},createElement(){return new Element()}};
  N.render(s,d,NOW);assert.equal(d.nodes.ms40Named.hidden,false);assert(d.nodes.log.classes.has('ms40-named'));assert.match(d.nodes.ms40NamedState.textContent,/UNAVAILABLE/);
  assert.match(d.nodes.ms40NamedPreview.textContent,/не штатный диагностический ответ/);
  assert.equal(d.nodes.ms40NamedCsv.disabled,true);
  const good={...s,ms40NamedContext:context,ms40NamedFrame:frame()};
  N.render(good,d,NOW);assert.match(d.nodes.ms40NamedState.textContent,/COHERENT_PAIR/);
  assert.equal(d.nodes.ms40NamedCsv.disabled,false);
  N.render(good,d,NOW+2000);assert.equal(d.nodes.ms40NamedCsv.disabled,true);
  N.render({...s,source:'none'},d,NOW);assert.match(d.nodes.ms40NamedState.textContent,/пар ДМРВ в сеансе: 0/);
  N.render({...s,file:{block:{id:'7951'}}},d,NOW);assert.equal(d.nodes.ms40Named.hidden,true);assert(!d.nodes.log.classes.has('ms40-named'));
});
console.log('PASS total',passed);
