import test from "node:test";
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {proposeOffline} from "./offline-autotune.mjs";
import {scenario} from "./demo-input.mjs";
const run=(edit)=>{const x=scenario();edit?.(x);return proposeOffline(x);};
const cell=(y,id)=>y.cells.find(c=>c.cell===id);
const count=(y,key)=>y.exclusionCounts[key]??0;
const reportPath=fileURLToPath(new URL("./report.mjs",import.meta.url));
const cli=(args,input)=>spawnSync(process.execPath,[reportPath,...args],{encoding:"utf8",input});

test("lean adds fuel, rich subtracts, sparse abstains; no false clipping at equal boundary",()=>{
 const y=run();assert.equal(y.applied,false);assert.equal(y.accepted,13);
 assert.equal(cell(y,"1800/low").correctionPct,5);
 assert.equal(cell(y,"1800/low").limited,false);
 assert.ok(Math.abs(cell(y,"2800/mid").correctionPct+4.44444)<.00001);
 assert.equal(cell(y,"3400/high").status,"INSUFFICIENT_DATA");
});
test("rejects start, warmup, transition, cut, misfire and narrowband",()=>{
 const y=run();for(const k of ["START_OR_STOP","WARMUP","TRANSIENT","FUEL_CUT","MISFIRE","UNSUPPORTED_SENSOR"])assert.equal(count(y,k),1,k);
});
test("matches prior operating window at configured delay",()=>{
 const add=x=>x.measurements.push({...x.measurements.at(-2),startMs:9020,endMs:9080});
 assert.equal(run(add).accepted,14);
 assert.equal(run(x=>{x.options.delayMs=0;add(x);}).accepted,13);
});
test("rejects boundary crossing and gaps",()=>{
 const y=run(x=>{x.measurements.push({...x.measurements.at(-2),startMs:9080,endMs:9200});});
 assert.equal(count(y,"NO_SINGLE_ALIGNED_WINDOW"),1);
 const z=run(x=>{x.operatingWindows[2].endMs=1700;});
 assert.equal(count(z,"NO_SINGLE_ALIGNED_WINDOW"),6);
});
test("honours settling and unknown states; ignores active ECU correction",()=>{
 assert.ok(count(run(x=>{x.options.settleMs=900;}),"SETTLING")>0);
 assert.equal(count(run(x=>{delete x.operatingWindows[2].fuelCut;}),"UNKNOWN_STATE"),6);
 assert.equal(count(run(x=>{x.operatingWindows[2].closedLoop=true;}),"ACTIVE_FUEL_FEEDBACK"),6);
});
test("rejects unknown unit, negative, dropped measurements",()=>{
 const y=run(x=>{x.measurements[2].unit="V";x.measurements[3].value=-1;x.measurements[4].quality="DROPOUT";});
 for(const k of ["UNKNOWN_UNIT","OUT_OF_RANGE","MEASUREMENT_INVALID"])assert.equal(count(y,k),1);
});
test("AFR conversion needs an explicit stoichiometric AFR",()=>{
 const y=run(x=>{x.targets.unit="AFR";for(const k in x.targets.cells)x.targets.cells[k]*=x.stoichAfr;
 for(const r of x.measurements)if(r.unit==="lambda"){r.unit="AFR";r.value*=x.stoichAfr;}});
 assert.equal(cell(y,"1800/low").correctionPct,5);
 assert.throws(()=>run(x=>{x.targets.unit="AFR";delete x.stoichAfr;}),/stoich/);
 assert.equal(count(run(x=>{x.measurements[2].unit="AFR";delete x.stoichAfr;}),"UNKNOWN_UNIT"),1);
});
test("rejects negative delay, seconds, overlapping/reversed timeline",()=>{
 assert.throws(()=>run(x=>{x.options.delayMs=-100;}),/delay/);
 assert.throws(()=>run(x=>{x.timeUnit="s";}),/ms/);
 assert.throws(()=>run(x=>{x.measurements[1].startMs=230;}),/interval/);
 assert.throws(()=>run(x=>{x.operatingWindows[0].endMs=-1;}),/interval/);
});
test("rejects mixed run, live mode and invalid limits",()=>{
 assert.throws(()=>run(x=>{x.measurements.at(-1).runId="other";}),/mixed/);
 assert.throws(()=>run(x=>{x.mode="LIVE";}),/offline/);
 assert.throws(()=>run(x=>{x.options.maxCorrectionPct=25;}),/limits/);
});
test("oversampling cannot manufacture confidence, minimum coverage distinct from count",()=>{
 const y=run(x=>{x.options.minSpacingMs=1200;});
 assert.ok(count(y,"CORRELATED_SAMPLE")>0);assert.equal(cell(y,"1800/low").status,"INSUFFICIENT_DATA");
 assert.equal(cell(run(x=>{x.options.minCoverageMs=610;}),"1800/low").status,"INSUFFICIENT_DATA");
});
test("caps rich/lean, detects split directions",()=>{
 const y=run(x=>{for(const r of x.measurements.slice(2,8))r.value=1.35;for(const r of x.measurements.slice(9,15))r.value=.7;});
 assert.equal(cell(y,"1800/low").correctionPct,5);assert.equal(cell(y,"1800/low").limited,true);
 assert.equal(cell(y,"2800/mid").correctionPct,-5);assert.equal(cell(y,"2800/mid").limited,true);
 const split=run(x=>{for(const r of x.measurements.slice(2,5))r.value=.8;});
 assert.equal(cell(split,"1800/low").status,"INCONSISTENT_DATA");
});
test("never mixes archives and synthetic measurements within a cell",()=>{
 const y=run(x=>{x.measurements[2].source="WIDEBAND_ARCHIVE";});
 assert.equal(cell(y,"1800/low").status,"INCONSISTENT_DATA");assert.equal(cell(y,"1800/low").correctionPct,null);
});
test("does not mutate input or publish map bytes",()=>{
 const x=scenario(),before=JSON.stringify(x),y=proposeOffline(x);
 assert.equal(JSON.stringify(x),before);assert.equal(y.applied,false);
 assert.ok(y.cells.every(c=>!("address" in c)&&!("rawByte" in c)));
});
test("missing target abstains; invalid target unit refuses",()=>{
 assert.equal(count(run(x=>{delete x.targets.cells["1800/low"];}),"NO_TARGET_CELL"),6);
 assert.throws(()=>run(x=>{x.targets.unit="volts";}),/target unit/);
});
test("CLI round-trips input, reports both directions and escapes user labels in standalone HTML",()=>{
 const example=cli(["--example-input"]);assert.equal(example.status,0);
 const out=cli(["-"],example.stdout);assert.equal(out.status,0);assert.deepEqual(JSON.parse(out.stdout),JSON.parse(JSON.stringify(run())));
 const x=JSON.parse(example.stdout);x.runId="<operator>";for(const r of [...x.measurements,...x.operatingWindows])r.runId=x.runId;
 const h=cli(["--html","-"],JSON.stringify(x));assert.equal(h.status,0);
 assert.match(h.stdout,/&lt;operator&gt;/);assert.doesNotMatch(h.stdout,/<operator>/);
 assert.match(h.stdout,/[+]5[.]00%/);assert.match(h.stdout,/-4[.]44%/);
});
test("CLI refuses unsupported data and returns no report",()=>{
 const x=cli(["-"],'{"mode":"LIVE"}');assert.equal(x.status,2);assert.equal(x.stdout,"");assert.match(x.stderr,/offline/);
});

test("returns factual median lambda and only attributes whole aligned rejected windows",()=>{
 const y=proposeOffline(scenario())
 const low=y.cells.find(c=>c.cell==="1800/low")
 const mid=y.cells.find(c=>c.cell==="2800/mid")
 const high=y.cells.find(c=>c.cell==="3400/high")
 assert.equal(low.observedLambda,1.05);assert.equal(mid.observedLambda,.86)
 assert.equal(low.cellExclusions.WARMUP,1);assert.equal(mid.cellExclusions.TRANSIENT,1)
 assert.equal(high.observedLambda,.98);assert.equal(high.reason,"MIN_SAMPLES")
 assert.equal(high.cellExclusions.UNSUPPORTED_SENSOR,1)
 const x=scenario();x.measurements=[]
 for(const c of proposeOffline(x).cells){
  assert.equal(c.observedLambda,null);assert.equal(c.correctionPct,null)
  assert.equal(c.reason,"NO_QUALIFIED_DATA")
 }
})
