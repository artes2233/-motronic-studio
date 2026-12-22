import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createMapReadTracker,reduceMapReadTracker as apply} from './mapReadTracker.ts';
const scope = {run:'run-1',epoch:1}, foreign = {run:'run-2',epoch:1};
const map = {map:77,start:0xf748,end:0xf74c};
const read = (tick, options={}) => ({...scope,source:'NATIVE_STOCK_7951_OPERAND',map:77,tick,address:0xf748,pc:0x36f0,raw:16,...options});
const frame = (startTick,endTick,reads,owner=scope) => ({type:'frame',window:{...owner,startTick,endTick},reads});
const open = (limit=3) => apply(apply(createMapReadTracker(limit),{type:'open',scope}),{type:'select',map});
test('only actual bytes from chosen map and exact active run/epoch',()=>{
 const s=apply(open(),frame(0,10,[read(1,{map:78}),read(2,{address:map.start-1}),read(3,{address:map.end}),read(4,{...foreign}),read(5,{epoch:2}),read(6,{source:'MODEL'}),read(7)]));
 assert.equal(s.current.tick,7); assert.deepEqual(s.history.map(x=>x.tick),[7]);
});
test('stale, end/future, duplicate, out of order and replay cannot enter history',()=>{
 let s=apply(open(),frame(10,20,[read(9),read(20),read(15),read(15),read(14)]));
 assert.equal(s.current.tick,15);
 assert.equal(apply(s,frame(10,20,[read(18)])),s);
 assert.equal(apply(s,frame(20,30,[read(24)],foreign)),s);
 s=apply(s,frame(20,30,[read(19)])); assert.equal(s.current,null); assert.equal(s.history.length,1);
});
test('bounded independent history; no-fresh invalidates current without erasing proof',()=>{
 let s=apply(open(2),frame(0,10,[read(1),read(2),read(3)]));
 assert.deepEqual(s.history.map(x=>x.tick),[2,3]);
 s=apply(s,{type:'no-fresh',scope}); assert.equal(s.current,null); assert.equal(s.history.length,2);
});
test('changing maps removes old cursor and history; stale frame cannot revive on selection',()=>{
 let s=apply(open(),frame(0,10,[read(1)]));
 s=apply(s,{type:'select',map:{map:78,start:0xf750,end:0xf754}});
 assert.equal(s.current,null); assert.equal(s.history.length,0);
 assert.equal(apply(s,frame(0,10,[read(9,{map:78,address:0xf750})])),s);
 s=apply(s,frame(10,20,[read(15,{map:78,address:0xf750})]));
 assert.equal(s.current.map,78); assert.equal(s.history.length,1);
});
test('OFF ends only the active scope, preserving a read-only history, never a cursor',()=>{
 let s=apply(open(),frame(0,10,[read(1)]));
 assert.equal(apply(s,{type:'off',scope:foreign}),s);
 s=apply(s,{type:'off',scope}); assert.equal(s.phase,'OFF'); assert.equal(s.current,null); assert.equal(s.history.length,1);
 assert.equal(apply(s,frame(10,20,[read(15)])),s);
 assert.equal(apply(s,{type:'open',scope}),s);
});
test('new run and epoch sever history and reject delayed old packets',()=>{
 let s=apply(open(),frame(0,10,[read(1)]));
 s=apply(s,{type:'open',scope:foreign}); assert.equal(s.history.length,0); assert.equal(s.current,null);
 assert.equal(apply(s,frame(10,20,[read(15)])),s);
 s=apply(s,frame(0,10,[read(2,foreign)],foreign)); assert.equal(s.current.run,foreign.run);
 s=apply(s,{type:'open',scope:{...foreign,epoch:2}}); assert.equal(s.history.length,0);
});
