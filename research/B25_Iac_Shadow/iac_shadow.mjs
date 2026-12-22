import {stockVmIac} from '../../studio/v2/editor/src/stockVmObservations.ts'
const finite=(v,a,b)=>typeof v==='number'&&Number.isFinite(v)&&v>=a&&v<=b
const safeTick=v=>Number.isSafeInteger(v)&&v>=0
function require(ok,why){if(!ok)throw new TypeError(why)}
const clamp=(x,a,b)=>Math.min(b,Math.max(a,x))
// Research-only valve/RPM perturbation. No OEM linkage; plant defaults untouched.
export function makeIacShadow(c){
 require(c&&typeof c.run==='string'&&/^[0-9a-f]{32}$/.test(c.run),'exact expected run required')
 require(c.polarity===1||c.polarity===-1,'explicit experimental HSO polarity required')
 for(const k of ['reference2','reference3'])require(finite(c[k],0,1),k)
 require(finite(c.valveRest,0,1)&&finite(c.valveGain,0,2)&&finite(c.valveTauSec,0.02,2),'experimental valve coefficients')
 require(finite(c.airRangeKgH,0,40)&&finite(c.torquePerKgH,0,6)&&finite(c.viscousNmPerRadS,0.001,3)
   &&finite(c.inertiaKgM2,.05,2),'experimental air/drag coefficients')
 require(finite(c.referenceRpm,100,1800)&&safeTick(c.maxAgeTicks)&&c.maxAgeTicks<480000,'experimental timing')
 const cfg=Object.freeze({...c})
 const rad0=cfg.referenceRpm*Math.PI/30
 let valve=cfg.valveRest,rad=rad0,lastCall=-1,lastEnd=null,lastSlot=null,lastAdmittedEnd=-1
 const fail=reason=>{
  valve=cfg.valveRest;rad=rad0;lastEnd=null;lastSlot=null
  return {scope:'RESEARCH_ONLY',status:reason,output:null}
 }
 return {
  // External native clock must advance; never infer freshness from receipt fields alone.
  step(view, now, loadNm, failure='none'){
   require(finite(loadNm,-30,30),'experimental load outside interval')
   require(['none','drop-hso2','drop-hso3'].includes(failure),'unsupported fault')
   if(!safeTick(now)||now<=lastCall)return fail('NONMONOTONIC_CLOCK')
   lastCall=now
   if(!view||view.run!==cfg.run||view.done||!view.frame)return fail('NO_CURRENT_RUN')
   const i=stockVmIac(view)
   if(!i)return fail('UNQUALIFIED')
   const m=view.mapEvidence
   if(m.nativeEnd<=lastAdmittedEnd||m.nativeEnd>now||now-m.nativeEnd>cfg.maxAgeTicks)return fail('NONCURRENT_WINDOW')
   if(lastEnd!==null&&(m.nativeStart!==lastEnd||m.slot!==lastSlot+1))return fail('WINDOW_DISCONTINUITY')
   const dt=(m.nativeEnd-m.nativeStart)/12000000
   lastEnd=m.nativeEnd;lastSlot=m.slot;lastAdmittedEnd=m.nativeEnd
   const d2=i.hso2.highPct/100,d3=i.hso3.highPct/100
   const p2=failure==='drop-hso2'?0:d2,p3=failure==='drop-hso3'?0:d3
   const target=clamp(cfg.valveRest+cfg.polarity*cfg.valveGain*(p2-p3-(cfg.reference2-cfg.reference3)),0,1)
   valve+=(target-valve)*(-Math.expm1(-dt/cfg.valveTauSec))
   const airDeltaKgH=(valve-cfg.valveRest)*cfg.airRangeKgH
   const torqueNm=cfg.torquePerKgH*airDeltaKgH-loadNm-cfg.viscousNmPerRadS*(rad-rad0)
   const speedGain=(-Math.expm1(-dt*cfg.viscousNmPerRadS/cfg.inertiaKgM2))/cfg.viscousNmPerRadS
   rad=clamp(rad+speedGain*torqueNm,0,2200*Math.PI/30)
   return {scope:'RESEARCH_ONLY',status:'MODELED',output:{valve,airDeltaKgH,rpm:rad*30/Math.PI,torqueNm,d2,d3,
    effectiveD2:p2,effectiveD3:p3,slot:m.slot,nativeEnd:m.nativeEnd,failure}}
  }
 }
}
