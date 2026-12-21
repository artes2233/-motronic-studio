import {warmPlant} from './plant'
export type Receipt={end:number,address:number,raw:number,pc:number,first:number,last:number,count:number,word:number|null,ack:number,latch:number}
export type Row={slot:number,pedal:number,rpm:number,afr:number,torque:number,brake:number,lambdaV:number,injector:number,cut:boolean,
 scale:number|null,next:number|null,control?:Receipt,trial?:Receipt,deltaAfr:number,deltaTorque:number,deltaRpm:number}
export type Study={schema:'fuel-pair/v1',run:string,profile:string,source:'VM_PAIR'|'MODEL',total:number,complete:boolean,delta:number,slots:number,hz:number|null,rows:Row[]}
export function demo(raw:number,delta:number):Study{
 if(!(Number.isInteger(raw)&&raw>=64&&raw<=247&&[0,4,8].includes(delta)))throw Error('Недопустимый пример')
 const base=warmPlant(),test=warmPlant(),rows:Row[]=[]
 let scale=1
 for(let slot=0;slot<350;slot++){
  const pedal=slot<50?0:Math.min(40,(slot-50)*2)
  const x=base(pedal,11,20,false,{fuelScale:1},3000)
  const y=test(pedal,11,20,false,{fuelScale:scale},3000)
  const next=slot>=150&&slot<250?(raw+delta)/raw:1
  rows.push({slot,pedal,rpm:y.rpm,afr:y.model.afr,torque:y.model.torque,brake:y.model.brakeNm,lambdaV:y.model.o2,
   injector:y.model.injector,cut:y.model.fuelCut,scale,next,deltaAfr:y.model.afr-x.model.afr,
   deltaTorque:y.model.torque-x.model.torque,deltaRpm:y.rpm-x.rpm})
  scale=next
 }
 return {schema:'fuel-pair/v1',source:'MODEL',profile:'M50_EXAMPLE_RAW_'+raw,delta,run:crypto.randomUUID().replace(/-/g,''),total:350,slots:350,hz:null,complete:true,rows}
}
function need(ok:boolean){if(!ok)throw Error('Отчёт не прошёл проверку источника, времени или входов')}
export function validateReport(r:Study,run:string,stock:Uint8Array):Study{
 need(!!r&&r.schema==='fuel-pair/v1'&&r.source==='VM_PAIR'&&r.profile==='B25_12MHZ_F0FC_PAIR'&&r.run===run&&/^[a-f0-9]{32}$/.test(run)&&r.hz===12000000&&
  r.delta===8&&r.complete===true&&r.total===350&&r.slots===350&&Array.isArray(r.rows)&&r.rows.length===350)
 const integer=(v:number,min:number,max:number)=>Number.isSafeInteger(v)&&v>=min&&v<=max
 for(let i=0;i<r.rows.length;i++){
  const p=r.rows[i],a=p.control!,b=p.trial!,active=i>=150&&i<250
  need(!!p&&p.slot===i&&!!a&&!!b&&p.pedal===Math.max(0,Math.min((i-50)*2,40))&&typeof p.cut==='boolean'&&
    [p.rpm,p.afr,p.torque,p.brake,p.lambdaV,p.injector,p.deltaAfr,p.deltaTorque,p.deltaRpm].every(Number.isFinite))
  for(const k of ['control','trial'] as const){
   const w=p[k]!,start=i?r.rows[i-1][k]!.end:0
   need(integer(w.end,(i+1)*480000,(i+1)*480000+199)&&integer(w.count,0,65535))
   if(w.address===-1)need(w.raw===-1&&w.first===0&&w.last===0)
   else need(i>=25&&integer(w.address,0xf11c,0xf1db)&&integer(w.first,start,w.end-1)&&integer(w.last,w.first,w.end-1)&&integer(w.pc,0,65535)&&
    w.raw===Math.min(255,stock[w.address-32768]+(k==='trial'&&active?8:0)))
   if(w.count===0)need(w.word===null&&w.ack===0&&w.latch===0)
   else need(integer(w.word!,0,65535)&&integer(w.ack,start,w.end)&&integer(w.latch,0,w.ack-32))
  }
  const k=a.address>=0&&a.address===b.address&&a.pc===b.pc&&a.raw>0&&b.raw>0&&(!active||b.raw>a.raw)&&a.word&&b.word&&a.latch>a.last&&b.latch>b.last?b.word/a.word:0
  const scale=i?r.rows[i-1].next:null
  need(near(p.next,k>=.8&&k<=1.2?k:null)&&near(p.scale,scale))
  if(scale===null||scale===1)need(p.deltaAfr===0&&p.deltaTorque===0&&p.deltaRpm===0)
 }
 return r
}
function near(x:number|null,y:number|null){return x===y||x!==null&&y!==null&&Number.isFinite(x)&&Math.abs(x-y)<1e-10}
export function verdict(r:Study){
 if(r.source==='MODEL')return r.delta===0?'Контроль без изменения':'Расчёт модели'
 const base=r.rows.slice(100,150),change=r.rows.slice(150,250),back=r.rows.slice(300,350)
 const readable=(p:Row)=>p.next!==null&&!p.cut
 const same=(p:Row)=>readable(p)&&p.next===1
 if(!r.complete||[base,change,back].some(rows=>rows.filter(readable).length<5))return 'Недостаточно пар'
 if(base.some(p=>readable(p)&&!same(p)))return 'Расхождение до опыта'
 const matches=change.filter(p=>readable(p)&&p.next!==1&&r.rows[p.slot+1].deltaAfr!==0)
 if(matches.length<3)return 'Эффект не подтверждён'
 const restored=new Set(back.filter(same).map(p=>p.trial!.address))
 if(back.some(p=>readable(p)&&!same(p))||!matches.some(p=>restored.has(p.trial!.address)))return 'Возврат не подтверждён'
 return 'Выход изменился и вернулся'
}
