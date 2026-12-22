import {readFileSync,mkdtempSync,copyFileSync,rmSync,writeFileSync} from 'node:fs'
import {spawnSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {tmpdir} from 'node:os'
import {dirname,join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {tape,validate} from '../map-coverage-12mhz/proof.mjs'

const tool=dirname(fileURLToPath(import.meta.url)),root=resolve(tool,'../../../..')
const monitor=join(root,'studio/windows/v1.3.6/monitor')
const must=(x,m)=>{if(!x)throw Error(m)}
const hash=b=>createHash('sha256').update(b).digest('hex')
const exec=(parts,other={})=>{
 const r=spawnSync(parts[0],parts.slice(1),{encoding:'utf8',timeout:45000,maxBuffer:9_000_000,...other})
 if(r.error)throw r.error
 return r
}
export function qualify(rows,stdout,receipt,threshold){
 must(receipt.status==='CLEAN_OFF'&&receipt.windows===rows.length,'No qualified complete starter session')
 const s=stdout.split(/\r?\n/).filter(x=>x.startsWith('S ')).map(x=>x.split(' ').slice(1).map(Number))
 must(s.length===rows.length&&s.every((x,i)=>x.length===14&&x[0]===i&&x[4]===rows[i].rpm&&Number.isInteger(x[8])&&x[8]>=0&&x[8]<=255),
  'Wrong named normal worker window or D4 code')
 const starting=s.filter((x,i)=>rows[i].starter&&rows[i].rpm>=40000&&i>=25)
 const after=s.filter((x,i)=>!rows[i].starter&&rows[i].rpm>=40000&&i>=25)
 must(starting.length>0&&after.length>0,'No qualified crank and running windows')
 return {qualifiedCrankWindows:starting.length,qualifiedLaterWindows:after.length,
  crankWindowsAboveRequiredD4:starting.filter(x=>x[8]>threshold).length,
  laterWindowsAboveRequiredD4:after.filter(x=>x[8]>threshold).length,
  targetReads:receipt.mapIds.filter(n=>[23,24,31,32].includes(n)),
  positiveControls:receipt.mapIds.filter(n=>[1,2,28,29,30].includes(n))}
}

function run(runtime){
 must(process.platform==='linux','Requires isolated Linux')
 const stat=exec(['python3','-B',join(tool,'verify_triggers.py'),'--runtime',runtime,'--monitor-source',monitor])
 must(stat.status===0,'Exact static/profile proof failed')
 const gate=JSON.parse(stat.stdout).selectionFacts.hotBitStrictUnsignedD4Threshold
 const cfg=readFileSync(join(runtime,'normal_dme31.json'))
 must(hash(cfg)==='fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60','Exact NTC profile')
 must(hash(readFileSync(join(root,'studio/v2/editor/src/plant.ts')))==='2bd551c9751341b1d8b56c543a3ec0f94ab4d84af877b03c2eed7e856c36b354','Exact plant')
 const {ntc}=JSON.parse(cfg),rom=readFileSync(join(runtime,'7951.bin'))
 const geom=join(root,'studio/windows/v1.3.6/tests/fixtures/data/tracker/body-index.csv')
 const index=new Map(readFileSync(geom,'utf8').trim().split(/\r?\n/).slice(1).map(l=>{
  const [id,tag,,lo,hi]=l.split(',');return [+id,{tag,lo:parseInt(lo,16),hi:parseInt(hi,16)}]
 }))
 const tmp=mkdtempSync(join(tmpdir(),'b25-starter-gate-'))
 try{
  const data=mkdtempSync(join(tmp,'data-')),worker=join(tmp,'worker')
  for(const f of ['7951.bin','mask.bin','stand_zero.boot.csv'])copyFileSync(join(runtime,f),join(data,f))
  must(exec(['g++','-O2','-std=c++17','-static','-DMOTRONIC_MODEL_HZ=12000000ULL','-DMOTRONIC_B25_COMPAT',join(monitor,'engine.cpp'),'-o',worker]).status===0,'Worker build failed')
  const runs=[0,20,50].map(air=>{
   const rows=tape([{name:'START',seconds:5,pedal:0,load:11,air,hold:0,crank:false}],ntc)
   const input=rows.map(r=>[1,r.rpm,...r.raw].join(' ')).join('\n')+'\n0 0 0 0 0 0 0 0\n'
   const p=exec(['unshare','-Urn','--','bwrap','--die-with-parent','--clearenv','--ro-bind',data,'/runtime','--ro-bind',worker,'/monitor','--dev','/dev','--chdir','/runtime','/monitor','stand_zero.boot.csv'],{input})
   const r=validate(p.stdout,p.stderr,p.status,rows,index,rom)
   return {airModelC:air,initialCoolantModelC:82,normalWindowCount:rows.length,...qualify(rows,p.stdout,r,gate)}
  })
  return {schema:'motronic-b25-starter-gate/v1',scope:'fresh ordinary stock virtual starts, not actual hot restart',
   clockHz:12000000,source:'ordinary S window D4 predicate aggregate only',thresholdRule:'strict unsigned D4 > '+gate+'; no degrees conversion',runs,
   note:'No BF byte was read, no coolant override, no RAW values or UART. Outcome reflects completed windows, not every in-window firmware instruction.'}
 }finally{rmSync(tmp,{recursive:true,force:true})}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 must(process.argv.length===4,'node starter-gate.mjs EXACT_LOCAL_RUNTIME /tmp/starter-proof.json')
 const report=run(resolve(process.argv[2]))
 writeFileSync(resolve(process.argv[3]),JSON.stringify(report,null,2)+'\n',{mode:0o600,flag:'wx'})
 console.log(JSON.stringify(report))
}
