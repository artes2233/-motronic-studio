import test from 'node:test'
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {mkdtempSync,writeFileSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {analyzeMsl,contractTemplate,inspectMsl,parseMsl,reopenMslReport} from './msl-evidence.mjs'
import {mslDemo,mslDemoContract} from './msl-demo.mjs'
const digest=s=>createHash('sha256').update(s).digest('hex')
function run(edit,{log=mslDemo(),different=false}={}){
 const sha=digest(log),meta=mslDemoContract(sha);edit?.(meta)
 return analyzeMsl(log,meta,{logSha256:different?'a'.repeat(64):sha,contractSha256:digest(JSON.stringify(meta))})
}
function alter(col,fn){
 const lines=mslDemo().split('\r\n'),names=lines[1].split('\t'),j=names.indexOf(col)
 assert.ok(j>=0)
 for(let i=3;i<lines.length-1;i++){const cells=lines[i].split('\t'); cells[j]=String(fn(cells[j],i-3));lines[i]=cells.join('\t')}
 return lines.join('\r\n')
}
test('native MSL headers, units, CRLF and declared origin remain format-only',()=>{
 const s=inspectMsl(mslDemo());assert.equal(s.admission,'FORMAT_ONLY');assert.equal(s.rows,121)
 assert.deepEqual(s.ratioChannels,[{name:'AFR external',unit:'AFR'}]);assert.equal(s.durationMs,12000);assert.ok(s.synthetic)
 assert.equal(inspectMsl(mslDemo().replace('sec\tRPM','ms\tRPM')).durationMs,12)
 assert.equal(inspectMsl(mslDemo().replace('0.1\t','MARK\r\n0.1\t')).marked,1)
})
test('sticky synthetic marker prevents promoting the built-in fixture to measured',()=>{
 assert.throws(()=>run(m=>{m.capture.origin='MEASURED_WIDEBAND_DECLARED'}),{code:'SYNTHETIC_IS_NOT_MEASURED'})
 const external=mslDemo().replace(/^; MOTRONIC_SYNTHETIC_FIXTURE\r\n/,'')
 const r=run(m=>{m.capture.origin='MEASURED_WIDEBAND_DECLARED'},{log:external})
 assert.equal(r.evidence.physicalVerification,'NOT_INDEPENDENTLY_VERIFIED')
 // This still uses generated test data to exercise the label branch, not a measured test.
 assert.equal(r.evidence.origin,'MEASURED_WIDEBAND_DECLARED')
})
test('known mixture: lean adds fuel, rich subtracts; absolute cap and separate AFR scales',()=>{
 const r=run();assert.ok(r.proposalOnly);assert.equal(r.applied,false)
 const lean=r.cells[0],rich=r.cells.at(-1)
 assert.equal(lean.observedLambda,1.06);assert.equal(lean.targetLambda,1)
 assert.equal(lean.metrics.rawPct,6);assert.equal(lean.correctionPct,5);assert.equal(lean.metrics.limited,true)
 assert.equal(rich.observedLambda,.86);assert.equal(rich.targetLambda,.90)
 assert.equal(rich.correctionPct,-4.444444);assert.equal(r.evidence.observedAfrBasis,14.3);assert.equal(r.evidence.targetAfrBasis,14.7)
 assert.equal(r.cells[1].reason,'NO_TARGET');assert.equal(r.cells[1].correctionPct,null)
 assert.equal(Object.values(r.totals.reasons).reduce((a,b)=>a+b),r.totals.excluded)
})
test('supports native lambda measurement while comparing in the same lambda system',()=>{
 const log=alter('AFR external',v=>Number(v)/14.3).replace('kPa\tAFR\t','kPa\tlambda\t')
 const r=run(m=>{m.observed={unit:'lambda',afrBasis:null}},{log})
 assert.deepEqual(r.cells.map(c=>c.correctionPct),[5,null,null,-4.444444])
})
test('rejects missing provenance, nonmatching exact file and missing contract',()=>{
 assert.throws(()=>run(m=>{m.capture.delayRef=''}),{code:'SOURCE_UNQUALIFIED'})
 assert.throws(()=>run(null,{different:true}),{code:'SOURCE_MISMATCH'})
 assert.throws(()=>analyzeMsl(mslDemo(),null,{}),{code:'CONTRACT_REQUIRED'})
})
test('channel names and units do not turn voltage or a target into a measured ratio',()=>{
 assert.throws(()=>run(null,{log:mslDemo().replace('kPa\tAFR\t','kPa\tV\t')}),{code:'SIGNAL_UNIT'})
 assert.throws(()=>run(m=>{m.columns.signal='AFR Target'},{log:mslDemo().replace('AFR external','AFR Target')}),{code:'TARGET_NOT_MEASURED'})
 assert.throws(()=>run(m=>{m.columns.valid=m.columns.closedLoop}),{code:'COLUMN_MAPPING'})
 assert.throws(()=>run(m=>{m.columns.closedLoop='100% EGO correction'}),{code:'COLUMN_MISSING'})
})
test('AFR must declare its own basis on both sides; invalid load units fail closed',()=>{
 assert.throws(()=>run(m=>{m.observed.afrBasis=null}),{code:'AFR_BASIS'})
 assert.throws(()=>run(m=>{m.target.afrBasis=null}),{code:'AFR_BASIS'})
 assert.throws(()=>run(m=>{m.loadUnit='%'}),{code:'STATE_UNIT'})
})
test('missing values and high precision timestamps are not imputed or concatenated',()=>{
 assert.throws(()=>parseMsl(mslDemo().replace('0.1\t','0.0\t')),{code:'MSL_CLOCK'})
 assert.throws(()=>parseMsl(mslDemo().replace('0.1\t','1.1\t')),{code:'MSL_CLOCK'})
 assert.throws(()=>parseMsl(mslDemo().replace('Time\tRPM','Time\tTime')),{code:'MSL_COLUMNS'})
 const r=run(null,{log:alter('AFR external',()=> 'NaN')})
 assert.equal(r.totals.accepted,0);assert.ok(r.totals.reasons.SIGNAL_OUT_OF_RANGE>0)
 assert.ok(r.cells.every(x=>x.correctionPct===null))
})
test('warmup/transitions, closed-loop, misfire, fuel cutoff and invalid sensor never create proposals',()=>{
 for(const [column,value] of [['Running',0],['Warm',0],['Steady',0],['DFCO',1],['Misfire',1],['EGO active',1],['WB Valid',0],['Warm','']]){
  const r=run(null,{log:alter(column,()=>value)});assert.equal(r.totals.accepted,0,column)
  assert.ok(r.cells.every(x=>x.correctionPct===null),column)
 }
})
test('delay and uncertainty cannot bridge state boundaries or dropped rows',()=>{
 const a=run(),b=run(m=>{m.timing.delayMs=240;m.timing.uncertaintyMs=120})
 assert.notEqual(a.totals.accepted,b.totals.accepted)
 assert.ok(b.totals.reasons.DELAY_WINDOW_UNRESOLVED>a.totals.reasons.DELAY_WINDOW_UNRESOLVED)
 const gap=mslDemo().split('\r\n').filter((_,i)=>i<41||i>49).join('\r\n')
 const c=run(null,{log:gap});assert.ok(c.totals.reasons.TIME_GAP_OR_LAST>1)
 assert.throws(()=>run(m=>{m.timing.uncertaintyMs=180}),{code:'TIME_POLICY'})
})
test('sparse, weak and contradictory groups withhold; no target interpolation',()=>{
 const sparse=run(m=>{m.qualification.minSamples=80});assert.equal(sparse.cells[0].reason,'MIN_SAMPLES')
 const short=run(m=>{m.qualification.minCoverageMs=8000});assert.equal(short.cells[0].reason,'MIN_COVERAGE')
 const inconsistent=run(null,{log:alter('AFR external',(v,i)=>i>=13&&i<29?12.2:v)})
 assert.equal(inconsistent.cells[0].reason,'DISAGREEMENT');assert.equal(inconsistent.cells[0].correctionPct,null)
})
test('actual boolean state channels; unitless 0/1 requires declaration and unknown values remain blocked',()=>{
 const log=mslDemo().replace('AFR\tbool\t','AFR\t\t')
 assert.throws(()=>run(null,{log}),{code:'STATE_UNIT'})
 assert.equal(run(m=>{m.flagEncoding={unitless01:true}},{log}).cells[0].correctionPct,5)
 const x=run(null,{log:alter('EGO active',()=>100)})
 assert.equal(x.totals.accepted,0);assert.ok(x.totals.reasons.STATE_UNKNOWN>0)
})
test('portable project is proposal-only; reject incoherence and never preserve raw/private pipe data',()=>{
 const base=run();const p=reopenMslReport(JSON.stringify(base));assert.equal(p.schema,base.schema)
 assert.deepEqual(JSON.parse(JSON.stringify(p)),JSON.parse(JSON.stringify(base)))
 for(const mutate of [
  r=>{r.applied=true},r=>{r.evidence.physicalVerification='CLAIMED_PROOF'},
  r=>{r.cells[0].correctionPct=25},r=>{r.cells[0].r=99},r=>{r.totals.accepted++},
  r=>{r.timing.delayMs=-1}
 ]){const x=structuredClone(base);mutate(x);assert.throws(()=>reopenMslReport(JSON.stringify(x)))}
 const imported=reopenMslReport(JSON.stringify({...base,originalRows:['do not publish'],gps:'private'}))
 assert.ok(!('originalRows' in imported)&&!('gps' in imported))
 assert.equal(contractTemplate('c'.repeat(64)).columns.signal,'')
})
test('command-line entry imports an external binary copy of the MSL bytes and emits reopenable report',()=>{
 const dir=mkdtempSync(join(tmpdir(),'motronic-msl-test-')),log=join(dir,'source.msl'),meta=join(dir,'contract.json')
 const raw=mslDemo(),side=mslDemoContract(digest(raw));writeFileSync(log,raw);writeFileSync(meta,JSON.stringify(side))
 const script=fileURLToPath(new URL('./msl-report.mjs',import.meta.url))
 const r=spawnSync(process.execPath,[script,log,meta],{encoding:'utf8',timeout:120000})
 assert.equal(r.status,0,r.stderr);assert.equal(reopenMslReport(r.stdout).cells[0].correctionPct,5)
 const invalid=spawnSync(process.execPath,[script,log,log],{encoding:'utf8',timeout:120000})
 assert.equal(invalid.status,2);assert.equal(invalid.stdout,'')
})
