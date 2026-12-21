import {createDiagnosticStatusAdapter} from './diagnosticStatusAdapter'
const id=(n:number)=>String(n).padStart(2,'0')
const ids=Array.from({length:34},(_,i)=>id(i+1))
const span=(a:number,b:number)=>ids.slice(a-1,b)
const groups={
 JOINT_VM:['06','07',...span(18,25)], ISOLATED_VM:['26','27','34'],
 METADATA_ONLY:['02'], LIFECYCLE_ONLY:['01','33'], BLOCKED_PROFILE:['30'],
 NOT_ADMITTED:['03','04','05'], DISABLED_STATE_CHANGE:[...span(8,17),'28','29','31','32']
}
const rows=createDiagnosticStatusAdapter(
 Object.entries(groups).flatMap(([status,ids])=>ids.map(id=>({id,status}))),ids,{
 profile:'stock_vm_dme31',
 romSha256:'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 maskSha256:'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
 }).rows
export function stockCatalogStatuses(jobs:readonly {id:string}[]){
 if(jobs.length!==ids.length||jobs.some((j,i)=>j.id!==ids[i]))return new Map<string,string>()
 return new Map(rows.map(r=>[r.id,r.label]))
}
