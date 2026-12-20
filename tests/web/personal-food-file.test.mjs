import test from 'node:test';
import assert from 'node:assert/strict';
import {createPersonalFoodExchange} from '../../apps/web/server/personal-food-file.mjs';

const source = {person: 'private:UAT-001', household: 'private:home-A'};
const destination = {...source, household: 'private:home-B'};
const alex = source.person, camila = 'private:UAT-002';
const options = {session: alex, source, destination, kinds: ['food','plan','intake']};
const common = {sourceId:'private:manual', provenance:'user-entered'};
const food = {...common, kind:'food', id:'private:food', name:'Fictional rice'};
const plan = {...common, kind:'plan', id:'private:plan', amount:null, unit:'g', occurredAt:'2026-11-22T12:30:00+11:00'};
const meal = {...plan, kind:'intake', id:'private:outside-meal', amount:0};
function setup(rows = [food, plan, meal]) {
  const stored = new Map(), reads = [];
  let permitted = true;
  const api = createPersonalFoodExchange({async transaction(session, scope, action, fn) {
    assert.equal(session, alex);
    assert.deepEqual(scope.source, source);
    assert.deepEqual(scope.destination, destination);
    if (!permitted) throw Error('Permission expired or withdrawn');
    const draft = new Map(stored);
    const result = await fn({
      readKind(kind) {
        assert.equal(action,'export');
        reads.push(kind);
        return rows.filter(row => row.kind === kind);
      },
      get(kind, id) { return draft.get(kind + '/' + id); },
      insert(row) { assert.equal(action,'import'); draft.set(row.kind + '/' + row.id, row); }
    });
    for (const [key, row] of draft) stored.set(key, row);
    return result;
  }});
  return {api, stored, reads, withdraw() { permitted = false; }};
}

test('selected export reads only intake and preserves an outside meal with measured zero', async () => {
  const {api, reads} = setup();
  const {file,rejected} = await api.exportFile({...options,kinds:['intake']});
  assert.deepEqual(reads,['intake']);
  assert.deepEqual(JSON.parse(file), {format:'offmenu.personal-food/1',source,destination,rows:[meal]});
  assert.deepEqual(rejected,[]);
});

test('preview separates rejected fields, selection, duplicates and conflicting content', async () => {
  const {api,stored} = setup();
  const doc = JSON.parse((await api.exportFile(options)).file);
  doc.rows.push({...meal,amount:'trace'});
  const preview = () => api.preview({...options,file:JSON.stringify(doc)});
  const first = await preview();
  assert.deepEqual(first.rejected,[{index:3,fields:['amount']}]);
  assert.equal(stored.size,0);
  assert.deepEqual(await first.confirm(alex,[0,2]),{inserted:2,duplicates:0,conflicts:[]});
  assert.deepEqual([...stored.values()],[food,meal]);
  const second = await preview();
  assert.deepEqual(await second.confirm(alex,[0,1,2]),{inserted:1,duplicates:2,conflicts:[]});
  assert.deepEqual(stored.get('plan/private:plan'),plan);
  doc.rows[2].amount = 42;
  assert.deepEqual((await (await preview()).confirm(alex,[2])).conflicts,[{kind:'intake',id:meal.id}]);
  assert.deepEqual(stored.get('intake/private:outside-meal'),meal);
});

test('malformed/private namespace IDs and unexpected fields stay out of both directions',async () => {
  const bad = [{...food,id:1},{...plan,sourceId:'gold:123'},{...meal,id:['private:meal']},{...meal,pantryTitle:'withheld'}];
  const {api} = setup(bad);
  const exported = await api.exportFile(options);
  assert.deepEqual(JSON.parse(exported.file).rows,[]);
  assert.deepEqual(exported.rejected.map(r=>r.fields),[['id'],['sourceId'],['id'],['pantryTitle']]);
  const preview = await api.preview({...options,file:JSON.stringify({...JSON.parse(exported.file),rows:bad})});
  assert.deepEqual(preview.rows,[]);
  await assert.rejects(preview.confirm(alex,[0]), /Unsupported/);
});

test('cancel, account switch, wrong household and withdrawn grant leave the destination empty',async () => {
  const {api,stored,withdraw} = setup();
  const file = (await api.exportFile(options)).file;
  const preview = () => api.preview({...options,file});
  const cancelled = await preview();
  cancelled.cancel();
  await assert.rejects(cancelled.confirm(alex,[0]), /closed/);
  await assert.rejects((await preview()).confirm(camila,[0]));
  await assert.rejects(api.preview({...options,file,destination:source}), /scope mismatch/);
  await assert.rejects(api.exportFile({...options,source:undefined}), /endpoint/);
  await assert.rejects(api.exportFile({...options,destination:{...destination,person:camila}}), /owner mismatch/);
  const pending = await preview();
  withdraw();
  await assert.rejects(pending.confirm(alex,[0]), /withdrawn/);
  assert.equal(stored.size,0);
});

test('unrecognized intake document reports nested field names without mapping or writes',async () => {
  const {api,stored} = setup();
  for (const format of ['foreign.intake/1','offmenu.personal-food/2',undefined]) {
    const file = JSON.stringify({format,rows:[{...meal,nutrients:{calories:null}}]});
    const preview = await api.preview({...options,file});
    assert.equal(preview.status,'unsupported');
    assert.ok(preview.fields.includes('rows[].nutrients.calories'));
    assert.ok(preview.fields.includes('rows[].amount'));
    assert.deepEqual(preview.rows,[]);
    assert.equal(preview.confirm,undefined);
  }
  assert.equal(stored.size,0);
});
