// Optional offline importer. Neither the v2 host nor any native profile calls this tool.
import {readFileSync,realpathSync,statSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {dirname,resolve,sep} from 'node:path'
import {admitCalibration,evaluateCapturedCharge} from '../editor/src/lg1CalibrationContract.ts'
import type {CalibrationTrust,EvidencePin} from '../editor/src/lg1CalibrationContract.ts'
import {fixture} from '../tests/fixtures/lg1-calibration/fixture-data.mts'
function json(path:string){
 if(statSync(path).size>262144)throw Error('JSON_TOO_BIG')
 return JSON.parse(readFileSync(path,'utf8'))
}
function declaredTrust(manifestPath:string):CalibrationTrust{
 const manifest=realpathSync(manifestPath),root=dirname(manifest),m=json(manifest)
 if(m.schema!=='lg1-evidence-pins/v1'||!Array.isArray(m.pins)||m.pins.length>32)throw Error('EVIDENCE_MANIFEST_FORMAT')
 const pins=new Map<string,EvidencePin>()
 for(const e of m.pins){
  if(typeof e?.id!=='string'||typeof e.file!=='string'||typeof e.kind!=='string'||!/^[0-9a-f]{64}$/.test(e.sha256)||pins.has(e.id))throw Error('EVIDENCE_MANIFEST_ENTRY')
  const target=realpathSync(resolve(root,e.file))
  if(!target.startsWith(root+sep))throw Error('EVIDENCE_OUTSIDE_OPERATOR_DIRECTORY')
  const s=statSync(target);if(!s.isFile()||s.size===0||s.size>16*1024*1024)throw Error('EVIDENCE_FILE_SIZE')
  if(createHash('sha256').update(readFileSync(target)).digest('hex')!==e.sha256)throw Error('EVIDENCE_DIGEST_MISMATCH')
  pins.set(e.id,{id:e.id,kind:e.kind as EvidencePin['kind'],sha256:e.sha256})
 }
 return {mode:'TRUSTED_EXTERNAL_BYTES',pins}
}
const args=process.argv.slice(2)
try{
 if(args.length===1&&args[0]==='--fixture'){
  const {profile,sample,trust}=fixture()
  console.log(JSON.stringify(evaluateCapturedCharge(admitCalibration(profile,trust),sample,trust),null,2))
 }else if(args.length===3&&args.every(x=>!x.startsWith('-'))){
  const [profile,sample,manifest]=args,trust=declaredTrust(manifest)
  const p=admitCalibration(json(profile),trust)
  console.log(JSON.stringify(evaluateCapturedCharge(p,json(sample),trust),null,2))
 }else throw Error('USAGE: node studio/v2/tools/lg1-calibration-check.mts PROFILE.json CAPTURE.json EVIDENCE-MANIFEST.json [or --fixture]')
}catch(e){
 const raw=e instanceof Error?e.message:'INVALID_INPUT'
 // Never echo paths, raw measurements or OS errors from a private operator file.
 const reason=/^(?:[A-Z0-9_]+)$/.test(raw)||raw.startsWith('USAGE:')?raw:'INVALID_OR_UNAVAILABLE_INPUT'
 console.error(JSON.stringify({status:'REJECTED_NO_OUTPUT',reason}));process.exitCode=1
}
