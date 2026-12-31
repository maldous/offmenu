import test from 'node:test';
import assert from 'node:assert/strict';
import {setupSharing} from '../../apps/web/src/sharing-ui.js';

import {serveBatch} from '../../apps/web/src/cooking-model.js';
import {createPantryBackup,restorePantryBackup} from '../../apps/web/src/pantry-backup.js';
import {validateKitchen} from '../../apps/web/server/kitchens.mjs';

const deferred=()=>{let resolve;const promise=new Promise(r=>{resolve=r;});return {promise,resolve};};
const settle=async()=>{for(let i=0;i<12;i++)await new Promise(r=>setImmediate(r));};
const kitchen=(id,role='viewer')=>({id:'synthetic-kitchen-'+id,name:'Synthetic '+id,role});
const state=id=>({inventory:[{id}],products:{},recipes:[],selections:[],profile:{locations:[],plan:[],shopping:[],shoppingChecked:[],batches:[],privatePreference:'retained'}});
function fixture(t){
 const globals=['document','window','navigator','localStorage','fetch','setInterval','setTimeout','clearTimeout'];
 const originals=new Map(globals.map(k=>[k,Object.getOwnPropertyDescriptor(globalThis,k)]));
 t.after(()=>{for(const [k,v] of originals)if(v)Object.defineProperty(globalThis,k,v);else delete globalThis[k];});
 class Element{constructor(tag){this.tag=tag;this.children=[];this.textContent='';}append(...nodes){this.children.push(...nodes);}replaceChildren(...nodes){this.children=nodes;}setAttribute(){} }
 const root=new Element('div'),storage=new Map(),writes=[],applied=[],statuses=[],intervals=[],calls=[];
 let account='synthetic-alice',demo=false,current=state('private'),handler=()=>undefined,refresh=async()=>{};
 const set=(k,v)=>Object.defineProperty(globalThis,k,{configurable:true,writable:true,value:v});
 set('document',{getElementById:()=>root,createElement:tag=>new Element(tag),hidden:false});set('window',{addEventListener(){}});set('navigator',{onLine:true});
 set('localStorage',{getItem:k=>storage.get(k)??null,setItem:(k,v)=>{writes.push(k);storage.set(k,v);},removeItem:k=>{writes.push(k);storage.delete(k);}});
 set('setInterval',fn=>{intervals.push(fn);return intervals.length;});set('setTimeout',()=>1);set('clearTimeout',()=>{});
 set('fetch',async(url,options)=>{calls.push({url,options});const v=handler(url,options);return v??{ok:true,json:async()=>url.endsWith('/members')?{members:[]}:url.endsWith('/state')?{state:state(url),revision:1}:{kitchens:[kitchen('a'),kitchen('b')]}};});
 const sharing=setupSharing({getUser:()=>account?{id:account}:null,isDemo:()=>demo,getKey:()=>account+'-inventory',snapshot:()=>current,apply:s=>{applied.push({account,state:s});current=s;},refreshSession:()=>refresh(),status:(...s)=>statuses.push(s),onScopeChange(){}});
 const all=()=>{const walk=n=>[n,...n.children.flatMap(walk)];return walk(root);};
 return {sharing,storage,writes,applied,statuses,calls,root,all,intervals,setAccount:a=>{account=a;},setDemo:v=>{demo=v;},setHandler:h=>{handler=h;},setRefresh:h=>{refresh=h;},setState:s=>{current=s;},getState:()=>current,click:label=>{const button=all().find(n=>n.tag==='button'&&n.textContent.includes(label));assert.ok(button,label);return button.onclick();},delay:suffix=>{const d=deferred();handler=url=>url.endsWith(suffix)?{ok:true,json:()=>d.promise}:undefined;return d;}};
}
for(const transition of ['account','reset','logout','demo'])test('delayed selection body discarded after '+transition,async t=>{
 const f=fixture(t);await f.sharing.render();const d=f.delay('/state');f.click('Synthetic a');await settle();
 if(transition==='account')f.setAccount('synthetic-bob');if(transition==='logout')f.setAccount(null);if(transition==='demo')f.setDemo(true);f.sharing.reset();
 d.resolve({state:state('stale-alice'),revision:1});await settle();assert.equal(f.applied.length,0);assert.deepEqual(f.writes,[]);assert.equal(f.sharing.active(),false);
});
test('newer selection supersedes older response body',async t=>{const f=fixture(t);await f.sharing.render();const d=f.delay('/synthetic-kitchen-a/state');f.click('Synthetic a');await settle();f.click('Synthetic b');await settle();const count=f.applied.length,writes=f.writes.length;assert.equal(count,1);d.resolve({state:state('stale-a'),revision:1});await settle();assert.equal(f.applied.length,count);assert.equal(f.writes.length,writes);assert.match(f.getState().inventory[0].id,/kitchen-b/);});
test('reset invalidates same-account membership render and detached authority buttons',async t=>{const f=fixture(t);f.setHandler(url=>url.endsWith('/state')?undefined:url.endsWith('/members')?{ok:true,json:async()=>({members:[{user_id:'synthetic-member',role:'editor',self:false}]})}:{ok:true,json:async()=>({kitchens:[kitchen('a','owner')]})});await f.sharing.render();f.click('Synthetic a');await settle();const invite=f.all().find(n=>n.textContent==='Create a private invitation code');assert.ok(invite);f.sharing.reset();const before=f.calls.length;await invite.onclick();assert.equal(f.calls.length,before);});
test('delayed membership body does not append stale controls',async t=>{const f=fixture(t);await f.sharing.render();const d=f.delay('/members');f.click('Synthetic a');await settle();f.setAccount('synthetic-bob');f.sharing.reset();await f.sharing.render();const rendered=f.all().map(n=>n.textContent);d.resolve({members:[{self:true,user_id:'synthetic-alice',role:'viewer'}]});await settle();assert.deepEqual(f.all().map(n=>n.textContent),rendered);});
test('viewer poll body is discarded after same-account reset',async t=>{const f=fixture(t);await f.sharing.render();f.click('Synthetic a');await settle();const d=f.delay('/state');const polling=f.intervals.at(-1)();await settle();f.sharing.reset();const count=f.applied.length,writes=f.writes.length;d.resolve({state:state('stale-poll'),revision:2});await polling;assert.equal(f.applied.length,count);assert.equal(f.writes.length,writes);});
test('account switch during session refresh prevents request submission',async t=>{const f=fixture(t);await f.sharing.render();const d=deferred();f.setRefresh(()=>d.promise);f.click('Synthetic a');await settle();const count=f.calls.length;f.setAccount('synthetic-bob');f.sharing.reset();d.resolve();await settle();assert.equal(f.calls.length,count);assert.equal(f.applied.length,0);});
test('normal viewer selection, read-only status and private kitchen restoration',async t=>{const f=fixture(t);await f.sharing.render();f.click('Synthetic a');await settle();assert.equal(f.sharing.active(),true);assert.equal(f.sharing.canWrite(),false);f.sharing.schedule();assert.match(f.statuses.at(-1)[0],/read-only/);f.click('Return to my private kitchen');await settle();assert.equal(f.sharing.active(),false);assert.equal(f.getState().inventory[0].id,'private');assert.equal(f.getState().profile.privatePreference,'retained');});
test('resume restores only current account kitchen and ignores delayed old membership',async t=>{const f=fixture(t);const key='synthetic-alice-inventory-shared-session';f.storage.set(key,JSON.stringify({selected:kitchen('a'),original:state('private')}));const d=f.delay('/api/kitchens');const resumed=f.sharing.resume();await settle();f.setAccount('synthetic-bob');f.sharing.reset();d.resolve({kitchens:[kitchen('a')]});await resumed;assert.equal(f.sharing.active(),false);assert.equal(f.applied.length,0);assert.deepEqual(f.writes,[]);});
test('pending editor changes prevent leaving and remain local',async t=>{const f=fixture(t);f.setHandler(url=>url==='/api/kitchens'?{ok:true,json:async()=>({kitchens:[kitchen('a','editor')]})}:undefined);await f.sharing.render();f.click('Synthetic a');await settle();f.setState(state('local-pending'));f.click('Return to my private kitchen');await settle();assert.equal(f.sharing.active(),true);assert.equal(f.getState().inventory[0].id,'local-pending');assert.ok(f.all().some(n=>n.textContent.includes('unsynced changes')));});
test('account and demo changes invalidate bodies even without reset',async t=>{const f=fixture(t);await f.sharing.render();const d=f.delay('/state');f.click('Synthetic a');await settle();f.setDemo(true);d.resolve({state:state('stale'),revision:1});await settle();assert.equal(f.applied.length,0);assert.deepEqual(f.writes,[]);});
test('delayed headers are rejected before the old response body is read',async t=>{const f=fixture(t);await f.sharing.render();const d=deferred();let reads=0;f.setHandler(url=>url.endsWith('/state')?d.promise:undefined);f.click('Synthetic a');await settle();f.setAccount('synthetic-bob');f.sharing.reset();d.resolve({ok:true,json:async()=>{reads++;return {state:state('stale'),revision:1};}});await settle();assert.equal(reads,0);assert.deepEqual(f.writes,[]);});
test('late poll membership revocation cannot close a newer kitchen',async t=>{const f=fixture(t);await f.sharing.render();f.click('Synthetic a');await settle();const d=f.delay('/api/kitchens');const poll=f.intervals.at(-1)();await settle();f.sharing.reset();f.setHandler(()=>undefined);await f.sharing.render();f.click('Synthetic b');await settle();const count=f.applied.length;d.resolve({kitchens:[]});await poll;assert.equal(f.sharing.active(),true);assert.equal(f.applied.length,count);assert.match(f.getState().inventory[0].id,/kitchen-b/);});
test('same-account resume applies saved viewer kitchen and preserves private preferences',async t=>{const f=fixture(t);f.storage.set('synthetic-alice-inventory-shared-session',JSON.stringify({selected:kitchen('a'),original:state('private')}));await f.sharing.resume();assert.equal(f.sharing.active(),true);assert.equal(f.sharing.canWrite(),false);assert.match(f.getState().inventory[0].id,/kitchen-a/);assert.equal(f.getState().profile.privatePreference,'retained');});
test('late invitation body cannot expose a code after reset',async t=>{const f=fixture(t);f.setHandler(url=>url==='/api/kitchens'?{ok:true,json:async()=>({kitchens:[kitchen('a','owner')]})}:undefined);await f.sharing.render();f.click('Synthetic a');await settle();const d=f.delay('/invites');const pending=f.click('Create a private invitation code');await settle();f.sharing.reset();await f.sharing.render();d.resolve({token:'synthetic-code'});await pending;assert.equal(f.all().some(n=>n.tag==='textarea'),false);});
test('old selection cannot overwrite a reset and same-kitchen resume generation',async t=>{const f=fixture(t);await f.sharing.render();const d=f.delay('/state');f.click('Synthetic a');await settle();f.sharing.reset();f.storage.set('synthetic-alice-inventory-shared-session',JSON.stringify({selected:kitchen('a'),original:state('private')}));f.setHandler(()=>undefined);await f.sharing.resume();const count=f.applied.length,writes=f.writes.length;d.resolve({state:state('stale-same-kitchen'),revision:1});await settle();assert.equal(f.applied.length,count);assert.equal(f.writes.length,writes);assert.notEqual(f.getState().inventory[0].id,'stale-same-kitchen');});

