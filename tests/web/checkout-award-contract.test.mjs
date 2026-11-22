import test from 'node:test';
import assert from 'node:assert/strict';
import {proposeCheckoutAward} from '../../apps/web/src/checkout-award-contract.js';

test('confirmed inventory and receipt saves propose one private trophy only in the same permitted scope',()=>{
 const id='8a8a8a8a-0000-4000-8000-000000000001';
 const scope={key:'synthetic-A-kitchen',identity:{owner:'synthetic-A'}};
 const receipt={id,mode:'shelf',stockSaved:true,receiptSaved:true};
 const args={enabled:true,trigger:'confirm-finish',canEdit:true,scope,currentScope:{...scope},receipt,completedOperations:[],awardedIds:[]};
 assert.equal(proposeCheckoutAward(args),'kitchen-shelf-starter-1');
 assert.deepEqual(args.completedOperations,[]);
 assert.deepEqual(args.awardedIds,[]);
 for(const invalid of [
  {enabled:false},{canEdit:false},{trigger:'draft'},{trigger:'cancel'},{trigger:'save-receipt'},
  {trigger:'restriction'},{receipt:{...receipt,mode:'waste'}},
  {receipt:{...receipt,receiptSaved:false}},{receipt:{...receipt,stockSaved:false}},
  {receipt:{...receipt,id:null}},{completedOperations:[id.toUpperCase()]},
  {awardedIds:['kitchen-shelf-starter-1']},{completedOperations:undefined},
  {currentScope:{...scope,identity:{...scope.identity}}},{currentScope:{...scope,key:'different'}},
 ]) assert.equal(proposeCheckoutAward({...args,...invalid}),null);
});
