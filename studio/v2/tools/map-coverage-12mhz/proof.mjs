import {spawnSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {copyFileSync,mkdtempSync,readFileSync,rmSync,writeFileSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {resolve,join,dirname} from 'node:path'
import {fileURLToPath} from 'node:url'
import {throttleVoltage,warmPlant} from '../../editor/src/plant.ts'
const root=resolve(dirname(fileURLToPath(import.meta.url)),'../../../..')
const monitor=join(root,'studio/windows/v1.3.6/monitor'),clockHz=12000000,ticks=480000,pre=42
const sha=b=>createHash('sha256').update(b).digest('hex')
const assets={
 '7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'stand_zero.boot.csv':'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83',
 'normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60',
}
const sources={
 'engine.cpp':'02bdac60aa7f5868f48db1635f069a82723d7b9b171ecc95e73121eece016614',
 'board.inc':'be8e890258c30f22ccb1c39e6b39eaaed11d096be520ddccfc195ab9ce88cbd3',
 'core58.inc':'ff3bdd1aa81849c1085cc6058dabd091831ed141f357e1c5eb6fe8afab39de0f',
 'ranges.inc':'e62511325884638a6d488142afb3cea363193a96951f164c1cd21d69ff0873d0',
}
const modelPin='2bd551c9751341b1d8b56c543a3ec0f94ab4d84af877b03c2eed7e856c36b354'
const targets=new Set([7,12,23,24,31,32,56,77,88,91]),controls=new Set([1,2,8,9,13,27,33,58,64,73,80,85])
const step=(name,seconds,pedal,load,air,hold=0,crank=false)=>({name,seconds,pedal,load,air,hold,crank})
const s=(seconds,air=20)=>step('START_AND_IDLE',seconds,0,11,air)
const plans=[
 ['warm-idle',[s(12),step('IDLE_BRAKE',7,0,34,20),step('IDLE_UNLOAD',5,0,0,20)]],
 ['intake-zero',[s(13,0),step('START_WARMUP',12,0,11,0)]],
 ['intake-fifty',[s(10,50),step('IDLE_BRAKE',10,0,60,50),step('IDLE_UNLOAD',5,0,0,50)]],
 ['progressive-load',[s(6),step('PART_LOAD_1',5,18,34,20,1600),step('PART_LOAD_2',6,31,34,20,2200),step('PART_LOAD_3',7,45,50,20,2800),step('LIFT',7,0,11,20)]],
 ['steps-and-overrun',[s(6),step('LOAD_WARM',6,25,20,20,1700),step('LOAD_TO_3K',8,45,20,20,3000),step('LIFT_AND_OVERRUN',7,0,0,20),step('LOAD_RETURN',6,32,11,20,2200),step('LIFT_TO_IDLE',6,0,11,20)]],
 ['twice-blip',[s(5),step('BLIP_1',2,45,11,20,2400),step('CLOSED_1',6,0,11,20),step('BLIP_2',2,65,11,20,2800),step('CLOSED_2',7,0,11,20)]],
 ['loaded-warmup',[s(7,45),step('HEAT_1',14,45,34,45,2600),step('HEAT_2',14,55,50,45,3200),step('WARM_IDLE',13,0,11,45)]],
 ['high-pedal',[s(7),step('RAMP_1',5,32,34,20,1900),step('RAMP_2',5,55,50,20,2700),step('HIGH_1',6,80,60,20,3400),step('HIGH_2',6,96,60,20,3900),step('CLOSED',8,0,11,20)]],
 ['hot-recrank-quick',[s(5,50),step('HEAT',25,55,50,50,3200),step('STALL_ON_BRAKE',3,0,60,50),step('HOT_CRANK',9,0,11,50,0,true),step('AFTER_HOT_CRANK',6,0,11,50)]],
 ['hot-recrank-soak',[s(5,50),step('HEAT',25,55,50,50,3200),step('STOPPED_AFTER_BRAKE',10,0,60,50),step('SOAK_CRANK',7,0,11,50,0,true),step('AFTER_SOAK_CRANK',8,0,11,50)]],
]
const need=(ok,msg)=>{if(!ok)throw Error(msg)}
const v=(x,scale,offset=0)=>Math.max(0,Math.min(1023,Math.round((x-offset)/scale)))
const h=x=>x.toString(16).toUpperCase().padStart(4,'0'),one=x=>Math.round(x*10)/10
export function tape(steps,ntc){
 let plant=warmPlant()
 const temp=c=>{let best=Infinity,k=-1;ntc.forEach((x,i)=>{const d=Math.abs(x-Math.round(c));if(d<best){best=d;k=i}});return k}
 const air=steps[0].air,rows=Array.from({length:pre},()=>({name:'POWER_ON_STATIONARY',pedal:0,load:11,air,hold:0,
  rpm:0,ect:82,starter:false,cut:false,raw:[0,v(throttleVoltage(0),.005),v(12.6,.017025),v(.45,.00125),temp(air),temp(82)]}))
 for(const {name,seconds,pedal,load,air,hold,crank} of steps){
  need([pedal,load,air].every((x,i)=>Number.isInteger(x)&&x>=0&&x<=[100,60,50][i]),'Model control bounds')
  for(let i=0;i<seconds*25;i++){
   const r=plant(pedal,load,air,rows.length===pre||(i===0&&crank),{},hold),m=r.model
   rows.push({name,pedal,load,air,hold,rpm:Math.round(r.rpm*1000),ect:r.ect,starter:m.starter,cut:m.fuelCut,
    raw:[v(m.mafV,.003175,1.899),v(m.tpsV,.005),v(m.battery,.017025),v(m.o2,.00125),temp(air),temp(r.ect)]})
  }
 }
 need(rows.length<=1800&&rows.every(x=>x.raw.every(y=>Number.isInteger(y)&&y>=0&&y<=1023)),'Bounded windows and model sensor codes')
 return rows
}
export function brief(rows){return rows.length?{
 iatSetpoints:[...new Set(rows.map(x=>x.air))],
 modelEctRange:[one(Math.min(...rows.map(x=>x.ect))),one(Math.max(...rows.map(x=>x.ect)))],
 modelRpmRange:[Math.round(Math.min(...rows.map(x=>x.rpm))/1000),Math.round(Math.max(...rows.map(x=>x.rpm))/1000)],
 modelStarterWindows:rows.flatMap((x,i)=>x.starter&&(!i||!rows[i-1].starter)?[{window:i,stage:x.name,ectC:one(x.ect)}]:[]),
 }:null}
const ints=x=>{need(x.every(s=>/^\d+$/.test(s)&&Number.isSafeInteger(+s)),'Counter format');return x.map(Number)}
export function validate(stdout,stderr,status,rows,index,rom){
 let slot=0,last=0,steps=0,off=false,cds=[],crank=0,overrun=0
 const pending=[],seen=new Map()
 for(const l of stdout.split(/\r?\n/).filter(Boolean)){
  need(!off,'Post-OFF receipt')
  const [type,...p]=l.split(' '),a=ints(p)
  if(type==='H'){
   const [id,n,t,pc,addr,b]=a,r=index.get(id)
   need(a.length===6&&r&&n>0&&pc>0&&pc<=65535&&addr>=r.lo&&addr<r.hi&&rom[addr-32768]===b&&
    pending.length<99&&!pending.some(x=>x.id===id),'Invalid PC/body/ROM-byte witness')
   pending.push({id,n,t,pc,addr});continue
  }
  if(type==='S'){
   const [i,lo,hi,k,rpm,n,cd,...rest]=a,x=rows[slot]
   need(a.length===14&&x&&i===slot&&lo===last&&hi>lo&&hi>=(i+1)*ticks&&hi<(i+1)*ticks+200&&k>steps&&rpm===x.rpm,'Window continuity/clock/echo')
   need(n===pending.length&&pending.every(m=>m.t>=lo&&m.t<hi)&&[cd,...rest].every(y=>y<=255)&&(!n||slot>=25&&rpm>=40000),'Stale, invalid or gated hit')
   for(const w of pending){
    if(!seen.has(w.id))seen.set(w.id,{id:w.id,count:0,window:slot,stage:x.name,pc:h(w.pc),address:h(w.addr),
     input:{pedal:x.pedal,load:x.load,intakeC:x.air,ectModelC:one(x.ect),holdModelRpm:x.hold,starter:x.starter,modelRpm:Math.round(x.rpm/1000),ecuCdRpm:cd*40}})
    seen.get(w.id).count+=w.n
   }
   if(cd)cds.push(cd*40)
   if(x.starter&&slot>=25&&rpm>=40000)crank++
   if(x.cut&&rpm>=1800000)overrun++
   pending.length=0;slot++;last=hi;steps=k;continue
  }
  need(type==='OFF'&&a.length===2&&slot===rows.length&&a[0]===slot&&a[1]===last&&!pending.length,'Off or unknown receipt')
  off=true
 }
 if(!off||status!==0||stderr.trim()){
  const m=/^VM_FAULT cycle=(\d+) pc=0x([a-f\d]+) reset=(\d+) watchdog=(\d+) drops=(\d+) overruns=(\d+) collisions=(\d+)/.exec(stderr.trim())
  return {status:'EXCLUDED_NO_CLEAN_OFF',completedWindows:slot,requestedWindows:rows.length,
   fault:m?{pc:m[2].toUpperCase(),reset:+m[3],watchdog:+m[4],drops:+m[5],overruns:+m[6],collisions:+m[7]}:null}
 }
 const witnesses=set=>[...seen.values()].filter(w=>set.has(w.id))
 return {status:'CLEAN_OFF',windows:slot,nativeSeconds:one(last/clockHz),mapIds:[...seen.keys()].sort((a,b)=>a-b),modeledCrankObservedWindows:crank,
  modelOverrunWindows:overrun,ecuNonzeroCdWindows:cds.length,ecuCdRange:cds.length?[Math.min(...cds),Math.max(...cds)]:null,
  targets:witnesses(targets),controls:witnesses(controls)}
}
const execute=(args,config={})=>{
 const r=spawnSync(args[0],args.slice(1),{encoding:'utf8',timeout:120000,maxBuffer:36000000,...config})
 if(r.error)throw r.error
 return r
}
const pinned=(p,s,max=700000)=>{const b=readFileSync(p);need(b.length&&b.length<=max&&sha(b)===s,'Fingerprint mismatch: '+p.split('/').at(-1));return b}
const flags=['-O2','-std=c++17','-static','-DMOTRONIC_MODEL_HZ=12000000ULL','-DMOTRONIC_B25_COMPAT']
export function run(runtime){
 need(process.platform==='linux'&&+process.versions.node.split('.')[0]>=24,'Requires isolated Linux + Node 24')
 const tmp=mkdtempSync(join(tmpdir(),'b25-read-'))
 try{
  for(const [path,sig] of Object.entries(sources))pinned(join(monitor,path),sig)
  pinned(join(root,'studio/v2/editor/src/plant.ts'),modelPin)
  for(const [file,sig] of Object.entries(assets))pinned(join(runtime,file),sig)
  const rom=pinned(join(runtime,'7951.bin'),assets['7951.bin'],32768)
  const {ntc}=JSON.parse(pinned(join(runtime,'normal_dme31.json'),assets['normal_dme31.json'],30000))
  need(ntc.length===1024&&ntc.every(Number.isInteger),'NTC profile')
  const rt=mkdtempSync(join(tmp,'rt-'));for(const x of ['7951.bin','mask.bin','stand_zero.boot.csv'])copyFileSync(join(runtime,x),join(rt,x))
  const worker=join(tmp,'monitor')
  need(execute(['g++',...flags,join(monitor,'engine.cpp'),'-o',worker]).status===0,'Build failed')
  const index=new Map(readFileSync(join(root,'studio/windows/v1.3.6/tests/fixtures/data/tracker/body-index.csv'),'utf8').trim()
   .split(/\r?\n/).slice(1).map(l=>{const [id,tag,,lo,hi]=l.split(',');return [+id,{tag,lo:parseInt(lo,16),hi:parseInt(hi,16)}]}))
  need(index.size===99&&[...index.values()].reduce((n,x)=>n+x.hi-x.lo,0)===1565,'Wrong stock geometry')
  const runs=[],all=new Set()
  for(const [scenario,steps] of plans){
   const rows=tape(steps,ntc),input=rows.map(r=>['1',r.rpm,...r.raw].join(' ')).join('\n')+'\n0 0 0 0 0 0 0 0\n'
   const w=execute(['unshare','-Urn','--','bwrap','--die-with-parent','--clearenv','--ro-bind',rt,'/runtime','--ro-bind',worker,'/monitor',
    '--dev','/dev','--chdir','/runtime','/monitor','stand_zero.boot.csv'],{input})
   const r=validate(w.stdout,w.stderr,w.status,rows,index,rom)
   r.mapIds?.forEach(i=>all.add(i));runs.push({scenario,steps,plannedModelInput:brief(rows),completeNativeModelInput:brief(rows.slice(0,r.windows??r.completedWindows)),...r})
   process.stderr.write(JSON.stringify({scenario,status:r.status,windows:r.windows??r.completedWindows,mapCount:r.mapIds?.length,fault:r.fault})+'\n')
  }
  need(runs.some(r=>r.status==='CLEAN_OFF'&&r.controls.length),'No live positive control; inspect sandbox availability')
  const labels=x=>[...x].sort((a,b)=>a-b).map(id=>({id,tag:index.get(id).tag}))
  const readTargets=[...targets].filter(id=>all.has(id)),readControls=[...controls].filter(id=>all.has(id))
  for(const [f,p] of Object.entries(assets))pinned(join(runtime,f),p)
  return {schema:'motronic-B25-12mhz-map-coverage/v1',scope:'FRESH_STOCK_LINUX_VIRTUAL_WINDOWS_ONLY',clockHz,
   sourceCommit:'c9e75be30fe929a69ff605b75ce7c3dcf74e8f59',sources,modelPin,assets,flags,workerSha:sha(readFileSync(worker)),
   totals:{scenarios:runs.length,clean:runs.filter(r=>r.status==='CLEAN_OFF').length,readMaps:all.size,readControls:readControls.length,
    readTargets:readTargets.length,completedCleanWindows:runs.reduce((n,r)=>n+(r.windows??0),0)},freshObserved:labels(all),targetsRead:labels(readTargets),
   targetsNotObserved:labels([...targets].filter(id=>!all.has(id))),runs}
 }finally{rmSync(tmp,{force:true,recursive:true})}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 need(process.argv.length===4,'node proof.mjs EXACT_LOCAL_RUNTIME /tmp/result.json')
 const report=run(resolve(process.argv[2]))
 writeFileSync(resolve(process.argv[3]),JSON.stringify(report,null,2)+'\n',{mode:0o600,flag:'wx'})
 console.log(JSON.stringify(report.totals))
}
