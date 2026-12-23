const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm')
const html=fs.readFileSync('Studio.html','utf8'),s=html.slice(html.indexOf('<script>')+8,html.lastIndexOf('</script>'))
const box={window:{},atob,Uint8Array}
vm.runInNewContext(s.replace("load('src/App')})();","window.test=load})();"),box)
const d=box.window.test('src/dme31Data'),c=box.window.MO.dme31Catalog
assert.equal(c.sha256,'e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b')
assert.equal(c.jobs.length,34);assert.equal(new Set(c.jobs.map(j=>j.name)).size,34)
const rows=d.archiveSamples(box.window.MO.archive)
assert.equal(rows.length,142);assert.equal(new Set(rows.map(s=>s.job)).size,8);assert.equal(new Set(rows.map(s=>s.epoch)).size,2)
assert.ok(rows.every(s=>s.responseTick>s.requestTick&&s.wireLine>0))
assert.ok(rows.filter(s=>s.job==='STATUS_LMM_VOLT').every(s=>s.unit==='V'))
assert.equal(d.archiveSamples(box.window.MO.archive.replace('1/min','m/s')).length,0)
const run='a'.repeat(32),other='b'.repeat(32),sample={job:'STATUS_MOTORDREHZAHL',epoch:1,slot:31,requestTick:10700000,responseTick:10900000,raw:21,display:'840',unit:'1/min',wireLine:90}
const view={run,done:false,frame:{tick:11000000},diagnostics:{kind:'FIXTURE',status:'READY',run,samples:[sample]}}
assert.equal(d.diagnosticSamples(view,true).kind,'FIXTURE')
const live={...view,diagnostics:{...view.diagnostics,kind:'DME31_VM'}}
assert.equal(d.diagnosticSamples(live,true).kind,'DME31_VM')
const unavailable={...view,diagnostics:{...view.diagnostics,kind:'NONE',status:'UNAVAILABLE',reason:'BLOCKED_NATIVE_PROFILE'}}
assert.match(d.diagnosticSamples(unavailable,true).reason,/профиль VM/)
assert.equal(d.diagnosticSamples(view,false).samples.length,0)
assert.equal(d.diagnosticSamples({...view,run:other},true).samples.length,0)
assert.equal(d.diagnosticSamples({...view,done:true},true).samples.length,0)
assert.equal(d.diagnosticSamples({...view,frame:null},true).samples.length,0)
assert.equal(d.diagnosticSamples({...view,frame:{tick:19000000}},true).samples.length,0)
for(const bad of [{run:other},{responseTick:16000000},{display:'860'},{unit:'V'},{job:'RAM_LESEN'},{raw:Infinity},{wireLine:0}]){
 assert.equal(d.diagnosticSamples({...view,diagnostics:{...view.diagnostics,samples:[{...sample,...bad}]}},true).samples.length,0)
}
assert.equal(d.diagnosticSamples({...view,diagnostics:{...view.diagnostics,samples:[sample,sample]}},true).samples.length,0)
console.log('PASS DME31 inventory, 142 archived named rows, exact source/unit, run/tick freshness and fail-closed responses')
