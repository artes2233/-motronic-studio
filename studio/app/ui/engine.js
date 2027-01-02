// Engine page: a schematic M50 seen from the intake side. Every value comes from the running session.
const engineView=(()=>{
  const NS='http://www.w3.org/2000/svg',svg=document.getElementById('m50')
  const S=(t,a={},...k)=>{const e=document.createElementNS(NS,t);for(const n in a)e.setAttribute(n,a[n]);e.append(...k);return e}
  const X=i=>375+i*86,car=()=>state.source==='car'||state.source==='replay',volts=i=>{const a=state.frame?.adc;return a?.[i]>=0?a[i]*5/1023:null},ms=()=>block.proto.tele==='ms40',ti=f=>f.fuelWord/(mass()?1000:500),T=n=>{const v=liveVar(mass()?n==='D4'?'ECT':'IAT':n);return v===null?null:ms()?ntc(v):v*.75-48},load=f=>mass()?n(f.loadMs,0,'мг на ход'):n(f.loadMs,2,'мс'),O2v=()=>{if(car())return typeof state.frame?.lambdaVolt==='number'?state.frame.lambdaVolt:null;const v=volts(2);return v===null?null:ms41()?1-v/5:ms()?v/5:v/4},
    mode=()=>ms41()?(t=>t('Топливо: добавка на полном газу')?'полный газ':t('Угол зажигания: холостой ход')?'холостой ход':'обычная езда')(t=>{const m=maps.find(m=>m.title===t);return!!m&&using(m)}):ms()?(b=>b>>2&1?'полный газ':ram(0x1000E)===0?'закрыт':'обычная езда')(ram(block.id==='ms40_1'?0xB8:0xB6)):ram(0xB6)&2?'холостой ход':ram(0xB6)&1?'полный газ':'обычная езда'
  const n=(v,d,u)=>typeof v==='number'&&Number.isFinite(v)?v.toFixed(d)+' '+u:'—',run=()=>state.frame?.rpm>300,F=()=>state.frame
  const O2=v=>v>.55?'богато':v<.35?'бедно':'граница'
  // id: name, chip position, leader points, live value, meaning, rows, tables, fault key
  const P={
    maf:{t:'ДМРВ',at:[14,12],to:[[92,64],[92,262]],v:f=>n(f.airGs*3.6*(car()?1:state.bench.maf||1),0,'кг/ч'),d:'Измеряет массу воздуха на впуске. По ней ЭБУ считает нагрузку, топливо и угол зажигания.',
      r:f=>[['Сигнал датчика',ms()?'в другом чипе':f.adc?.[0]>0?n(m31()?mafVolt(f.adc[0]/4):f.adc[0]*5/1023,2,'В'):broken('maf')?'нет':'—'],['Воздуха в двигатель',n(f.airGs*3.6,0,'кг/ч')],['Нагрузка в ЭБУ',load(f)]],m:[100,33,74]},
    tps:{t:'Датчик дросселя',at:[342,12],to:[[356,64],[308,118],[308,264]],v:f=>n(f.tps,0,'%'),d:'Показывает, насколько открыт дроссель. По нему ЭБУ узнаёт холостой ход, полный газ и резкое нажатие.',
      r:f=>[...volts(1)===null?[]:[['Сигнал',n(volts(1),2,'В')]],['Дроссель открыт',n(f.tps,0,'%')],['ЭБУ считает',mode()]],m:[34,36,85,43]},
    cam:{t:'Датчик распредвала',at:[178,12],to:[[262,64],[268,200]],v:()=>broken('cam')?'нет сигнала':run()&&!car()?'есть сигнал':'—',d:'Один импульс на два оборота коленвала. По нему ЭБУ различает такты и впрыскивает в нужный цилиндр.',r:()=>[['Импульсов в секунду',run()&&!car()&&!broken('cam')?n(F().rpm/120,1,''):'0']],m:[63,64]},
    coils:{t:'Катушки, 6 шт.',at:[506,12],to:[[582,64],[547,150]],v:f=>run()?n(f.ign,1,'°'):'—',d:'У каждой свечи своя катушка. ЭБУ заряжает её заранее и разряжает в момент искры.',
      r:f=>[['Угол до ВМТ',run()?n(f.ign,1,'°'):'—'],['Время заряда',run()&&f.dwellRaw?n(f.dwellRaw*125/f.rpm,1,'мс'):'—']],m:[58,57,55,62]},
    inj:{t:'Форсунки, 6 шт.',at:[670,12],to:[[676,64],[676,238]],v:f=>!run()?'—':f.cut?'закрыты':f.fuelWord?n(ti(f),2,'мс'):'—',d:'ЭБУ открывает каждую форсунку один раз за цикл на время, которое задают топливные карты.',
      r:f=>[['Время впрыска',!run()?'—':f.cut?'топливо выключено':f.fuelWord?n(ti(f),2,'мс'):'—'],['Занято цикла',!run()||f.cut||!f.fuelWord||!(f.rpm>300)?'—':n(ti(f)*f.rpm/1200,0,'%')],...car()?[]:[['Производительность',Math.round(state.bench.injectors*100)+'% штатной']],['Смесь по факту',run()&&f.wide<25?n(f.wide,1,'AFR'):'—']],m:[27,26,102,9],k:'injector',kt:'Отключить форсунку одного цилиндра'},
    ecu:{get t(){return'ЭБУ '+block.title.replace(/^0 261 20\d /,'').replace(/^Siemens /,'')},at:[904,12],w:182,to:[[995,64],[995,112]],v:f=>n(f.vbat,1,'В'),get d(){return car()?state.car?.armed?'Блок в машине. Вы разрешили менять его работу до выключения зажигания. Чип не меняется.':'Блок в машине. Программа только читает его, правки туда не идут.':'Здесь работает настоящая прошивка этого блока. Все решения на рисунке приняла она.'},
      r:f=>[['Напряжение',n(f.vbat,1,'В')],['Обороты в ЭБУ',n(f.ecuRpm,0,'об/мин')],['Нагрузка в ЭБУ',load(f)],['Режим',f.start?'пуск':f.cut?'топливо выключено':run()?'работа':'ждёт']],m:[101]},
    purge:{t:'Вентиляция бака',at:[14,452],to:[[92,452],[112,404]],v:f=>run()&&!ms()&&!car()?n(f.purgeRaw/2.55,0,'%'):'—',d:'Подаёт в двигатель пары бензина из угольного фильтра. Модель двигателя эти пары не учитывает.',r:f=>[['Команда ЭБУ',ms()?'на этом стенде не показана':run()&&!car()?n(f.purgeRaw/2.55,0,'%'):'—']],m:[93]},
    crank:{t:'Датчик коленвала',at:[14,588],to:[[150,588],[232,522]],v:f=>broken('crank')?'нет сигнала':n(f.rpm,0,'об/мин'),d:'Читает диск со 58 зубьями и пропуском двух. Без него ЭБУ не знает оборотов, и двигатель глохнет.',
      r:f=>[['Зубьев в секунду',n(broken('crank')?0:f.rpm/60*58,0,'')],['Обороты в ЭБУ',n(f.ecuRpm,0,'об/мин')]],m:[101]},
    iac:{t:'Клапан ХХ',at:[178,588],to:[[262,588],[262,398]],v:f=>run()&&(!car()||f.idleValve)?n(f.idleValve,0,'%'):'—',d:'Пропускает воздух мимо закрытого дросселя. Им ЭБУ держит холостые обороты.',
      r:f=>[['Открыт',run()?n(f.idleValve,0,'%'):'—'],['ЭБУ держит обороты',f.idleTarget&&run()?n(f.idleTarget,0,'об/мин'):'—']],m:[91,79,85]},
    ect:{t:'Датчик ОЖ',at:[342,588],to:[[418,588],[418,330]],v:f=>n(T('D4'),0,'°C'),d:'Температура двигателя. От неё зависят пуск, прогрев, холостые обороты и угол.',
      r:f=>[...volts(4)===null?[]:[['Сигнал',n(volts(4),2,'В')]],['ЭБУ считает',n(T('D4'),0,'°C')],...car()?[]:[['На самом деле',n(f.ect,0,'°C')]]],m:[28,22,15,91]},
    iat:{t:'Датчик воздуха',at:[506,588],to:[[590,588],[590,312]],v:f=>n(T('D0'),0,'°C'),d:'Температура воздуха во впускном коллекторе. Холодный воздух плотнее, и топлива нужно больше.',
      r:f=>[...volts(3)===null?[]:[['Сигнал',n(volts(3),2,'В')]],['ЭБУ считает',n(T('D0'),0,'°C')],...car()?[]:[['На самом деле',n(f.iat,0,'°C')]]],m:[14,59]},
    lambda:{t:'Лямбда-зонд',at:[744,588],to:[[840,588],[918,520]],get off(){return block.id==='ms40_1'&&((cal[0xCDA6-calStart]&0x1C)===4||cal[0xCE80-calStart]>=240)},v:()=>broken('lambda')?'отключён':run()&&O2v()!==null?O2(O2v())+(mass()?'':' '+O2v().toFixed(2)+' В'):'—',get d(){return this.off?'Сообщает, богатая смесь или бедная. В этой прошивке зонд отключён настройкой: ЭБУ его не слушает и топливо по нему не поправляет.':'Сообщает, богатая смесь или бедная. По нему ЭБУ сам поправляет топливо на холостом ходу и в обычной езде.'},
      r:f=>[['Сигнал',n(mass()?volts(2):O2v(),2,'В')],...ms41()?[['На этом датчике','4,5 В бедно, 0,4 В богато']]:ms()?[]:[['Граница богато/бедно','0.46 В']],['Смесь по факту',run()&&f.wide<25?n(f.wide,1,'AFR'):'—']],m:[74,70,223]},
    pump:{t:'Бензонасос',at:[924,588],w:162,to:[],v:f=>car()?'—':f.rpm>0||f.cranking?'качает':'стоит',d:'Отдельного выхода насоса стенд пока не показывает: состояние выведено из вращения двигателя.',r:()=>[],m:[]}
  }
  // The numbers are those of M3.1. Other programs carry the same tables under other numbers, sometimes one with VANOS and one without: found by the name.
  const NAME={100:'Характеристика ДМРВ',33:'Нагрузка по дросселю',74:'Лямбда: нагрузка, выше которой регулирование',36:'Разгон: добавка топлива',85:'Клапан ХХ: придержать',58:'Угол зажигания: обычная езда',57:'Угол зажигания: полный газ',55:'Угол зажигания: холостой ход',62:'Время накопления катушек',27:'Топливо: обычная езда',26:'Топливо: полный газ',102:'Константа форсунок',9:'Время открытия форсунок',101:'Отсечка по оборотам',93:'Вентиляция бака: открытие клапана',91:'Обороты ХХ',79:'Клапан ХХ: открытие',28:'Пуск: доза топлива',22:'После пуска: добавка топлива',15:'Прогрев: добавка топлива',14:'Топливо: поправка на температуру воздуха',59:'Защита от детонации: насколько',70:'Лямбда: плавный шаг'}
  const NAME40={33:'Если отказал ДМРВ',34:'Если отказал датчик дросселя',58:'Угол зажигания',62:'Число по напряжению',27:'Топливо: время впрыска',26:'Обогащение на полном газу',102:'Константа форсунок',9:'Задержка форсунки',101:'Отсечка по оборотам',91:'Обороты холостого хода',79:'Клапан холостого хода: открытие',28:'Пуск: время впрыска',14:'Плотность воздуха',59:'Угол: поправка на температуру воздуха'}
  const NAME41={100:'Характеристика ДМРВ',58:'Угол зажигания: обычная езда',55:'Угол зажигания: холостой ход',62:'Накопление катушки от напряжения',27:'Топливо: время впрыска',26:'Топливо: добавка на полном газу',9:'Задержка форсунки от напряжения',101:'Отсечка по оборотам',91:'Холостой ход: обороты',79:'Клапан ХХ: открытие по температуре',28:'Пуск: время впрыска',22:'После пуска: обогащение',15:'Прогрев: добавка топлива по температуре',59:'Угол зажигания: поправка от температуры',74:'Лямбда: с какой температуры на ходу',70:'Лямбда: настройка'}
  const linked=l=>ms41()?[...new Set(l.flatMap(i=>NAME41[i]?maps.filter(m=>m.title===NAME41[i]).slice(0,1):[]))]:ms()?l.flatMap(i=>NAME40[i]?maps.filter(m=>m.title.startsWith(NAME40[i])).slice(0,i===91?1:2):[]):m31()?l.map(i=>maps.find(m=>m.id===i)).filter(Boolean):l.flatMap(i=>NAME[i]?maps.filter(m=>m.title.startsWith(NAME[i])).slice(0,2):[])
  const FAULT={maf:1,tps:1,cam:1,crank:1,ect:1,iat:1,lambda:1},broken=k=>!car()&&state.bench?.broken.includes(k)
  let sel='maf',phase=0,last=0,raf=0
  // ---- drawing
  const g={},fire=[],pist=[],rod=[],inj=[],coil=[]
  const rect=(x,y,w,h,c,r=4)=>S('rect',{x,y,width:w,height:h,rx:r,class:c}),path=(d,c)=>S('path',{d,class:c})
  function draw(){
    const a=[]
    a.push(path('M820 400 C905 400 888 505 965 512 L1092 512','pipeOut'),path('M820 400 C905 400 888 505 965 512 L1092 512','pipeIn'))
    a.push(path('M868 322 L950 344 L950 476 L868 500 Z','metal2'),rect(950,384,40,52,'metal2'))                                 // gearbox
    a.push(path('M300 494 H872 V540 H560 L540 572 H330 L300 540 Z','metal2'))                                                     // sump
    a.push(rect(300,322,572,176,'metal'),rect(296,232,576,94,'metal3'))                                                            // block, head
    a.push(path('M320 236 V186 Q320 168 338 168 H848 Q866 168 866 186 V236 Z','cover'),rect(345,178,496,26,'cover2',6))            // valve cover
    a.push(path('M300 214 H262 Q252 214 252 224 V506 Q252 516 262 516 H300 Z','metal3'))                                           // timing cover
    a.push(rect(190,238,9,216,'fan',4),rect(199,334,53,24,'metal2'),rect(226,306,18,80,'belt',4))                                  // fan
    g.wheel=S('g',{});for(let i=0;i<9;i++)g.wheel.append(S('rect',{x:212,width:20,height:5,class:'tooth'}));a.push(rect(210,404,24,108,'pulley',4),g.wheel,rect(234,430,20,56,'metal2',2))
    for(let i=0;i<6;i++){const x=X(i)
      a.push(rect(x-29,336,58,146,'bore',5));fire[i]=rect(x-27,338,54,36,'fire',5);rod[i]=S('line',{class:'rod'});pist[i]=S('g',{},rect(x-27,0,54,30,'piston',4),S('line',{x1:x-27,x2:x+27,y1:8,y2:8,class:'ring'}));a.push(fire[i],rod[i],pist[i],S('text',{x,y:478,class:'cylNo'},String(i+1)))
      coil[i]=rect(x-20,146,40,40,'coil',5);a.push(coil[i],S('line',{x1:x,x2:x,y1:186,y2:204,class:'lead'}))}
    a.push(rect(340,240,505,9,'rail'))
    for(let i=0;i<6;i++){const x=X(i);inj[i]=rect(x-7,247,14,24,'inj',3);a.push(path(`M${x-17} 268 h34 v30 h-34 Z`,'metal2'),inj[i])}
    a.push(rect(336,280,520,40,'plenum',18))                                                                                       // plenum, boot, MAF, air box
    a.push(path('M126 270 C180 262 214 268 292 272 L292 316 C214 324 180 318 126 312 Z','boot'));for(let x=150;x<280;x+=18)a.push(S('line',{x1:x,x2:x,y1:268,y2:316,class:'rib'}))
    a.push(rect(8,226,50,130,'cover',6),rect(56,264,72,54,'metal2',5),S('ellipse',{cx:92,cy:291,rx:9,ry:21,class:'bore'}),S('line',{x1:92,x2:92,y1:276,y2:306,class:'wire'}))
    a.push(rect(290,262,48,64,'metal',5),S('circle',{cx:314,cy:294,r:21,class:'bore'}));g.flap=S('line',{x1:314,x2:314,y1:275,y2:313,class:'flap'});a.push(g.flap)
    a.push(path('M232 318 V372 H246','hose'),path('M284 372 H356 V318','hose'),rect(242,352,44,44,'metal2',8));g.iac=S('rect',{x:248,width:32,rx:3,class:'level'});a.push(rect(248,358,32,32,'bore',3),g.iac)
    a.push(path('M130 388 H166 V316','hose thin'),rect(96,372,34,32,'cover',6))                                                   // purge valve
    a.push(rect(256,192,24,22,'sensor'),rect(410,314,16,20,'sensor'),rect(582,304,16,20,'sensor'),rect(222,512,22,18,'sensor'),S('g',{transform:'rotate(38 918 512)'},rect(908,496,20,30,'sensor')))
    a.push(rect(918,112,154,92,'metal',6),rect(930,124,130,40,'cover2',4),S('text',{x:995,y:150,class:'plate',id:'plate'},'M3.1'),path('M995 204 C995 262 940 250 872 262','harness'))
    for(const k in P){const p=P[k],w=p.w||156,[x,y]=p.at;if(p.to.length)a.push(S('polyline',{points:p.to.map(q=>q.join()).join(' '),class:'lead2'}),S('circle',{cx:p.to[p.to.length-1][0],cy:p.to[p.to.length-1][1],r:4,class:'dot'}))
      const val=S('text',{x:x+10,y:y+42,class:'val'},'—'),c=S('g',{class:'chip',tabindex:0,role:'button','data-k':k},S('rect',{x,y,width:w,height:52,rx:6}),S('text',{x:x+10,y:y+19,class:'name'},p.t),val);p.el=c;p.val=val
      c.onclick=()=>{sel=k;update()};c.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();sel=k;update()}};a.push(c)}
    svg.replaceChildren(...a);pose(false)
  }
  // Crank angle of each cylinder in firing order 1-5-3-6-2-4, 120 degrees apart over a 720 degree cycle.
  const ORDER=[0,4,2,5,1,3],offset=ORDER.reduce((o,c,i)=>(o[c]=i*120,o),[])
  function pose(live){
    const f=F()
    for(let i=0;i<6;i++){const a=((phase-offset[i])%720+720)%720,y=374+(1-Math.cos(a*Math.PI/180))/2*62,burn=live&&!f.cut&&a<70
      pist[i].setAttribute('transform',`translate(0 ${y})`);for(const[k,v]of[['x1',X(i)],['y1',y+28],['x2',X(i)+Math.sin(a*Math.PI/180)*13],['y2',482]])rod[i].setAttribute(k,v)
      fire[i].setAttribute('height',Math.max(4,y-338));fire[i].style.opacity=burn?1-a/80:0
      coil[i].classList.toggle('on',live&&(a>690||a<14));inj[i].classList.toggle('on',live&&!f.cut&&a>300&&a<300+Math.min(200,20+(mass()?f.loadMs/63:f.loadMs)*22))}
    for(const[i,t]of[...g.wheel.children].entries())t.setAttribute('y',407+((i*12+phase*.3)%102))
  }
  function tick(now){raf=0;if($('engine').hidden||m43Block())return;const f=F(),dt=Math.min(.05,(now-last)/1000);last=now;if(run()&&!state.paused&&!matchMedia('(prefers-reduced-motion: reduce)').matches){phase=(phase+f.rpm*6*dt/20)%72000;pose(true)}else pose(false);raf=requestAnimationFrame(tick)}
  // ---- live values and the card of the chosen part
  let shown=''
  // M43 deliberately has no inherited M50 piston animation or inferred sensor states.
  // The one session frame that feeds the other panels is also used here. No second worker or polling transport.
  let m43Box, m43Rows, m43Status, m43Title, m43Note
  function m43Update(){
    if(!m43Box){
      m43Title=el('h2',{})
      m43Status=el('p',{id:'m43Status'})
      m43Note=el('p',{id:'m43Note',className:'muted'})
      const table=el('table',{id:'m43Rows'});table.style.borderCollapse='collapse';table.style.width='100%'
      m43Rows={}
      for(const [key,label] of [
        ['run','Сеанс'],['t','Время виртуального прогона'],['ecuRpm','Обороты ЭБУ'],['rpm','Обороты модели'],
        ['load','Нагрузка ЭБУ (число ЭБУ)'],['reset','Перезапуски виртуального ЭБУ'],
        ['tps','Дроссель модели'],['ect','ОЖ модели'],['afr','AFR модели'],['torque','Момент модели'],
        ['diag','Штатная диагностика'],['tune','Автонастройка'],['car','Связь с машиной']
      ]){
        const value=el('td',{id:'m43-'+key,textContent:'—'});value.style.padding='8px';value.style.textAlign='right';value.style.borderBottom='1px solid var(--line)'
        const name=el('th',{scope:'row',textContent:label});name.style.padding='8px';name.style.textAlign='left';name.style.fontWeight='normal';name.style.borderBottom='1px solid var(--line)'
        table.append(el('tr',{},name,value));m43Rows[key]=value
      }
      m43Box=el('section',{id:'m43Session',ariaLabel:'Единый сеанс M43'},m43Title,m43Status,m43Note,table)
      m43Box.setAttribute('aria-label','Единый сеанс M43')
      Object.assign(m43Box.style,{gridArea:'1 / 1 / -1 / -1',overflow:'auto',padding:'12px',minWidth:'0'})
      $('engine').append(m43Box)
    }
    const b=state.file.block,f=m43Frame(),put=(node,v)=>{if(node.textContent!==v)node.textContent=v}
    put(m43Title,'M43 — '+b.title)
    const status=f?(state.paused?'PAUSED':'LIVE'):'UNAVAILABLE'
    m43Box.dataset.status=status
    m43Box.dataset.run=f?state.run:''
    m43Box.dataset.seq=f?String(state.seq):''
    put(m43Status,f?status+' · виртуальный ЭБУ и модель, один кадр':'UNAVAILABLE · свежего кадра действующего ЭБУ нет')
    m43Status.className=f?'good':'warnText'
    put(m43Note,!b.bench?'Для этого образа доступны карты файла. Исполнение двигателя и поток данных ещё не подтверждены. CPU-only проверка не является запуском двигателя.':f?'Обороты ЭБУ и состояние модели приведены раздельно. Показания модели не являются измерениями автомобиля.':state.source==='replay'?'Открыта запись. Архивные кадры не считаются текущим сеансом.':'Включите виртуальный двигатель. Прочерк означает, что значение сейчас не получено.')
    const value=(x,d=0,u='')=>Number.isFinite(x)?x.toFixed(d)+(u?' '+u:''):'—'
    const v={run:f?state.run:'—',t:f?value(f.t,2,'с'):'—',ecuRpm:f?value(f.ecuRpm,0,'об/мин'):'—',rpm:f?value(f.rpm,0,'об/мин'):'—',
      load:f?value(f.loadMs):'—',reset:f?value(f.resets):'—',tps:f?value(f.tps,0,'%'):'—',ect:f?value(f.ect,1,'°C'):'—',
      afr:f&&f.rpm>300&&f.wide<25?value(f.wide,2):'—',torque:f?value(f.net,1,'Н·м'):'—',
      diag:b.diag?'Доступна в профиле':'UNAVAILABLE',tune:b.tune?'Доступна в профиле':'UNAVAILABLE',car:b.carBauds.length?'Доступна в профиле':'UNAVAILABLE'}
    for(const k in v)put(m43Rows[k],v[k])
  }
  function update(){
    const m43=m43Block()
    svg.parentElement.hidden=$('engine').querySelector('.hint').hidden=$('part').hidden=m43
    if(m43Box)m43Box.hidden=!m43
    if(m43){shown='';m43Update();return}
    const pl=$('plate');if(pl)pl.textContent=(m31()?'M3.1 · ':'')+block.id.slice(0,4).toUpperCase();
    if(!pist.length)draw();if(!raf){last=performance.now();raf=requestAnimationFrame(tick)}
    const f=F(),chips=svg.querySelectorAll('.chip');$('mayBreak').hidden=car();$('slowNote').textContent=(car()?'Показания с вашей машины. Прочерк: этого ЭБУ по проводу не сообщает. ':'')+(run()?'Движение замедлено в 20 раз.':'')
    for(const c of chips){const k=c.dataset.k,p=P[k],bad=broken(p.k||k);p.val.textContent=f?bad&&FAULT[k]&&!/нет сигнала|отключён/.test(p.v(f))?p.v(f)+' (обрыв)':p.v(f):'—';c.classList.toggle('bad',!!bad);c.classList.toggle('cur',k===sel);c.setAttribute('aria-pressed',k===sel);c.setAttribute('aria-label',p.t+': '+p.val.textContent)}
    g.flap.setAttribute('transform',`rotate(${(f?f.tps:0)*.85} 314 294)`);const h=f&&run()?f.idleValve*.32:0;g.iac.setAttribute('height',h);g.iac.setAttribute('y',390-h)
    const p=P[sel],key=p.k||sel,bad=broken(key),can=!car()&&(FAULT[sel]||p.k),id=sel+bad+car()
    if(shown!==block.id+id){shown=block.id+id
      const b=el('button',{id:'partToggle',textContent:bad?'Подключить обратно':p.kt||'Отключить датчик',className:bad?'primary':''});b.onclick=act(async()=>{await bench(key,broken(key)?0:1);update()})
      $('part').replaceChildren(el('h2',{textContent:p.t}),el('p',{className:'muted',textContent:p.d}),el('table',{id:'partRows'}),...(can?[b]:[]),...(bad?[el('p',{className:'muted',textContent:'ЭБУ работает по запасным значениям. '+(state.file.block.diag?'Код ошибки можно прочитать в разделе «Диагностика».':'')})]:[]),...(p.m.length?[el('div',{className:'partMaps'},el('span',{className:'muted',textContent:'Связанные карты'}),...linked(p.m).map(m=>el('button',{className:'link',textContent:m.title,onclick:()=>{pick(m);go('tune')}})))]:[]))}
    $('partRows').replaceChildren(...(f?p.r(f):p.r&&[]).map(([a,b])=>el('tr',{},el('td',{textContent:a}),el('td',{textContent:b}))))
  }
  return{update,parts:P,select:k=>{sel=k;update()}}
})()
