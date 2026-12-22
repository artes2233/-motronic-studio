// Offline hypothesis only. Do not infer meter flow from ECU voltage/RAW.
export const target011='0280213011'
type Source='INDEPENDENT_BENCH'|'SYNTHETIC_TEST'
type Point={id:string,run:string,flowGs:number,voltage:number}
export type Curve={part:string,source:Source,referenceId:string,conditions:string,fit:Point[],hold:Point[],maxErrorV:number}
const valid=(p:Point)=>!!p&&typeof p.id==='string'&&p.id.trim()!==''&&typeof p.run==='string'&&p.run.trim()!==''&&Number.isFinite(p.flowGs)&&p.flowGs>=0&&Number.isFinite(p.voltage)&&p.voltage>=0
export function qualifyMeter(curve:Curve|null,part:string){
 const deny=(reason:string)=>({status:'UNKNOWN',reason,estimateV:(_q:number):number|null=>null,maxHoldoutErrorV:null as number|null})
 if(!curve||!part||curve.part!==part||!['INDEPENDENT_BENCH','SYNTHETIC_TEST'].includes(curve.source)||!curve.referenceId?.trim()||!curve.conditions?.trim())return deny('IDENTITY_OR_REFERENCE')
 const {fit,hold,maxErrorV}=curve
 if(!Array.isArray(fit)||!Array.isArray(hold)||fit.length<3||hold.length<2||![...fit,...hold].every(valid)||new Set([...fit,...hold].map(p=>p.id)).size!==fit.length+hold.length)return deny('POINTS')
 if(!Number.isFinite(maxErrorV)||maxErrorV<=0||fit.slice(1).some((p,i)=>p.flowGs<=fit[i].flowGs||p.voltage<=fit[i].voltage))return deny('RANGE')
 const fitRuns=new Set(fit.map(p=>p.run))
 const knots=fit.map(p=>[p.flowGs,p.voltage])
 const interpolate=(q:number)=>{
  if(!Number.isFinite(q)||q<knots[0][0]||q>knots[knots.length-1][0])return null
  const j=knots.findIndex(([x])=>x>=q)
  return j===0?knots[0][1]:knots[j-1][1]+(q-knots[j-1][0])*(knots[j][1]-knots[j-1][1])/(knots[j][0]-knots[j-1][0])
 }
 // Two separate interpolation segments; coincident fit points do not test curve shape.
 const segments=new Set<number>(),errors:number[]=[]
 for(const p of hold){
  const h=interpolate(p.flowGs)
  if(h===null||fitRuns.has(p.run)||knots.some(k=>k[0]===p.flowGs))return deny('HOLDOUT_INDEPENDENCE_OR_DOMAIN')
  segments.add(knots.findIndex(k=>k[0]>p.flowGs));errors.push(Math.abs(h-p.voltage))
 }
 const e=Math.max(...errors)
 if(segments.size<2||e>maxErrorV)return deny('HOLDOUT_COVERAGE_OR_ERROR')
 return {status:curve.source==='SYNTHETIC_TEST'?'MODEL_ONLY':'DECLARED_BENCH_MATCH_IN_RANGE',reason:'HELD_OUT_FORWARD_V_ONLY',maxHoldoutErrorV:e,estimateV:interpolate}
}
