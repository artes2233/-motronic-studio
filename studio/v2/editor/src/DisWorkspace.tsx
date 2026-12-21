import React,{useEffect,useRef,useState} from 'react'
import type {DisKind as Kind,DisJobDiscovery as Job,DisJobResult as Result,DisJobsViewProps as DisWorkspaceProps} from './dme31Jobs'
export type {DisJobsViewProps as DisWorkspaceProps} from './dme31Jobs'

const steps=[
 {title:'Идентификация',hint:'Сверьте профиль и идентификацию блока.',ids:[6,2,1,33]},
 {title:'Короткий тест',hint:'Проверьте доступность блока и соберите результаты одного сеанса.',ids:[]},
 {title:'Память ошибок',hint:'Отличайте полученные ошибки от неподтверждённого ответа.',ids:[7,8]},
 {title:'Параметры',hint:'Выберите измеряемую величину, затем запросите показание.',ids:[22,23,24,18,19,20,21,25,26,27,34,3,4,5]},
 {title:'План проверок',hint:'Перейдите к проверкам по результатам текущего короткого теста.',ids:[]},
 {title:'Сервис',hint:'Проверьте источник операции перед её выполнением.',ids:[9,10,11,12,13,14,15,16,17,28,29,30,31,32]}
]
const codes=['INITIALISIERUNG','INFO','RAM_LESEN','ROM_LESEN','ADC_LESEN','IDENT','FS_LESEN','FS_LOESCHEN','STEUERN_EV_1','STEUERN_EV_2','STEUERN_EV_3','STEUERN_EV_4','STEUERN_EV_5','STEUERN_EV_6','STEUERN_TEV','STEUERN_LL_STELLER','STEUERN_LSH','STATUS_LMM_VOLT','STATUS_DKP_VOLT','STATUS_ZUENDWINKEL','STATUS_L_SONDE','STATUS_MOTORDREHZAHL','STATUS_MOTORTEMPERATUR','STATUS_AN_LUFTTEMPERATUR','STATUS_UBATT','STATUS_GESCHWINDIGKEIT','STATUS_DIGITAL','UPROG_EIN','UPROG_AUS','CO_ABGLEICH_LESEN','CO_ABGLEICH_VERSTELLEN','CO_ABGLEICH_PROGRAMMIEREN','DIAGNOSE_ENDE','STATUS_LAST']
const names=['Начать сеанс','Сведения о профиле','Чтение ОЗУ','Чтение ПЗУ','Общие входы АЦП','Идентификация блока','Прочитать память ошибок','Очистить память ошибок','Форсунка 1','Форсунка 2','Форсунка 3','Форсунка 4','Форсунка 5','Форсунка 6','Клапан вентиляции бака','Регулятор холостого хода','Подогрев лямбда-зонда','ДМРВ','Датчик дросселя','Угол зажигания','Лямбда-зонд','Обороты двигателя','Температура двигателя','Температура впуска','Напряжение питания','Скорость автомобиля','Цифровые входы','UPROG: включение','UPROG: выключение','Прочитать CO','Регулировка CO','Программирование CO','Завершить сеанс','Диагностическая нагрузка']
const kindLabel:Record<Kind,string>={NATIVE_VM:'Штатный интерфейс VM',SIMULATED:'Учебная модель',METADATA:'Описание профиля',
 LIFECYCLE:'Управление сеансом',MODEL:'Расчёт модели двигателя',ARCHIVE:'Архивный результат',BLOCKED:'Недоступно'}
const num=(id:string)=>/^\d{1,2}$/.test(id)?Number(id):codes.indexOf(id)+1
const trainingTitles:Record<number,string>={3:'Учебный снимок ОЗУ',4:'Учебный маркер ПЗУ',5:'Учебные каналы АЦП',
 26:'Архив счётчика P22',27:'Цифровые состояния модели',28:'Открыть учебный допуск',29:'Закрыть учебный допуск',
 30:'Прочитать учебное CO',31:'Черновик учебного CO',32:'Сохранить учебное CO'}
