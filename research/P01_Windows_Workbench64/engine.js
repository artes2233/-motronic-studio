'use strict';
const Bench=(()=>{
  const CONFIG='motronic405-bench-v1';
  const CLOCK=8000000,ORIGIN=120000,MAX=80000000,MIN_EVENT=16;
  const sources=['RPM',...Array.from({length:8},(_,i)=>'ADC'+i),'PIN0','PIN1','P23'];
  const maxValue={RPM:6500,PIN0:255,PIN1:255,P23:1,...Object.fromEntries(sources.filter(s=>s.startsWith('ADC')).map(s=>[s,1023]))};
  const int=(v,min,max,name)=>{
    if(!Number.isSafeInteger(v)||v<min||v>max)throw Error(name+': нужно целое от '+min+' до '+max);
    return v;
  };
  function model(c) {
    const duration=int(c.duration,2000000,MAX,'Длительность'), quant=int(c.interval,1000,10000000,'Шаг линейного ADC');
    if(!Array.isArray(c.rows)||c.rows.length>64)throw Error('Не более 64 изменений');
    const tracks=Object.fromEntries(sources.map(s=>[s,[{t:0,v:int(c.initial[s],0,maxValue[s],s),m:'step'}]]));
    for(const r of c.rows){
      const s=r.s;
      if(!sources.includes(s))throw Error('Неизвестный вход');
      const t=int(r.t,1,duration-1,'Время изменения'),v=int(r.v,0,maxValue[s],s);
      if(!['step','ramp'].includes(r.m)||(r.m==='ramp'&&!s.startsWith('ADC')&&s!=='RPM'))throw Error('Линейный переход только для RPM и ADC');
      if(s==='RPM'&&v>0&&v<500)throw Error('RPM: либо 0, либо 500–6500');
      tracks[s].push({t,v,m:r.m});
    }
    if(tracks.RPM[0].v>0&&tracks.RPM[0].v<500)throw Error('RPM: либо 0, либо 500–6500');
    for(const t of Object.values(tracks)){
      t.sort((a,b)=>a.t-b.t);
      for(let i=1;i<t.length;i++)if(t[i].t===t[i-1].t)throw Error('Два изменения одного входа в один такт');
    }
    return {duration,quant,tracks};
  }
  function baseContract(c) {
    const {duration,tracks}=model(c);
    for (const s of ['RPM','P23','PIN0','PIN1']) {
      if(tracks[s].length>1)throw Error('Динамические RPM/P23/PIN: используйте экспорт CSV');
    }
    if(tracks.PIN0[0].v||tracks.PIN1[0].v)throw Error('Ненулевые PIN0/PIN1: используйте экспорт CSV');
    if(c.rows.length>32)throw Error('Совместимый JSON: не более 32 изменений ADC');
    if(c.rows.some(r=>r.m!=='step'))throw Error('Линейные переходы: используйте экспорт CSV');
    return {schema:CONFIG,rpm_nominal:tracks.RPM[0].v,adc_raw10:Array.from({length:8},(_,i)=>tracks['ADC'+i][0].v),
            phase_enabled:Boolean(tracks.P23[0].v),duration_model_cycles:duration,
            steps:c.rows.map(r=>({cycle:r.t,adc_channel:Number(r.s.slice(3)),raw10:r.v})).sort((a,b)=>a.cycle-b.cycle||a.adc_channel-b.adc_channel)};
  }
  function scenario(c){
    const {duration,quant,tracks}=model(c);
    let events=[[0,'BOARD',0,32],[0,'P23',0,1]];
    for(const s of ['PIN0','PIN1'])if(tracks[s][0].v||tracks[s].length>1)events.push([0,'PIN',s==='PIN1'?1:0,tracks[s][0].v]);
    const put=(t,k,i,v)=>{events.push([t,k,i,v]);if(events.length>160000)throw Error('Слишком много строк для MVP');};
    for(let j=0;j<8;j++){
      const a=tracks['ADC'+j];put(0,'ADC',j,a[0].v);
      for(let z=1;z<a.length;z++){
        const l=a[z-1],r=a[z];let last=l.v;
        if(r.m==='ramp')for(let t=l.t+quant;t<r.t;t+=quant){
          const n=Math.round(l.v+(r.v-l.v)*(t-l.t)/(r.t-l.t));if(n!==last)put(t,'ADC',j,n);last=n;
        }
        put(r.t,'ADC',j,r.v);
      }
    }
    for(const s of ['PIN0','PIN1'])for(const e of tracks[s].slice(1))put(e.t,'PIN',s==='PIN1'?1:0,e.v);
    const knots=tracks.RPM;
    const order={BOARD:0,ADC:1,PIN:2,HSI:3,P23:4};
    const finish=()=>events.sort((a,b)=>a[0]-b[0]||(a[0]===0&&a[1]==='P23'?-1:a[0]===0&&b[1]==='P23'?1:0)||
      order[a[1]]-order[b[1]]||a[2]-b[2]);
    // Constant-RPM benchmark uses exact integer rounding of the runner.
    if(knots.length===1&&tracks.P23.length===1){
      const rpm=knots[0].v;
      if(rpm){
        const at=k=>ORIGIN+Math.floor((2*k*4000000+rpm)/(2*rpm));
        for(let g=0;at(g*120+1)<duration;g++){
          for(let k=1;k<=116;k++){
            const tick=at(g*120+k);if(tick>=duration)break;
            put(tick,'HSI',1,k%2);
          }
          if(tracks.P23[0].v&&g%2){
            const tick=at(g*120+3);
            if(tick<duration)put(tick,'P23',0,0);
            if(tick+5000<duration)put(tick+5000,'P23',0,1);
          }
        }
      }
      // BOARD must be the first row (one-time setup).
      finish();events.sort((a,b)=>a[0]-b[0]||(a[0]===0&&a[1]==='BOARD'?-1:a[0]===0&&b[1]==='BOARD'?1:0));
      return events;
    }
    let t=ORIGIN,slot=0,rev=0,level=0,phase=0,z=0,phaseIndex=0,previousEdge=-MIN_EVENT;
    while(knots[z+1]&&knots[z+1].t<=t)z++;
    // Integrate modeled RPM over each constant/linear segment. One position
    // at each of 120 half-slots per revolution; positions 116–119 are absent.
    const factor=2/CLOCK;
    while(t<duration){
      const l=knots[z], r=knots[z+1],end=r?r.t:duration;
      const slope=r&&r.m==='ramp'?(r.v-l.v)/(end-l.t):0;
      const rpm=l.v+slope*(t-l.t),span=end-t,need=(1-phase)/factor;
      const area=rpm*span+0.5*slope*span*span;
      if(area+1e-7<need || area<=0){
        phase+=Math.max(0,area)*factor;t=end;z++;continue;
      }
      let dt;
      if(slope===0)dt=need/rpm;
      else dt=2*need/(rpm+Math.sqrt(Math.max(0,rpm*rpm+2*slope*need)));
      if(!Number.isFinite(dt)||dt<0)throw Error('Не удалось рассчитать позиции HSI');
      t=Math.min(end,t+dt);phase=0;
      if(slot===2&&rev%2===1){
        while(tracks.P23[phaseIndex+1]&&tracks.P23[phaseIndex+1].t<=t)phaseIndex++;
        if(tracks.P23[phaseIndex].v){
          const tick=Math.round(t);
          if(tick<duration)put(tick,'P23',0,0);if(tick+5000<duration)put(tick+5000,'P23',0,1);
        }
      }
      if(slot<116&&Math.round(t)<duration){
        const tick=Math.round(t);
        if(tick-previousEdge<MIN_EVENT)throw Error('HSI: слишком плотные события');
        level^=1;put(tick,'HSI',1,level);previousEdge=tick;
      }
      slot=(slot+1)%120;if(slot===0)rev++;
      if(t>=end-1e-8){t=end;z++;}
    }
    finish();events.sort((a,b)=>a[0]-b[0]||(a[0]===0&&a[1]==='BOARD'?-1:a[0]===0&&b[1]==='BOARD'?1:0));
    return events;
  }
  const csv=c=>scenario(c).map(r=>r.join(';')).join('\n')+'\n';
  const selected=['CD','4472','D2','457C','44D8','44DE','4114','4006','4643'];
  function trace(text){
    if(text.length>32000000)throw Error('Файл трассы слишком большой');
    let lines=text.replace(/^\uFEFF/,'').trimEnd().split(/\r?\n/);
    const h=lines.shift().split(';');
    if(new Set(h).size!==h.length||!h.includes('cycles')||!h.includes('pc_hex'))throw Error('Нужен trace.csv штатного VM');
    const ix=h.indexOf('cycles'),cols=selected.filter(s=>h.includes(s));
    if(!cols.length||!lines.length)throw Error('Нет поддерживаемых сырых каналов');
    const values=Object.fromEntries(cols.map(s=>[s,[]]));
    const stride=Math.max(1,Math.ceil(lines.length/1600));
    let last=-1;
    for(let i=0;i<lines.length;i++){
      const a=lines[i].split(';');
      if(a.length!==h.length||!/^\d+$/.test(a[ix]))throw Error('Повреждена строка трассы '+(i+2));
      const t=Number(a[ix]);
      if(!Number.isSafeInteger(t)||t<last)throw Error('Нарушен порядок тактов');
      last=t;
      for(const k of cols){
        const raw=a[h.indexOf(k)];
        if(!/^\d+$/.test(raw)||!Number.isSafeInteger(Number(raw)))throw Error('Некорректное сырое поле '+k);
        if(i%stride===0||i===lines.length-1)values[k].push([t,Number(raw)]);
      }
    }
    return {count:lines.length,stride,last,values};
  }
  return {model,csv,baseContract,trace};
})();
if(typeof module==='object'&&module.exports)module.exports=Bench;
