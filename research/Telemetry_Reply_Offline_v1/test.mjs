import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {versionReply,syntheticRawReply} from "./telemetry_reply.mjs";

let passed=0, cases=[];
const check=(label,fn)=>{fn();passed++;cases.push(label);};
const frame=(a,b)=>({engine_rpm:a,coolant_temperature:b});
const reference=versionReply();
check("version: exact profile, version, no samples",()=>{
  assert.equal(reference.schema,"motronic405.telemetry_reply.host.v1");
  assert.equal(reference.profile_contract_version,1);
  assert.equal(reference.profile.bosch_hardware,"0261200405");
  assert.equal(reference.profile.project_variant,"B25_AT_7951");
  assert.equal(reference.mode,"OFFLINE_VERSION");
  assert.deepEqual(reference.channels,[]);
  assert.equal(reference.firmware_integrated,false);
  assert.equal(reference.physical_scale_verified,false);
});
check("version: rejects all arguments",()=>assert.throws(()=>versionReply({}),/VERSION_HAS_NO_ARGUMENTS/));
check("fixture: two fixed channels, RAW only",()=>{
  const r=syntheticRawReply(frame(0,65535));
  assert.equal(r.mode,"TEST_RAW");
  assert.equal(r.physical_scale_verified,false);
  assert.equal(r.firmware_integrated,false);
  assert.deepEqual(r.channels,[
    {id:"engine_rpm",unit:"RAW",value:0,quality:"SYNTHETIC"},
    {id:"coolant_temperature",unit:"RAW",value:65535,quality:"SYNTHETIC"}
  ]);
});
check("fixture: missing remains null, not zero",()=>{
  assert.deepEqual(syntheticRawReply(frame(null,0)).channels.map(x=>[x.value,x.quality]),
    [[null,"MISSING"],[0,"SYNTHETIC"]]);
});
check("fixture: output is immutable and repeatable",()=>{
  const a=syntheticRawReply(frame(82,193)), b=syntheticRawReply(frame(82,193));
  assert.ok([a,a.profile,a.channels,...a.channels].every(Object.isFrozen));
  assert.equal(JSON.stringify(a),JSON.stringify(b));
});
for (const [name,value] of Object.entries({negative:-1,too_large:65536,fraction:1.25,
    string:"12",not_finite:Infinity,not_number:NaN,boolean:true,undefined:undefined})) {
  check("fixture rejects invalid RAW: "+name,()=>assert.throws(()=>syntheticRawReply(frame(value,0)),/INVALID_TEST_RAW/));
}
for (const name of ["address","size","third_channel","source_kind","live"]) {
  check("fixture rejects extra field: "+name,()=>assert.throws(()=>syntheticRawReply({...frame(1,2),[name]:1}),/UNEXPECTED_TEST_FIELDS/));
}
check("fixture rejects missing channel",()=>assert.throws(()=>syntheticRawReply({engine_rpm:42}),/UNEXPECTED_TEST_FIELDS/));
check("fixture rejects symbol key",()=>assert.throws(()=>syntheticRawReply({...frame(1,2),[Symbol("extra")]:3}),/UNEXPECTED_TEST_FIELDS/));
check("fixture rejects prototype-based source",()=>assert.throws(()=>syntheticRawReply(Object.create(frame(1,2))),/INVALID_TEST_FIXTURE/));
check("fixture rejects accessors without invoking them",()=>{
  let called=false;
  const getter={get engine_rpm(){called=true;return 2;},coolant_temperature:3};
  assert.throws(()=>syntheticRawReply(getter),/TEST_FIELDS_MUST_BE_DATA/);
  assert.equal(called,false);
});
check("fixture rejects null or array instead of object",()=>{
  assert.throws(()=>syntheticRawReply(null),/INVALID_TEST_FIXTURE/);
  assert.throws(()=>syntheticRawReply([1,2]),/INVALID_TEST_FIXTURE/);
});
const stockPath=process.env.MOT405_LOCAL_STOCK_REFERENCE;
let rechecked=null;
if (stockPath) {
  check("untouched reference stock matches size and SHA",()=>{
    const b=readFileSync(stockPath);
    rechecked=createHash("sha256").update(b).digest("hex");
    assert.equal(b.length,reference.profile.stock_size_bytes);
    assert.equal(rechecked,reference.profile.stock_sha256);
  });
}
console.log(JSON.stringify({
  host_test_status:"PASS",
  tests:passed,
  platform:process.platform+" "+process.arch+" / Node "+process.versions.node,
  cases,
  stock_sha256_rechecked:rechecked,
  firmware_diff_created:false,
  firmware_candidate_sha256:null,
  firmware_modified_ranges:[],
  firmware_checksum_verification:"NOT_RUN_NO_CANDIDATE",
  stock_diagnostic_regression:"NOT_RUN_NO_CANDIDATE",
  firmware_or_emu_executed:false,
  version_example:reference,
  synthetic_example:syntheticRawReply(frame(0,193))
},null,2));