test('opening two kitchens and returning home keeps the original private serving',async t=>{
  const f=fixture(t);
  const batch={id:'batch-a',recipeId:'recipe-a',title:'Dinner',servings:1,remaining:1,
    undone:false,allocations:[],events:[],totals:{}};
  const serving=serveBatch({batch,inventory:[{cookBatchId:batch.id,quantity:1}],
    portions:1,completion:50,memberId:'private-diner',date:'2026-11-22',eventId:'serving-a'});
  const home={inventory:[],recipes:[],products:{},profile:{servings:1,batches:[serving.batch],history:[serving.log]}};
  const projected=validateKitchen(home);
  assert.deepEqual(projected.profile.batches[0].events,[{id:'serving-a',type:'inventory-removal',
    quantity:1,draw:1,date:'2026-11-22',reason:'serving'}]);
  assert.ok(!Object.hasOwn(projected.profile,'history'));
  const other=validateKitchen({...home,profile:{servings:1,batches:[]}});
  f.setHandler(url=>url.endsWith('/state')?{ok:true,json:async()=>({
    state:url.includes('kitchen-a')?projected:other,revision:1})}:undefined);
  f.setState(home);
  await f.sharing.render();
  for(const [label,expected] of [['Synthetic a',projected],['Synthetic b',other],['Return to my private kitchen',home]]){
    await f.click(label);
    const current=f.getState();
    assert.deepEqual(current.profile.batches,expected.profile.batches);
    const restored=restorePantryBackup(createPantryBackup(current)).state;
    assert.equal(restored.profile.history[0].memberId,'private-diner');
    assert.equal(restored.profile.history[0].servings,.5);
    assert.deepEqual(restored.profile.history[0].servingOccurrence,serving.log.servingOccurrence);
  }
});

