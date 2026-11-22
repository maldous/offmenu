import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {parse} from 'acorn';
import {validateRecipes} from '../../apps/web/src/model.js';
import {setupRecipeImport} from '../../apps/web/src/recipe-import.js';

const app = readFileSync(new URL('../../apps/web/src/app.js', import.meta.url), 'utf8');
const html = readFileSync(new URL('../../apps/web/assets/index.html', import.meta.url), 'utf8');
const binding = parse(app, {ecmaVersion:'latest', sourceType:'module'}).body.find(
  node => node.declarations?.some(entry => entry.id.name === 'resetRecipeImport')
);
const recipe = id => ({id, title:id, source:'fixture', license:'private', servings:1,
  ingredients:[{ingredient:'rice'}], instructions:[]});
const file = records => new Blob([JSON.stringify(records)]);
function fixture() {
  const nodes = new Map(), writes = [], store = new Map();
  const $ = id => {
    assert.ok(html.includes('id="'+id+'"'), id);
    if (!nodes.has(id)) nodes.set(id, {
      ownerDocument:{createElement:() => ({})}, focus(){},
      replaceChildren(...children){ this.children = children; }
    });
    return nodes.get(id);
  };
  const context = {setupRecipeImport, validateRecipes, $, recipes:[], RECIPES:'library', t:s=>s,
    sharing:{active:()=>false}, markDirty(){}, findMeals(){},
    localStorage:{getItem:key=>store.get(key)??null,
      setItem(key, raw){assert.equal(key,'library'); store.set(key, raw); writes.push(JSON.parse(raw));}}};
  vm.runInNewContext(app.slice(binding.start, binding.end), context);
  const input = $('recipe-import'), save = $('recipe-import-save'), cancel = $('recipe-import-cancel');
  const status = $('recipe-import-status'), titles = $('recipe-import-titles');
  function choose(selected) {
    input.files = selected ? [selected] : [];
    return input.onchange();
  }
  return {input, save, cancel, status, titles, choose, writes, context, store};
}
for (const action of ['button', 'picker cancel', 'empty selection']) {
  test(action+' cancels an unfinished read without a preview or write', async () => {
    const f = fixture(), pending = Promise.withResolvers();
    const read = f.choose({size:200, text:()=>pending.promise});
    if (action === 'button') f.cancel.onclick();
    if (action === 'picker cancel') f.input.oncancel();
    if (action === 'empty selection') await f.choose();
    pending.resolve(JSON.stringify([recipe('obsolete')]));
    await read;
    f.save.onclick();
    assert.deepEqual(f.titles.children, []);
    assert.equal(f.status.textContent, '');
    assert.deepEqual(f.writes, []);
  });
}
for (const outcome of ['success', 'failure']) {
  test('a late '+outcome+' leaves the replacement preview and save intact', async () => {
    const f = fixture(), old = Promise.withResolvers();
    const reading = f.choose({size:200, text:()=>old.promise});
    await f.choose(file([recipe('replacement')]));
    if (outcome === 'success') old.resolve(JSON.stringify([recipe('obsolete')]));
    else old.reject(Error('obsolete error'));
    await reading;
    assert.match(f.status.textContent, /Showing 1/);
    assert.deepEqual(f.titles.children.map(item=>item.textContent), ['replacement']);
    assert.equal(f.writes.length, 0);
    f.save.onclick();
    f.save.onclick();
    assert.deepEqual(f.writes, [[recipe('replacement')]]);
  });
}
test('maximum JSON batch previews a sample and commits all records once', async () => {
  const f = fixture();
  const records = Array.from({length:10000}, (_,i)=>recipe(String(i)));
  const selected = file(records);
  assert.ok(selected.size <= 2_000_000);
  await f.choose(selected);
  assert.match(f.status.textContent, /10,000.*Showing 5/);
  assert.deepEqual(f.titles.children.map(item=>item.textContent), ['0','1','2','3','4']);
  assert.equal(f.writes.length, 0);
  f.save.onclick();
  assert.deepEqual(f.writes, [records]);
  await f.choose(file([recipe('over-library-limit')]));
  f.save.onclick();
  assert.match(f.status.textContent, /10,000/);
  assert.equal(f.writes.length, 1);
});
test('invalid replacements discard the prepared selection', async () => {
  const f = fixture();
  for (const invalid of [new Blob(['{']), {size:2_000_001}, file(Array(10001).fill(recipe('a')))]) {
    await f.choose(file([recipe('previous')]));
    await f.choose(invalid);
    assert.equal(f.save.hidden, true);
    assert.deepEqual(f.titles.children, []);
    f.save.onclick();
    assert.equal(f.writes.length, 0);
  }
});
test('existing IDs are never silently replaced, and an identical retry is a no-op', async () => {
  const f = fixture(), existing = recipe('same');
  f.store.set('library', JSON.stringify([existing]));
  await f.choose(file([{...existing,title:'Revised'}, recipe('new')]));
  assert.match(f.status.textContent, /conflicting recipe ID/);
  assert.equal(f.save.hidden, true);
  f.save.onclick();
  f.cancel.onclick();
  assert.deepEqual(f.writes, []);
  assert.deepEqual(JSON.parse(f.store.get('library')), [existing]);
  await f.choose(file([existing]));
  assert.match(f.status.textContent, /already in your library/);
  f.save.onclick();
  assert.deepEqual(f.writes, []);
  await f.choose(file([existing, recipe('new')]));
  f.cancel.onclick();
  f.save.onclick();
  assert.deepEqual(f.writes, []);
  await f.choose(file([existing, recipe('new')]));
  f.save.onclick();
  assert.deepEqual(f.writes, [[existing, recipe('new')]]);
  await f.choose(file([recipe('new')]));
  f.save.onclick();
  assert.equal(f.writes.length, 1);
});

test('conflicting duplicate IDs within a single file block the whole batch', async () => {
  const f = fixture(), first = recipe('duplicate');
  await f.choose(file([first, {...first,title:'Other'}, recipe('new')]));
  assert.equal(f.save.hidden, true);
  f.save.onclick();
  assert.deepEqual(f.writes, []);
});

test('a changed persisted destination before confirm or while loading cannot be overwritten', async () => {
  const f = fixture(), concurrent = recipe('concurrent');
  await f.choose(file([recipe('pending')]));
  f.store.set('library', JSON.stringify([concurrent]));
  f.save.onclick();
  assert.match(f.status.textContent, /library changed/);
  assert.deepEqual(f.writes, []);
  const deferred = Promise.withResolvers();
  const read = f.choose({size:200,text:()=>deferred.promise});
  f.context.RECIPES = 'different-private-library';
  deferred.resolve(JSON.stringify([recipe('pending')]));
  await read;
  assert.match(f.status.textContent, /library changed/);
  f.save.onclick();
  assert.deepEqual(JSON.parse(f.store.get('library')), [concurrent]);
  assert.deepEqual(f.writes, []);
});
