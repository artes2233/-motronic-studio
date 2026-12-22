import test from 'node:test';
import assert from 'node:assert/strict';
import {createMapEvidenceV1} from './mapEvidence.mjs';
import {createMapReadTracker,reduceMapReadTracker} from './mapReadTracker.ts';
import {createMapEvidenceTracker} from './mapEvidenceTracker.mjs';
const deps={createMapEvidenceV1,createMapReadTracker,reduceMapReadTracker};
const start=(run='run-a',epoch=1)=>{
  const scope={run,epoch,worker:{}},pipe={...scope,origin:'PINNED_NATIVE_PIPE'};
  const app=createMapEvidenceTracker(scope,{stockCell:(map,a)=>map+32767===a?16:undefined},deps);
  app.select({map:1,start:32768,end:32769});
  const frame=(i,h=[])=>({...pipe,kind:'frame',h,
    s:['S',i,i*480000,(i+1)*480000,i+1,900000,h.length,...Array(8).fill(0)].join(' ')});
  for(let i=0;i<25;i++)app.frame(frame(i));
  const hits=['H 2 2 12000000 14064 32769 16','H 1 5 12000000 14064 32768 16'];
  return {app,frame,hits,off:(slot,exitCode=0)=>({...pipe,kind:'terminal',exitCode,
    off:['OFF',slot,slot*480000].join(' ')})};
};
test('same-tick other map does not consume active hit; next map-only window clears current',()=>{
  const {app,frame,hits}=start();
  assert.equal(app.frame(frame(25,hits)).hits.length,2);
  const first=app.view().tracker;
  assert.equal(first.current.map,1);assert.equal(first.current.count,5);
  assert.equal(first.history.length,1);
  app.frame(frame(26,['H 2 2 12480000 14064 32769 16']));
  assert.equal(app.view().tracker.current,null);assert.equal(app.view().tracker.history.length,1);
});
test('fault and timeout never emit OFF; valid fixture terminal accepted',()=>{
  for(const kind of ['FAULT','TIMEOUT']){
    const {app,frame,hits,off}=start();app.frame(frame(25,hits));app.stopRequested();app.abort(kind);
    assert.equal(app.view().phase,kind);assert.equal(app.view().tracker.current,null);
    assert.throws(()=>app.close(off(26)));assert.throws(()=>app.frame(frame(26)));
  }
  const bad=start();bad.app.stopRequested();
  assert.throws(()=>bad.app.close(bad.off(25,1)));assert.equal(bad.app.view().phase,'FAULT');
  const good=start();good.app.stopRequested();
  assert.equal(good.app.close(good.off(25)).kind,'off');assert.equal(good.app.view().phase,'OFF');
});
test('new run gets no history and rejects an old process receipt',()=>{
  const a=start();a.app.frame(a.frame(25,a.hits));a.app.abort('FAULT');
  const b=start('run-b',2);assert.equal(b.app.view().tracker.history.length,0);
  assert.throws(()=>b.app.frame(a.frame(25,a.hits)));assert.equal(b.app.view().phase,'FAULT');
  assert.equal(b.app.view().tracker.history.length,0);assert.equal(a.app.view().tracker.history.length,1);
});
