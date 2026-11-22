import test from 'node:test';
import assert from 'node:assert/strict';
import {setupRecipeLibrary} from '../../apps/web/src/recipe-library-ui.js';

class Element {
  children = [];
  dataset = {};
  value = '';
  checked = false;
  open = false;
  append(...items) { this.children.push(...items); }
  prepend(item) { this.children.unshift(item); }
  replaceChildren(...items) { this.children = items; this.textContent = ''; }
  setAttribute(name, value) { this[name] = value; }
  addEventListener() {}
  showModal() { this.open = true; }
  close() { this.open = false; }
  querySelector(selector) {
    const field = selector.match(/data-field=(\w+)/)[1];
    for (const child of this.children) {
      if (child.dataset?.field === field) return child;
      const nested = child.querySelector?.(selector);
      if (nested) return nested;
    }
  }
}

function fixture(t) {
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  }
  const prior = globalThis.document;
  globalThis.document = {getElementById: element, createElement: () => new Element(),
    createTextNode: textContent => ({textContent})};
  t.after(() => { if (prior) globalThis.document = prior; else delete globalThis.document; });
  const manifest = {format:'offmenu-curated/1', status:'curated-release-ready', privateProviderData:false,
    acquisitionAtRuntime:false, curatedAcceptance:{status:'all-curated-records-exercised'}, releaseId:'test',
    records:1, library:{schema:'offmenu-recipe-library/1', records:1, languages:['en']}};
  t.mock.method(globalThis, 'fetch', async url => {
    if (url === '/recipes/manifest.json') return Response.json(manifest);
    const params = new URL(url, 'https://example.org').searchParams;
    const query = params.get('query');
    const record = {id:'offmenu:recipe:rice', kind:'recipe', curation:{schema:'offmenu-curation/1', rawSourcePayloadPublished:false},
      provenance:{sourceId:'world-recipes', visibility:'public', license:'CC BY-SA 4.0', url:'https://example.org/rice', attribution:query},
      data:{name:'Rice', languages:['en'], yield:{value:2}, ingredients:[{name:'rice', amount:100, unit:'g'}], directions:['Cook rice.']}};
    return Response.json({source:'world-recipes', releaseId:'test', manifestSha256:params.get('manifestSha256'),
      records:query === 'withdrawn' ? [] : [record], nextCursor:null});
  });
  const saved = [];
  const ui = setupRecipeLibrary({inventory:() => [], saveRecipe:recipe => saved.push(recipe)});
  const get = name => element('world-recipe-' + name);
  async function search(query) {
    get('query').value = query;
    await get('load').onclick();
  }
  const reviewButton = () => get('results').children[0].children.at(-1);
  const save = () => { get('confirm').checked = true; get('save').onclick(); };
  return {get, search, reviewButton, save, saved, ui};
}

test('replacement typing immediately cancels an open review, including its source and save action', async t => {
  const {get, search, reviewButton, save, saved, ui} = fixture(t);
  await search('original');
  await reviewButton().onclick();
  assert.equal(get('dialog').open, true);
  get('query').value = 'withdrawn';
  get('query').oninput();
  try {
    save();
    assert.equal(saved.length, 0);
    assert.equal(get('dialog').open, false);
    assert.equal(get('source').children.length, 0);
    assert.deepEqual(ui.reportContext(), {});
  } finally {
    await get('load').onclick(); // Flush the debounce and receive the empty edition.
  }
  assert.equal(get('results').children.length, 0);
  assert.equal(get('source').children.length, 0);
});

test('a late open and a detached same-ID result cannot select or save a replacement record', async t => {
  const {get, search, reviewButton, save, saved} = fixture(t);
  await search('original');
  const old = reviewButton();
  const pending = old.onclick();
  const replacement = search('replacement');
  await pending;
  const reopened = get('dialog').open;
  await replacement;
  assert.equal(reopened, false);
  await old.onclick();
  save();
  assert.equal(saved.length, 0);
  assert.equal(get('source').children.length, 0);
  await reviewButton().onclick();
  assert.equal(get('dialog').open, true);
  save();
  assert.deepEqual(saved.map(r => r.provenance.attribution), ['replacement']);
});
