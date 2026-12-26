/* Siemens MS40 named telemetry presentation. No transport, memory or calibration access. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MS40Named = api;
})(globalThis, () => {
  'use strict';
  const CATALOG = 'MS401K20.PRG 1.09';
  const QUALIFIED = new Set(['CAR_FACTORY_NAMED', 'VIRTUAL_FACTORY_NAMED']);
  const BLOCKS = new Set(['ms40_0', 'ms40_1']);
  const acceptedId = v => typeof v === 'string' && /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/.test(v);
  const n = v => typeof v === 'number' && Number.isFinite(v);
  /**
   * @typedef {'ms40_0'|'ms40_1'} BlockId
   * @typedef {'CAR_FACTORY_NAMED'|'VIRTUAL_FACTORY_NAMED'} NamedSource
   * @typedef {{blockId:BlockId,source:NamedSource,ownerId:string,runId:string}} Context
   * @typedef {{value:number,unit:string,frameId:string}} NamedValue
   * @typedef {Context & {frameId:string,sequence:number,observedAtUtc:string,values:Record<string,NamedValue>}} NamedFrame
   * @typedef {{key:string,name:string,job:string,unit:string|null,evidence:string,vanos?:boolean,min?:number,max?:number}} Channel
   */
  /** @type {Channel[]} */
  const channels = [
    {key:'mafV',name:'ДМРВ, напряжение',job:'STATUS_LMM_VOLT',unit:'V',min:0,max:5,evidence:'PRG'},
    {key:'mafKgh',name:'ДМРВ, массовый расход',job:'STATUS_LMM',unit:'kg/h',min:0,evidence:'SEMANTIC_REPO_CROSSCHECK'},
    {key:'rpm',name:'Обороты',job:'STATUS_MOTORDREHZAHL',unit:'rpm',min:0,evidence:'PRG'},
    {key:'tpsPct',name:'Дроссель',job:'STATUS_DKP',unit:'%',min:0,max:100,evidence:'NORMALIZED_UNIT_REQUIRED'},
    {key:'tpsV',name:'Дроссель, напряжение',job:'STATUS_DKP_VOLT',unit:'V',min:0,max:5,evidence:'NORMALIZED_UNIT_REQUIRED'},
    {key:'ectC',name:'Температура ОЖ',job:'STATUS_MOTORTEMPERATUR',unit:'°C',evidence:'PRG'},
    {key:'iatC',name:'Температура воздуха',job:'STATUS_AN_LUFTTEMPERATUR',unit:'°C',evidence:'PRG'},
    {key:'ignDeg',name:'Угол зажигания',job:'STATUS_ZUENDWINKEL',unit:'°KW',evidence:'PRG'},
    {key:'batteryV',name:'Напряжение сети',job:'STATUS_UBATT',unit:'V',min:0,evidence:'PRG'},
    {key:'speedKmh',name:'Скорость автомобиля',job:'STATUS_GESCHWINDIGKEIT',unit:'km/h',min:0,evidence:'PRG'},
    {key:'lambdaV',name:'Лямбда-зонд, напряжение',job:'STATUS_L_SONDE',unit:'V',evidence:'PRG'},
    {key:'trimInt',name:'Интегратор смеси (шкала не установлена)',job:'STATUS_INT',unit:null,evidence:'UNIT_UNCONFIRMED'},
    {key:'trimAdd',name:'Аддитивная коррекция (шкала не установлена)',job:'STATUS_ADD',unit:null,evidence:'UNIT_UNCONFIRMED'},
    {key:'trimMul',name:'Мультипликативная коррекция (шкала не установлена)',job:'STATUS_MUL',unit:null,evidence:'UNIT_UNCONFIRMED'},
    {key:'knockAdc1V',name:'Детонация, датчик 1',job:'STATUS_KLOPF_ADC1',unit:'V',min:0,evidence:'PRG'},
    {key:'knockAdc2V',name:'Детонация, датчик 2',job:'STATUS_KLOPF_ADC2',unit:'V',min:0,evidence:'PRG'},
    ...Array.from({length:6},(_,i)=>({key:'knockMean'+(i+1),name:'Детонация, среднее цилиндра '+(i+1),job:'STATUS_K_MW_'+(i+1),unit:null,evidence:'UNIT_CONFLICT_PRG'})),
    {key:'vanosAdvanceMs',name:'VANOS, время ранней перестановки',job:'STATUS_VANOS_FRUEHVERSTELLZEIT',unit:'ms',min:0,evidence:'PRG_TABLE',vanos:true},
    {key:'vanosRetardMs',name:'VANOS, время поздней перестановки',job:'STATUS_VANOS_SPAETVERSTELLZEIT',unit:'ms',min:0,evidence:'PRG_TABLE',vanos:true},
    {key:'vanosSpreadDeg',name:'VANOS, угол раздвижения',job:'STATUS_SPREIZUNG',unit:'°KW',evidence:'PRG_TABLE',vanos:true}
  ];
  Object.freeze(channels); channels.forEach(Object.freeze);
  /** MS40.0 uses the common profile only as a candidate: the cited PRG is for MS40.1. */
  function profile(blockId) {
    if (!BLOCKS.has(blockId)) return [];
    return channels.filter(c => !c.vanos || blockId==='ms40_1').map(c=>({
      ...c, catalog:CATALOG, variantEvidence:blockId==='ms40_1'?'CATALOG_MS40_1':'CANDIDATE_MS40_0'
    }));
  }
  function identity(x) {
    return x && BLOCKS.has(x.blockId) && QUALIFIED.has(x.source) &&
      acceptedId(x.ownerId) && acceptedId(x.runId) ?
      [x.blockId,x.source,x.ownerId,x.runId].join('|') : null;
  }
  function invalid(code,blockId) {
    return {status:'UNAVAILABLE',reason:code,rows:profile(blockId).map(c=>({...c,value:null,status:'UNAVAILABLE'})),pair:null};
  }
  /** Validate a single coherent, freshly observed named response, without reconstructing missing signals. */
  function qualify(packet, expected, nowMs=Date.now(), maxAgeMs=1000) {
    const key=identity(expected), blockId=expected?.blockId;
    if (!key || identity(packet)!==key) return invalid('SOURCE_OR_IDENTITY',blockId);
    if (!acceptedId(packet.frameId) || !Number.isSafeInteger(packet.sequence) || packet.sequence<0)
      return invalid('FRAME_IDENTITY',blockId);
    if (typeof packet.observedAtUtc!=='string'||!packet.observedAtUtc.endsWith('Z'))
      return invalid('OBSERVATION_TIME',blockId);
    const at=Date.parse(packet.observedAtUtc);
    if (!n(at)||!n(nowMs)||!n(maxAgeMs)||maxAgeMs<=0||at>nowMs||nowMs-at>maxAgeMs)
      return invalid('STALE_OR_FUTURE',blockId);
    if (!packet.values || typeof packet.values!=='object'||Array.isArray(packet.values))
      return invalid('NO_VALUES',blockId);
    const rows=profile(blockId).map(c=>{
      const v=Object.prototype.hasOwnProperty.call(packet.values,c.key)?packet.values[c.key]:null;
      const ok=c.unit!==null&&v&&v.frameId===packet.frameId&&v.unit===c.unit&&n(v.value)&&
        (c.min===undefined||v.value>=c.min)&&(c.max===undefined||v.value<=c.max);
      return {...c,value:ok?v.value:null,status:ok?'READ':'UNAVAILABLE'};
    });
    const v=rows.find(r=>r.key==='mafV'), q=rows.find(r=>r.key==='mafKgh');
    const pair=(v?.status==='READ'&&q?.status==='READ')?Object.freeze({
      blockId,source:packet.source,ownerId:packet.ownerId,runId:packet.runId,
      frameId:packet.frameId,sequence:packet.sequence,observedAtUtc:new Date(at).toISOString(),mafV:v.value,mafKgh:q.value
    }):null;
    return {status:rows.some(r=>r.status==='READ')?'READ':'UNAVAILABLE',
      reason:pair?'COHERENT_PAIR':'NO_COHERENT_MAF_PAIR',rows,pair};
  }
  /** Existing application frame preview: the bench includes modeled 87C51GB peripherals.
   * This path CANNOT populate qualified rows or the measured curve. */
  function appPreview(s) {
    const b=s?.file?.block?.id;
    if (!BLOCKS.has(b) || s.source!=='virtual' || !acceptedId(s.run) ||
      !Number.isSafeInteger(s.seq) || !s.frame || typeof s.frame!=='object') return [];
    const f=s.frame, values={rpm:f.rpm,mafKgh:n(f.airGs)?f.airGs*3.6:null,tpsPct:f.tps,
      ectC:f.ect,iatC:f.iat,ignDeg:f.ign,batteryV:f.vbat,lambdaV:f.lambdaVolt};
    return profile(b).filter(c=>n(values[c.key])&&(c.min===undefined||values[c.key]>=c.min)&&
      (c.max===undefined||values[c.key]<=c.max)).map(c=>({...c,value:values[c.key],status:'VIRTUAL_BENCH_PREVIEW'}));
  }
  /** Bounded same-session pair recorder. Duplicates, old frames and source switches never enter a curve. */
  class PairRecorder {
    constructor(max=3000) { this.max=Math.min(10000,Math.max(1,Number.isSafeInteger(max)?max:3000)); this.reset(); }
    reset(){this.key=null;this.lastSeq=-1;this.lastFrame=null;this.lastAt=-Infinity;this.lastSignature=null;this.seen=new Set();this.seenOrder=[];this.rows=[];}
    accept(packet,expected,nowMs=Date.now()){
      const key=identity(expected);
      if (key!==this.key){this.reset();this.key=key;}
      const result=qualify(packet,expected,nowMs);
      if (!key||result.reason==='SOURCE_OR_IDENTITY') {this.reset();return result;}
      if (result.status!=='READ') return result;
      const at=Date.parse(packet.observedAtUtc);
      const signature=JSON.stringify(result.rows.map(r=>[r.key,r.status,r.value]));
      if(packet.sequence===this.lastSeq&&packet.frameId===this.lastFrame&&at===this.lastAt)
        return signature===this.lastSignature?result:invalid('DUPLICATE_CHANGED',expected.blockId);
      if(packet.sequence<=this.lastSeq||this.seen.has(packet.frameId)||at<=this.lastAt)
        return invalid('OUT_OF_ORDER',expected.blockId);
      this.lastSeq=packet.sequence;this.lastFrame=packet.frameId;this.lastAt=at;this.lastSignature=signature;
      this.seen.add(packet.frameId);this.seenOrder.push(packet.frameId);
      if(this.seenOrder.length>10000)this.seen.delete(this.seenOrder.shift());
      if(result.pair){this.rows.push(result.pair);if(this.rows.length>this.max)this.rows.shift();}
      return result;
    }
    csv() {
      if (!this.rows.length) return '';
      const head='Block,Source,Owner,Run,Frame,Sequence,Observed_UTC,MAF_V,MAF_kg_h';
      return [head,...this.rows.map(r=>[r.blockId,r.source,r.ownerId,r.runId,r.frameId,r.sequence,r.observedAtUtc,r.mafV,r.mafKgh].join(','))].join('\n')+'\n';
    }
  }
  const recorder=new PairRecorder();
  let previousRender=null;
  function getContext(s) {
    // Only trusted application state can supply this optional contract. It is absent in the current backend.
    const c=s?.ms40NamedContext;
    if (!identity(c)||c.blockId!==s.file?.block?.id||c.runId!==s.run) return null;
    return (c.source==='CAR_FACTORY_NAMED'&&s.source==='car')||
      (c.source==='VIRTUAL_FACTORY_NAMED'&&s.source==='virtual')?c:null;
  }
  function render(s,doc=globalThis.document,nowMs=Date.now()){
    const box=doc?.getElementById('ms40Named');
    if (!box) return;
    const block=s?.file?.block?.id;
    // The existing chart and map grid explicitly occupy row 3. Give the named panel its own row.
    doc.getElementById('log')?.classList?.toggle('ms40-named',BLOCKS.has(block));
    if (!BLOCKS.has(block)) {recorder.reset();box.hidden=true;previousRender=null;return;}
    box.hidden=false;
    const state=doc.getElementById('ms40NamedState'),list=doc.getElementById('ms40NamedRows'),
      preview=doc.getElementById('ms40NamedPreview'),download=doc.getElementById('ms40NamedCsv');
    const context=getContext(s);
    if(!context) recorder.reset();
    const result=context?recorder.accept(s.ms40NamedFrame,context,nowMs):invalid('NO_NAMED_SOURCE',block);
    const p=appPreview(s);
    const renderedIdentity=context&&result.status==='READ'?[identity(context),s.ms40NamedFrame?.frameId]:null;
    const renderKey=JSON.stringify([block,renderedIdentity,result.reason,result.rows.map(r=>[r.status,r.value]),recorder.rows.length,p.map(v=>[v.key,v.value])]);
    if(renderKey===previousRender)return;
    previousRender=renderKey;
    state.textContent=result.status+' · '+result.reason+
      ' · подтверждённых пар ДМРВ в сеансе: '+recorder.rows.length+
      (renderedIdentity?' · '+context.source+' / '+context.ownerId+' / '+context.runId+' / '+s.ms40NamedFrame.frameId:'')+
      (block==='ms40_0'?' · профиль 40.0: совместимость с MS401K20 требует проверки':'');
    const rows=result.rows.map(r=>{
      const tr=doc.createElement('tr');
      [r.name,r.job,r.unit??'не подтверждена',r.value===null?'—':String(r.value),r.status,r.evidence].forEach(t=>{
        const td=doc.createElement('td');td.textContent=t;tr.append(td);
      });return tr;
    });
    list.replaceChildren(...rows);
    preview.textContent=p.length?'Последний кадр виртуального стенда (не штатный диагностический ответ, в кривую не записывается; свежесть не подтверждена): '+
      p.map(v=>v.name+' '+v.value.toFixed(2)+' '+v.unit).join(' · '):'Нет отдельного кадра виртуального стенда.';
    download.disabled=!recorder.rows.length||result.status!=='READ';
    download.onclick=()=>{
      if(download.disabled) return;
      const csv=recorder.csv();if(!csv)return;
      const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
      const a=doc.createElement('a');a.href=url;a.download='ms40_named_maf_pairs.csv';a.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    };
  }
  return Object.freeze({profile,qualify,appPreview,PairRecorder,getContext,render});
});
