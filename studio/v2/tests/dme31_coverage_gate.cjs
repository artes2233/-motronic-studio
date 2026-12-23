'use strict'
// Static production-boundary audit only. No HTTP, guest, PRG or physical ECU.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
function audit(read){
 const jobs=JSON.parse(read('data/dme31-jobs.json')).jobs
 const code=read('editor/src/dme31CatalogStatus.ts')
 const {stripTypeScriptTypes}=require('node:module')
 const table=code.slice(code.indexOf('const id='),code.indexOf('const rows='))
 const js=stripTypeScriptTypes?stripTypeScriptTypes(table):require('../editor/node_modules/typescript').transpile(table)
 const categories=require('node:vm').runInNewContext(js+';groups')
 const expected={
  JOINT_VM:['IDENT','FS_LESEN','STATUS_LMM_VOLT','STATUS_DKP_VOLT','STATUS_ZUENDWINKEL','STATUS_L_SONDE','STATUS_MOTORDREHZAHL','STATUS_MOTORTEMPERATUR','STATUS_AN_LUFTTEMPERATUR','STATUS_UBATT'],
  ISOLATED_VM:['STATUS_GESCHWINDIGKEIT','STATUS_DIGITAL','STATUS_LAST'],
  METADATA_ONLY:['INFO'],LIFECYCLE_ONLY:['INITIALISIERUNG','DIAGNOSE_ENDE'],
  BLOCKED_PROFILE:['CO_ABGLEICH_LESEN'],NOT_ADMITTED:['RAM_LESEN','ROM_LESEN','ADC_LESEN'],
  DISABLED_STATE_CHANGE:['FS_LOESCHEN',...Array.from({length:6},(_,i)=>'STEUERN_EV_'+(i+1)),
   'STEUERN_TEV','STEUERN_LL_STELLER','STEUERN_LSH','UPROG_EIN','UPROG_AUS','CO_ABGLEICH_VERSTELLEN','CO_ABGLEICH_PROGRAMMIEREN']
 }
 assert.equal(jobs.length,34)
 assert.deepEqual(jobs.map(j=>j.id),Array.from({length:34},(_,i)=>String(i+1).padStart(2,'0')))
 assert.equal(new Set(jobs.map(j=>j.name)).size,34)
 assert.deepEqual(Object.keys(categories).sort(),Object.keys(expected).sort())
 const names=new Map()
 for(const [kind,ids] of Object.entries(categories)){
  assert.deepEqual(Array.from(ids,i=>jobs[Number(i)-1]?.name).sort(),expected[kind].slice().sort(),kind)
  for(const i of ids){assert.ok(!names.has(i));names.set(i,kind)}
 }
 assert.equal(names.size,34)
 const wired=expected.JOINT_VM.filter(n=>n.startsWith('STATUS_')).sort()
 const prodChannels=[...read('host/NamedDiagChannels.cs').matchAll(/new Channel\("([A-Z0-9_]+)"/g)].map(m=>m[1]).sort()
 const editorChannels=[...read('editor/src/dme31Data.ts').matchAll(/^\s*(STATUS_[A-Z0-9_]+):\{/gm)].map(m=>m[1]).sort()
 assert.deepEqual(prodChannels,wired,'worker named read surface drift')
 assert.deepEqual(editorChannels,wired,'editor named read surface drift')
 const session=read('editor/src/Dme31Session.tsx')
 const diagCalls=[...session.matchAll(/\bcall\('([^']+)'/g)].map(m=>m[1])
 assert.deepEqual([...new Set(diagCalls)].sort(),['end/','start','state/'])
 assert.equal((session.match(/\bcall\(/g)||[]).length,diagCalls.length+1,'review newly non-literal diagnostic dispatch')
 const host=read('host/Studio.cs')
 const dispatch=host.slice(host.indexOf(' internal string Dispatch('),host.indexOf('   string[] fields=op.Split'))
 assert.ok(dispatch.length>0)
 assert.deepEqual([...dispatch.matchAll(/op=="(diag\/[^"]+)"/g)].map(m=>m[1]),['diag/start'])
 assert.ok(dispatch.includes('a.Length==3&&diag!=null&&diag.Id==a[2]&&(a[1]=="state"||a[1]=="end")'),'same-run host allowlist missing')
 assert.deepEqual([...dispatch.matchAll(/a\[1\]=="([^"]+)"/g)].map(m=>m[1]),['state','end','end'])
 const native=read('host/Dme31WinSession.cs')
 const stand=read('host/NamedDiagStand.cs')
 assert.ok(/capabilities=new\{readDtc=open,readDtcMode="AUTOMATIC"\}/.test(native))
 assert.ok(/s\.FaultDone/.test(native)&&/linked\.Count==8&&!linked\.FaultDone\)send=linked\.IssueFault/.test(stand))
 for(const j of jobs){
  const group=names.get(j.id)
  if(j.scope==='MUTATING'){
   assert.equal(group,'DISABLED_STATE_CHANGE')
   // Local exercises may name a catalog entry; the native allowlist above must not expose it.
   assert.ok(!diagCalls.includes(j.name)&&!dispatch.includes(j.name)&&!prodChannels.includes(j.name),'mutating catalog item present in native dispatch')
  }else assert.notEqual(group,'DISABLED_STATE_CHANGE')
 }
 const role={IDENT:'virtual identity after start',FS_LESEN:'automatic read after 8 channels',
  INITIALISIERUNG:'session open, not PRG job',DIAGNOSE_ENDE:'session close, not PRG job'}
 return jobs.map(j=>({id:j.id,name:j.name,category:names.get(j.id),uiOperation:wired.includes(j.name)?'same-run named read':role[j.name]??'none',scope:j.scope,catalogProof:j.proof}))
}
if(require.main===module){
 const root=path.join(__dirname,'..')
 const read=p=>fs.readFileSync(path.join(root,p),'utf8')
 const report=audit(read)
 const negatives=[
  ['data/dme31-jobs.json','"name": "STATUS_LAST"','"name": "STATUS_ECU_NOT_REAL"'],
  ['editor/src/dme31CatalogStatus.ts',"ISOLATED_VM:['26','27','34']","ISOLATED_VM:['26','27']"],
  ['host/NamedDiagChannels.cs','"STATUS_MOTORDREHZAHL"','"FS_LOESCHEN"'],
  ['editor/src/Dme31Session.tsx',"call('start')","call('clear')"],
  ['host/Studio.cs','a[1]=="state"||a[1]=="end"','a[1]=="state"||a[1]=="end"||a[1]=="clear"'],
  ['host/Dme31WinSession.cs','readDtcMode="AUTOMATIC"','readDtcMode="MUTATING"']
 ]
 for(const [p,from,to] of negatives){
  assert.ok(read(p).includes(from),p)
  assert.throws(()=>audit(q=>q===p?read(q).replace(from,to):read(q)))
 }
 if(process.argv.includes('--table'))
  console.log('| ID | Entry | UI evidence category | Operation |\n|---|---|---|---|\n'+report.map(r=>'| '+[r.id,r.name,r.category,r.uiOperation].join(' | ')+' |').join('\n'))
 else console.log('PASS: 34 documented entries; 8 named reads, identity, automatic fault read; 14 mutating entries disabled; 6 negative controls. Static audit; no VM run.')
}
module.exports={audit}
