'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const rom='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822';
const mask='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8';
const map77='3477972f6e3606264ae52cb098eabd152158ddea';
const map56='29e4c667f4f102e0e166ae55998a2d7f8049cce8';
const pinned=Object.freeze({maps:'3185a6364ebb5941d2ae5a17fb7cb4eddaf8e4c9b7efa39b3137ec2002458ea6',constants:'dbb7ddb348a4f19649a02fedfe1951f61573aaebb959935348b516c8316a74e5'});
const receipt=Object.freeze({rom,mask,sourceCommit:map77,id:77,descriptor:0xf742,address:0xf748,pc:0x36f0,tick:80206500,raw:16});
const sha=s=>createHash('sha256').update(s).digest('hex');

function parseCsv(text) {
  let rows=[], row=[], value='', state=0;
  const field=()=>{row.push(value);value='';state=0;};
  const end=()=>{field();rows.push(row);row=[];};
  text=text.replace(/^\uFEFF/,'');
  for (let i=0;i<text.length;i++) {
    const c=text[i];
    if(state===1) {
      if(c==='"' && text[i+1]==='"'){value+='"';i++;}
      else if(c==='"')state=2;
      else value+=c;
    } else if(c===';') field();
    else if(c==='\n' || c==='\r'){
      if(c==='\r' && text[i+1]==='\n')i++;
      end();
    } else if(c==='"'){assert(state===0 && !value,'invalid CSV quote');state=1;}
    else {assert(state!==2,'invalid CSV after quote');value+=c;}
  }
  assert(state!==1,'unclosed CSV quote');
  if(row.length || value || state===2)end();
  const keys=rows.shift();
  assert(keys && new Set(keys).size===keys.length,'invalid CSV header');
  return rows.map(r=>{
    assert(r.length===keys.length,'invalid CSV width');
    return Object.fromEntries(keys.map((k,i)=>[k,r[i]]));
  });
}
const hex=s=>{assert(/^[0-9a-f]{4}$/i.test(s),'invalid 16-bit address');return parseInt(s,16);};
const dec=s=>{assert(/^\d+$/.test(s) && Number.isSafeInteger(+s),'invalid integer');return +s;};
function enumerate(text, n){
  const rows=parseCsv(text).sort((a,b)=>dec(a.ID)-dec(b.ID));
  assert(rows.length===n && rows.every((r,i)=>dec(r.ID)===i+1),'IDs incomplete or duplicate');
  return rows;
}
function build(mapsText, constantsText, reportObservation=null) {
  const inputSha256={maps:sha(mapsText),constants:sha(constantsText)};
  assert.deepEqual(inputSha256,pinned,'input catalogs are not the pinned B25 versions');
  const address=row=>{
    const cpu=hex(row.CPU),bin=hex(row.BIN);
    assert(cpu-bin===0x8000,'CPU/BIN offset');
    return cpu;
  };
  const maps=enumerate(mapsText,99).map(row=>{
    const id=dec(row.ID), descriptor=address(row), start=hex(row.Начало_CPU), end=hex(row.Конец_CPU_не_включая);
    const rows=dec(row.Строки), cols=dec(row.Столбцы), width=dec(row.Байт_на_ячейку);
    assert(rows>0 && cols>0 && [1,2].includes(width) && descriptor<=start && end-start===rows*cols*width,'invalid map geometry');
    assert(/^[0-9a-f]{64}$/.test(row.SHA256_тела),'invalid body digest');
    return {id,descriptor,start,end,rows,cols,width,individualRead:null,scopeNote:null,physicalEffect:null};
  });
  assert(new Set(maps.map(r=>r.descriptor)).size===99,'duplicate descriptor');
  const constants=enumerate(constantsText,51).map(row=>{
    const id=dec(row.ID), cpu=address(row), width=dec(row.Ширина);
    assert([1,2].includes(width) && new RegExp('^[0-9a-f]{'+2*width+'}$','i').test(row.Байты),'invalid constant width');
    return {id,cpu,width,individualRead:null,physicalEffect:null};
  });
  if (reportObservation!==null) {
    assert.deepEqual(reportObservation,receipt,'not the single pinned report observation');
    const row=maps[76];
    assert(row.descriptor===receipt.descriptor && receipt.address>=row.start && receipt.address<row.end,'receipt outside catalog body');
    row.individualRead={...receipt,provenance:'REPORT_ONLY'};
  }
  assert(maps[6].descriptor===0xef58 && maps[55].descriptor===0xf3a1,'scope entries do not match catalog');
  maps[6].scopeNote={state:'SKIPPED_IN_TESTED_PROFILE',sourceCommit:map77};
  maps[55].scopeNote={state:'RECEIVER_SOURCE_ABSENT_IN_TESTED_BOARD',sourceCommit:map56};
  return {profile:{rom,mask},inputSha256,staticCounts:{maps:maps.length,constants:constants.length},
    reportOnlyAggregate:{mapReads:97,outOf:99,sourceCommit:map77,qualification:'REPORTED_UNION_NOT_RECONSTRUCTED'},
    includedIndividualReadCount:maps.filter(r=>r.individualRead).length,maps,constants};
}
function inputs(dir) {
  return ['maps','constants'].map(s=>fs.readFileSync(path.join(dir,'b25_7951_'+s+'.csv'),'utf8'));
}
if(require.main===module){
  const [dir]=process.argv.slice(2);
  if(!dir)throw Error('Usage: node coverage.cjs /path/to/docs/verification');
  console.log(JSON.stringify(build(...inputs(dir),receipt),null,2));
}
module.exports={build,parseCsv,receipt,inputs};
