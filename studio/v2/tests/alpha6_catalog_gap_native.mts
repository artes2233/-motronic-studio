/* Exact Alpha 6 native Linux observer + existing offline plant. No Windows Host,
 * legacy archives, PIPE_TEST, firmware changes, external UART, device or memory writes.
 */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {execFileSync,spawnSync} from 'node:child_process';
import {readFileSync,mkdtempSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
import {dirname,join,resolve} from 'node:path';
import {warmPlant} from '../editor/src/plant.ts';

const source='9be6690ab832aa6866190197c5ac86c70e76f7b9';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'../../..');
const src=join(root,'studio/windows/v1.3.6/monitor');
const args=process.argv.slice(2);
assert.equal(args.length,1,'Usage: node [--experimental-strip-types] alpha6_catalog_gap_native.mts <private runtime folder>');
const runtime=resolve(args[0]);
const sha=(x:Buffer)=>createHash('sha256').update(x).digest('hex');
const pins={
 '7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'stand_zero.boot.csv':'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83',
 'normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60'
};
function pinned(){
 for(const [name,pin] of Object.entries(pins))assert.equal(sha(readFileSync(join(runtime,name))),pin,name);
}
pinned();
for(const part of ['engine.cpp','board.inc','core58.inc','ranges.inc','iac_window.h','logical_io_window.inc']){
 const body=readFileSync(join(src,part));
 // A shallow checkout may omit the original parent object; exact source content is mandatory.
 const original=execFileSync('git',['show',source+':studio/windows/v1.3.6/monitor/'+part],{cwd:root});
 assert.deepEqual(body,original,part);
}
const rawPlant=readFileSync(join(root,'studio/v2/editor/src/plant.ts'));
assert.deepEqual(rawPlant,execFileSync('git',['show',source+':studio/v2/editor/src/plant.ts'],{cwd:root}));
const dir=mkdtempSync(join(tmpdir(),'b25-gap-observer-'));
const worker=join(dir,'observer');
execFileSync('g++',['-std=c++17','-O2','-DMOTRONIC_MODEL_HZ=12000000ULL','-DMOTRONIC_B25_COMPAT',
 '-DMOTRONIC_IAC_TRACE','-DMOTRONIC_PASSIVE_IO_WINDOW',join(src,'engine.cpp'),'-o',worker],{cwd:dir,stdio:'inherit'});
const ranges=[...readFileSync(join(src,'ranges.inc'),'utf8').matchAll(/\{\s*0x([a-f\d]+)\s*,\s*0x([a-f\d]+)\s*\}/gi)].map(x=>[parseInt(x[1],16),parseInt(x[2],16)]);
assert.equal(ranges.length,99);
const rom=readFileSync(join(runtime,'7951.bin'));
const {ntc}=JSON.parse(readFileSync(join(runtime,'normal_dme31.json'),'utf8')) as {ntc:number[]};
assert.equal(ntc.length,1024);
const blank=['EF58','EFAA','F0A7','F0B1','F1F6','F200','F3A1','F742','F806','F824'];
const ids=[7,12,23,24,31,32,56,77,88,91];
const pathBlock=['BRANCH_ACTIVATION_UNKNOWN','STATE_TO_CONTROLS_UNKNOWN','CATCH_WINDOW_OR_SELECTOR_UNKNOWN','CATCH_WINDOW_OR_SELECTOR_UNKNOWN',
 'START_IAT_OR_SELECTOR_UNKNOWN','START_IAT_OR_SELECTOR_UNKNOWN','VIRTUAL_RECEIVER_RESPONSE_UNATTESTED','BRANCH_ACTIVATION_UNKNOWN','BRANCH_ACTIVATION_UNKNOWN','BRANCH_ACTIVATION_UNKNOWN'];
