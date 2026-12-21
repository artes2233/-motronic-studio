import React,{useRef,useState,useEffect} from 'react'
import {prepare,advanceLifecycle,EngineState,Inputs,Stage,Soak} from './startLifecycle'
import {download} from './project'

const labels:Record<Stage,string>={stopped:'Остановлен',cranking:'Прокрутка', 'first-fire':'Первые вспышки',running:'Работает',warming:'Прогрев',coasting:'Выбег',failed:'Не завёлся'}
const initial:Inputs={ignition:true,starter:false,fuel:true,spark:true}
type Dot={t:number,rpm:number,clt:number,starter:boolean,stage:Stage}
const dot=(s:EngineState):Dot=>({t:s.timeS,rpm:s.rpm,clt:s.coolantC,starter:s.starter,stage:s.stage})
export default function StartLifecyclePanel({close}:{close:()=>void}){
 const [soak,setSoak]=useState<Soak>({coolantC:-20,intakeC:-20}),[state,render]=useState(()=>prepare(soak))
 const [inputs,setInputs]=useState<Inputs>({...initial}),[auto,setAuto]=useState(false),[detail,setDetail]=useState(true)
 const s=useRef(state),inputsRef=useRef(inputs),trace=useRef<Dot[]>([dot(state)]),transitions=useRef<string[]>([])
 inputsRef.current=inputs
 const update=(p:Partial<Inputs>)=>{const n={...inputsRef.current,...p};inputsRef.current=n;setInputs(n)}
 function select(p:Soak){const n=prepare(p);setAuto(false);setSoak(p);s.current=n;render(n);trace.current=[dot(n)];transitions.current=[];update(initial)}
 function tick(seconds:number){
   for(let k=0;k<Math.round(seconds*20);k++){
     const was=s.current.stage,x=advanceLifecycle(s.current,inputsRef.current,.05)
     s.current=x
     if(was!==x.stage){transitions.current.push(x.timeS.toFixed(2)+' с: '+labels[x.stage]);if(transitions.current.length>12)transitions.current.shift()}
     trace.current.push(dot(x));if(trace.current.length>12001)trace.current.shift()
   }
   render(s.current)
 }
 useEffect(()=>{if(!auto)return;const h=window.setInterval(()=>tick(.1),100);return()=>window.clearInterval(h)},[auto])
 function save(){download('m50_pusk_model.csv',['source,time_s,model_rpm,model_clt_C,starter,stage',...trace.current.map(p=>['LIFECYCLE_MODEL',p.t.toFixed(3),p.rpm.toFixed(3),p.clt.toFixed(3),+p.starter,p.stage].join(','))].join('\r\n'))}
 const prepared=state.timeS===0,points=trace.current,windowS=detail?12:600,end=Math.max(windowS,state.timeS),from=end-windowS
 const recent=points.filter(p=>p.t>=from),stride=Math.max(1,Math.ceil(recent.length/900))
 const graph=recent.filter((p,k)=>!(k%stride)||k===recent.length-1||(k&&recent[k-1].starter!==p.starter))
 const top=Math.max(1200,Math.ceil(Math.max(...graph.map(q=>q.rpm),1)/200)*200)
 const x=(p:Dot)=>40+(p.t-from)/windowS*680
 const path=(f:(p:Dot)=>number)=>graph.map((p,k)=>(k?'L':'M')+x(p).toFixed(1)+' '+f(p).toFixed(1)).join(' ')
 return <section className="engBox startCycle" aria-label="Стенд пуска и прогрева" style={{padding:'1em',margin:'1em',overflow:'auto'}}>
  <div className="engTop"><button onClick={close}>← Двигатель</button><h2>Пуск и прогрев</h2><span>Отдельный профиль · только модель</span></div>
  <p>Холодная ОЖ и впуск задаются до стартера. Штатный профиль 7951 не запущен; модельные впрыск и искра не являются ответами ЭБУ.</p>
  <fieldset disabled={!prepared}><legend>Подготовить мотор</legend>
   <button onClick={()=>select({coolantC:-20,intakeC:-20})}>Мороз −20 / −20 °C</button> <button onClick={()=>select({coolantC:82,intakeC:20})}>Тёплый +82 / +20 °C</button>
   {(['coolantC','intakeC'] as const).map((k,j)=><label key={k} style={{margin:'0 .6em'}}>{j?'Впуск':'ОЖ'} °C <input type="number" aria-label={j?'Температура впуска до пуска':'Температура ОЖ до пуска'} min={-40} max={110} value={soak[k]} onChange={e=>{const v=e.target.valueAsNumber;if(Number.isFinite(v)&&v>=-40&&v<=110)select({...soak,[k]:v})}}/></label>)}
  </fieldset>
  <p>{(['fuel','spark'] as const).map((k,j)=><label key={k} style={{marginRight:'1em'}}><input type="checkbox" checked={inputs[k]} onChange={e=>update({[k]:e.target.checked})}/>{j?'Искра модели':'Топливо модели'}</label>)}</p>
  <div><button disabled={inputs.starter} onClick={()=>{update({ignition:true,starter:true});setAuto(true)}}>Включить стартер</button> <button disabled={!inputs.starter} onClick={()=>update({starter:false})}>Отпустить стартер</button> <button onClick={()=>{update({ignition:false,starter:false});setAuto(true)}}>Выключить зажигание</button> <button onClick={()=>setAuto(!auto)}>{auto?'Пауза':'Продолжить'}</button> <button disabled={auto} onClick={()=>tick(.1)}>+0,1 с</button> <button disabled={auto} onClick={()=>tick(10)}>+10 с</button> <button onClick={()=>select(soak)}>Сбросить опыт</button> <button disabled={prepared} onClick={save}>CSV модели</button></div>
  <h3 data-testid="start-stage">{labels[state.stage]}</h3>
  <p><b data-testid="start-rpm">{state.rpm.toFixed(0)}</b> об/мин модели · ОЖ <b data-testid="start-clt">{state.coolantC.toFixed(2)}</b> °C · Впуск {state.intakeC.toFixed(1)} °C · Стартер {state.starter?'в работе':'выключен'} · <span data-testid="start-time">{state.timeS.toFixed(2)}</span> с</p>
  <p>Вспышек: <b data-testid="start-fires">{state.fires}</b> · Первая: {state.firstFireS===null?'нет':state.firstFireS.toFixed(2)+' с'} · {state.stopCause}</p>
  <p>График · <span style={{color:'#40c8c0'}}>обороты (0…{top} об/мин)</span> · <span style={{color:'#ffb459'}}>ОЖ (−40…110 °C)</span> · <span style={{color:'#b09cff'}}>стартер (выкл/вкл)</span> <button onClick={()=>setDetail(!detail)}>Окно: {windowS} с</button></p>
  <svg role="img" aria-label="История оборотов, температуры ОЖ и стартера" viewBox="0 0 735 160" style={{background:'#142230',width:'100%',maxHeight:220}}>
   <path stroke="#426070" fill="none" d="M40 8V132H720 M40 142H720"/><path fill="none" stroke="#ffb459" d={path(p=>132-(p.clt+40)/150*120)}/><path fill="none" stroke="#40c8c0" d={path(p=>132-p.rpm/top*120)}/><path fill="none" stroke="#b09cff" d={path(p=>p.starter?138:150)}/>
  </svg>
  <p>{transitions.current.join(' · ')||'Подготовлен, вал неподвижен.'}</p>
  <small>Модельный воздух, энергия сгорания, стартер, трение, теплоёмкость и теплоотдача иллюстративны. Теплоотвод связан с температурой впуска (предположение об окружающем воздухе). Обороты следуют из баланса моментов, не из карты цели ХХ.</small>
 </section>
}
