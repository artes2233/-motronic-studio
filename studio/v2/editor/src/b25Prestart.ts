export type StartProfile='start'|'startiacplus'|'startiacminus'|'startcoupled'|'startcoupledgeo'|'startcoupledv3'|'startcoupledv3experiment'
export type DraftTemps={coolant:string;intake:string}
export const defaultPrestart={coolant:'82',intake:'20'}
export const frostPrestartC=-20
export type FrostIntake=-20|20
export type PreparedView={source:'HOST_MODEL_INPUTS';run:string;preset?:'FROST_LAB'|'TEMPERATURE_ENTRY';requestedCoolantC:number;requestedIntakeC:number;phase:'WAITING_FRAME'|'APPLIED_AT_REST'|'STARTER_SELECTED'|'CLOSED';slot:number|null}
function inRange(v:unknown,max:number):v is number{return typeof v==='number'&&Number.isInteger(v)&&v>=0&&v<=max}
export function readyTemperatures(t:DraftTemps){
 return /^\d{1,3}$/.test(t.coolant)&&/^\d{1,2}$/.test(t.intake)&&inRange(Number(t.coolant),100)&&inRange(Number(t.intake),50)
}
export function startOperation(profile:StartProfile,draft?:DraftTemps,frostIntake?:FrostIntake){
 if(frostIntake!==undefined){
  if(profile!=='start'||draft||frostIntake!==frostPrestartC&&frostIntake!==20)return null
  return {path:frostIntake===frostPrestartC?'startfrost':'startfrostwarmintake',air:frostIntake}
 }
 if(!draft)return {path:profile,air:20}
 if(profile!=='start'||!readyTemperatures(draft))return null
 const coolant=Number(draft.coolant),air=Number(draft.intake)
 return {path:'startprepared/'+coolant+'/'+air,air}
}
type FrostReceipt=PreparedView & {preset:'FROST_LAB';requestedCoolantC:-20;requestedIntakeC:FrostIntake}
export function isFrostPrestart(r:PreparedView|null|undefined,run:string|null):r is FrostReceipt{
 return !!r&&!!run&&r.run===run&&r.source==='HOST_MODEL_INPUTS'&&r.preset==='FROST_LAB'&&
   r.requestedCoolantC===frostPrestartC&&(r.requestedIntakeC===frostPrestartC||r.requestedIntakeC===20)&&
   ['WAITING_FRAME','APPLIED_AT_REST','STARTER_SELECTED','CLOSED'].includes(r.phase)
}
export function qualifiedPrestart(r:PreparedView|null|undefined,run:string|null,frame:{slot:number;rpm:number;air:number;ect:number;model:{starter:boolean}}|null,done:boolean){
 if(!r||!run||r.run!==run||r.source!=='HOST_MODEL_INPUTS')return null
 if(!isFrostPrestart(r,run)&&(r.preset!==undefined&&r.preset!=='TEMPERATURE_ENTRY'||!inRange(r.requestedCoolantC,100)||!inRange(r.requestedIntakeC,50)))return null
 if((r.phase==='CLOSED')!==done||!['WAITING_FRAME','APPLIED_AT_REST','STARTER_SELECTED','CLOSED'].includes(r.phase))return null
 if(r.phase==='APPLIED_AT_REST'&&(!frame||r.slot!==frame.slot||frame.rpm!==0||frame.model.starter||frame.air!==r.requestedIntakeC||frame.ect!==r.requestedCoolantC))
  return {...r,phase:'WAITING_FRAME' as const,slot:null}
 return r
}
export const preparing=(r:PreparedView|null|undefined)=>r?.phase==='WAITING_FRAME'||r?.phase==='APPLIED_AT_REST'
