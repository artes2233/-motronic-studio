import {createHash} from 'node:crypto'
import {spawnSync} from 'node:child_process'
import {copyFileSync,mkdtempSync,readFileSync,rmSync,writeFileSync} from 'node:fs'
import {dirname,join,resolve} from 'node:path'
import {tmpdir} from 'node:os'
import {fileURLToPath} from 'node:url'
import {tape,validate} from '../map-coverage-12mhz/proof.mjs'

const root=resolve(dirname(fileURLToPath(import.meta.url)),'../../../..'),dir=join(root,'studio/windows/v1.3.6/monitor')
const pins={
 '7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'stand_zero.boot.csv':'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83',
 'normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60',
}
const source={
 'engine.cpp':'02bdac60aa7f5868f48db1635f069a82723d7b9b171ecc95e73121eece016614',
 'board.inc':'be8e890258c30f22ccb1c39e6b39eaaed11d096be520ddccfc195ab9ce88cbd3',
 'core58.inc':'ff3bdd1aa81849c1085cc6058dabd091831ed141f357e1c5eb6fe8afab39de0f',
 'ranges.inc':'e62511325884638a6d488142afb3cea363193a96951f164c1cd21d69ff0873d0',
}
const modelPin='2bd551c9751341b1d8b56c543a3ec0f94ab4d84af877b03c2eed7e856c36b354'
const sha=b=>createHash('sha256').update(b).digest('hex'),check=(x,s)=>{if(!x)throw Error(s)}
const pin=(path,d)=>{const b=readFileSync(path);check(sha(b)===d,'Source/profile differs: '+path.split('/').at(-1));return b}
const cmd=(args,rest={})=>{
 const r=spawnSync(args[0],args.slice(1),{encoding:'utf8',timeout:70000,maxBuffer:12_000_000,...rest})
 if(r.error)throw r.error
 return r
}
const step=(name,seconds,pedal,load,air=50,hold=0,crank=false)=>({name,seconds,pedal,load,air,hold,crank})
const idle=step('START_AND_IDLE',10,0,11)
const hot=[step('START_AND_IDLE',5,0,11),step('HEAT',25,55,50,50,3200)]
const drag=(seconds,load)=>step('BRAKE',seconds,0,load)
const release=step('RELEASE_BRAKE',3,0,11)
const slowCrank=step('REQUEST_RESTART',5,0,11,50,0,true)
const plan=[
 ['power-on-no-crank',[idle],42],
 ['idle-50-normal',[idle,drag(3,50),release],null],
 ['idle-55-boundary',[idle,drag(4,55),release],null],
 ['idle-59-boundary',[idle,drag(3,59),release],null],
 ['idle-60-off-before',[idle,drag(3,60)],332],
 ['idle-60-first-crossing',[idle,drag(3,60)],333],
 ['idle-60-short-then-release',[idle,drag(.8,60),release],null],
 ['hot-60-restart',[...hot,drag(3,60),slowCrank],null],
 ['hot-brake-delayed-60',[...hot,release,drag(5,60),slowCrank],null],
]
function readable(r){
 return {stage:r.name,pedal:r.pedal,load:r.load,airModelC:r.air,coolantModelC:Math.round(r.ect*1000)/1000,
  rpmModel:r.rpm/1000,starterModel:r.starter,modeledOverrun:r.cut}
}
export function edge(rows){
 let moved=false
 for(let i=0;i<rows.length;i++){
  if(rows[i].rpm>=40000)moved=true
  if(moved&&rows[i].rpm<40000)return i
 }
 return null
}
export function summarize(rows,native,stderr,receipt){
 const count=receipt.windows??receipt.completedWindows,frames=native.split(/\r?\n/).filter(x=>x.startsWith('S ')).map(x=>x.split(' ').slice(1).map(Number))
 check(frames.length===count,'Receipt framing mismatch')
 const confirmedTail=frames.slice(-5).map(f=>({window:f[0],nativeEndTick:f[2],rpmEcuCd:f[6]*40,...readable(rows[f[0]])}))
 const match=/^VM_FAULT cycle=(\d+) pc=0x([\da-f]+) /.exec(stderr.trim())
 const restartPlan=rows.findIndex(r=>r.name==='REQUEST_RESTART'&&r.starter)
 const firstCross=edge(rows)
 return {status:receipt.status,requestedWindows:rows.length,completedWindows:count,
  confirmedTail,nextUnconfirmedWindow:count<rows.length?{window:count,...readable(rows[count])}:null,
  firstRequestedSub40AfterMotion:firstCross,
  requestedRestartWindow:restartPlan<0?null:restartPlan,
  restartWindowCompleted:restartPlan>=0&&restartPlan<count,
  fault:receipt.fault??null,
  faultOffsetFromLastConfirmedTicks:match&&confirmedTail.length?Number(match[1])-confirmedTail.at(-1).nativeEndTick:null,
  lastEcuCdAfterRelease:receipt.status==='CLEAN_OFF'&&confirmedTail.at(-1)?.stage==='RELEASE_BRAKE'?confirmedTail.at(-1).rpmEcuCd:null}
}
function main(runtime,scenarios=[]){
 check(process.platform==='linux','Isolated Linux required')
 check(new Set(scenarios).size===scenarios.length&&scenarios.every(x=>plan.some(([id])=>id===x)),'Unknown or duplicate scenario')
 const selected=scenarios.length?plan.filter(([id])=>scenarios.includes(id)):plan
 for(const [f,p] of Object.entries(source))pin(join(dir,f),p)
 pin(join(root,'studio/v2/editor/src/plant.ts'),modelPin)
 const model=JSON.parse(pin(join(runtime,'normal_dme31.json'),pins['normal_dme31.json']))
 check(model.ntc.length===1024,'NTC profile')
 const index=new Map(readFileSync(join(root,'studio/windows/v1.3.6/tests/fixtures/data/tracker/body-index.csv'),'utf8').trim().split(/\r?\n/).slice(1).map(l=>{
  const [i,tag,,lo,hi]=l.split(',');return [+i,{tag,lo:parseInt(lo,16),hi:parseInt(hi,16)}]
 }))
 check(index.size===99,'Exact catalog')
 const w=mkdtempSync(join(tmpdir(),'bd7e-native-'))
 try{
  const rt=mkdtempSync(join(w,'rt-')),bin=join(w,'worker')
  for(const f of ['7951.bin','mask.bin','stand_zero.boot.csv']){pin(join(runtime,f),pins[f]);copyFileSync(join(runtime,f),join(rt,f))}
  check(cmd(['g++','-O2','-std=c++17','-static','-DMOTRONIC_MODEL_HZ=12000000ULL','-DMOTRONIC_B25_COMPAT',join(dir,'engine.cpp'),'-o',bin]).status===0,'Build failure')
  const runs=[]
  for(const [scenario,steps,end] of selected){
   const rows=tape(steps,model.ntc).slice(0,end??undefined)
   const text=rows.map(x=>[1,x.rpm,...x.raw].join(' ')).join('\n')+'\n0 0 0 0 0 0 0 0\n'
   const a=cmd(['unshare','-Urn','--','bwrap','--die-with-parent','--clearenv','--ro-bind',rt,'/runtime','--ro-bind',bin,'/monitor','--dev','/dev','--chdir','/runtime','/monitor','stand_zero.boot.csv'],{input:text})
   const r=validate(a.stdout,a.stderr,a.status,rows,index,readFileSync(join(rt,'7951.bin')))
   const brief=summarize(rows,a.stdout,a.stderr,r)
   runs.push({scenario,steps,...brief})
   console.error(scenario,JSON.stringify({state:brief.status,n:brief.completedWindows,cross:brief.firstRequestedSub40AfterMotion,last:brief.confirmedTail.at(-1)?.rpmModel,
    plannedNext:brief.nextUnconfirmedWindow?.rpmModel,bd7e:brief.fault?.pc,offset:brief.faultOffsetFromLastConfirmedTicks,releaseCD:brief.lastEcuCdAfterRelease}))
  }
  check(runs.some(x=>x.status==='CLEAN_OFF'&&x.completedWindows>0),'No actual native windows')
  return {schema:'motronic-bd7e-model-boundary/v1',scope:'fresh ordinary virtual inputs; no native changes; no physical ECU',clockHz:12000000,
   sourceCommit:'c9e75be30fe929a69ff605b75ce7c3dcf74e8f59',workerSha:sha(readFileSync(bin)),source,modelPin,pins,
   limitations:['Model numbers are applied parameters only when the corresponding S window completed. The fault-window input is a request without completion.',
    'BD7E is a native reset indication, not proof of a specific internal condition. No native behavior filtered or continued after reset.'],runs}
 }finally{rmSync(w,{recursive:true,force:true})}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 check(process.argv.length>=4,'node check.mjs PINNED_RUNTIME /tmp/bd7e.json [case ...]')
 const result=main(resolve(process.argv[2]),process.argv.slice(4))
 writeFileSync(resolve(process.argv[3]),JSON.stringify(result,null,2)+'\n',{flag:'wx',mode:0o600})
}
