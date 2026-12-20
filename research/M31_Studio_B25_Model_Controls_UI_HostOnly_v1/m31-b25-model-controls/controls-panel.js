(function(root){
'use strict';
function mount(host,api=root.M31B25Controls,send){
 const doc=host.ownerDocument,q=k=>host.querySelector('[data-m="'+k+'"]'),put=(k,v)=>{q(k).textContent=v;};
 const num=t=>new Intl.NumberFormat('ru-RU').format(t);
 const pct=t=>(Number(t)/10).toLocaleString('ru-RU')+'%';
 let lastRun='';
 function dl(k,rows){const n=q(k);n.replaceChildren();for(const [text,value] of rows){
  const a=doc.createElement('dt'),b=doc.createElement('dd');a.textContent=text;b.textContent=String(value);n.append(a,b);
 }}
 function svg(k,a,text){const n=doc.createElementNS('http://www.w3.org/2000/svg',k);Object.entries(a).forEach(([p,v])=>n.setAttribute(p,v));if(text!==undefined)n.textContent=text;return n;}
 function axis(s){
  const plot=q('axis'),req=s.requested;plot.replaceChildren();if(!req)return;
  const left=70,right=670,start=req.target_tick,end=start+2000000,x=t=>left+(right-left)*(t-start)/(end-start);
  plot.append(svg('line',{x1:left,x2:right,y1:40,y2:40,class:'track'}));
  plot.append(svg('text',{x:left,y:76,class:'ticklabel'},num(start)),svg('text',{x:right,y:76,class:'ticklabel','text-anchor':'end'},num(end)));
  const mark=(tick,cls,y,label)=>{const n=svg('circle',{cx:x(tick),cy:y,r:4,class:cls});n.append(svg('title',{},label+' · '+num(tick)));plot.append(n);};
  mark(start,'mark-h',40,'Целевой такт');if(s.host)mark(s.host.scheduled_model_input_tick,'mark-h',53,'Шаг хоста');
  if(s.applied)mark(s.applied.tick,'mark-a',26,'Нативное APPLIED');if(s.frame)mark(s.frame.tick,'mark-f',18,'Нативный ответ');
 }
 function paint(s){
  const tag=s.binding?s.binding.run_id+'@'+s.binding.ui_epoch:'';
  if(tag!==lastRun){q('pedal_amp').value='0';q('brake_amp').value='0';lastRun=tag;}
  put('identity',s.binding?'Штатная B25 · модельный run '+s.binding.run_id:'Нет подтверждённого источника');
  for(const [key,label] of [['pedal','pedalLabel'],['brake','brakeLabel']]){
   q(key+'_amp').disabled=!s.canSend;q(key+'_send').disabled=!s.canSend;put(label,pct(q(key+'_amp').value||0));
  }
  put('status',s.notice||(s.binding?'Ожидается подтверждённая граница модели.':'Офлайн: команды и нативный вывод недоступны.'));
  const r=s.requested;
  dl('ticks',r?[['Запрошено на такт',num(r.target_tick)],['Хост подтвердил приём',s.staged?s.staged.state:'Ожидание'],
   ['Шаг модели хоста',s.host?num(s.host.scheduled_model_input_tick)+' (не APPLIED)':'Нет данных'],
   ['Нативное применение',s.applied?num(s.applied.tick):'UNKNOWN'],
   ['Такт нативного ответа',s.frame?num(s.frame.tick):'UNKNOWN']]:[]);
  dl('native',s.frame?[[s.frame.channel,s.frame.raw+' '+s.frame.encoding],['Такт запроса',num(s.frame.request_tick)],
   ['Такт ответа',num(s.frame.tick)],['Байты кадра',s.frame.frame_hex],['Строка свидетельства',s.frame.source_line],
   ['SHA-256 свидетельства',s.frame.evidence_sha256]]:[['Состояние','Нет свежего подтверждённого кадра']]);
  axis(s);
 }
 const m=api.create({send,render:paint});
 for(const [key,field,label] of [['pedal','pedal_permille','pedalLabel'],['brake','brake_permille','brakeLabel']]){
  q(key+'_amp').addEventListener('input',e=>put(label,pct(e.target.value)));
  q(key+'_send').addEventListener('click',()=>m.request(field,Number(q(key+'_amp').value)));
 }
 paint(m.state);return m;
}
if(typeof module==='object'&&module.exports)module.exports={mount};
else{root.M31B25ControlsPanel={mount};const h=document.getElementById('m31-model-controls');if(h)mount(h);}
})(globalThis);
