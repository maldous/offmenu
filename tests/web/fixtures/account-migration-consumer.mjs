import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {createOffMenuIdentityClient} from '../../../apps/web/src/offmenu-identity-client.js';

const app = readFileSync(new URL('../../../apps/web/src/app.js', import.meta.url), 'utf8');
const transport = readFileSync(new URL('../../../apps/web/src/session-fetch.js', import.meta.url), 'utf8');

// These declarations occupy one physical line in the selected application.
// Fail closed if that source shape changes; never supply a copied algorithm.
function declaration(prefix) {
  const matches = app.split('\n').filter(line => line.startsWith(prefix));
  assert.equal(matches.length, 1, `Unique actual declaration: ${prefix}`);
  return matches[0];
}

export const accountA = Object.freeze({id: 'fixture-account-A'});
export const accountB = Object.freeze({id: 'fixture-account-B'});
export const bases = ['offmenu-pantry-v1', 'offmenu-products-v1', 'offmenu-recipes-v1',
  'offmenu-profile-v1', 'offmenu-selections-v1'];
export const keysFor = suffix => [...bases.map(key => key + suffix),
  bases[0] + suffix + '-revision', bases[0] + suffix + '-dirty'];
export const deferred = () => {
  let resolve, reject;
  const promise = new Promise((yes, no) => {resolve = yes; reject = no;});
  return {promise, resolve, reject};
};
export const kitchen = owner => ({
  inventory: [{id: owner + '-lot', name: 'Synthetic rice', quantity: 2, unit: 'g'}],
  products: {[owner + '-barcode']: {name: 'Synthetic rice'}},
  recipes: [{id: owner + '-recipe', name: 'Synthetic recipe'}],
  profile: {name: owner + '-kitchen'}, selections: [owner + '-recipe'],
});

export async function consumer() {
  const storage = new Map(), writes = [], requests = [], effects = [], sdkCalls = [];
  const elements = new Map();
  let sdkUser = null;
  const reset = name => ({reset: (...args) => effects.push([name, ...args])});
  const context = vm.createContext({
    Error, JSON, AbortSignal, Map, createOffMenuIdentityClient,
    lifecycleFixture: null,
    fixtureSDK: {
      getUser: async () => {sdkCalls.push('getUser'); return sdkUser;},
      refreshSession: async () => {sdkCalls.push('refreshSession'); await context.refreshHook();},
    },
    fetch: async (path, options) => {
      // No host fetch, SDK import, browser profile or real request is exposed.
      assert.equal(path, '/api/state');
      requests.push({path, method: options.method, body: options.body,
        contentType: options.headers['Content-Type']});
      assert.equal(options.signal.aborted, false);
      return context.respond(path, options);
    },
    respond: async () => ({ok: true, json: async () => ({revision: 21, state: kitchen('cloud')})}),
    refreshHook: async () => {},
    localStorage: {
      getItem: key => storage.get(key) ?? null,
      setItem: (key, value) => {writes.push(['set', key, value]); storage.set(key, String(value));},
      removeItem: key => {writes.push(['remove', key]); storage.delete(key);},
    },
    $: id => {
      if (!elements.has(id)) elements.set(id, {replaceChildren() {effects.push(['clear', id]);}});
      return elements.get(id);
    },
    t: value => value,
    setLocalizedText: (element, text) => {element.textContent = text;},
    apiError: (data, fallback) => Error(data.error || fallback),
    insights: {resetPrices() {}},
    care: reset('care'), recipeCommunity: reset('recipeCommunity'),
    communityAI: reset('communityAI'), personalAI: reset('personalAI'),
    administration: reset('administration'), adminOperations: reset('adminOperations'),
    accountBackup: reset('accountBackup'), dataUi: reset('dataUi'),
    demoMode: false, shopsRequest: 0, recoveryMode: false,
    requestIdentity: {owner: null}, user: null, authResolved: false,
    revision: 0, dirty: false, lots: [], products: {}, recipes: [],
    confirm: () => true, fetchRecipes: async () => [],
    validateRecipes: rows => rows,
    loadProfile: () => effects.push(['loadProfile']),
    pantry: () => effects.push(['pantry']), findMeals: () => effects.push(['findMeals']),
    syncReady: true, autoSync: reset('autoSync'),
  });
  const producer = declaration('const {getSettings,getUser,login,signup,logout,oauthLogin,');
  const sdkImport = "await import('@netlify/identity')";
  assert.equal(producer.split(sdkImport).length, 2, 'Only the default SDK import is substituted');
  Object.assign(context, await vm.runInContext(`(async()=>{${producer.replace(sdkImport, 'fixtureSDK')}
    return {getUser,refreshSession};})()`, context));
  assert.equal(context.getUser, context.fixtureSDK.getUser, 'Actual factory preserves default Netlify SDK');
  vm.runInContext(transport.replace(/^export /m, '') + '\n' +
    declaration('const boundFetch=sessionFetch(') + '\n' +
    ['switchAccount', 'cloudRequest', 'loadCloud'].map(name =>
      declaration((name === 'switchAccount' ? '' : 'async ') + 'function ' + name + '(')).join('\n'),
  context, {filename: 'actual-account-consumer.js'});
  return {
    context, storage, writes, requests, effects, sdkCalls,
    switchTo(next, demo = false) {
      sdkUser = next;
      context.demoMode = demo;
      context.switchAccount(next);
    },
    setSDKUser(next) {sdkUser = next;},
    snapshot() {
      return JSON.stringify({storage: [...storage], lots: context.lots, products: context.products,
        recipes: context.recipes, revision: context.revision, dirty: context.dirty,
        effects, status: elements.get('sync-status')});
    },
  };
}
