#!/usr/bin/env node
import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {analyzeMsl,contractTemplate,inspectMsl,MAX_MSL_BYTES,MAX_REPORT_BYTES,reopenMslReport} from './msl-evidence.mjs'
import {mslDemo,mslDemoContract} from './msl-demo.mjs'
const hash=x=>createHash('sha256').update(x).digest('hex')
const read=(path,max)=>{
 const bytes=readFileSync(path==='-'?0:path)
 if(!bytes.length||bytes.length>max)throw Error('Файл пуст или превышает допустимый размер.')
 return {source:new TextDecoder('utf-8',{fatal:true}).decode(bytes),sha:hash(bytes)}
}
try{
 const [arg,other,...extra]=process.argv.slice(2)
 if(extra.length)throw Error('Неожиданные аргументы')
 let result
 if(arg==='--demo-msl'&&!other){process.stdout.write(mslDemo());process.exit(0)}
 if(arg==='--demo-contract'&&!other)result=mslDemoContract(hash(mslDemo()))
 else if(arg==='--inspect'&&other){const x=read(other,MAX_MSL_BYTES);result={...inspectMsl(x.source),sha256:x.sha};}
 else if(arg==='--template'&&other){const x=read(other,MAX_MSL_BYTES);inspectMsl(x.source);result=contractTemplate(x.sha)}
 else if(arg==='--reopen'&&other)result=reopenMslReport(read(other,MAX_REPORT_BYTES).source)
 else if(arg&&other&&!arg.startsWith('--')){
  const x=read(arg,MAX_MSL_BYTES),m=read(other,MAX_REPORT_BYTES)
  result=analyzeMsl(x.source,JSON.parse(m.source.replace(/^\uFEFF/,'')),{logSha256:x.sha,contractSha256:m.sha})
 }else throw Error('Usage: node msl-report.mjs <run.msl> <contract.json> | --inspect <run.msl|-> | --template <run.msl> | --reopen <report.json> | --demo-msl | --demo-contract')
 process.stdout.write(JSON.stringify(result,null,2)+'\n')
}catch(error){process.stderr.write((error.code?error.code+': ':'')+error.message+'\n');process.exitCode=2}
