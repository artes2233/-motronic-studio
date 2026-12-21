import React,{useEffect,useRef,useState} from 'react'
import {stockVmLogicalIo} from './stockVmObservations'
import {advanceTorque,adaptVmFuel,FuelAnchor,LogicalFuelReceipt} from './torqueBalance'
import type {View} from './runtime'

// Observational replay only. Never feeds this hypothetical rpm back to a native stand.
export default function VmTorqueView({view}:{view:View}){
 const [on,setOn]=useState(false),[angle,setAngle]=useState<number|null>(null)
 const state=useRef<{anchor:FuelAnchor;receipt:LogicalFuelReceipt;rpm:number}|null>(null)
 const [value,setValue]=useState<{run:string;slot:number;angle:number;rpm:number;nm:number}|null>(null)
 useEffect(()=>{
  if(!on||angle===null||!view.frame||!view.run||!stockVmLogicalIo(view)){state.current=null;setValue(null);return}
  const r=view.logicalIoEvidence as LogicalFuelReceipt,frame=view.frame
  const airflow=frame.model.airGs
  if(airflow===undefined||!(airflow>=0)||!Number.isFinite(airflow)){state.current=null;setValue(null);return}
  const prev=state.current
  // Polls may repeat or skip native frames. No time interpolation, no cross-run carry.
  if(prev&&prev.receipt.run===r.run&&prev.receipt.slot===r.slot)return
  let next=null
  if(prev&&prev.receipt.run===r.run){
   const fuel=adaptVmFuel(prev.receipt,r.run,r.slot,r.nativeStart,prev.anchor)
   if(fuel.fuelGs!==null){
    const x=advanceTorque({rpm:prev.rpm,dt:(r.nativeEnd-r.nativeStart)/r.nativeHz,airGs:airflow,
     fuelGs:fuel.fuelGs,sparkDeg:angle,fuelEnabled:true,sparkEnabled:true,
     starterNm:frame.model.starter&&prev.rpm<550?68:0,brakeNm:frame.model.brakeNm,
     frictionNm:6+.013*prev.rpm,pumpingNm:(2+.003*prev.rpm)*(1-.7*frame.pedal/100)})
    next={run:r.run,slot:r.slot,angle,rpm:x.rpm,nm:x.combustionNm}
    state.current={...prev,receipt:r,rpm:x.rpm}
   }
  }
  if(!next){
   const raw=r.fuel6040.lastRaw
   state.current=raw!==null&&raw>0&&airflow>0?{receipt:r,rpm:frame.rpm,
    anchor:{source:'MODEL_ANCHOR',run:r.run,raw,fuelGs:airflow/14.7}}:null
  }
  setValue(next)
 },[on,angle,view])
 const visible=on&&value&&angle===value.angle&&view.run===value.run&&view.frame?.slot===value.slot&&!view.done
 return <div data-id="vm-torque-hypothesis"><button aria-pressed={on} onClick={()=>{state.current=null;setValue(null);setOn(!on)}}>Сравнить с моделью момента</button>
 {on&&<><label>Искра для расчёта <select value={angle??''} onChange={e=>{state.current=null;setValue(null);setAngle(e.target.value===''?null:Number(e.target.value))}}>
 <option value="">Угол неизвестен</option><option value="10">Гипотеза 10° до ВМТ</option><option value="20">Гипотеза 20° до ВМТ</option></select></label>
 <small>{!visible?'Нет оценки: нужны заданный угол, топливная привязка и смежные окна.':
 'Гипотеза: '+value.nm.toFixed(1)+' Н·м сгорания · '+value.rpm.toFixed(0)+' об/мин модели'}</small>
 <small>Слово блока меняет только долю топлива. Привязка г/с = модельный воздух / 14,7 в первом пригодном окне. Искра не измерена. Этот расчёт не управляет VM.</small></>}</div>
}
