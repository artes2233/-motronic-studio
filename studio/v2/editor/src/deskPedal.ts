export const pedalPct=(v:number)=>Math.round(Math.max(0,Math.min(100,v)))
export const UP_MS=1200,DOWN_MS=650
export type PedalRamp={origin:number,from:number,at:number,down:boolean}
export const beginRamp=(value:number,now:number):PedalRamp=>({origin:pedalPct(value),from:pedalPct(value),at:now,down:false})
export function position(r:PedalRamp,now:number) {
 const dt=Math.max(0,now-r.at)
 return pedalPct(r.down?Math.max(r.origin,r.from-dt*100/DOWN_MS):r.from+dt*100/UP_MS)
}
export function releaseRamp(r:PedalRamp,now:number,value=position(r,now)):PedalRamp{
 return r.down?r:{...r,from:Math.max(r.origin,pedalPct(value)),at:now,down:true}
}
export function targetRpm(text:string){
 const n=Number(text)
 return text.trim()&&Number.isInteger(n)&&n>=800&&n<=6400?n:null
}
export function ignoresSpace(tag:string,type:string,editable:boolean,role:string){
 return editable||role==='textbox'||role==='dialog'||tag==='TEXTAREA'||tag==='SELECT'||tag==='BUTTON'||tag==='A'||(tag==='INPUT'&&type!=='range')
}
