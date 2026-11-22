import assert from 'node:assert/strict';
import test from 'node:test';
import {selectRetailerDetailSource} from '../../apps/web/src/retailer-detail-selection.js';
const au={edition:'synthetic-v2',vendor:'synthetic',productId:'opaque-1',market:'AU',servingId:'au-serving',locator:'synthetic-au',displayName:'Example'};
const gb={...au,market:'GB',servingId:'gb-serving',locator:'synthetic-gb'};
const approve=q=>({...q,approved:true});
test('exact opaque choice keeps same-name markets and servings distinct',()=>{
  const result=selectRetailerDetailSource(au,[gb,au],approve);
  assert.deepEqual(result,{status:'selected',source:{edition:'synthetic-v2',vendor:'synthetic',productId:'opaque-1',market:'AU',servingId:'au-serving',locator:'synthetic-au',operation:'retailer-detail-preview'},servingSize:'unverified'});
  assert.equal(selectRetailerDetailSource(gb,[au,gb],approve).source.locator,'synthetic-gb');
});
test('missing market, guessed by name, crossed serving, stale edition, or conflicting pins are unavailable',()=>{
  const unexpectedlyResolved=()=>assert.fail('must not consult permission for ambiguous records');
  for(const input of [{displayName:'Example'},{...au,market:undefined},{...au,servingId:'gb-serving'},{...au,edition:'synthetic-v1'}]){
    assert.deepEqual(selectRetailerDetailSource(input,[au,gb],unexpectedlyResolved),{status:'unavailable'});
  }
  assert.equal(selectRetailerDetailSource(au,[au,{...au,locator:'alternate'}],unexpectedlyResolved).status,'unavailable');
});
test('missing locator, forged row permission or mismatched trusted grants do not yield detail',()=>{
  for(const grant of [undefined,{...au,approved:true},{...approve({...au,operation:'retailer-detail-preview'}),locator:'different'}]){
    assert.equal(selectRetailerDetailSource(au,[{...au,approved:true}],()=>grant).status,'unavailable');
  }
  assert.equal(selectRetailerDetailSource(au,[{...au,locator:''}],approve).status,'unavailable');
});
