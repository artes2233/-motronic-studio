const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm')
let html=fs.readFileSync('Studio.html','utf8')
let s=html.slice(html.indexOf('<script>')+8,html.lastIndexOf('</script>'))
new vm.Script(s)
const box={window:{},atob,Uint8Array,Blob}
vm.runInNewContext(s.replace("load('src/App')})();","window.test=load})();"),box)
const P=box.window.test('src/project'),T=box.window.test('src/mac'),stock=P.stock
assert.equal(P.maps.length,99)
assert.equal(P.addresses.length,1565)
assert.equal(P.scalars.length,51)
assert.equal(P.totals.reduce((a,b)=>a+b),6305111)
assert.equal(P.totals.filter(x=>x).length,61)
assert.equal(P.evidence.length,792)
assert.deepEqual(P.corrected(stock),stock)
assert.deepEqual(P.bytesOf(Buffer.concat([stock,stock])).length,32768)
assert.throws(()=>P.bytesOf(Buffer.concat([stock,Buffer.alloc(32768)])))
assert.throws(()=>P.bytesOf(stock.slice(1)))
let b=stock.slice();b[0x711c]=135
assert.deepEqual(P.restore(P.project(b)),b)
assert.equal(P.corrected(b)[0x799d],stock[0x799d]+7)
for(const patch of [[[0,1]],[[0x711c,-1]],[[0x711c,300]],[[0x711c,1],[0x711c,2]]]){
 assert.throws(()=>P.restore(JSON.stringify({format:'Studio2/B25/1',sha:P.sha,patch})))
}
b[0]=20;assert.equal(P.isProject(b),false);assert.throws(()=>P.corrected(b))
assert.equal(T.diffClusters(b,stock,0).length,2)
assert.equal(T.countChangedBytes(b,stock),2)
let keys=new Set(['0:0','0:1','0:2'])
const test=T.TableOps.interpolate(keys,'horizontal',p=>[10,255,40][p.c],p=>[1,2,4][p.c],p=>0)
assert.equal(test.get('0:1'),20)
assert.equal(T.TableOps.tsv(T.TableOps.parseGrid('1\t2\r\n3\t4')),'1\t2\n3\t4')
let xml=P.xdf({});assert.equal(xml.match(/<XDFTABLE /g).length,99)
console.log('PASS offline JS, 99 maps, 1565 cells, 51 fields, 792 rows, B25, CAL, JSON, malformed projects, bank rejection, HEX diff, interpolation, TSV, XDF')
const L=box.window.test('src/lab'), defs={27:{...L.initial(P.maps[26]),unit:'TEST',title:'A&B',k:-0.25,b:10,decimals:2}}
const view={id:27,open:[27,1],mode:'Вместе',end:191}
const ws=L.workspace(stock,{defs,notes:'Заметка',versions:[{name:'A',data:P.project(stock)}]},view)
const copy=L.unpack(ws)
assert.equal(copy.book.defs[27].unit,'TEST')
assert.equal(copy.view.end,191)
assert.equal(L.scaled(copy.book.defs[27],128),'-22.00 TEST')
assert.equal(L.unpack(P.project(stock)).view.id,27)
assert.match(L.linearXdf(defs),/X\*-0.25\+10/)
assert.match(L.linearXdf(defs),/A&amp;B/)
for(const mutate of [a=>a.view.end=192,a=>a.book.defs[27].k=0,a=>a.book.versions[0].data='{}',a=>a.view.open=[1,1],a=>a.view.mode='unknown',a=>a.book.defs[0]={}]){
 const a=JSON.parse(ws);mutate(a);assert.throws(()=>L.unpack(JSON.stringify(a)))
}
assert.equal(L.catalog(stock).length,99)
for(const m of P.maps){
 const a=stock.slice();a[m.ptrSlot-32768]^=1
 assert.ok(!L.catalog(a).includes(m))
 assert.equal(L.tableAt(m.dataAddr+m.rows*m.cols-1),m)
}
const extra=L.candidates(stock,'U8')
assert.ok(extra.length>0&&extra.every(x=>x.bits===8))
for(const fmt of ['U8','LE16','BE16'])for(const c of L.candidates(stock,fmt)){
 assert.ok(P.maps.every(m=>c.address>=m.dataAddr+m.rows*m.cols||c.address+c.rows*c.cols*c.bits/8<=m.headerAddr-32768))
}
assert.equal(L.locate(Uint8Array.of(1,255,8,255),'?? FF').join(','),'0,2')
assert.throws(()=>L.locate(stock,'GG'))
assert.throws(()=>L.locate(stock,'??'))
console.log('PASS workspace v2, legacy JSON, invalid snapshots, linear XDF export, 99 pointer mutations, bounded scan, wildcard HEX')
const log='time_s,rpm,speed_kmh\n'+Array.from({length:11},(_,i)=>[i/10,2000+i*20,36+i*.36].join(',')).join('\n')
const run=s=>L.dyno(s,1000,.6,0),pts=run(log)
assert.equal(pts.length,7)
assert.ok(Math.abs(pts[3].kw-(1000+0.5*1.225*.6*10.5**2)*10.5/1000)<1e-9)
assert.equal(run(L.demo).length,57)
assert.equal(run(log.replaceAll(',',';').replaceAll('.',',')).length,7)
for(const bad of [log.replace('speed_kmh','speed'),log.replace('0.1,','0,'),log.replace('0.1,','0.7,'),log.replace('2000','5000'),log.replace('36.36','x'),log.substring(0,50)])assert.throws(()=>run(bad))
assert.throws(()=>L.dyno(log,0,.5,.01))
console.log('PASS dyno reference acceleration, decimal comma, missing speed, gaps, mixed gear, invalid mass')
const plant=box.window.test('src/plant'),advance=plant.warmPlant()
const refs=fs.existsSync('WebFixture.exe')?JSON.parse(require('child_process').execFileSync(require('path').resolve('WebFixture.exe'),['model'],{encoding:'utf8'})):null
if(refs)assert.equal(refs.length,800)
for(let i=0;i<800;i++){
 const throttle=i<400?(i<100||i>=200?0:18):(i<500?25:i<600?50:i<700?100:0)
 const r=advance(throttle,i>=275?44:11,i>=300?28:20,false,{},i<400?0:i<600?3000:1800)
 assert.ok(plant.validReading(r))
 if(refs)[r.rpm,r.ect,...plant.keys.map(k=>r.model[k])].forEach((n,j)=>assert.ok(Math.abs(n-refs[i][j])<(j===0?.00051:1e-7),'model difference '+i+' / '+j))
 if(i===99)assert.ok(r.rpm>830&&r.rpm<860)
 if(i===199)assert.ok(r.rpm>1900)
 if(i===399)assert.ok(r.rpm<900)
}
const forced=advance(40,21,30,false,{volts:11.5,coolant:77,fan:true,retard:true})
assert.equal(forced.ect,77);assert.equal(forced.model.battery,11.5);assert.equal(forced.model.fan,true)
assert.ok(!plant.validReading({...forced,pedal:50}))
assert.ok(!plant.validReading({...forced,model:{...forced.model,afr:NaN}}))
console.log('PASS M50 model warm idle, pedal, load, intake, overrides and incomplete frame rejection')
if(refs)console.log('PASS TS vs C# M50 model over 800 frames x 14 channels incl. dyno and lowered target')
for(const target of [800,1000,1500,2000,2500,3000,3500,4500,5500,6400]){
 const step=plant.warmPlant()
 for(const gas of [0,25,50,75,100,0]){
  let f
  for(let j=0;j<150;j++){
   f=step(gas,11,20,false,{},target)
   assert.ok(f.rpm<=target&&f.model.brakeNm>=0&&f.model.brakeNm<=320)
  }
  if(gas)assert.ok(Math.abs(f.rpm-target)<.01&&f.model.brakeNm>0)
  else if(target>900)assert.ok(f.rpm<target&&f.model.brakeNm===0)
 }
}
for(const invalid of [NaN,700,7000,3000.4,-1])assert.throws(()=>plant.warmPlant()(15,5,15,false,{},invalid))
console.log('PASS 10 dyno setpoints x 6 pedal stages, 9000 frames, no fixed target overshoot, coasting and invalid inputs')
const audio=box.window.test('src/engineSound')
const idleSound=audio.soundParams({rpm:840,pedal:0,model:{running:true,torque:40}},true,45)
const loadedSound=audio.soundParams({rpm:3000,pedal:75,model:{running:true,torque:200}},true,45)
assert.equal(idleSound.hz,42);assert.equal(loadedSound.hz,150)
assert.ok(loadedSound.exhaust>idleSound.exhaust&&loadedSound.cutoff>idleSound.cutoff)
const cut=audio.soundParams({rpm:3000,pedal:0,model:{running:true,fuelCut:true,torque:0}},true,45)
assert.equal(cut.exhaust,0);assert.ok(cut.mechanical>0)
const startSound=audio.soundParams({rpm:230,pedal:0,model:{starter:true,running:false,torque:0}},true,45)
assert.equal(startSound.exhaust,0);assert.equal(startSound.mechanical,.25)
for(const [f,on,v] of [[null,true,70],[{rpm:0},true,70],[{rpm:3000},false,100],[{rpm:3000,pedal:0,model:{}},true,0]])assert.equal(audio.soundParams(f,on,v).gain,0)
const param=()=>({value:0,cancelScheduledValues(){},setTargetAtTime(x){this.value=x}})
const nodes=[]
const node=()=>({connect(n){return n},frequency:param(),Q:param(),gain:param(),playbackRate:param(),disconnect(){},setPeriodicWave(){},start(){this.started=true},stop(){this.stopped=true}})
const fake={destination:{},currentTime:1,createGain:node,createBiquadFilter:node,createOscillator(){const n=node();nodes.push(n);return n},createPeriodicWave(){return {}},close(){this.closed=true;return Promise.resolve()}}
const soundGraph=new audio.EngineSound(fake);soundGraph.update({rpm:1800,pedal:50,model:{running:true,torque:120}},true,70)
assert.ok(nodes.every(n=>n.started));assert.equal(nodes[0].frequency.value,90)
soundGraph.close();soundGraph.close();assert.ok(nodes.every(n=>n.stopped)&&fake.closed)
console.log('PASS synthetic engine sound: idle/load/crank/fuel cut, mute/stop and Web Audio lifecycle')

