// Small in-page store: AutoTune (LiveWideband) publishes its latest live report and
// AEM reading; the Datalogger side panel and gauges subscribe. Nothing is applied.
import {useEffect,useState} from 'react'
export type AutoTuneCell={cell:string;targetLambda:number|null;observedLambda:number|null;samples:number;correctionPct:number|null;status:string;reason?:string|null}
export type AutoTuneSnapshot={runId:string;source:string;accepted:number;excluded:number;cells:AutoTuneCell[];rpm:number[];load:number[];at:number}
export type WidebandSnapshot={lambda:number|null;quality:string;source:string;at:number}
type State={report:AutoTuneSnapshot|null;wideband:WidebandSnapshot|null;dismissed:string|null}
let state:State={report:null,wideband:null,dismissed:null}
const subs=new Set<(s:State)=>void>()
function emit(){for(const f of subs)f(state)}
export function publishReport(report:AutoTuneSnapshot|null){state={...state,report};emit()}
export function publishWideband(wideband:WidebandSnapshot|null){state={...state,wideband};emit()}
export function dismissReport(){state={...state,dismissed:state.report?state.report.runId+':'+state.report.at:null};emit()}
export function useAutoTuneStore(){
 const [s,set]=useState(state)
 useEffect(()=>{subs.add(set);set(state);return()=>{subs.delete(set)}},[])
 return s
}
