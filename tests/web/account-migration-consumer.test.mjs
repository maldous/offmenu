import test from 'node:test';
import assert from 'node:assert/strict';
import {accountA, accountB, bases, keysFor, deferred, kitchen, consumer} from './fixtures/account-migration-consumer.mjs';

const namespaces = ['', '-user-' + accountA.id, '-user-' + accountB.id, '-demo',
  '-user-fixture-account-a'];
function seed(f) {
  for (const suffix of namespaces) {
    const state = kitchen('local' + suffix);
    const values = [state.inventory, state.products, state.recipes, state.profile, state.selections];
    bases.forEach((base, i) => f.storage.set(base + suffix, JSON.stringify(values[i])));
    f.storage.set(bases[0] + suffix + '-revision', '13');
    f.storage.set(bases[0] + suffix + '-dirty', '1');
  }
}
const selectedKeys = f => ['KEY', 'PRODUCTS', 'RECIPES', 'PROFILE', 'SELECTIONS'].map(key => f.context[key]);
function unchangedOthers(f, before, suffix) {
  for (const [key, value] of before) {
    if (!keysFor(suffix).includes(key)) assert.equal(f.storage.get(key), value, key);
  }
}

test('actual switchAccount selects guest/A/B/demo namespaces without merging or relabeling bytes', async () => {
  const f = await consumer(); seed(f);
  const before = [...f.storage];
  let previous;
  for (const [next, demo, suffix] of [[null, false, ''], [accountA, false, namespaces[1]],
    [accountB, false, namespaces[2]], [accountB, true, '-demo'],
    [{id: 'fixture-account-a'}, false, namespaces[4]], [accountA, false, namespaces[1]], [null, false, '']]) {
    f.switchTo(next, demo);
    assert.deepEqual(selectedKeys(f), bases.map(base => base + suffix));
    assert.equal(f.context.requestIdentity.owner, demo ? null : next?.id ?? null);
    assert.notEqual(f.context.requestIdentity, previous);
    previous = f.context.requestIdentity;
    assert.equal(f.context.revision, 13);
    assert.equal(f.context.dirty, true);
    assert.deepEqual([...f.storage], before);
  }
  assert.deepEqual(f.writes, []);
  assert.deepEqual(f.requests, []);
});

for (const [next, suffix] of [[null, ''], [accountA, namespaces[1]], [accountB, namespaces[2]]]) {
  test(`actual stable load writes only ${suffix || 'guest'} and preserves other kitchens`, async () => {
    const f = await consumer(); seed(f); f.switchTo(next);
    const before = [...f.storage], state = kitchen('received');
    f.context.respond = async () => ({ok: true, json: async () => ({revision: 21, state})});
    await f.context.loadCloud(false);
    assert.equal(f.requests.length, 1);
    assert.deepEqual(f.requests[0], {path: '/api/state', method: 'GET', body: undefined, contentType: 'application/json'});
    assert.deepEqual(f.sdkCalls, next ? ['refreshSession', 'getUser'] : ['getUser']);
    assert.deepEqual(f.writes.map(([, key]) => key), [...bases.map(base => base + suffix),
      bases[2] + suffix, bases[0] + suffix + '-revision', bases[0] + suffix + '-dirty']);
    for (const [i, value] of [state.inventory, state.products, state.recipes, state.profile, state.selections].entries()) {
      assert.deepEqual(JSON.parse(f.storage.get(bases[i] + suffix)), value);
    }
    assert.equal(f.context.revision, 21);
    assert.equal(f.context.dirty, false);
    assert.equal(f.storage.get(bases[0] + suffix + '-revision'), '21');
    assert.equal(f.storage.has(bases[0] + suffix + '-dirty'), false);
    unchangedOthers(f, before, suffix);
    assert.ok(f.effects.some(([name]) => name === 'autoSync'));
  });
}

test('confirmation refusal leaves local copy, revision, dirty marker and UI effects intact', async () => {
  const f = await consumer(); seed(f); f.switchTo(accountA);
  let prompts = 0;
  f.context.confirm = () => {prompts++; return false;};
  f.context.fetchRecipes = () => {throw Error('Recipes must not load after refusal');};
  const before = f.snapshot();
  await f.context.loadCloud();
  assert.equal(prompts, 1);
  assert.equal(f.snapshot(), before);
  assert.deepEqual(f.writes, []);
});

test('a canceled fixture request leaves the browser copy untouched', async () => {
  const f = await consumer(); seed(f); f.switchTo(accountA);
  f.context.respond = async () => {throw new DOMException('Synthetic cancellation', 'AbortError');};
  const before = f.snapshot();
  await assert.rejects(f.context.loadCloud(), {name: 'AbortError'});
  assert.equal(f.snapshot(), before);
  assert.deepEqual(f.writes, []);
});

test('demo cloud load is refused before SDK refresh or any fixture request', async () => {
  const f = await consumer(); seed(f); f.switchTo(accountA, true);
  const before = f.snapshot();
  await assert.rejects(f.context.loadCloud(false), /Exit the demo/);
  assert.equal(f.snapshot(), before);
  assert.deepEqual(f.sdkCalls, []);
  assert.deepEqual(f.requests, []);
  assert.deepEqual(f.writes, []);
});

test('SDK producer mismatch fails before request or storage effects', async () => {
  const f = await consumer(); seed(f); f.switchTo(accountA); f.setSDKUser(accountB);
  const before = f.snapshot();
  await assert.rejects(f.context.loadCloud(false), /Account changed/);
  assert.equal(f.snapshot(), before);
  assert.deepEqual(f.requests, []);
  assert.deepEqual(f.writes, []);
});

for (const boundary of ['refresh', 'response', 'body', 'recipes']) {
  for (const transition of ['B', 'same account new generation', 'guest', 'demo']) {
    test(`actual ${boundary} await rejects stale A after ${transition}, before all writes`, async () => {
      const f = await consumer(); seed(f); f.switchTo(accountA);
      const reached = deferred(), release = deferred();
      const pause = async () => {reached.resolve(); await release.promise;};
      if (boundary === 'refresh') f.context.refreshHook = pause;
      f.context.respond = async () => {
        if (boundary === 'response') await pause();
        return {ok: true, json: async () => {
          if (boundary === 'body') await pause();
          return {revision: 99, state: kitchen('stale-A')};
        }};
      };
      f.context.fetchRecipes = async () => {if (boundary === 'recipes') await pause(); return [];};
      const pending = f.context.loadCloud(false);
      await reached.promise;
      f.switchTo(transition === 'B' ? accountB : transition === 'guest' ? null : accountA, transition === 'demo');
      const before = f.snapshot();
      release.resolve();
      await assert.rejects(pending, /Account changed/);
      assert.equal(f.snapshot(), before);
      assert.deepEqual(f.writes, []);
      assert.equal(f.requests.length, boundary === 'refresh' ? 0 : 1);
      assert.equal(f.context.revision, 13);
      assert.equal(f.context.dirty, true);
    });
  }
}