const SLOT=480000;
const wait=32; // 1.28 s at rest crosses the unchanged slot>=25 worker gate before cranking.
const even=(x:number)=>x-Math.trunc(x)===.5&&Math.trunc(x)%2===0?Math.trunc(x):Math.round(x);
const volts=(v:number,step:number,off=0)=>Math.min(1023,Math.max(0,even((v-off)/step)));
const temp=(v:number)=>ntc.reduce((best,n,i)=>Math.abs(n-even(v))<Math.abs(ntc[best]-even(v))?i:best,0);
type Phase={name:string;slots:number;pedal:number;load:number;hold?:number};
const idle={name:'IDLE',slots:200,pedal:0,load:11};
const scenario=[
 {name:'STOCK_WARM',ect:82,iat:20,phases:[idle]},
 {name:'FROST_FIXED',ect:-20,iat:-20,phases:[idle]},
 {name:'ZERO_COLD',ect:0,iat:0,phases:[idle]},
 {name:'ROOM_FIRST_CATCH',ect:20,iat:20,phases:[idle]},
 {name:'HOT_PREPARED',ect:95,iat:50,phases:[idle]},
 {name:'WARM_DRIVE_LIGHT',ect:82,iat:20,phases:[{...idle,slots:80},{name:'LOADED',slots:120,pedal:18,load:34},{name:'LIFT',slots:100,pedal:0,load:34}]},
 {name:'WARM_DRIVE_MID',ect:82,iat:20,phases:[{...idle,slots:80},{name:'LOADED',slots:120,pedal:45,load:34,hold:2650},{name:'LIFT',slots:100,pedal:0,load:34}]},
 {name:'HOT_WOT_BRAKED',ect:95,iat:50,phases:[{...idle,slots:80},{name:'WOT_STEP',slots:100,pedal:100,load:34,hold:3050},{name:'LIFT',slots:100,pedal:0,load:34}]},
 {name:'WARM_STAGED_HIGH',ect:82,iat:20,phases:[{...idle,slots:80},{name:'MID',slots:100,pedal:50,load:20,hold:3050},{name:'RAMP',slots:100,pedal:90,load:25,hold:4400},{name:'HIGH',slots:120,pedal:100,load:25,hold:5750},{name:'LIFT',slots:80,pedal:0,load:34}]},
 {name:'COOLANT_WARMER_THAN_AIR',ect:40,iat:0,phases:[{...idle,slots:80},{name:'PARTIAL',slots:100,pedal:25,load:20},{name:'LIFT',slots:80,pedal:0,load:34}]},
 {name:'HOT_COOL_INTAKE',ect:100,iat:0,phases:[idle]},
] satisfies Array<{name:string;ect:number;iat:number;phases:Phase[]}>;
const wanted=()=>Array.from({length:100},()=>null as null|Record<string,unknown>);
function run(plan:typeof scenario[number]){
 const samples:Array<{phase:string;pedal:number;load:number;hold:number;rpm:number;ect:number;iat:number;adc:number[];starter:boolean}>=[];
 for(let slot=0;slot<wait;slot++)samples.push({phase:'AT_REST',pedal:0,load:11,hold:0,rpm:0,ect:plan.ect,iat:plan.iat,
   adc:[volts(1.9,.003175,1.899),volts(.5,.005),volts(12.6,.017025),volts(.45,.00125),temp(plan.iat),temp(plan.ect)],starter:false});
 const plant=warmPlant();
 for(const phase of plan.phases as Phase[])for(let i=0;i<phase.slots;i++){
  const first=samples.length===wait;
  const f=plant(phase.pedal,phase.load,plan.iat,first,first?{coolant:plan.ect}:{},phase.hold??0);
  const m=f.model;
  const adc=[volts(m.mafV,.003175,1.899),volts(m.tpsV,.005),volts(m.battery,.017025),volts(m.o2,.00125),temp(plan.iat),temp(f.ect)];
  samples.push({phase:m.starter?'CRANK':phase.name,pedal:phase.pedal,load:phase.load,hold:phase.hold??0,ect:f.ect,iat:plan.iat,
    rpm:Math.round(f.rpm*1000),adc,starter:m.starter});
 }
 const input=samples.map(s=>'1 '+s.rpm+' '+s.adc.join(' ')).join('\n')+'\n0 0 0 0 0 0 0 0\n';
 const result=spawnSync(worker,['stand_zero.boot.csv'],{cwd:runtime,input,encoding:'utf8',timeout:75_000,maxBuffer:12_000_000});
 const hit=wanted();const phases=new Map<string,{slots:number;minRpm:number;maxRpm:number;minEct:number;maxEct:number}>();
 let frames=0,last=0,steps=0,off=false,pending=new Map<number,number[]>(), j1=0,j2=0;
 for(const line of result.stdout?.trim().split(/\r?\n/)??[]){
  if(!line)continue;
  assert.equal(off,false,'data after OFF');
  const [t,...fields]=line.split(' '), q=fields.map(s=>{assert.match(s,/^\d+$/);return Number(s);});
  assert.ok(q.every(Number.isSafeInteger));
  if(t==='OFF'){assert.deepEqual(q,[samples.length,last]);assert.equal(frames,samples.length);assert.equal(pending.size,0);assert.ok(!j1&&!j2);off=true;continue;}
  if(t==='J1'||t==='J2'){assert.equal(q[0],frames);assert.equal(q[1],last);assert.ok(q[2]>last);
   if(t==='J1'){assert.equal(q.length,17);assert.equal(j1,0);j1=q[2];}else{assert.equal(q.length,20);assert.equal(j2,0);j2=q[2];}continue;}
  if(t==='H'){assert.equal(q.length,6);const [id,count,tick,pc,addr,raw]=q;
   assert.ok(id>=1&&id<=99&&count>0&&!pending.has(id));
   assert.ok(pc>=0&&pc<=65535&&addr>=ranges[id-1][0]&&addr<ranges[id-1][1]);
   assert.equal(rom[addr-0x8000],raw);assert.ok(tick>=last);pending.set(id,q);continue;}
  assert.equal(t,'S');assert.equal(q.length,14);assert.equal(j1,q[2]);assert.equal(j2,q[2]);j1=j2=0;
  const [slot,a,b,s,rpm,count,cd]=q, applied=samples[frames];
  assert.ok(applied&&slot===frames&&a===last&&b>=(slot+1)*SLOT&&b<(slot+1)*SLOT+200&&s>steps&&rpm===applied.rpm&&count===pending.size);
  assert.ok(q.slice(6).every(x=>x<=255));
  assert.ok(!count||slot>=25&&rpm>=40_000);
  const p=phases.get(applied.phase)??{slots:0,minRpm:Infinity,maxRpm:0,minEct:Infinity,maxEct:-Infinity};
  p.slots++;p.minRpm=Math.min(p.minRpm,rpm/1000);p.maxRpm=Math.max(p.maxRpm,rpm/1000);
  p.minEct=Math.min(p.minEct,applied.ect);p.maxEct=Math.max(p.maxEct,applied.ect);phases.set(applied.phase,p);
  for(const [id,[,count,tick,pc,address,raw]] of pending){
   assert.ok(tick<b);hit[id]??={slot,phase:applied.phase,pedal:applied.pedal,load:applied.load,iatC:applied.iat,
    ectC:+applied.ect.toFixed(3),rpm:rpm/1000,guestCdRpm:cd*40,hold:applied.hold,starter:applied.starter,
    tick,pc,address,raw,count};
  }
  pending.clear();last=b;steps=s;frames++;
 }
 const cleanOff=!result.error&&result.status===0&&off&&frames===samples.length&&!result.stderr.trim();
 return {name:plan.name,initial:{coolantC:plan.ect,intakeC:plan.iat,atRestSlots:wait},plan:plan.phases,
   cleanOff,frames,plannedFrames:samples.length,lastNativeTick:last,
   fault:cleanOff?null:(result.error?.code??(/^VM_FAULT[^\r\n]*/m.exec(result.stderr??'')?.[0]??'NO_CLEAN_OFF')),
   naturalMaps:cleanOff?hit.slice(1).filter(Boolean).length:null,observations:cleanOff?hit:wanted(),phases:Object.fromEntries(phases)};
}
const results=scenario.map(run);
pinned();
const usable=results.filter(x=>x.cleanOff);
const gaps=blank.map((tag,k)=>{
 const id=ids[k],witness=usable.flatMap(x=>x.observations[id]?[{scenario:x.name,...x.observations[id]}]:[]);
 return {id,tag,status:witness.length?'NATIVE_LINUX_NATURAL_READ':usable.length?'NOT_OBSERVED_IN_COMPLETED_LINUX_SCENARIOS':'NO_QUALIFIED_SCENARIO',blocker:witness.length?null:pathBlock[k],witness};
});
assert.ok(usable.some(x=>x.observations[27]),'No positive F0FC read from a clean run; all negatives unqualified');
console.log(JSON.stringify({source,nativeHz:12_000_000,classification:'LINUX_NATIVE_WORKER_WITH_EXISTING_OFFLINE_PLANT_NOT_WINDOWS_HOST',workerSha256:sha(readFileSync(worker)),
 milestones:{completed:usable.length,attempted:results.length,totalObserved:SetCount(),previouslyUnseenNow:gaps.filter(x=>x.witness.length).length},
 positiveControl:usable.flatMap(x=>x.observations[27]?[{scenario:x.name,...x.observations[27]}]:[]),gaps,scenarios:results.map(({observations,...s})=>s)},null,2));
function SetCount(){return Array.from({length:99},(_,k)=>k+1).filter(id=>usable.some(x=>x.observations[id])).length;}
