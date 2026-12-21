import React,{useEffect,useRef,useState} from 'react'
import {MAX_MSL_BYTES,MAX_REPORT_BYTES} from '../../offline/autotune/msl-evidence.mjs'
import {replayRecommendation} from '../../offline/autotune/recommendation-review.mjs'
import type {ReviewBundle} from '../../offline/autotune/recommendation-review.mjs'

type Part='review'|'log'|'contract'
const fields:Record<Part,{label:string;accept:string;limit:number}>={
 review:{label:'Выбрать предложения JSON/CSV',accept:'.json,.csv',limit:MAX_REPORT_BYTES},
 log:{label:'Выбрать исходный MSL',accept:'.msl,text/plain',limit:MAX_MSL_BYTES},
 contract:{label:'Выбрать исходный контракт',accept:'.json,application/json',limit:MAX_REPORT_BYTES},
}
const parts=['review','log','contract'] as const
export default function CalibrationRecommendation({admission,onOpen,onClear}:{
 admission:string|null; onOpen:(x:ReviewBundle)=>void;onClear:()=>void
}){
 const [files,setFiles]=useState<Partial<Record<Part,File>>>({}),[busy,setBusy]=useState(false),[issue,setIssue]=useState('')
 const [success,setSuccess]=useState('')
 const nonce=useRef(0),controls={review:useRef<HTMLInputElement>(null),log:useRef<HTMLInputElement>(null),contract:useRef<HTMLInputElement>(null)}
 useEffect(()=>()=>{nonce.current++},[])
 function clear(){
  nonce.current++;setBusy(false);setIssue('');setSuccess('');setFiles({});onClear()
  for(const k of parts)if(controls[k].current)controls[k].current!.value=''
 }
 function pick(k:Part,f:File){
  nonce.current++;setBusy(false);setIssue('');setSuccess('');onClear()
  if(controls[k].current)controls[k].current!.value=''
  if(!f.size||f.size>fields[k].limit){
   setIssue('Файл пуст или больше предельного размера: '+fields[k].label+'.')
   setFiles(before=>({...before,[k]:undefined}));return
  }
  setFiles(before=>({...before,[k]:f}))
 }
 async function replay(){
  if(!files.review||!files.log||!files.contract||admission)return
  const n=++nonce.current
  onClear();setBusy(true);setIssue('');setSuccess('')
  try{
   const [r,l,c]=await Promise.all([files.review.arrayBuffer(),files.log.arrayBuffer(),files.contract.arrayBuffer()])
   const {bundle,kind}=await replayRecommendation(r,l,c)
   if(n!==nonce.current)return
   const count=bundle.report.cells.filter(x=>x.correctionPct!==null).length
   setSuccess(kind+' · пересчитано по исходному MSL · '+count+' предложений · ничего не применено.')
   onOpen(bundle)
  }catch(error){if(n===nonce.current)setIssue(error instanceof Error?error.message:'Не удалось сверить предложения.')}
  finally{if(n===nonce.current)setBusy(false)}
 }
 return <details className="calRecommendation" data-testid="f0fc-recommendation">
  <summary>Предпросмотр предложений ШДК · F0FC</summary>
  <p>Выберите пару A/B, где A — эталон 7951 B25. Затем откройте экспорт и те же исходные файлы ШДК. Сверка идёт локально; BIN A/B и черновик не меняются.</p>
  <div className="calActions">
   {parts.map(k=><label key={k}>
    <input hidden ref={controls[k]} type="file" accept={fields[k].accept} onChange={e=>{const f=e.currentTarget.files?.[0];if(f)pick(k,f)}}/>
    <button type="button" onClick={()=>controls[k].current?.click()}>{fields[k].label}</button>
    <small title={files[k]?.name}>{files[k]?.name??'Не выбран'}</small>
   </label>)}
  </div>
  <div className="calActions">
   <button type="button" className="calPrimary" disabled={!!admission||busy||parts.some(k=>!files[k])} onClick={()=>void replay()}>Сверить и подсветить F0FC</button>
   <button type="button" disabled={!parts.some(k=>files[k])&&!issue} onClick={clear}>Убрать предложения</button>
   {busy&&<span role="status">Пересчитываю…</span>}
  </div>
  {admission&&<p className="calWarn" role="status">{admission}</p>}
  {issue&&<p className="calWarn" role="alert">Отказ: {issue}</p>}
  {success&&<p className="calGood" role="status">{success}</p>}
 </details>
}