assert.equal(audio.loopSpec(2,0,.8,850).referenceRpm,850)
assert.throws(()=>audio.loopSpec(2,1.7,.8,850))
assert.throws(()=>audio.loopSpec(2,0,.8,0))
const demo=Float32Array.from({length:400},(_,i)=>Math.sin(i*.13))
const loop=audio.smoothLoop(demo,30);assert.equal(loop.length,370)
const delta=Math.abs(loop[0]-loop[loop.length-1])
assert.ok(delta<.10);assert.ok(loop.every(n=>Math.abs(n)<=.701))
assert.throws(()=>audio.smoothLoop(new Float32Array(400),30))
assert.ok(box.window.MO.sample.length>30000)
assert.equal(atob(box.window.MO.sample).slice(0,4),'RIFF')
const rframe={rpm:2360,pedal:50,model:{running:true,torque:140}}
assert.equal(audio.sampleParams(rframe,true,50,1180).rate,2)
assert.equal(audio.sampleParams(rframe,false,50,1180).gain,0)
assert.ok(audio.sampleParams({...rframe,model:{...rframe.model,fuelCut:true}},true,50,1180).gain<audio.sampleParams(rframe,true,50,1180).gain)
let sampleNode=node()
const rec=new audio.RecordedEngineSound({...fake,createBufferSource(){return sampleNode}},fake.destination)
rec.select({},1180);rec.update(rframe,true,50)
assert.equal(sampleNode.playbackRate.value,2);assert.ok(sampleNode.started&&sampleNode.loop)
rec.clear();assert.ok(sampleNode.stopped&&!rec.active)
console.log('PASS recording mode: bundled RIFF, loop bounds, crossfade, pitch, load, mute and cleanup')