const title=(j:Job)=>trainingTitles[num(j.id)]||names[num(j.id)-1]||j.label
const canon=(id:string)=>num(id)>0?'D'+num(id):id
const same=(a:string,b:string)=>canon(a)===canon(b)
const statusLabel:Record<Result['status'],string>={OK:'Выполнено',READ:'Получены данные',VERIFIED_EMPTY:'Память проверена: ошибок нет',UNAVAILABLE:'Нет подтверждённого ответа',BLOCKED:'Операция недоступна'}
export default function DisWorkspace({jobs,result,busyJobId,onExecute,tools={}}:DisWorkspaceProps){
 const [step,setStep]=useState(0),[selected,select]=useState(''),[search,setSearch]=useState('')
 const training=tools.training
 const searchText=search.trim().toLocaleLowerCase('ru'),all=Boolean(searchText)
 const idList=steps[step].ids
 const list=all?jobs.filter(j=>(j.id+' '+(codes[num(j.id)-1]||'')+' '+title(j)+' '+j.label).toLocaleLowerCase('ru').includes(searchText)):idList.map(i=>jobs.find(j=>num(j.id)===i)).filter((j):j is Job=>Boolean(j))
 const job=list.find(j=>same(j.id,selected))||list[0]
 const normal=job&&result&&same(job.id,result.jobId)&&job.kind===result.kind&&(job.kind==='LIFECYCLE'||job.kind==='SIMULATED'||job.available||result.status==='BLOCKED'||result.status==='UNAVAILABLE')&&(job.kind!=='NATIVE_VM'||(tools.connected===true&&!training?.active))&&(job.kind!=='SIMULATED'||training?.active===true)&&(!busyJobId)?result:null
 const resultBox=useRef<HTMLDivElement>(null)
 const nativeProof=normal?.kind==='NATIVE_VM'&&(normal.status==='READ'||normal.status==='VERIFIED_EMPTY'||normal.status==='OK')&&!!normal.run&&(num(normal.jobId)===6||!!normal.epoch)&&(normal.status!=='VERIFIED_EMPTY'||num(normal.jobId)===7)
 const missingProof=normal?.kind==='NATIVE_VM'&&(normal.status==='READ'||normal.status==='VERIFIED_EMPTY'||normal.status==='OK')&&!nativeProof
 const hasOutput=!!normal&&!missingProof&&normal.status!=='UNAVAILABLE'&&normal.status!=='BLOCKED'
 useEffect(()=>{if(resultBox.current)resultBox.current.scrollTop=0},[job?.id,normal])
 function changeStep(i:number){setStep(i);select('');setSearch('')}
 function details(action?:()=>void){if(!action)return;action();const box=resultBox.current?.closest('section[aria-label="Сеанс диагностики"]')||station.current?.parentElement?.closest('section[aria-label="Сеанс диагностики"]');box?.querySelector('.disWork')?.scrollIntoView({block:'nearest'})}
 const station=useRef<HTMLElement>(null)
 const action=job?.kind==='METADATA'?'Показать описание':job?.kind==='NATIVE_VM'?(num(job.id)===34?'Дождаться ответа VM':'Запросить у VM'):
  job?.kind==='SIMULATED'?'Выполнить на модели':job?.kind==='MODEL'?'Показать снимок модели':job?.kind==='ARCHIVE'?'Открыть архивный пример':'Выполнить'
 return <section className="disStation" ref={station} aria-label="Рабочее место диагностики">
  <header className="disStationHead"><div><span className="disKicker">MOTRONIC STUDIO / ДИАГНОСТИКА</span><h2>Проверка блока DME</h2></div><span className="disSessionTag">{training?.active?'Учебный стенд':tools.connected?'Сеанс VM':'Сеанс VM не активен'}</span></header>
  <div className="disProfile"><strong>Bosch 405</strong><span>Профиль: M50B25 · DME 3.1 · SW 7951</span><span>Один виртуальный блок · не автомобиль</span></div>
  <div className="disStationBody"><nav aria-label="Этапы диагностики"><h3>Ход проверки</h3>{steps.map((s,i)=><button key={s.title} type="button" className="disStep" aria-current={!all&&i===step?'step':undefined} onClick={()=>changeStep(i)}><span>{String(i+1).padStart(2,'0')}</span>{s.title}</button>)}</nav>
  <div className="disWorkPane"><div className="disPageTitle"><div><span className="disKicker">{all?'ПОИСК ПО КАТАЛОГУ':'ЭТАП '+(step+1)+' / '+steps.length}</span><h3>{all?'Результаты поиска':steps[step].title}</h3></div><label>Найти функцию<input type="search" aria-label="Поиск по всем функциям" placeholder="Название или код" value={search} onChange={e=>{setSearch(e.target.value);select('')}}/></label></div>
  <p className="disIntro">{all?'Найдено: '+list.length+' из '+jobs.length:steps[step].hint}</p>
  {(all||idList.length>0)?<div className="disSelectDetail"><div className="disSelectList" role="group" aria-label="Выбор функции">{list.map(j=><button key={j.id} type="button" data-dis-job={j.id} data-dis-kind={j.kind} className="disJob" aria-pressed={j.id===job?.id} onClick={()=>select(j.id)}><span className="disNum">{String(num(j.id)||'—').padStart(2,'0')}</span><span>{title(j)}<small>{kindLabel[j.kind]}</small></span><span className="disCircle" data-available={j.available} aria-label={j.available?'Доступно':'Недоступно'} /></button>)}{!list.length&&<p>{all?'Совпадений нет.':'Контроллер не передал функции для этого этапа.'}</p>}</div>
   <div className="disCard" aria-label="Сведения и результат функции">{job?<><div className="disCardTop"><span className="disKicker">ВЫБРАННАЯ ФУНКЦИЯ</span><code>{codes[num(job.id)-1]||job.id}</code></div><h4>{title(job)}</h4><p>{job.label}</p><dl><dt>Источник</dt><dd>{kindLabel[job.kind]}{job.source&&<> · {job.source}</>}</dd><dt>Доступность</dt><dd>{job.available?'Доступно':'Недоступно'}{job.reason&&<> · {job.reason}</>}</dd></dl>
    {num(job.id)===31&&training?.active&&training.coInput&&<label className="disCoInput">Условное CO (учебное)
     <input inputMode="numeric" maxLength={3} value={training.coInput.value} onChange={e=>training.coInput?.onChange(e.target.value)}/>
    </label>}
    <button type="button" className="disRun" disabled={!job.available||job.kind==='BLOCKED'||busyJobId!==null} onClick={()=>{if(job.available&&job.kind!=='BLOCKED'&&busyJobId===null)onExecute(job.id)}}>{busyJobId&&same(busyJobId,job.id)?'Выполняется…':action}</button>
    {num(job.id)===34&&<section className="disReceipt" aria-label="Отдельно: нагрузка модели">
      <span className="disKicker">МОДЕЛЬ ДВИГАТЕЛЯ · НЕ ОТВЕТ ЭБУ</span>
      {tools.modelLoad?.status==='OK'?<dl>{tools.modelLoad.rows.map((r,i)=><React.Fragment key={i}><dt>{r.label}</dt><dd>{r.value}</dd></React.Fragment>)}</dl>:
       <p>Нет свежего кадра нагрузки модели.</p>}
     </section>}
    {!all&&step===2&&tools.onFaults&&<button type="button" className="disSee" onClick={()=>details(tools.onFaults)}>К записям сеанса ↓</button>}{!all&&step===3&&tools.onValues&&<button type="button" className="disSee" onClick={()=>details(tools.onValues)}>Сводка параметров ↓</button>}
    <div className="disReceipt" role="status" aria-label="Результат операции DME31" data-job-result={normal?.jobId} data-dis-kind={normal?.kind} data-dis-status={missingProof?'UNAVAILABLE':normal?.status} ref={resultBox}><span className="disKicker">РЕЗУЛЬТАТ</span>{normal?<><strong>{missingProof?'Источник ответа не подтверждён':statusLabel[normal.status]}</strong>{nativeProof&&<span className="disProof">Ответ виртуального ЭБУ · {normal.run}{normal.epoch&&<> / {normal.epoch}</>}</span>}{normal.kind==='SIMULATED'&&<span className="disTraining">Симуляция · не ответ ЭБУ</span>}{!missingProof&&<p>{normal.message}</p>}{hasOutput&&!!normal.rows.length&&<dl>{normal.rows.map((r,i)=><React.Fragment key={i}><dt>{r.label}</dt><dd>{r.value}</dd></React.Fragment>)}</dl>}</>:<p>Нет результата этой функции в текущем контексте.</p>}</div>
   </>:<p>Выберите другую функцию или измените запрос.</p>}</div></div>:
   step===4&&tools.plan?<div className="disGuided disGuidedPlan"><span className="disKicker">ПРОВЕРКИ ПО РЕЗУЛЬТАТАМ</span>{tools.plan}</div>:
   <div className="disGuided"><span className="disKicker">{step===1?'КОРОТКИЙ ТЕСТ DME':'ПРОВЕРКИ ПО РЕЗУЛЬТАТАМ'}</span><h4>{step===1?'Состояние виртуального блока':'Проверка найденных отклонений'}</h4><p>{step===1?'Опросите текущий сеанс. Отказ или тайм-аут не означают, что ошибок нет.':'Используйте результаты текущего сеанса. Это план Studio для DME, а не оригинальные сервисные модули BMW.'}</p><button type="button" className="disRun" disabled={step===1?!tools.onShortTest:!tools.onPlan} onClick={step===1?tools.onShortTest:()=>details(tools.onPlan)}>{step===1?'Запустить короткий тест':'Открыть план проверок'}</button>{step===1&&!tools.onShortTest&&<p>{tools.connected?'Сеанс уже открыт. Результаты доступны в памяти ошибок и параметрах.':'Для запуска выберите блок и подключите виртуальный сеанс; учебный стенд должен быть закрыт.'}</p>}</div>}
  </div></div>
  <footer className="disFoot"><div>{training&&<button type="button" disabled={!training.active&&!training.canStart} onClick={training.active?training.onReset:training.onStart}>{training.active?'Выйти из учебного стенда':'Учебный стенд'}</button>}{tools.onExport&&<button type="button" onClick={tools.onExport}>Экспорт отчёта</button>}</div><div><button type="button" disabled={!all&&step===0} onClick={()=>changeStep(all?step:Math.max(0,step-1))}>← Назад</button><button className="disForward" type="button" disabled={all||step===steps.length-1} onClick={()=>changeStep(Math.min(steps.length-1,step+1))}>Далее →</button></div></footer>
 </section>
}
