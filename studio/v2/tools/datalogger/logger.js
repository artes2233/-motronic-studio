'use strict';
(function(root, factory){
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.MotronicOfflineLogger = factory();
})(globalThis, function(){
  const MAX_ROWS=12000, MAX_SIZE=8*1024*1024, WINDOW=.04;
  const VM_HEAD='run_id,slot,tick,model_rpm,pedal_pct,manual_load_pct,air_C,model_ect_C,RAM_CD_decimal,RAM_D2_decimal,RAM_D4_decimal,RAM_AE_decimal,RAM_44D8_decimal,RAM_44D9_decimal,RAM_44E2_decimal,RAM_44E3_decimal';
  const modelColumns=[['mafV','ДМРВ','В'],['tpsV','ДПДЗ','В'],['battery','Питание','В'],['o2','Лямбда-зонд','В'],['afr','AFR','AFR'],['spark','Опережение зажигания','°'],['injector','Впрыск','мс'],['torque','Момент','Н·м'],['idle','Клапан ХХ','%'],['dwell','Накопление','мс'],['brakeNm','Тормозной момент','Н·м'],['holdRpm','Задание удержания','об/мин']];
  const boolColumns=['fuelCut','fan','starter','running'];
  const VM_FULL=VM_HEAD+','+[...modelColumns.map(x=>x[0]),...boolColumns].map(x=>'model_'+x).join(',');
  const FUEL_HEAD='source,run,slot,stage,pedal,rpm,control_raw,trial_raw,control_6040,trial_6040,ratio_next,ratio_applied,model_afr,model_torque_nm,brake_nm,model_ms,delta_afr,delta_nm';
  const F0FC=Object.freeze({tag:'F0FC',base:0xf11c,rows:16,cols:12});
  const ch=(key,title,unit,layer='Модель')=>({key,title,unit,layer});
  const COMMON=[ch('rpm','Обороты','об/мин'),ch('pedal','Педаль','%')];
  const VM_CH=[...COMMON,ch('load','Заданная нагрузка','%'),ch('air','Воздух','°C'),ch('ect','ОЖ','°C'),...VM_HEAD.split(',').slice(8).map(k=>ch(k,k.slice(4,-8),'RAW8','ЭБУ VM · RAM')), ...modelColumns.map(([k,title,u])=>ch(k==='brakeNm'?'brake':k,title,u)),...boolColumns.map(k=>ch(k,k,'0/1'))];
  const FUEL_CH=[...COMMON,ch('afr','AFR','AFR'),ch('torque','Момент','Н·м'),ch('brake','Тормозной момент','Н·м'),ch('injector','Впрыск','мс')];
  const WORD_CH=[ch('controlWord','6040 · контроль','RAW16','ЭБУ VM'),ch('trialWord','6040 · опыт','RAW16','ЭБУ VM')];
  function need(ok,reason){if(!ok) throw new Error(reason);}
  function num(x, label, min=-Infinity,max=Infinity, integer=false){
    const v=typeof x==='number'?x:typeof x==='string'&&/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(x)?Number(x):NaN;
    need(Number.isFinite(v)&&v>=min&&v<=max&&(!integer||Number.isSafeInteger(v)),label+': неверное число');
    return v;
  }
  function optional(x,...args){return x===''||x===null||x===undefined?null:num(x,...args);}
  function ident(x){need(typeof x==='string'&&/^[a-f0-9]{32}$/.test(x),'Нет корректного идентификатора run');return x;}
  function bounded(list){need(Array.isArray(list)&&list.length>0&&list.length<=MAX_ROWS,'Пустой архив или слишком много строк');return list;}
  function csv(text){
    // The Studio writers emit no quoted text fields. Reject unknown dialects instead of guessing.
    const lines=text.replace(/^\uFEFF/,'').trimEnd().split(/\r?\n/);
    const header=lines.shift().split(',');
    need(new Set(header).size===header.length,'Повтор столбца');
    return {header,rows:bounded(lines).map(line=>{
      const row=line.split(',');need(row.length===header.length&&!line.includes('"'),'Некорректная строка Studio CSV');return row;
    })};
  }
  const pos=(slot,v)=>({slot:num(slot,'slot',0,Number.MAX_SAFE_INTEGER,true),...v});
  function done(schema,run,source,channels,samples,counts=null){
    for(let i=1;i<samples.length;i++)
      need(samples[i].slot>samples[i-1].slot&&samples[i].clock>samples[i-1].clock,'Не возрастают slot или время');
    const start=samples[0].clock;
    const normalized=samples.map(x=>({...x,t:x.clock-start}));
    return {schema,run,source,channels,samples:normalized,duration:normalized.at(-1).t,counts};
  }
  function checkSame(rows, i, expected, title){for(const row of rows)need(row[i]===expected,'В одном файле смешаны '+title);}
  function mapCsv(header,rows){
    const fixed=VM_HEAD.split(',');
    need(header.join(',')===VM_FULL,'Неизвестная схема VM CSV');
    const run=ident(rows[0][0]);checkSame(rows,0,run,'разные run');
    const samples=rows.map(r=>{
      const vals={rpm:num(r[3],'RPM',0),pedal:num(r[4],'Педаль',0,100),load:num(r[5],'Нагрузка',0,100),air:num(r[6],'Воздух'),ect:num(r[7],'ОЖ')};
      for(let i=8;i<fixed.length;i++)vals[fixed[i]]=num(r[i],fixed[i],0,255,true);
      const slot=num(r[1],'slot',0,Math.floor((Number.MAX_SAFE_INTEGER-200)/320000)-1,true), low=(slot+1)*320000;
      const tick=num(r[2],'UI tick вне окна 8 МГц',low,low+199,true);
      modelColumns.forEach(([k],i)=>vals[k==='brakeNm'?'brake':k]=num(r[fixed.length+i],'model_'+k));
      boolColumns.forEach((k,i)=>vals[k]=num(r[fixed.length+modelColumns.length+i],'model_'+k,0,1,true));
      return pos(slot,{clock:tick/8000000,vals});
    });
    return done('Studio VM CSV · 8 МГц UI',run,'VM',VM_CH,samples);
  }
  function modelValues(r){return {rpm:num(r.rpm,'RPM',0),pedal:num(r.pedal,'Педаль',0,100),afr:num(r.afr,'AFR',0),torque:num(r.torque,'Момент'),brake:num(r.brake,'Тормозной момент'),injector:num(r.injector,'Впрыск',0)};}
  function fuelCsv(header,rows){
    need(header.join(',')===FUEL_HEAD,'Неизвестная схема F0FC CSV');
    const source=rows[0][0],run=ident(rows[0][1]);need(source==='MODEL'||source==='VM_PAIR','Неизвестный источник F0FC');
    checkSame(rows,0,source,'источники');checkSame(rows,1,run,'разные run');
    const samples=rows.map(r=>{
      const vals=modelValues({pedal:r[4],rpm:r[5],afr:r[12],torque:r[13],brake:r[14],injector:r[15]});
      if(source==='VM_PAIR'){
        vals.controlWord=optional(r[8],'6040',0,65535,true);
        vals.trialWord=optional(r[9],'6040',0,65535,true);
      } else need(r.slice(6,10).every(x=>x===''),'У MODEL не должно быть данных ЭБУ');
      const slot=num(r[2],'slot',0,349,true);
      need(r[3]===(slot<150?'A1':slot<250?'B':'A2'),'Фаза CSV не соответствует окну');
      if(source==='VM_PAIR')for(const j of [6,7])num(r[j],'F0FC RAW',-1,255,true);
      for(const j of [10,11])optional(r[j],'Отношение');
      for(const j of [16,17])num(r[j],'Модельная дельта');
      return pos(slot,{clock:slot*WINDOW,vals});
    });
    return done('Studio F0FC CSV · окно 40 мс',run,source,source==='MODEL'?FUEL_CH:[...FUEL_CH,...WORD_CH],samples);
  }
  function fuelJson(doc){
    need(doc&&doc.schema==='fuel-pair/v1'&&(doc.source==='MODEL'||doc.source==='VM_PAIR'),'Неизвестная схема JSON');
    const run=ident(doc.run), rows=bounded(doc.rows), native=doc.source==='VM_PAIR';
    need(doc.total===350&&doc.slots===350&&doc.complete===true&&rows.length===350,'Требуется полный экспорт F0FC JSON (не live-снимок)');
    need(native?doc.hz===12000000&&doc.profile==='B25_12MHZ_F0FC_PAIR'&&doc.delta===8:doc.hz===null&&/^M50_EXAMPLE_RAW_\d{2,3}$/.test(doc.profile)&&[0,4,8].includes(doc.delta),'Неизвестный профиль или тактовая частота F0FC JSON');
    const counts=native?{control:Array(F0FC.rows*F0FC.cols).fill(0),trial:Array(F0FC.rows*F0FC.cols).fill(0)}:null;
    const ends={control:0,trial:0};
    const samples=rows.map((r,i)=>{
      need(r&&typeof r==='object'&&(r.run===undefined||r.run===run)&&(r.source===undefined||r.source===doc.source),'Смешанный run/source в JSON');
      const slot=num(r.slot,'slot',i,i,true), vals=modelValues(r), reads={};
      if(native) for(const kind of ['control','trial']){
        const item=r[kind];need(item&&typeof item==='object'&&(item.run===undefined||item.run===run),'Нет пары квитанций или смешанный run');
        const end=num(item.end,'native end',(slot+1)*480000,(slot+1)*480000+199,true);
        const address=num(item.address,'Карта F0FC',-1,0xffff,true);
        const start=ends[kind]; ends[kind]=end;
        const count=num(item.count,'Принятые кадры',0,65535,true);
        vals[kind+'Word']=count?num(item.word,'6040',0,65535,true):null;
        if(!count)need(item.word===null&&item.ack===0&&item.latch===0,'Несогласованное пустое окно 6040');
        else { const ack=num(item.ack,'ack',start,end,true);num(item.latch,'latch',0,ack-32,true); }
        if(address===-1){need(item.raw===-1&&item.first===0&&item.last===0,'Неоднозначное пустое чтение');continue;}
        const at=address-F0FC.base;
        need(slot>=25&&at>=0&&at<counts[kind].length,'Адрес вне тела карты F0FC');
        const raw=num(item.raw,'F0FC RAW',0,255,true);
        const first=num(item.first,'Первое чтение',start,end-1,true);
        const last=num(item.last,'Последнее чтение',first,end-1,true);
        const pc=num(item.pc,'PC',0,65535,true);
        reads[kind]={address,raw,last,pc};
        counts[kind][at]++;
      } else need(r.control===undefined&&r.trial===undefined,'Слои MODEL и VM_PAIR смешаны');
      return pos(slot,{clock:slot*WINDOW,vals,reads});
    });
    return done('Studio F0FC JSON · окно 40 мс',run,doc.source,native?[...FUEL_CH,...WORD_CH]:FUEL_CH,samples,counts);
  }
  function widebandJson(doc){
    need(doc.timeUnit==='ms'&&['HOST_MONOTONIC_MS','MODEL_MONOTONIC_MS'].includes(doc.clock),'Нет часов ШДК');
    need(typeof doc.runId==='string'&&/^[a-zA-Z0-9_-]{1,80}$/.test(doc.runId),'Нет run ШДК');
    const model=doc.telemetrySource==='VIRTUAL_BENCH',physical=doc.telemetrySource==='ZEROCAL_AA55';
    need(model||physical||doc.telemetrySource==='UNAVAILABLE','Источник телеметрии ШДК');
    need(model?doc.clock==='MODEL_MONOTONIC_MS':doc.clock==='HOST_MONOTONIC_MS','Часы не соответствуют источнику');
    const expected=model?'SYNTHETIC_WIDEBAND':'AEM_30_0300_SERIAL';
    const points=new Map();
    function row(ms){ms=num(ms,'Время ШДК',0);if(!points.has(ms))points.set(ms,{clock:ms/1000,vals:{},maxGap:.5,exactOnly:true});return points.get(ms);}
    need(Array.isArray(doc.frames)&&doc.frames.length<=MAX_ROWS,'Кадры ШДК');
    let prior=-1;
    for(const f of doc.frames){
      need(f.runId===doc.runId&&f.source===doc.telemetrySource&&f.timeMs>prior,'Чужой/неупорядоченный кадр ШДК');prior=f.timeMs;
      // AA55 without proven scales exports null physical channels; keep them empty, never 0.
      const p=row(f.timeMs);p.vals.rpm=optional(f.rpm,'RPM',0,10000);p.vals.load=optional(f.load,'Нагрузка',0,100);
      p.vals.coolant=optional(f.coolant,'ОЖ',-50,150);p.vals.throttle=optional(f.throttle,'Дроссель',0,100);
      p.vals.narrowbandV=optional(f.narrowbandVolts,'УДК В',0,5);p.vals.o2Integrator=optional(f.o2Integrator,'O2 integrator',0,65535,true);
    }
    const observations=doc.rawReadings??doc.measurements;
    need(Array.isArray(observations)&&observations.length<=MAX_ROWS,'Замеры ШДК');prior=-1;
    for(const m of observations){
      need(m.source===expected,'Смешан источник ШДК');
      const raw=doc.rawReadings!==undefined,ms=raw?m.observedMs:m.startMs;
      need(ms>prior,'Не возрастают часы замеров ШДК');prior=ms;
      const p=row(ms);let value=null;
      if(raw){
        if(m.quality==='VALID'){
          const age=ms-num(m.receivedMs,'Получение ШДК',0),ttl=num(m.staleMs??1000,'TTL ШДК',100,10000);
          need(age>=0&&age<=ttl,'Устаревший замер ШДК');value=num(m.lambda,'ШДК λ',.55,2);
        }
      }else{
        need(m.runId===doc.runId&&m.unit==='lambda'&&m.quality==='VALID','Контракт замера ШДК');value=num(m.value,'ШДК λ',.55,2);
      }
      p.vals.widebandLambda=value;
    }
    const samples=[...points.values()].sort((a,b)=>a.clock-b.clock).map((p,slot)=>({...p,slot}));bounded(samples);
    const layer=model?'Модель · синтетический ШДК':'Архив · заявленный AEM serial';
    const channels=[ch('widebandLambda','AEM · λ','λ',layer),ch('narrowbandV','Штатный узкополосный','В',model?'Модель':'ЭБУ · напряжение, если доступно'),
      ch('o2Integrator','O₂ integrator','RAW16',model?'Модель':'ЭБУ · AA55'),ch('rpm','Обороты','об/мин',layer),ch('load','Нагрузка','%',layer),ch('throttle','Дроссель','%',layer),ch('coolant','ОЖ','°C',layer)];
    return done('Studio Wideband JSON · точки без интерполяции',doc.runId,model?'MODEL_WIDEBAND':'WIDEBAND_LIVE',channels,samples);
  }
// DME31.prg e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b; T_NTC @43747, display conventions only.
  const KW71_NTC=[194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,194,185,185,185,185,178,178,178,178,172,172,172,172,167,167,167,167,162,162,162,162,157,157,157,157,153,153,153,153,150,150,150,150,146,146,146,146,143,143,143,143,140,140,140,140,138,138,138,138,135,135,135,135,133,133,133,133,130,130,130,130,128,128,128,128,126,126,126,126,124,124,124,124,122,122,122,122,120,120,120,120,119,119,119,119,117,117,117,117,115,115,115,115,114,114,114,114,112,112,112,112,111,111,111,111,110,110,110,110,108,108,108,108,107,107,107,107,106,106,106,106,104,104,104,104,103,103,103,103,102,102,102,102,101,101,101,101,100,100,100,100,99,99,99,99,98,98,98,98,97,97,97,97,96,96,96,96,95,95,95,95,94,94,94,94,93,93,93,93,92,92,92,92,91,91,91,91,90,90,90,90,89,89,89,89,88,88,88,88,87,87,87,87,86,86,86,86,86,86,86,86,85,85,85,85,84,84,84,84,83,83,83,83,82,82,82,82,82,82,82,82,81,81,81,81,80,80,80,80,80,80,80,80,79,79,79,79,78,78,78,78,77,77,77,77,77,77,77,77,76,76,76,76,75,75,75,75,75,75,75,75,74,74,74,74,73,73,73,73,73,73,73,73,72,72,72,72,71,71,71,71,71,71,71,71,70,70,70,70,70,70,70,70,69,69,69,69,68,68,68,68,68,68,68,68,67,67,67,67,67,67,67,67,66,66,66,66,66,66,66,66,65,65,65,65,64,64,64,64,64,64,64,64,63,63,63,63,63,63,63,63,62,62,62,62,62,62,62,62,61,61,61,61,60,60,60,60,60,60,60,60,60,60,60,60,59,59,59,59,59,59,59,59,58,58,58,58,58,58,58,58,57,57,57,57,57,57,57,57,56,56,56,56,56,56,56,56,55,55,55,55,55,55,55,55,54,54,54,54,54,54,54,54,53,53,53,53,53,53,53,53,52,52,52,52,52,52,52,52,51,51,51,51,51,51,51,51,50,50,50,50,50,50,50,50,49,49,49,49,49,49,49,49,48,48,48,48,48,48,48,48,47,47,47,47,47,47,47,47,47,47,47,47,46,46,46,46,46,46,46,46,45,45,45,45,45,45,45,45,44,44,44,44,44,44,44,44,43,43,43,43,43,43,43,43,43,43,43,43,42,42,42,42,42,42,42,42,41,41,41,41,41,41,41,41,40,40,40,40,40,40,40,40,39,39,39,39,39,39,39,39,39,39,39,39,38,38,38,38,38,38,38,38,37,37,37,37,37,37,37,37,36,36,36,36,36,36,36,36,35,35,35,35,35,35,35,35,35,35,35,35,34,34,34,34,34,34,34,34,33,33,33,33,33,33,33,33,32,32,32,32,32,32,32,32,31,31,31,31,31,31,31,31,31,31,31,31,30,30,30,30,30,30,30,30,29,29,29,29,29,29,29,29,28,28,28,28,28,28,28,28,27,27,27,27,27,27,27,27,26,26,26,26,26,26,26,26,26,26,26,26,25,25,25,25,25,25,25,25,24,24,24,24,24,24,24,24,23,23,23,23,23,23,23,23,22,22,22,22,22,22,22,22,21,21,21,21,21,21,21,21,20,20,20,20,20,20,20,20,19,19,19,19,19,19,19,19,19,19,19,19,18,18,18,18,18,18,18,18,17,17,17,17,17,17,17,17,16,16,16,16,16,16,16,16,15,15,15,15,14,14,14,14,14,14,14,14,13,13,13,13,13,13,13,13,12,12,12,12,12,12,12,12,11,11,11,11,11,11,11,11,10,10,10,10,10,10,10,10,9,9,9,9,9,9,9,9,8,8,8,8,7,7,7,7,7,7,7,7,6,6,6,6,6,6,6,6,5,5,5,5,4,4,4,4,4,4,4,4,3,3,3,3,2,2,2,2,2,2,2,2,1,1,1,1,0,0,0,0,0,0,0,0,-1,-1,-1,-1,-2,-2,-2,-2,-3,-3,-3,-3,-3,-3,-3,-3,-4,-4,-4,-4,-5,-5,-5,-5,-6,-6,-6,-6,-6,-6,-6,-6,-7,-7,-7,-7,-8,-8,-8,-8,-9,-9,-9,-9,-10,-10,-10,-10,-11,-11,-11,-11,-12,-12,-12,-12,-13,-13,-13,-13,-14,-14,-14,-14,-15,-15,-15,-15,-16,-16,-16,-16,-17,-17,-17,-17,-18,-18,-18,-18,-20,-20,-20,-20,-21,-21,-21,-21,-22,-22,-22,-22,-24,-24,-24,-24,-25,-25,-25,-25,-27,-27,-27,-27,-29,-29,-29,-29,-31,-31,-31,-31,-33,-33,-33,-33,-35,-35,-35,-35,-38,-38,-38,-38,-41,-41,-41,-41,-45,-45,-45,-45,-49,-49,-49,-49,-56,-56,-56,-56,-65,-65,-65,-65];
  function stockJson(doc){
    need(doc.schema==='studio-stock-kw71/v1'&&doc.source==='STOCK_KW71'&&doc.clock==='host monotonic ms'&&doc.hardware==='UNVERIFIED_ON_HARDWARE','Неверный профиль KW71');
    const units={rpm:'1/min',loadMs:'ms',ignition:'Grad KW',mafVolts:'V',tpsVolts:'V',batteryVolts:'V',narrowbandVolts:'V',intake:'Grad C',coolant:'Grad C'};
    const channels=Object.entries(units).map(([k,u])=>ch(k,k,u,'STOCK_KW71 · DME31.prg'));
    const samples=bounded(doc.samples).map(s=>{
      need(s.source==='STOCK_KW71'&&s.provenance==='DME31.prg'&&s.quality==='DME31_PRG_DISPLAY_UNCALIBRATED'&&Object.hasOwn(units,s.key)&&s.unit===units[s.key],'Неизвестный канал / источник KW71');
      need(typeof s.payloadHex==='string'&&/^[0-9a-f]{4}$/.test(s.payloadHex),'RAW KW71');
      const raw=num(s.raw,'raw',0,['rpm','loadMs','ignition'].includes(s.key)?255:1023,true);
      need(raw===(['rpm','loadMs','ignition'].includes(s.key)?parseInt(s.payloadHex.slice(0,2),16):parseInt(s.payloadHex,16)),'RAW payload не совпадает');
      const scale={rpm:[40,0],loadMs:[.05,0],ignition:[-.75,78],mafVolts:[.003175,1.899],tpsVolts:[.005,0],batteryVolts:[.017025,0],narrowbandVolts:[.00125,0]}[s.key];
      const display=scale?raw*scale[0]+scale[1]:KW71_NTC[raw];
      need(Math.abs(num(s.value,'display')-display)<1e-8,'Пересчёт не совпадает с DME31.prg');
      const seq=num(s.sequence,'counter',3,255,true);need(seq%2===1,'Нечётный ответ KW71');
      return pos((seq-3)/2,{clock:num(s.timeMs,'timeMs',0,Number.MAX_SAFE_INTEGER)/1000,vals:{[s.key]:display}});
    });
    need(samples.length<=127,'Лимит KW71');
    return done('Stock KW71 JSON · раздельные блоки',ident(doc.run),'STOCK_KW71',channels,samples);
  }
  function parse(text){
    need(typeof text==='string'&&text.length<=MAX_SIZE,'Файл больше допустимого размера');
    if(text.trimStart().replace(/^\uFEFF/,'').startsWith('{')){const doc=JSON.parse(text.replace(/^\uFEFF/,''));return doc.schema==='motronic.wideband.log.v1'?widebandJson(doc):doc.schema==='studio-stock-kw71/v1'?stockJson(doc):fuelJson(doc);}
    const {header,rows}=csv(text);
    if(header[0]==='run_id')return mapCsv(header,rows);
    if(header[0]==='source')return fuelCsv(header,rows);
    throw Error('Неизвестный формат: нужен Studio VM CSV или F0FC CSV/JSON');
  }
  function continuous(a,b){return b.slot===a.slot+1&&b.t-a.t<=(a.maxGap??WINDOW*1.5)+1e-9;}
  function at(run,t){
    if(!run||!Number.isFinite(t)||t<0||t>run.duration+1e-9)return null;
    const s=run.samples;let lo=0,hi=s.length;
    while(lo<hi){const m=(lo+hi)>>1;if(s[m].t<t)lo=m+1;else hi=m;}
    const a=s[lo-1],b=s[lo];
    if(b&&Math.abs(b.t-t)<1e-9)return b;
    if(a&&Math.abs(a.t-t)<1e-9)return a;
    if(!a||!b||a.exactOnly||!continuous(a,b))return null;
    const nearest=t-a.t<=b.t-t?a:b;
    return Math.abs(t-nearest.t)<=WINDOW/2+1e-9?nearest:null;
  }
  function segments(run,key){
    const out=[];let previous=null,part=null;
    for(const sample of run.samples){
      if(!Number.isFinite(sample.vals[key])){previous=null;part=null;continue;}
      if(!previous||!continuous(previous,sample)){part=[];out.push(part);}
      part.push([sample.t,sample.vals[key]]);previous=sample;
    }
    return out;
  }
  function archiveRead(run,t,side){
    if(side!=='control'&&side!=='trial')return null;
    const sample=run?.counts?at(run,t):null;
    const read=sample?.reads?.[side];
    if(!read)return null;
    return {...read,map:F0FC.tag,side,slot:sample.slot,t:sample.t,run:run.run};
  }
  // Descriptive checks over exported samples, not an ECU diagnostic or a cause classification.
  function archiveReport(run){
    const issues=[];
    const signals={rpm:'Только модель в этом формате',telemetry:'Не экспортируется',dtc:'DTC отсутствуют в схеме, состояние ошибок неизвестно'};
    if(!run)return {issues,signals};
    if(run.source==='STOCK_KW71')return {issues,signals:{rpm:'DME31.prg: RAM CD × 40, не калиброванный замер',telemetry:'Раздельные read-only KW71 блоки; между блоками неизвестно',dtc:'Память ошибок читается отдельно, отсутствие DTC из этого лога не следует'}};
    const vm=run.source==='VM', pair=run.source==='VM_PAIR';
    if(vm){signals.rpm='Модель и оценка по RAM CD × 40; нет отдельной квитанции RPM';signals.telemetry='Снимок RAM виртуального ЭБУ';}
    if(pair)signals.telemetry='Логические слова 6040, не импульсы форсунок';
    function item(kind,from,to,detail,extra){
      issues.push({kind,from:from.t,to:to.t,firstSlot:from.slot,lastSlot:to.slot,detail,...extra});
    }
    const waiting={control:null,trial:null};
    let mismatch=null;
    const closeMismatch=()=>{
      if(mismatch?.length>=3){
        item('RPM_MISMATCH',mismatch.start,mismatch.end,
          'Модель и оценка CD × 40 расходятся; это не DTC и не доказанная неисправность.',
          {maxRpmDelta:mismatch.max,modelRpm:mismatch.model,ramRpm:mismatch.ecu});
      }
      mismatch=null;
    };
    const closeMissing=side=>{
      const missing=waiting[side];if(!missing)return;
      item('TELEMETRY_UNAVAILABLE',missing.start,missing.end,'В этих окнах нет слова 6040.',{side});
      waiting[side]=null;
    };
    if(run.source==='WIDEBAND_LIVE'||run.source==='MODEL_WIDEBAND'){signals.rpm=run.source==='MODEL_WIDEBAND'?'Модель':'Архив AA55; не проверен физически';signals.telemetry='Точки AEM λ, УДК В и O2 integrator раздельно; нет интерполяции';return {issues,signals};}
    if(!vm&&!pair)item('TELEMETRY_UNAVAILABLE',run.samples[0],run.samples.at(-1),'Экспорт только модели: нет данных ЭБУ.',{});
    for(let i=0;i<run.samples.length;i++){
      const a=run.samples[i-1],b=run.samples[i], gap=a&&!continuous(a,b);
      if(gap){
        item('GAP',a,b,'В этом промежутке нет экспортированных наблюдений. Причина не определена.',{missingSlots:b.slot-a.slot-1});
        closeMismatch();closeMissing('control');closeMissing('trial');
      }
      if(vm){
        const model=b.vals.rpm, ecu=b.vals.RAM_CD_decimal*40, delta=Math.abs(model-ecu);
        if(delta>Math.max(80,.05*model)){
          if(!mismatch)mismatch={start:b,end:b,length:1,max:delta,model,ecu};
          else{
            mismatch.end=b;mismatch.length++;
            if(delta>mismatch.max){mismatch.max=delta;mismatch.model=model;mismatch.ecu=ecu;}
          }
        }else closeMismatch();
      }
      if(pair)for(const side of ['control','trial']){
        if(Number.isFinite(b.vals[side+'Word']))closeMissing(side);
        else if(waiting[side])waiting[side].end=b;
        else waiting[side]={start:b,end:b};
      }
    }
    closeMismatch();closeMissing('control');closeMissing('trial');
    issues.sort((a,b)=>a.from-b.from||a.to-b.to);
    return {issues,signals};
  }
  return {parse,at,segments,archiveRead,archiveReport,F0FC,MAX_SIZE,VM_HEAD,VM_FULL,FUEL_HEAD};
});