for(const legacy of [false,true])test('serving from a shared copy survives return to the untouched private batch, legacy='+legacy,async t=>{
  const f=fixture(t),shared=kitchen('copy','owner');
  const batch={id:'batch-a',recipeId:'recipe-a',title:'Dinner',servings:1,remaining:1,
    undone:false,allocations:[],events:[],totals:{}};
  const lot={id:'lot-a',barcode:'local:dinner',name:'Dinner',ingredient:'dinner',
    unit:'count',cookBatchId:batch.id,quantity:1};
  const home={inventory:[lot],recipes:[],products:{},profile:{servings:1,batches:[batch],history:[]}};
  let remote;
  f.setState(home);
  f.setHandler((url,options)=>{
    if(url==='/api/kitchens'&&options.method==='POST'){
      remote=validateKitchen(JSON.parse(options.body).state);
      return {ok:true,json:async()=>shared};
    }
    if(url.endsWith('/state'))return {ok:true,json:async()=>({state:remote,revision:1})};
  });
  await f.sharing.render();
  await f.click('Create a shared kitchen from this inventory');
  const current=f.getState();
  const served=serveBatch({batch:current.profile.batches[0],inventory:current.inventory,
    kitchenId:current.profile.kitchenId,portions:1,completion:50,date:'2026-11-22',eventId:'shared-serving'});
  if(legacy){delete served.log.kitchenId;delete served.log.servingOccurrence.kitchenId;}
  f.setState({...current,inventory:served.inventory,profile:{...current.profile,batches:[served.batch],history:[served.log]}});
  // Resume from the acknowledged shared projection, as after a successful sync.
  remote=validateKitchen(f.getState());
  const selected=f.getState();
  const savedSession=f.storage.get('synthetic-alice-inventory-shared-session');
  f.sharing.reset();
  f.storage.set('synthetic-alice-inventory-shared-session',savedSession);
  f.setHandler(url=>({ok:true,json:async()=>url.endsWith('/state')?{state:remote,revision:2}:
    url.endsWith('/members')?{members:[]}:{kitchens:[{...shared,role:'viewer'}]}}));
  await f.sharing.resume();
  await f.sharing.render();
  await f.click('Return to my private kitchen');
  assert.equal(f.sharing.active(),false);
  const exported=createPantryBackup(f.getState());
  const restored=restorePantryBackup(JSON.parse(JSON.stringify(exported))).state;
  assert.equal(restored.inventory[0].quantity,1);
  assert.equal(restored.profile.batches[0].remaining,1);
  assert.deepEqual(restored.profile.batches[0].events,[]);
  assert.equal(restored.profile.history[0].servedPortions,1);
  assert.equal(restored.profile.history[0].servings,.5);
  for(const change of [{completion:25,servings:.25},{slot:'Lunch'},{id:'other'},{kitchenId:'other'}]){
    const altered=structuredClone(exported);
    Object.assign(altered.profile.history[0],change);
    assert.throws(()=>restorePantryBackup(altered),/Invalid serving event/);
  }
  const damaged=structuredClone(selected);
  damaged.profile.batches[0].events=[];
  assert.throws(()=>createPantryBackup(damaged),/Invalid serving event/);
});
