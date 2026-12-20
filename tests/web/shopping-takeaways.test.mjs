import test from 'node:test';
import assert from 'node:assert/strict';
import {setupInsights} from '../../apps/web/src/insights-ui.js';

test('shopping takeaway gestures distinguish gross recipe amounts from shortfalls and notes', async t => {
  const date = '2026-11-22';
  const recipe = {id:'r', servings:1, ingredients:[
    {ingredient:'rice', quantity:100, unit:'g'},
    {ingredient:'spice', quantity:null}
  ]};
  const kitchen = {
    date, usePantry:false, recipes:[recipe], products:{},
    inventory:[{id:'one', ingredient:'rice', quantity:40, unit:'g'},
      {id:'two', ingredient:'rice', quantity:0, unit:'ml'}],
    profile:{plan:[{recipeId:'r', date, servings:1}],
      shopping:[{id:'note', name:'tea', amount:'one box', checked:false}]}
  };
  let selected = kitchen;
  const outputs = {};
  const elements = new Map();
  const element = () => ({append(){}, dataset:{}});
  const control = id => {
    if (!elements.has(id)) elements.set(id, element());
    return elements.get(id);
  };
  t.mock.method(globalThis, 'fetch', () => assert.fail('unexpected network request'));
  const originalDocument = Object.getOwnPropertyDescriptor(globalThis, 'document');
  Object.defineProperty(globalThis, 'document', {configurable:true, value:{createElement:element, getElementById:control}});
  t.after(() => {
    if (originalDocument) Object.defineProperty(globalThis, 'document', originalDocument);
    else delete globalThis.document;
  });
  const originalNavigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  Object.defineProperty(globalThis, 'navigator', {configurable:true, value:{share:async ({text}) => {outputs.share = text;}}});
  t.after(() => {
    if (originalNavigator) Object.defineProperty(globalThis, 'navigator', originalNavigator);
    else delete globalThis.navigator;
  });
  setupInsights({
    getData:() => selected, today:() => date, persist:() => assert.fail('unexpected write'),
    download:(filename, content) => {outputs[filename] = content;}
  });
  async function collect() {
    control('shopping-csv').onclick();
    control('shopping-jsonld').onclick();
    await control('share-shopping').onclick();
    return Object.values(outputs);
  }
  const before = structuredClone(kitchen);
  const gross = await collect();
  assert.equal(gross.length, 3);
  for (const result of gross) {
    assert.match(result, /100 g \(gross recipe requirement\)/);
    assert.match(result, /Review source quantity/);
    assert.match(result, /one box/);
  }
  selected = {...kitchen, usePantry:true};
  for (const result of await collect()) {
    assert.match(result, /60 g/);
    assert.doesNotMatch(result, /gross recipe requirement/);
  }
  assert.deepEqual(kitchen, before);
});
