import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { PINS } from './capability_card_data.mjs';
import { mountCapabilityCard, resolveCapabilityProfile } from './capability_card.mjs';

class Node {
  constructor(d, tag) { this.ownerDocument=d; this.tagName=tag; this.children=[]; this.dataset={}; this.attrs=new Map(); this._text=''; }
  setAttribute(k,v) { this.attrs.set(k,v); }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this._text=''; this.children=nodes; }
  set textContent(v) { this._text=String(v); this.children=[]; }
  get textContent() { return this._text+this.children.map(c=>c.textContent).join(' '); }
  set innerHTML(_) { throw new Error('unexpected HTML injection'); }
}
const d={createElement: tag => new Node(d,tag)};
const make=()=>new Node(d,'div');
const by=key=>PINS.profiles.find(r=>r.profile===key);
const pid=p=>{ const {profile,rom_sha256,mask_sha256}=by(p); return {profile,rom_sha256,mask_sha256}; };
const all=n=>[n,...n.children.flatMap(all)];
const controls=n=>all(n).filter(k=>['button','a','input','form','select'].includes(k.tagName));
const commonOpenAll = node => assert.equal(controls(node).length,0);

test('B25 exact: archived Studio long only; F22C bounded',()=> {
  const n=make(), c=mountCapabilityCard(n), v=c.setProfile(pid('B25'));
  assert.equal(v.status,'STUDIO_LONG_PASS'); assert.equal(v.studio_long,'PASS');
  assert.equal(v.current_live,false); assert.equal(v.device_actions_permitted,false);
  assert.match(n.textContent,/Длинный сеанс из Studio пройден/);
  assert.match(n.textContent,/62,577 модельных с/);
  assert.match(n.textContent,/Только одна ячейка F20A\/F22C/);
  assert.match(n.textContent,/не весь ЭБУ или состояние двигателя/);
  commonOpenAll(n);
});
test('ZERO CAL 14400 proof is standalone long; Studio long remains pending',()=> {
  const n=make(),v=mountCapabilityCard(n).setProfile(pid('ZERO_CAL_14400'));
  assert.equal(v.status,'STANDALONE_LONG_PASS_STUDIO_PENDING'); assert.equal(v.studio_long,'PENDING');
  assert.equal(v.standalone_long,'PASS'); assert.equal(v.fast_enabled,false);
  assert.match(n.textContent,/Длинный сеанс пройден в отдельном раннере/);
  assert.match(n.textContent,/Длинный сеанс из Studio пока не подтверждён/);
  assert.match(n.textContent,/62,576 модельных с/);
  assert.ok(v.evidence.some(x=>x.role==='STANDALONE_LONG'&&x.run_id==='564eefbeb1d649ac9f04f94155db983c'));
  assert.ok(v.evidence.some(x=>x.role==='STUDIO_SHORT'));
  assert.ok(!v.evidence.some(x=>x.role==='STUDIO_LONG'));
  assert.deepEqual(Object.values(v.map_statuses),['UNKNOWN','UNKNOWN','UNKNOWN']);
  commonOpenAll(n);
});
test('ZERO CAL 2400 short only: no long evidence and no foreign run',()=> {
  const n=make(),v=mountCapabilityCard(n).setProfile(pid('ZERO_CAL_2400'));
  assert.equal(v.status,'STUDIO_SHORT_ONLY');
  assert.equal(v.studio_long,'NOT_RUN'); assert.equal(v.standalone_long,'NOT_RUN');
  assert.equal(v.seconds_model,null);
  assert.match(n.textContent,/Только короткий сеанс из Studio/i);
  assert.doesNotMatch(n.textContent,/62,57|564eefbeb|F22C/);
  assert.equal(v.evidence.length,1); assert.equal(v.evidence[0].role,'STUDIO_SHORT');
  commonOpenAll(n);
});
test('LOCKED AA55 and native lookup are neither diagnostics nor current FAST/client map reads',()=> {
  const n=make(), v=mountCapabilityCard(n).setProfile(pid('LOCKED'));
  assert.equal(v.status,'STANDARD_DIAG_UNKNOWN');
  assert.equal(v.external_io_enabled,false); assert.equal(v.fast_enabled,false);
  assert.match(n.textContent,/Штатная диагностика DME31 не подтверждена/);
  assert.match(n.textContent,/Есть архив AA55; действующий FAST-клиент не подтверждён/);
  assert.deepEqual(Object.values(v.map_statuses),['UNKNOWN','UNKNOWN','UNKNOWN']);
});
test('drop-in on profile change replaces all rows and attributions, not just heading',()=> {
  const n=make(), c=mountCapabilityCard(n);
  const b=c.setProfile(pid('B25'));
  assert.ok(n.textContent.includes(b.evidence[0].run_id));
  assert.ok(n.textContent.includes(b.rom_sha256));
  const z=c.setProfile(pid('ZERO_CAL_14400'));
  assert.ok(!n.textContent.includes(b.rom_sha256));
  assert.ok(!n.textContent.includes(b.evidence[0].run_id));
  assert.doesNotMatch(n.textContent,/F22C/);
  const s=c.setProfile(pid('ZERO_CAL_2400'));
  assert.ok(!n.textContent.includes(z.historical_run));
  assert.ok(!n.textContent.includes(z.rom_sha256));
  assert.ok(n.textContent.includes(s.rom_sha256));
  c.clear();
  assert.ok(!n.textContent.includes(s.rom_sha256));
  assert.equal(all(n).filter(x=>x.tagName==='details'||x.tagName==='dl').length,0);
  assert.match(n.textContent,/Доказательства не привязаны/);
  assert.ok(n.children[0].attrs.has('aria-label'));
});
test('wrong ROM, mask, label, hash fragment, alias, getters and inherited identity are refused',()=> {
  const x=pid('ZERO_CAL_14400'), y=pid('ZERO_CAL_2400');
  const bad=[{...x,rom_sha256:y.rom_sha256},{...x,mask_sha256:'0'.repeat(64)},
      {...x,rom_sha256:x.rom_sha256.slice(0,8)},{...x,profile:'BOOTWIN'},
      {...x,profile:'ZERO_CAL_14400_VIRTUAL_DME31_60S'},Object.create(x),{...x,profile:'__proto__'}];
  const getter={...x};
  Object.defineProperty(getter,'rom_sha256',{get(){throw new Error('must not call getter')}});
  bad.push(getter);
  for (const b of bad) assert.equal(resolveCapabilityProfile(b).status,'UNKNOWN_IDENTITY');
});
test('caller claims cannot promote statuses or grant permissions',()=> {
  const x=resolveCapabilityProfile({...pid('ZERO_CAL_14400'),
    studio_long:'PASS',fast_enabled:true,device_actions_permitted:true,map_statuses:{RESTORE:'PASS',APPLIED_EFFECT:'PASS'}});
  assert.equal(x.studio_long,'PENDING');
  assert.equal(x.fast_enabled,false); assert.equal(x.device_actions_permitted,false);
  assert.equal(x.map_statuses.RESTORE,'UNKNOWN'); assert.equal(x.map_statuses.APPLIED_EFFECT,'UNKNOWN');
  assert.throws(()=>x.map_statuses.RESTORE='PASS',TypeError);
  assert.throws(()=>x.evidence[0].run_id='foreign',TypeError);
});
test('component is no-transport and untrusted display text is not used',()=> {
  const n=make(); mountCapabilityCard(n).setProfile({...pid('B25'), tit:'<script>alert(1)</script>'});
  commonOpenAll(n); assert.doesNotMatch(n.textContent,/script|alert/);
  const s=readFileSync(new URL('./capability_card.mjs',import.meta.url),'utf8');
  assert.doesNotMatch(s,/\b(fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon|openSerial|postMessage)\s*[(]/);
});

