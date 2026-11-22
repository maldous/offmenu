import test from 'node:test';
import assert from 'node:assert/strict';
import {validateKitchen} from '../../apps/web/server/kitchens.mjs';
import {mergeStates,applyKitchen,kitchenProjection,recoverCheckpoint} from '../../apps/web/src/sync-model.js';
import {writeKitchenEntries} from '../../apps/web/src/kitchen-storage.js';

const list=id=>({id,name:id,archived:false,rows:[],checks:[],hidden:[]});
function kitchen(){
  return {inventory:[],products:{},selections:[],recipes:[],profile:{
    country:'AU',units:'metric',servings:2,shoppingLists:{revision:'base',lists:['one','two','three'].map(list)}
  }};
}
test('named lists round trip through the server kitchen validator without local drafts or inventory writes',()=>{
  const original=kitchen();
  original.profile.shoppingDraft={name:'Private unconfirmed item'};
  const saved=validateKitchen(original);
  assert.deepEqual(saved.profile.shoppingLists,original.profile.shoppingLists);
  assert.equal(saved.profile.shoppingDraft,undefined);
  const remote=kitchen();
  delete remote.profile.shoppingLists;
  assert.equal(applyKitchen(original,kitchenProjection(remote)).profile.shoppingLists,undefined);
  assert.deepEqual(original.inventory,[]);
});
test('reconnect preserves a list reorder and another editor’s new row',()=>{
  const base=kitchen(), local=structuredClone(base), remote=structuredClone(base);
  local.profile.shoppingLists.revision='first';remote.profile.shoppingLists.revision='second';
  local.profile.shoppingLists.lists.reverse();
  remote.profile.shoppingLists.lists[1].rows.push({id:'apple-1',name:'Apple',amount:'',checked:false});
  const result=recoverCheckpoint({version:1,base,state:local},remote);
  assert.equal(result.recovered,true);
  assert.deepEqual(result.conflicts,[]);
  assert.deepEqual(result.state.profile.shoppingLists.lists.map(l=>l.id),['three','two','one']);
  assert.equal(result.state.profile.shoppingLists.lists[1].rows[0].id,'apple-1');
  assert.deepEqual(result.state.inventory,[]);
});
test('two incompatible concurrent reorders produce a visible conflict',()=>{
  const base=kitchen(), local=structuredClone(base), remote=structuredClone(base);
  local.profile.shoppingLists.lists.reverse();
  remote.profile.shoppingLists.lists.push(remote.profile.shoppingLists.lists.shift());
  assert.ok(mergeStates(base,local,remote).conflicts.includes('/profile/shoppingLists/lists/order'));
});
test('failed receipt save restores the last shopping profile, inventory and staged basket',()=>{
  const values=new Map([['profile','old list'],['inventory','old stock'],['draft','old basket']]);
  const storage={getItem:key=>values.get(key)??null,removeItem:key=>values.delete(key),
    setItem(key,value){if(value==='too large')throw Error('quota');values.set(key,value);}};
  assert.throws(()=>writeKitchenEntries(storage,[['profile','new list'],['draft',null],['inventory','too large']]),/quota/);
  assert.equal(values.get('profile'),'old list');assert.equal(values.get('inventory'),'old stock');assert.equal(values.get('draft'),'old basket');
});
