import test from 'node:test';
import assert from 'node:assert/strict';
import {createDiagnosticStatusAdapter as create} from './diagnostic-status-adapter.mjs';

const spec = [
  ['sensor_read','JOINT_VM'], ['isolated_read','ISOLATED_VM'],
  ['description_only','METADATA_ONLY'], ['lifecycle_step','LIFECYCLE_ONLY'],
  ['blocked_adjustment_read','BLOCKED_PROFILE'], ['generic_query','NOT_ADMITTED'],
  ['mutating_operation','DISABLED_STATE_CHANGE'],
].map(([id,status]) => ({id,status}));
const inventory = spec.map(x => x.id);
const pins = {profile:'synthetic_profile',romSha256:'a'.repeat(64),maskSha256:'b'.repeat(64)};
const session = {...pins,mode:'virtual',open:true};
test('requires exact independent local inventory', () => {
  assert.equal(create(spec,inventory,pins).rows.length,7);
  const changed = [{...spec[0],id:'alien'}, ...spec.slice(1)];
  for (const pair of [[spec.slice(1),inventory],[changed,inventory],[spec,[...inventory.slice(1),inventory[1]]],[[spec[1],...spec.slice(1)],inventory],[[{...spec[0],status:'__proto__'},...spec.slice(1)],inventory]]) {
    assert.throws(() => create(...pair,pins));
  }
});
test('blocked result is unavailable, never 0; unknown, isolated, and effectful never admitted', () => {
  const a = create(spec,inventory,pins);
  for (const id of [...inventory.slice(1),'unknown']) {
    assert.equal(a.statusRow(id,{...session,value:0},inventory).value,null);
    assert.equal(a.canOfferNamedRead(id,session,inventory),false);
  }
  assert.equal(a.statusRow('blocked_adjustment_read',session,inventory).status,'BLOCKED_PROFILE');
});
test('joint verification cannot bypass current host allowlist or exact open profile', () => {
  const a = create(spec,inventory,pins), id = inventory[0];
  assert.equal(a.canOfferNamedRead(id,session,[id]),true);
  for (const s of [{...session,open:false},{...session,mode:'real'},{...session,profile:'other'},{...session,romSha256:'c'.repeat(64)},{...session,maskSha256:'d'.repeat(64)},undefined]) {
    assert.equal(a.canOfferNamedRead(id,s,[id]),false);
  }
  for (const list of [undefined,[],{includes:()=>true}]) assert.equal(a.canOfferNamedRead(id,session,list),false);
});
