import React,{useRef,useState,useEffect} from 'react'
import {prepare,advanceLifecycle,EngineState,Inputs,Stage,Soak} from './startLifecycle'
import type {IdleMode,IdleState} from './idleFeedback'
import {prepareIdle} from './idleFeedback'
import {thermalHypothesis,ThermalState} from './thermalBalance'
import {download} from './project'

const labels:Record<Stage,string>={stopped:'Остановлен',cranking:'Прокрутка', 'first-fire':'Первые вспышки',running:'Работает',warming:'Прогрев',coasting:'Выбег',failed:'Не завёлся'}
const initial:Inputs={ignition:true,starter:false,fuel:true,spark:true,accessoryNm:0}
type Dot={t:number,rpm:number,clt:number,starter:boolean,stage:Stage,idle:IdleState,shaftNm:number,combustionNm:number,heat:ThermalState}
const dot=(s:EngineState):Dot=>({t:s.timeS,rpm:s.rpm,clt:s.coolantC,starter:s.starter,stage:s.stage,idle:s.idle??prepareIdle(),shaftNm:s.shaftNm,combustionNm:s.combustionNm,heat:s.thermal})
export default function StartLifecyclePanel({close}:{close:()=>void}){
 const [soak,setSoak]=useState<Soak>({coolantC:-20,intakeC:-20}),[state,render]=useState(()=>prepare(soak))
 const [mode,setMode]=useState<IdleMode>('fixed')
 const [inputs,setInputs]=useState<Inputs>({...initial}),[auto,setAuto]=useState(false),[detail,setDetail]=useState<12|600|'all'>(12)
 const s=useRef(state),inputsRef=useRef(inputs),trace=useRef<Dot[]>([dot(state)]),transitions=useRef<string[]>([])
 inputsRef.current=inputs
 const update=(p:Partial<Inputs>)=>{const n={...inputsRef.current,...p};inputsRef.current=n;setInputs(n)}
 function select(p:Soak){const n=prepare(p);setAuto(false);setSoak(p);s.current=n;render(n);trace.current=[dot(n)];transitions.current=[];update(initial)}
 function tick(seconds:number){
   const interval=seconds>=60?.5:.05
   for(let k=0;k<Math.round(seconds/interval);k++){
     const was=s.current.stage,x=advanceLifecycle(s.current,{...inputsRef.current,idleMode:mode},interval)
     s.current=x
     if(was!==x.stage){transitions.current.push(x.timeS.toFixed(2)+' с: '+labels[x.stage]);if(transitions.current.length>12)transitions.current.shift()}
     trace.current.push(dot(x))
   }
   if(trace.current.length>16001)trace.current=trace.current.slice(-16001)
   render(s.current)
 }
 useEffect(()=>{if(!auto)return;const h=window.setInterval(()=>tick(.1),100);return()=>window.clearInterval(h)},[auto,mode])
 function save(){download('m50_pusk_model.csv',['source,time_s,model_rpm,model_clt_C,starter,stage,idle_mode,loop_enabled,model_target_rpm,model_hso2_high,model_hso3_high,model_valve_fraction,model_throttle_gs,model_bypass_gs,model_inlet_total_gs,model_maf_gs,model_maf_v,model_accessory_nm,model_combustion_nm,shaft_net_nm,thermal_profile,ambient_c,metal_c,radiator_c,thermostat_fraction,fan,stored_delta_j,combustion_heat_j,friction_heat_j,surroundings_j,residual_j',...trace.current.map(p=>['LIFECYCLE_MODEL',p.t.toFixed(3),p.rpm.toFixed(3),p.clt.toFixed(3),+p.starter,p.stage,p.idle.mode,+p.idle.enabled,p.idle.targetRpm??'',p.idle.hso2High.toFixed(4),p.idle.hso3High.toFixed(4),p.idle.opening.toFixed(4),p.idle.throttleGs.toFixed(4),p.idle.bypassGs.toFixed(4),p.idle.meteredGs.toFixed(4),p.idle.mafSensedGs.toFixed(4),p.idle.mafV.toFixed(4),p.idle.accessoryNm,p.combustionNm.toFixed(3),p.shaftNm.toFixed(3),p.heat.profile,p.heat.ambientC,p.heat.metalC.toFixed(3),p.heat.radiatorC.toFixed(3),p.heat.thermostat.toFixed(5),+p.heat.fan,p.heat.storedDeltaJ.toFixed(3),p.heat.combustionHeatJ.toFixed(3),p.heat.frictionHeatJ.toFixed(3),p.heat.surroundingsJ.toFixed(3),p.heat.balanceErrorJ.toFixed(6)].join(','))].join('\r\n'))}
 const prepared=state.timeS===0,points=trace.current,windowS=detail==='all'?Math.max(12,state.timeS-(points[0]?.t??0)):detail,end=Math.max(windowS,state.timeS),from=end-windowS
 const airTop=Math.max(6,Math.ceil(Math.max(...points.map(q=>q.idle.meteredGs),1)))
 const a=state.idle??prepareIdle()
 const tempMid=state.thermal
 const recent=points.filter(p=>p.t>=from),stride=Math.max(1,Math.ceil(recent.length/900))
 const graph=recent.filter((p,k)=>!(k%stride)||k===recent.length-1||(k&&recent[k-1].starter!==p.starter))
 const top=Math.max(1200,Math.ceil(Math.max(...graph.map(q=>q.rpm),1)/200)*200)
 const x=(p:Dot)=>40+(p.t-from)/windowS*680
 const path=(f:(p:Dot)=>number)=>graph.map((p,k)=>(k?'L':'M')+x(p).toFixed(1)+' '+f(p).toFixed(1)).join(' ')
 return <section className="engBox startCycle" aria-label="Стенд пуска и прогрева" style={{padding:'1em',margin:'1em',overflow:'auto'}}>
  <div className="engTop"><button onClick={close}>← Двигатель</button><h2>Пуск и прогрев</h2><span>Отдельный профиль · только модель</span></div>
  <p>ОЖ и впуск задаются независимо до стартера. Штатный профиль 7951 не запущен; модельные впрыск и искра не являются ответами ЭБУ.</p>
  <fieldset disabled={!prepared}><legend>Подготовить мотор</legend>
   <button onClick={()=>select({coolantC:-20,intakeC:-20})}>Мороз −20 / −20 °C</button> <button onClick={()=>select({coolantC:82,intakeC:20})}>Тёплый +82 / +20 °C</button>
   {(['coolantC','intakeC'] as const).map((k,j)=><label key={k} style={{margin:'0 .6em'}}>{j?'Впуск':'ОЖ'} °C <input type="number" aria-label={j?'Температура впуска до пуска':'Температура ОЖ до пуска'} min={-40} max={110} value={soak[k]} onChange={e=>{const v=e.target.valueAsNumber;if(Number.isFinite(v)&&v>=-40&&v<=110)select({...soak,[k]:v})}}/></label>)}
   <label style={{display:'block',margin:'0.7em 0'}}>Модельный РХХ <select aria-label="Модельный РХХ" value={mode} onChange={e=>setMode(e.target.value as IdleMode)}>
    <option value="fixed">Фиксированное открытие (контроль)</option>
    <option value="hso3-opens">Обратная связь · гипотеза HSO3−HSO2</option>
    <option value="hso2-opens">Обратная связь · обратная гипотеза HSO2−HSO3</option>
   </select></label>
  </fieldset>
  <p>{(['fuel','spark'] as const).map((k,j)=><label key={k} style={{marginRight:'1em'}}><input type="checkbox" checked={inputs[k]} onChange={e=>update({[k]:e.target.checked})}/>{j?'Искра модели':'Топливо модели'}</label>)}</p>
  <div><button disabled={inputs.starter} onClick={()=>{update({ignition:true,starter:true});setAuto(true)}}>Включить стартер</button> <button disabled={!inputs.starter} onClick={()=>update({starter:false})}>Отпустить стартер</button> <button onClick={()=>{update({ignition:false,starter:false});setAuto(true)}}>Выключить зажигание</button> <button onClick={()=>setAuto(!auto)}>{auto?'Пауза':'Продолжить'}</button> <button disabled={auto} onClick={()=>tick(.1)}>+0,1 с</button> <button disabled={auto} onClick={()=>tick(10)}>+10 с</button> <button disabled={auto||inputs.starter} onClick={()=>{tick(300);setDetail('all')}}>+5 мин модели</button> <button onClick={()=>select(soak)}>Сбросить опыт</button> <button disabled={prepared} onClick={save}>CSV модели</button></div>
  <p><button aria-pressed={Boolean(inputs.accessoryNm)} disabled={!inputs.accessoryNm&&(!state.fires||state.stage==='stopped')} onClick={()=>update({accessoryNm:inputs.accessoryNm?0:7})}>{inputs.accessoryNm?'Снять нагрузку генератора':'Добавить нагрузку генератора +7 Н·м'}</button> <span>Приложено: <b data-testid="idle-load">{a.accessoryNm}</b> Н·м · удержание оборотов отключено</span></p>
  <h3 data-testid="start-stage">{labels[state.stage]}</h3>
  <p><b data-testid="start-rpm">{state.rpm.toFixed(0)}</b> об/мин модели · ОЖ <b data-testid="start-clt">{state.coolantC.toFixed(2)}</b> °C · Впуск {state.intakeC.toFixed(1)} °C · Стартер {state.starter?'в работе':'выключен'} · <span data-testid="start-time">{state.timeS.toFixed(2)}</span> с</p>
  <p>Вспышек: <b data-testid="start-fires">{state.fires}</b> · Первая: {state.firstFireS===null?'нет':state.firstFireS.toFixed(2)+' с'} · {state.stopCause}</p>
  <p>График · <span style={{color:'#40c8c0'}}>обороты (0…{top} об/мин)</span> · <span style={{color:'#ffb459'}}>ОЖ (−40…110 °C)</span> · <span style={{color:'#b09cff'}}>стартер (выкл/вкл)</span> <button onClick={()=>setDetail(detail===12?600:detail===600?'all':12)}>Окно: {detail==='all'?'весь прогон':detail+' с'}</button></p>
  <svg role="img" aria-label="История оборотов, температуры ОЖ и стартера" viewBox="0 0 735 160" style={{background:'#142230',width:'100%',maxHeight:220}}>
   <path stroke="#426070" fill="none" d="M40 8V132H720 M40 142H720"/><path fill="none" stroke="#ffb459" d={path(p=>132-(p.clt+40)/150*120)}/><path fill="none" stroke="#40c8c0" d={path(p=>132-p.rpm/top*120)}/><path fill="none" stroke="#b09cff" d={path(p=>p.starter?138:150)}/>
  </svg>
  <section aria-label="Тепловой баланс модели">
   <h3>Тепловой баланс</h3>
   <p>Металл <b data-testid="thermal-metal">{tempMid.metalC.toFixed(2)}</b> °C · Радиатор <b data-testid="thermal-radiator">{tempMid.radiatorC.toFixed(2)}</b> °C · Воздух вокруг {tempMid.ambientC} °C</p>
   <p>Термостат <b data-testid="thermal-valve">{(tempMid.thermostat*100).toFixed(1)}</b>% · вентилятор {tempMid.fan?'вкл.':'выкл.'} · тепло от сгорания <b data-testid="thermal-heat">{(tempMid.combustionHeatJ/1000).toFixed(1)}</b> кДж · отдано в воздух {(tempMid.surroundingsJ/1000).toFixed(1)} кДж</p>
   <p><span style={{color:'#ffb459'}}>ОЖ</span> · <span style={{color:'#ff8172'}}>металл</span> · <span style={{color:'#78d0f8'}}>радиатор</span> · <span style={{color:'#8ae4ad'}}>открытие термостата (0…100%)</span></p>
   <svg role="img" aria-label="Тепловой график: ОЖ, металл, радиатор, термостат" viewBox="0 0 735 132" style={{background:'#142230',width:'100%',maxHeight:165}}>
    <path stroke="#426070" fill="none" d="M40 6V118H720"/><path stroke="#ffb459" fill="none" d={path(p=>118-(p.clt+40)*110/160)}/>
    <path stroke="#ff8172" fill="none" d={path(p=>118-(p.heat.metalC+40)*110/160)}/><path stroke="#78d0f8" fill="none" d={path(p=>118-(p.heat.radiatorC+40)*110/160)}/>
    <path stroke="#8ae4ad" fill="none" d={path(p=>118-110*p.heat.thermostat)}/>
   </svg>
   <small>{thermalHypothesis.id} · начало открытия {thermalHypothesis.thermostatBeginC} °C, полное {thermalHypothesis.thermostatFullC} °C: допущения модели. Остывание продолжается после выключения зажигания. Повторный пуск сохраняет тепло.</small>
  </section>
  <section aria-label="Модель РХХ и ДМРВ">
    <h3>РХХ → воздух → ДМРВ</h3>
    <p>Цель модели: <b data-testid="idle-target">{a.targetRpm===null?'—':a.targetRpm.toFixed(0)}</b> об/мин · <span>{a.enabled?'Обратная связь активна':'Обратная связь не действует'}</span> · Цель и обороты штатного ЭБУ: не читаются.</p>
    <p>HSO2: <b data-testid="idle-hso2">{(100*a.hso2High).toFixed(1)}</b>% · HSO3: <b data-testid="idle-hso3">{(100*a.hso3High).toFixed(1)}</b>% · Клапан: <b data-testid="idle-opening">{(100*a.opening).toFixed(1)}</b>%</p>
    <p>Дроссель: {a.throttleGs.toFixed(2)} + РХХ: <b data-testid="idle-bypass">{a.bypassGs.toFixed(2)}</b> = {a.meteredGs.toFixed(2)} г/с · ДМРВ: <b data-testid="idle-maf">{a.mafSensedGs.toFixed(2)}</b> г/с · {a.mafV.toFixed(2)} В модели</p>
    <p><span style={{color:'#79caff'}}>HSO2</span> · <span style={{color:'#ff82cf'}}>HSO3 (0…100% HIGH)</span> · <span style={{color:'#78ec96'}}>обходной поток</span> · <span style={{color:'#ffc872'}}>ДМРВ (0…{airTop} г/с)</span></p>
    <svg role="img" aria-label="История двух обмоток РХХ и потоков воздуха" viewBox="0 0 735 128" style={{background:'#142230',width:'100%',maxHeight:165}}>
     <path stroke="#426070" fill="none" d="M40 6V118H720"/><path fill="none" stroke="#79caff" d={path(p=>118-110*p.idle.hso2High)}/><path fill="none" stroke="#ff82cf" d={path(p=>118-110*p.idle.hso3High)}/>
     <path fill="none" stroke="#78ec96" d={path(p=>118-110*p.idle.bypassGs/airTop)}/><path fill="none" stroke="#ffc872" d={path(p=>118-110*p.idle.mafSensedGs/airTop)}/>
    </svg>
    <small>Доли логических выходов, не измеренные токи. Полярность, положение клапана, расход и напряжение ДМРВ — непроверенные модельные допущения.</small>
  </section>
  <p>{transitions.current.join(' · ')||'Подготовлен, вал неподвижен.'}</p>
  <small>Модельный воздух, энергия сгорания, стартер, трение, теплоёмкость и теплоотдача иллюстративны. В этой панели температура среды принимается равной исходной температуре впуска, но ОЖ меняется независимо от неё. Обороты следуют из баланса моментов, не из карты цели ХХ.</small>
 </section>
}
