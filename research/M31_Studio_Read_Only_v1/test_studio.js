import {test} from "node:test";
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdtemp,mkdir,readFile,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {
  BIN_MAX, SCHEMA_MAX, FIELDS, inspectBin, decodeSchemaText, classifyCut, interpolateAt, nextSavedIndex, buildMarkers,
  bilinear, compareBase, effectiveLimit, makeArchiveAssembler, validateRows
} from "./studio.js";

const here=fileURLToPath(new URL("./",import.meta.url)), python=process.env.PYTHON||"python3";
const sha=b=>createHash("sha256").update(b).digest("hex");
const L={rpm:6500,source:"SYNTHETIC_DEMO"};
const frame=(t,props={})=>({t,kind:"FRAME",...Object.fromEntries(FIELDS.map(k=>[k,null])),ecu_cut_flag:null,ecu_cut_cause:null,...props});
const gap=t=>frame(t,{kind:"GAP"});
const close=(x,y)=>assert(Math.abs(x-y)<1e-9,"numeric inequality: "+x+" vs "+y);

test("flags outrank hints; threshold equality, strict DFCO bounds, rev/DFCO/general separate",()=>{
  assert.equal(classifyCut(frame(0,{rpm:6500}),L).reason,"REV_LIMIT_HEURISTIC");
  assert.equal(classifyCut(frame(0,{rpm:6499.99}),L).state,"UNKNOWN");
  assert.equal(classifyCut(frame(0,{rpm:6500}),null).state,"UNKNOWN");
  for(const props of [{rpm:1500,tps_pct:1,pw_ms:0},{rpm:1600,tps_pct:2,pw_ms:0},{rpm:1600,tps_pct:1,pw_ms:null},{rpm:1600,tps_pct:null,pw_ms:0}]) {
    assert.equal(classifyCut(frame(0,props),L).state,"UNKNOWN");
  }
  assert.equal(classifyCut(frame(0,{rpm:1500.01,tps_pct:1.99,pw_ms:0}),L).reason,"DFCO_HEURISTIC");
  assert.equal(classifyCut(frame(0,{rpm:6500,tps_pct:1,pw_ms:0}),L).reason,"AMBIGUOUS_HEURISTICS");
  assert.deepEqual(classifyCut(frame(0,{rpm:6500,tps_pct:1,pw_ms:0,ecu_cut_flag:0}),L),
    {state:"CLEAR",source:"ECU_FLAG_REPORTED",reason:null,hints:["REV_LIMIT_HEURISTIC","DFCO_HEURISTIC"]});
  assert.equal(classifyCut(frame(0,{ecu_cut_flag:1}),L).reason,"GENERAL_CUT");
  assert.equal(classifyCut(frame(0,{ecu_cut_flag:1,ecu_cut_cause:"DFCO"}),L).reason,"DFCO");
  assert.equal(classifyCut(frame(0,{ecu_cut_flag:1,ecu_cut_cause:"REV_LIMIT"}),L,true).source,"SYNTHETIC_FLAG");
  assert.equal(classifyCut(gap(1),L).state,"UNKNOWN");
});
test("synchronised numeric interpolation, missing channels, both kinds of gaps, flag never interpolated",()=>{
  const rows=[frame(0,{rpm:2000,pw_ms:4,tps_pct:4,ecu_cut_flag:0}),
    frame(.5,{rpm:4000,pw_ms:0,tps_pct:null,ecu_cut_flag:1}),gap(.6),frame(.7,{rpm:3000}),frame(2.4,{rpm:5000})];
  const mid=interpolateAt(rows,.25,.75);
  assert.equal(mid.view,"CALCULATED");assert.deepEqual(mid.from,[0,.5]);assert.equal(mid.rpm,3000);assert.equal(mid.pw_ms,2);
  assert.equal(mid.tps_pct,null);assert.equal(mid.ecu_cut_flag,null);assert.equal(classifyCut(mid,L).source,"INTERPOLATED_NO_FLAG");
  assert.equal(interpolateAt(rows,.5,.5).ecu_cut_flag,1);
  for(const t of [.55,.6,.65,1,3,-1]) {
    const unknown=interpolateAt(rows,t,.75);
    assert.equal(unknown.view,"UNKNOWN");assert(FIELDS.every(k=>unknown[k]===null));
  }
  assert.equal(interpolateAt([rows[0],rows[1]],.25,.5).view,"CALCULATED");
  assert.equal(nextSavedIndex(rows,.5,1),2);assert.equal(nextSavedIndex(rows,.6,-1),1);
  assert.equal(nextSavedIndex(rows,.3,-1),0);assert.equal(nextSavedIndex(rows,.3,1),1);
  assert.equal(nextSavedIndex(rows,2.4,1),4);
});
test("markers mark transitions, not every row; explicit and inferred time gaps stay distinct",()=>{
  const rows=[frame(0,{ecu_cut_flag:1}),frame(.2,{ecu_cut_flag:1}),gap(.3),gap(.4),
    frame(.6,{ecu_cut_flag:1,ecu_cut_cause:"REV_LIMIT"}),frame(1.5,{rpm:6500}),frame(1.6,{ecu_cut_flag:0})];
  const m=buildMarkers(rows,L,.75,false);
  assert.deepEqual(m.map(x=>[x.t,x.kind]),[[0,"ACTIVE"],[.3,"GAP"],[.6,"ACTIVE"],[.6,"TIME_GAP"],[1.5,"HEURISTIC"],[1.6,"CLEAR"]]);
  assert.equal(m[3].until,1.5);
});
function example(){
  const b=Buffer.alloc(192);
  b.write("SYNTHETIC TEST BYTES, NOT FIRMWARE",90);
  for(const [a,v] of [[4,1000],[6,3000],[8,0],[10,60],[12,100],[14,200],[16,300],[18,400],[20,3000]]) b.writeUInt16LE(v,a);
  const h=sha(b), data=(offset,mult=1)=>({offset,storage:"u16le",mult,add:0});
  const spec={schema:"m31-studio-map-schema.v1",rom_sha256:h,rom_size:b.length,
    tables:[{id:"fixture_fuel",channel:"base_pw_ms",unit:"ms",rows:{channel:"rpm",unit:"rpm",count:2,data:data(4)},
      cols:{channel:"load",unit:"%",count:2,data:data(8)},data:data(12,.01),tolerance:.1}],
    rev_limit:{unit:"rpm",data:data(20)}};
  const header=["time_s","kind","rpm","load_pct","aem_30_0300_afr","ignition_deg","pw_ms","tps_pct","coolant_c","base_pw_ms","ecu_cut_flag","ecu_cut_cause","rom_sha256"];
  const content=[
    [0,"FRAME",1000,0,14.7,50,99,10,70,1,0,"",h],
    [.2,"FRAME",1500,30,"",60,0,1,71,2,"","",h],
    [.4,"FRAME",1600,30,15.2,60,0,2,72,2.1,"","",h],
    [.6,"FRAME",1600,30,15.2,"",0,1.999,73,2.3,"","",h],
    [.7,"GAP","","","","","","","","","","",""],
    [.8,"FRAME",3000,60,15.2,59,2,.5,74,4,"","",h],
    [1,"FRAME",3200,60,15.2,58,0,.5,75,4,"","",h],
    [1.2,"FRAME",3000,30,15.2,57,1,2,76,3.5,1,"",h],
    [2.5,"FRAME",2500,30,15.2,50,1,5,77,3,"","",h],
  ];
  const csv="\uFEFF"+[header,...content].map(r=>r.join(";")).join("\r\n")+"\r\n";
  return {b,h,spec,csv,content,header};
}
test("browser BIN import accepts arbitrary bytes; bounded preview, SHA mismatch and bounds fail closed",async()=>{
  const {b,h,spec}=example(), unknown=await inspectBin(b);
  assert.equal(unknown.status,"RAW_ONLY_UNKNOWN_SCHEMA");assert.equal(unknown.identity.sha256,h);
  assert.equal(unknown.identity.bytes,192);assert.equal(unknown.identity.preview_bytes,128);
  assert.equal(unknown.identity.hex_preview.split(" ").length,128);assert.deepEqual(unknown.maps,[]);
  assert.equal((await inspectBin(b,{...spec,rom_sha256:"0".repeat(64)})).status,"SCHEMA_REJECTED");
  assert.equal((await inspectBin(b,{...spec,rom_size:193})).status,"SCHEMA_REJECTED");
  const oob=structuredClone(spec);oob.tables[0].data.offset=190;
  assert.match((await inspectBin(b,oob)).verification_reason,/bounds/);
  const wrongUnit=structuredClone(spec);wrongUnit.tables[0].unit="RAW";
  assert.equal((await inspectBin(b,wrongUnit)).maps.length,0);
  const nullUnit=structuredClone(spec); nullUnit.tables[0].channel="pw_ms"; nullUnit.tables[0].unit=null;
  assert.equal((await inspectBin(b,nullUnit)).maps.length,0);
  await assert.rejects(inspectBin(new Uint8Array(0)),/1–2097152/);
  await assert.rejects(inspectBin(new Uint8Array(BIN_MAX+1)),/1–2097152/);
  assert.throws(()=>decodeSchemaText('{"schema":1,"schema":2}'),/duplicate/);
  assert.throws(()=>decodeSchemaText('{"unit":"%","\\u0075nit":"RAW"}'),/duplicate/);
  assert.throws(()=>decodeSchemaText('[]'),/object/);
  assert.throws(()=>decodeSchemaText(" ".repeat(SCHEMA_MAX+1)),/size/);
  assert.throws(()=>decodeSchemaText(new Uint8Array([0xff])),/encoding/i);
  const precise=await inspectBin(b,decodeSchemaText("\uFEFF"+JSON.stringify(spec)));
  assert.equal(precise.status,"SCHEMA_VERIFIED");assert.equal(precise.rev_limit.rpm,3000);
  assert.deepEqual(precise.maps[0].values,[1,2,3,4]);
});
test("same-profile same-unit base only; correct boundaries and no clamp or comparisons with final output",async()=>{
  const {b,h,spec}=example(), img=await inspectBin(b,spec), m=img.maps[0], meta={kind:"SAVED_CSV",rom_sha256:h,load_unit:"%"};
  assert.equal(bilinear(m,3000,60),4);
  close(bilinear(m,2000,30),2.5);
  assert.equal(bilinear(m,999,30),null);assert.equal(bilinear(m,2000,61),null);
  const r=frame(0,{rpm:2000,load:30,pw_ms:99,ignition_deg:7});
  assert.equal(compareBase(r,m,meta,img).status,"SKIP_MISSING_BASE");
  close(compareBase({...r,base_pw_ms:2.7},m,meta,img).delta,.2);
  assert.equal(compareBase({...r,base_pw_ms:2.6},m,meta,img).status,"BASE_MATCH");
  assert.equal(compareBase({...r,base_pw_ms:2.7},m,{...meta,load_unit:"RAW"},img).status,"SKIP_UNIT");
  assert.equal(compareBase({...r,base_pw_ms:2.7},m,{...meta,rom_sha256:"0".repeat(64)},img).status,"SKIP_PROFILE");
  assert.equal(compareBase({...r,base_pw_ms:2.7,view:"CALCULATED"},m,meta,img).status,"SKIP_INTERPOLATED");
  assert.equal(effectiveLimit(meta,img).rpm,3000);
  assert.equal(effectiveLimit({...meta,rom_sha256:null},img),null);
  assert.equal(effectiveLimit({...meta,kind:"SYNTHETIC",rom_sha256:null},img).rpm,6500);
});
const wait=ms=>new Promise(r=>setTimeout(r,ms));
function controlled(args=[]) {
  const child=spawn(python,[join(here,"server.py"),"--port","0",...args],{stdio:["ignore","pipe","pipe"],cwd:here});
  let out="",err="",failed=null;
  child.stdout.on("data",b=>{out+=b;});child.stderr.on("data",b=>{err+=b;});
  child.on("error",e=>{failed=e;});
  const exited=new Promise(resolve=>{
    child.once("close",(code,signal)=>resolve({code,signal,out,err}));
    child.once("error",e=>resolve({code:-1,signal:null,out,err:String(e)}));
  });
  return {exited,async ready() {
    for(let i=0;i<220;i++){
      assert(!failed,failed?.message); const match=/^M31_STUDIO (http:\/\/127\.0\.0\.1:\d+)/m.exec(out);
      if(match){
        try{const p=await fetch(match[1]+"/api/session",{signal:AbortSignal.timeout(500)});if(p.ok)return match[1];}
        catch(error){if(child.exitCode!==null)throw error;}
      }
      if(child.exitCode!==null)throw new Error("Server exited: "+err+"\n"+out);
      await wait(30);
    }
    throw new Error("Server not ready: "+err+"\n"+out);
  },async stop(){
    if(child.exitCode===null&&!failed)child.kill();
    const killer=setTimeout(()=>{if(child.exitCode===null&&!failed)child.kill("SIGKILL");},1000);
    try{await exited;}finally{clearTimeout(killer);}
  }};
}
const json=async(host,route)=>{
  const r=await fetch(host+route);assert.equal(r.status,200);assert.match(r.headers.get("content-type"),/application\/json/);return r.json();
};
async function nativeWS(host,s){
  const client=new WebSocket(host.replace("http:","ws:")+"/ws/archive");
  const acc=makeArchiveAssembler(s), messages=[];
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>{client.close();reject(new Error("WS timeout"));},6000);
    function fail(e){clearTimeout(timer);client.close();reject(e);}
    client.addEventListener("message",e=>{
      try{messages.push(JSON.parse(e.data));acc.accept(messages.at(-1));}catch(error){fail(error);}
    });
    client.addEventListener("error",()=>fail(new Error("WebSocket failed")));
    client.addEventListener("close",e=>{
      clearTimeout(timer);
      try{resolve({...acc.finish(e.code),messages});}catch(error){reject(error);}
    });
  });
}
async function inServer(args,f){
  const p=controlled(args);
  try {const host=await p.ready(); await f(host);}
  finally {await p.stop();}
}
async function failsAtStart(args,re){
  const p=controlled(args);let timeout=null;
  try{
    const r=await Promise.race([p.exited,new Promise((_,reject)=>{timeout=setTimeout(()=>reject(new Error("did not reject input")),4500);})]);
    assert.notEqual(r.code,0); assert.match(r.err,re);assert.doesNotMatch(r.out,/M31_STUDIO/);
  }finally{clearTimeout(timeout);await p.stop();}
}
test("real local HTTP and WS entry: assets, archive/verification/markers parity and guarded route",async()=>{
  await inServer([],async host=>{
    const r=await fetch(host+"/");assert.equal(r.status,200);assert.match(await r.text(),/<title>M31 Studio/);
    assert.match(r.headers.get("content-security-policy"),/frame-ancestors 'none'/);
    const c=await fetch(host+"/styles.css");assert.equal(c.status,200);assert.match(await c.text(),/#121417/);
    const j=await fetch(host+"/studio.js");assert.equal(j.status,200);assert.match(await j.text(),/function mount/);
    const [s,a,b,k]=await Promise.all(["/api/session","/api/telemetry","/api/verification","/api/anomalies"].map(x=>json(host,x)));
    assert.equal(s.kind,"SYNTHETIC");assert.equal(s.archive_only,true);assert.equal(s.no_ecu_transport,true);
    assert.equal(a.rows.length,76);assert.equal(s.frame_count,74);
    assert.equal(b.runtime,"NOT_RUN");assert.equal(b.bin.source,"SYNTHETIC_BYTES_NOT_FIRMWARE");
    assert.equal(b.bin.status,"SCHEMA_VERIFIED");assert.equal(k.rev_limit.rpm,6500);assert.equal(k.same_profile,true);
    assert.equal(k.base_results.demo_fuel.BASE_DIFFERENCE,1);assert.equal(k.base_results.demo_ign.BASE_DIFFERENCE,1);
    assert.deepEqual(k.markers,buildMarkers(a.rows,effectiveLimit(s,b.bin),s.max_gap_s,true));
    assert.equal(a.rows.find(z=>z.t===5).rpm,null);assert.equal(interpolateAt(a.rows,5.1,s.max_gap_s).view,"UNKNOWN");
    const live=await nativeWS(host,s);
    assert.deepEqual(live.rows,a.rows);assert.deepEqual(live.bin,b.bin);
    const {session_id: ignored, ...analysis}=k;
    assert.equal(ignored,s.session_id);assert.deepEqual(live.analysis,analysis);
    assert.equal(live.messages.at(-1).type,"end");
    const wire=live.messages;
    const incomplete=makeArchiveAssembler(s);incomplete.accept(wire[0]);incomplete.accept(wire[1]);
    assert.throws(()=>incomplete.finish(1006),/complete/);
    const mixed=makeArchiveAssembler(s);mixed.accept(wire[0]);
    assert.throws(()=>mixed.accept({...wire[1],session_id:"0".repeat(24)}),/mixed/);
    const duplicate=makeArchiveAssembler(s);duplicate.accept(wire[0]);duplicate.accept(wire[1]);
    assert.throws(()=>duplicate.accept(wire[1]),/reordered/);
    const late=makeArchiveAssembler(s);late.accept(wire[0]);
    assert.throws(()=>late.accept(wire.at(-1)),/order/);
    assert.equal((await fetch(host+"/api/session",{method:"POST",body:"ignore"})).status,405);
    assert.equal((await fetch(host+"/api/session",{headers:{origin:"http://example.invalid"}})).status,403);
  });
});
test("real CLI saved CSV: unknown BIN vs exact scheme, semicolon/BOM, named base, no 6500 fallback",async()=>{
  const dir=await mkdtemp(join(tmpdir(),"m31-fixtures-"));
  try{
    const {b,h,spec,csv}=example(), rom=join(dir,"new-unknown-no-database.bin"),schema=join(dir,"explicit.json"),log=join(dir,"saved.csv");
    await Promise.all([writeFile(rom,b),writeFile(schema,JSON.stringify(spec)),writeFile(log,csv)]);
    const args=["--csv",log,"--bin",rom];
    await inServer(args,async host=>{
      const [s,v,k]=await Promise.all(["session","verification","anomalies"].map(a=>json(host,"/api/"+a)));
      assert.equal(s.kind,"SAVED_CSV");assert.equal(s.rom_sha256,h);assert.equal(s.source_sha256,sha(Buffer.from(csv)));
      assert.equal(v.bin.status,"RAW_ONLY_UNKNOWN_SCHEMA");assert.equal(v.bin.identity.sha256,h);assert.equal(v.same_session_rom,false);
      assert.equal(k.rev_limit,null);assert(k.markers.every(m=>m.reason!=="REV_LIMIT_HEURISTIC"&&m.reason!=="AMBIGUOUS_HEURISTICS"));
    });
    await inServer([...args,"--schema",schema],async host=>{
      const [s,t,v,a]=await Promise.all(["session","telemetry","verification","anomalies"].map(z=>json(host,"/api/"+z)));
      assert.equal(v.bin.status,"SCHEMA_VERIFIED");assert.equal(v.same_session_rom,true);
      assert.equal(t.rows[1].aem_30_0300_afr,null);assert.equal(t.rows[0].pw_ms,99);
      assert.deepEqual(a.markers.map(m=>m.reason??m.kind),["CLEAR","DFCO_HEURISTIC","GAP","REV_LIMIT_HEURISTIC","AMBIGUOUS_HEURISTICS","GENERAL_CUT","TIME_GAP"]);
      assert.equal(a.rev_limit.rpm,3000);
      assert.equal(a.base_results.fixture_fuel.BASE_DIFFERENCE,1);assert.equal(a.base_results.fixture_fuel.SKIP_DOMAIN,1);
      assert.equal(a.base_differences_first_500[0].base_channel,"base_pw_ms");
      const expected=compareBase(t.rows[3],v.bin.maps[0],s,v.bin);close(a.base_differences_first_500[0].delta,expected.delta);
      assert.equal(buildMarkers(t.rows,a.rev_limit,s.max_gap_s,false).length,a.markers.length);
      assert.equal(JSON.parse(JSON.stringify(t)).rows[4].rpm,null);
      const ws=await nativeWS(host,s);assert.deepEqual(ws.rows,t.rows);
    });
    await writeFile(schema,JSON.stringify({...spec,rom_sha256:"0".repeat(64)}));
    await inServer([...args,"--schema",schema],async host=>{
      const v=await json(host,"/api/verification");assert.equal(v.bin.status,"SCHEMA_REJECTED");assert.match(v.bin.verification_reason,/SHA-256 mismatch/);
      assert.deepEqual(v.bin.maps,[]);assert.equal(v.bin.identity.sha256,h);assert.equal(v.same_session_rom,false);
    });
    await writeFile(schema,JSON.stringify({...spec,rom_size:b.length+1}));
    await inServer([...args,"--schema",schema],async host=>{
      const v=await json(host,"/api/verification");assert.equal(v.bin.status,"SCHEMA_REJECTED");assert.match(v.bin.verification_reason,/size mismatch/);
    });
  }finally{await rm(dir,{force:true,recursive:true});}
});
test("CLI rejects empty/oversized/non-file BIN, invalid saved CSV and schema without a BIN",async()=>{
  const dir=await mkdtemp(join(tmpdir(),"m31-invalid-"));
  try{
    const empty=join(dir,"empty.bin"),tooBig=join(dir,"big.bin"),bad=join(dir,"bad.csv"),extra=join(dir,"directory");
    await Promise.all([writeFile(empty,Buffer.alloc(0)),writeFile(tooBig,Buffer.alloc(BIN_MAX+1)),mkdir(extra)]);
    for(const file of [empty,tooBig,extra])await failsAtStart(["--bin",file],/expected a regular file/);
    for(const [s,needle] of [
      ["\uFEFF",/empty CSV header/],["time_s,rpm\n0,1000\n0,2000\n",/must increase/],
      ["time_s,kind,rpm\n0,GAP,1200\n",/GAP contains values/],["time_s,rpm,load_raw,load_pct\n0,1,2,2\n",/one unit/],
      ["time_s,rpm\n0,NaN\n",/invalid rpm/],["time_s,rom_sha256\n0,"+"1".repeat(64)+"\n1,"+"2".repeat(64)+"\n",/mixes multiple/]
    ]) {
      await writeFile(bad,s);await failsAtStart(["--csv",bad],needle);
    }
    await failsAtStart(["--schema",extra],/--schema requires --bin/);
  } finally {await rm(dir,{force:true,recursive:true});}
});
test("long archive is chunked and partial ROM bindings do not infer a profile",async()=>{
  const dir=await mkdtemp(join(tmpdir(),"m31-chunks-")), log=join(dir,"saved.csv");
  const h="a".repeat(64);
  try{
    await writeFile(log,"time_s,load_raw,rpm,rom_sha256\n"+
      Array.from({length:269},(_,i)=>[i/8,i,1200+i,i===100?"":h].join(",")).join("\n")+"\n");
    await inServer(["--csv",log],async host=>{
      const s=await json(host,"/api/session");assert.equal(s.rom_sha256,null);assert.equal(s.load_unit,"RAW");
      const w=await nativeWS(host,s);
      assert.deepEqual(w.messages.filter(x=>x.type==="rows").map(x=>[x.start,x.rows.length]),[[0,128],[128,128],[256,13]]);
      assert.equal(w.rows[100].load,100);
      assert.equal(w.rows.at(-1).rpm,1468);
      assert.throws(()=>validateRows(w.rows.slice(0,128),s),/incomplete/);
      assert.equal((await json(host,"/api/verification")).bin.status,"NO_BIN");
    });
  }finally{await rm(dir,{force:true,recursive:true});}
});
/* No graphical browser here: this DOM/Canvas adapter checks the real JS module
   against the actual network entry point, including user event handlers. */
test("DOM adapter with actual HTTP/WS: controls, GAP, local file import, no upload and server reset",async()=>{
  const old={doc:globalThis.document,loc:globalThis.location,fetch:globalThis.fetch,
    request:globalThis.requestAnimationFrame,cancel:globalThis.cancelAnimationFrame};
  class El{
    constructor(){this.children=[];this.events={};this.value="";this.files=[];this.dataset={};this.style={};this.textContent="";
      this.clientWidth=520;this.clientHeight=280;this.attributes={};}
    append(...c){this.children.push(...c);}
    replaceChildren(...c){this.children=c;}
    addEventListener(k,f){this.events[k]=f;}
    setAttribute(k,v){this.attributes[k]=v;}
    getContext(){return new Proxy({}, {get:()=>()=>{},set:()=>true});}
    trigger(k){return this.events[k]?.({target:this});}
  }
  const html=await readFile(join(here,"index.html"),"utf8"), el=new Map([...html.matchAll(/\bid="([^"]+)"/g)].map(m=>[m[1],new El()]));
  el.get("channel").value="rpm";
  let animation=null,nextId=0,requests=[];
  try{
    await inServer([],async host=>{
      globalThis.document={getElementById:id=>el.get(id),createElement:()=>new El()};
      globalThis.location=new URL(host);
      globalThis.fetch=(path,options)=>{requests.push([path,options?.method]);return old.fetch(new URL(path,host),options);};
      globalThis.requestAnimationFrame=fn=>{animation=fn;return ++nextId;};
      globalThis.cancelAnimationFrame=()=>{animation=null;};
      const tick=now=>{const f=animation;assert(f);animation=null;f(now);};
      await import("./studio.js?dom-integration");
      for(let i=0;i<140&&el.get("transport").dataset.state!=="READY";i++)await wait(20);
      assert.match(el.get("transport").textContent,/СИНТЕТИКА.*локальный WS.*не Live/);
      assert.equal(el.get("mapSelect").children.length,2);assert.match(el.get("binNotice").textContent,/не прошивка/);
      assert.match(el.get("clock").textContent,/сохранённый кадр/);
      await el.get("next").trigger("click");assert.equal(Number(el.get("seek").value),.2);
      await el.get("prev").trigger("click");assert.equal(Number(el.get("seek").value),0);
      el.get("speed").value="2";el.get("speed").trigger("change");
      el.get("play").trigger("click");tick(100);tick(225);assert.equal(Number(el.get("seek").value),.25);assert.match(el.get("clock").textContent,/расчёт/);
      el.get("play").trigger("click");assert.equal(animation,null);
      el.get("seek").value="5.1";el.get("seek").trigger("input");
      assert.equal(el.get("cutBadge").textContent,"UNKNOWN");
      assert(el.get("metrics").children.every(tile=>tile.children[1].textContent==="UNKNOWN"));
      const before=requests.length,{b,spec,h}=example();
      const asFile=(name,bytes)=>({name,size:bytes.length,arrayBuffer:async()=>bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength)});
      el.get("binFile").files=[asFile("unknown.bin",b)];await el.get("binFile").trigger("change");
      assert(el.get("binIdentity").textContent.includes(h));assert.match(el.get("binNotice").textContent,/Неизвестный профиль/);
      assert.equal(el.get("mapSelect").children.length,0);assert.equal(requests.length,before);
      el.get("schemaFile").files=[asFile("wrong.json",Buffer.from(JSON.stringify({...spec,rom_sha256:"0".repeat(64)})))];
      await el.get("schemaFile").trigger("change");assert.match(el.get("binNotice").textContent,/Схема отклонена/);assert.equal(el.get("mapSelect").children.length,0);
      el.get("schemaFile").files=[asFile("correct.json",Buffer.from(JSON.stringify(spec)))];
      await el.get("schemaFile").trigger("change");assert.equal(el.get("mapSelect").children.length,1);assert.equal(requests.length,before);
      el.get("seek").value="0.2";el.get("seek").trigger("input");
      assert.match(el.get("comparison").textContent,/нет совпадения SHA/);
      el.get("useServer").trigger("click");assert.equal(el.get("mapSelect").children.length,2);
      assert.match(el.get("transport").textContent,/СИНТЕТИКА/);
      assert.equal(requests.filter(x=>x[1]==="POST").length,0);
    });
  }finally{
    globalThis.fetch=old.fetch;
    for(const [k,v] of [["document",old.doc],["location",old.loc],["requestAnimationFrame",old.request],["cancelAnimationFrame",old.cancel]]) {
      if(v===undefined)delete globalThis[k];else globalThis[k]=v;
    }
  }
});
