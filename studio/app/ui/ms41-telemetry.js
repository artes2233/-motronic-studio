'use strict';
// MS41 named engineering-unit logger. This module neither opens a serial port
// nor converts addresses/raw bytes; a provider must deliver named values.
(function(root, factory) {
  const api = factory();
  if(typeof module==='object' && module.exports) module.exports=api;
  else root.MS41Telemetry=api;
})(typeof globalThis==='object' ? globalThis : this, function(){
  const CHANNELS = Object.freeze([
    ['rpm','Обороты','об/мин',['RPM','Engine Speed (rpm)','Engine Speed [rpm]']],
    ['battery_v','Напряжение АКБ','В',['Battery_V','Battery Voltage (V)','Battery Voltage [V]']],
    ['ect_c','ОЖ','°C',['Coolant_C','Coolant Temp (C)','Coolant Temperature (°C)']],
    ['iat_c','Воздух','°C',['Intake_C','Intake Air Temp (C)','Intake Air Temperature (°C)']],
    ['maf_kg_h','Расход воздуха','кг/ч',['MAF_kg_h','Air_kgh','Mass Airflow (kg/h)','Mass Air Flow (kg/h)']],
    ['tps_pct','Дроссель','%',['TPS_pct','Throttle Position (%)','TPS (%)']],
    ['load_mg_stroke','Нагрузка','мг/ход',['Load_mg_stroke','Engine Load (mg/stroke)']],
    ['ign_deg','УОЗ','°ПКВ',['Spark_deg','Ignition Angle (deg)','Ignition Timing (deg)']],
    ['inj_ms','Время впрыска','мс',['Fuel_Inj_ms','Injection Time (ms)','Injector Pulsewidth (ms)']],
    ['lambda1_v','Лямбда B1','В',['Lambda1_V','Lambda 1 (V)']],
    ['lambda2_v','Лямбда B2','В',['Lambda2_V','Lambda 2 (V)']],
    ['trim1_pct','Коррекция B1','%',['Trim1_pct','Lambda Int 1 (%)','STFT Bank 1 (%)']],
    ['trim2_pct','Коррекция B2','%',['Trim2_pct','Lambda Int 2 (%)','STFT Bank 2 (%)']],
    ['knock_deg','Коррекция детонации','°ПКВ',['Knock_deg','Knock Current (deg)','Knock Retard (deg)']],
    ['vanos_deg','Угол VANOS','°ПКВ',['Vanos_deg','VANOS Angle (deg)']],
    ['vanos_state','Состояние VANOS','0/1',['Vanos_state','VANOS (0/1)']]
  ].map(([key,label,unit,aliases])=>Object.freeze({key,label,unit,aliases:Object.freeze(aliases)})));
  const PROFILES=Object.freeze({
    'MS41.0':Object.freeze({name:'MS41.0',targets:'M52, не OBD-II',catalog:'MS410DS0/MS410DS1'}),
    'MS41.1':Object.freeze({name:'MS41.1',targets:'M52 OBD-II',catalog:'MS411DS1/MS411DS2'}),
    'MS41.2':Object.freeze({name:'MS41.2',targets:'S52 (US)',catalog:'MS41.2 — проверить точный SW'})
  });
  const norm=s=>String(s).trim().toLowerCase();
  const keys=new Set(CHANNELS.map(c=>c.key));
  const finite=x=>typeof x==='number'&&Number.isFinite(x);
  const text=x=>typeof x==='string'&&x.trim().length>0&&x.length<=180;
  const fail=message=>{throw Error(message)};
  function profile(id){return Object.hasOwn(PROFILES,id)?PROFILES[id]:fail('Неизвестный профиль MS41.')}
  function checkValue(key,n){
    if(!finite(n))return false;
    if(key==='rpm'||key==='battery_v'||key==='maf_kg_h'||key==='load_mg_stroke'||key==='inj_ms')return n>=0;
    if(key==='tps_pct')return n>=0&&n<=100;
    if(key==='vanos_state')return n===0||n===1;
    return true;
  }
  class NamedTelemetrySession{
    constructor({profile:which,sessionId,source,providerId}){
      this.profile=profile(which).name;
      if(!text(sessionId)||!text(providerId)||!['OFFLINE_CSV','NAMED_PROVIDER'].includes(source))fail('Не указан источник или сеанс.');
      this.sessionId=sessionId;this.source=source;this.providerId=providerId;
      this.rows=[];this.lastSeq=-1;this.lastTime=-Infinity;this.closed=false;
    }
    accept(frame){
      if(this.closed)fail('Сеанс закрыт.');
      if(frame.profile!==this.profile||frame.sessionId!==this.sessionId||frame.source!==this.source||frame.providerId!==this.providerId)fail('Кадр другого сеанса, профиля или источника.');
      if(!Number.isSafeInteger(frame.seq)||frame.seq<0||frame.seq<=this.lastSeq||!finite(frame.time_s)||frame.time_s<0||frame.time_s<=this.lastTime)fail('Повтор или нарушение порядка времени/кадров.');
      if(!frame.values||typeof frame.values!=='object'||Array.isArray(frame.values))fail('Нет именованных значений.');
      const values={};let count=0;
      for(const key of keys){
        const val=frame.values[key];
        if(val===undefined||val===null){values[key]=null;continue}
        if(!checkValue(key,val))fail('Недопустимое значение '+key+'.');
        values[key]=val;count++;
      }
      if(!count)fail('В кадре нет известных параметров.');
      if(this.rows.length>=50000)fail('Лимит 50 000 записей.');
      const row=Object.freeze({time_s:frame.time_s,seq:frame.seq,values:Object.freeze(values)});
      this.rows.push(row);this.lastTime=frame.time_s;this.lastSeq=frame.seq;return row;
    }
    close(){this.closed=true}
    summary(){
      const rows=this.rows, n=rows.length, first=rows[0], last=rows[n-1];
      const gaps=rows.slice(1).map((row,i)=>row.time_s-rows[i].time_s).sort((a,b)=>a-b);
      const middle=gaps.length>>1, median=gaps.length?(gaps[middle]+gaps[Math.floor((gaps.length-1)/2)])/2:null;
      const stats={};
      for(const c of CHANNELS){
        let count=0, sum=0,min=Infinity,max=-Infinity;
        for(const row of rows){const v=row.values[c.key];if(v!==null){count++;sum+=v;min=Math.min(v,min);max=Math.max(v,max)}}
        stats[c.key]={count,min:count?min:null,max:count?max:null,mean:count?sum/count:null,last:last?.values[c.key]??null};
      }
      return {source:this.source,providerId:this.providerId,sessionId:this.sessionId,profile:this.profile,count:n,
        duration_s:n>1?last.time_s-first.time_s:null, average_hz:n>1?(n-1)/(last.time_s-first.time_s):null,
        median_hz:median?1/median:null,max_gap_s:gaps.length?gaps[gaps.length-1]:null,stats};
    }
  }
  // Read RFC-style quoted CSV without silently converting blank cells to zero.
  function csvRows(input){
    if(typeof input!=='string'||input.length>10*1024*1024)fail('CSV слишком большой (10 МБ).');
    const str=input.replace(/^\uFEFF/,'');let rows=[],row=[],field='',quoted=false,doneQuote=false;
    function pushField(){row.push(field);field='';doneQuote=false}
    function pushRow(){pushField();if(row.some(x=>x.trim()!==''))rows.push(row);row=[];if(rows.length>50001)fail('Лимит 50 000 записей.')}
    for(let i=0;i<str.length;i++){const ch=str[i];
      if(quoted){if(ch==='"'){if(str[i+1]==='"'){field+='"';i++}else{quoted=false;doneQuote=true}}else field+=ch;continue}
      if(ch===',' ){pushField();continue}
      if(ch==='\n'||ch==='\r'){pushRow();if(ch==='\r'&&str[i+1]==='\n')i++;continue}
      if(doneQuote)fail('Неверная кавычка CSV.');
      if(ch==='"'){if(field!=='')fail('Неверная кавычка CSV.');quoted=true;continue}
      field+=ch;
    }
    if(quoted)fail('Незакрытая кавычка CSV.');
    if(row.length||field!==''||doneQuote)pushRow();
    return rows;
  }
  function importCsv(input,{profile:which,sessionId,providerId}){
    profile(which);const data=csvRows(input);
    if(data.length<3)fail('Нужны заголовки и хотя бы две записи.');
    const headers=data[0].map(norm), index=(aliases)=>{const found=headers.map((h,i)=>aliases.map(norm).includes(h)?i:-1).filter(i=>i>=0);if(found.length>1)fail('Дублирующее поле CSV: '+aliases[0]);return found[0]??-1};
    const sec=index(['time_s','time (s)','time [s]']), ms=index(['time_ms','time (ms)','time [ms]']);
    if((sec===-1)===(ms===-1))fail('Нужен один столбец времени в секундах или мс: time_s / time_ms.');
    const pc=index(['profile']),sid=index(['session_id']),src=index(['source']),pro=index(['provider_id']),seq=index(['seq']);
    const map=CHANNELS.map(c=>[c.key,index([c.key,...c.aliases])]).filter(([,i])=>i>=0);
    if(!map.length)fail('Нет известных столбцов с явными единицами.');
    const session=new NamedTelemetrySession({profile:which,sessionId,source:'OFFLINE_CSV',providerId});
    let originalSession, originalSource, originalProvider;const meta=(row,i)=>i>=0?row[i].trim():null;
    function number(row,i,required=false){
      const s=meta(row,i);
      if(s===null||!s){if(required)fail('Не заполнено поле CSV.');return null}
      if(!/^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(s)||!Number.isFinite(Number(s)))fail('Ожидалось число с десятичной точкой.');
      return Number(s);
    }
    data.slice(1).forEach((row,i)=>{
      if(row.length!==headers.length)fail('Число столбцов CSV не совпало, строка '+(i+2)+'.');
      if(pc>=0&&meta(row,pc)!==which)fail('Профиль CSV не совпадает.');
      if(sid>=0){const v=meta(row,sid);if(!v||(i&&v!==originalSession))fail('В CSV смешаны сеансы.');originalSession=v}
      if(src>=0){const v=meta(row,src);if(!v||(i&&v!==originalSource))fail('В CSV смешаны источники.');originalSource=v}
      if(pro>=0){const v=meta(row,pro);if(!v||(i&&v!==originalProvider))fail('В CSV смешаны поставщики.');originalProvider=v}
      const values=Object.fromEntries(map.map(([key,j])=>[key,number(row,j)]));
      session.accept({profile:which,sessionId,source:'OFFLINE_CSV',providerId,seq:seq>=0?number(row,seq,true):i,
        time_s:number(row,sec>=0?sec:ms,true)/(sec>=0?1:1000),values});
    });
    session.close();return session;
  }
  return Object.freeze({CHANNELS,PROFILES,NamedTelemetrySession,importCsv});
});
