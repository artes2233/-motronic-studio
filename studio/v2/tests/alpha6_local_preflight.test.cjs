'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {coldGate,report,sources}=require('./alpha6_local_preflight.cjs');
const src=path.resolve(__dirname,'..');
function get(){return Object.fromEntries(Object.keys(sources).map(n=>[n,fs.readFileSync(path.join(src,n),'utf8')]));}
test('Pinned production host and controls cannot request both cold inputs',()=>{const x=coldGate(get());assert.equal(x.status,'NOT_AVAILABLE');assert.deepEqual(x.initialModelC,{ect:82,iat:20});assert.deepEqual(x.acceptedIntakeRangeC,[0,50]);});
test('An edited source is never reported as this pinned negative',()=>{const b=get();b['host/ApproxM50.cs']=b['host/ApproxM50.cs'].replace('Ect=82','Ect=-20');assert.equal(coldGate(b).status,'REVIEW_SOURCE_CHANGED');});
test('Do not infer a result from a missing UI or a model fixture',()=>{const b=get();delete b['editor/src/DeskControls.tsx'];assert.equal(coldGate(b).status,'UNKNOWN_SOURCE');});
test('A missing host/worker/Edge is not accepted as a VM run',()=>{const r=report({install:path.join(__dirname,'_nonexistent_preflight'),source:src,edge:false,manifest:null,platform:'win32'});assert.equal(r.status,'BLOCKED');assert.equal(r.pkg.worker,'MISSING');assert.equal(r.nativeSoak,'NOT_RUN');assert.equal(r.nativePair,'NOT_RUN');assert.ok(r.blockers.includes('MS_EDGE_CHANNEL_NOT_FOUND'));});

