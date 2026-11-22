import test from 'node:test';
import assert from 'node:assert/strict';
import {nextPositiveAward} from '../../apps/web/src/achievement-eligibility.js';

test('only the opted-in private scope can propose each reviewed positive award once',()=>{
 const awardedIds=[];
 const award=event=>nextPositiveAward({enabled:true,event,awardedIds});
 assert.equal(nextPositiveAward({event:'checkout-receipt-committed'}),null);
 assert.equal(award('checkout-receipt-committed'),'kitchen-shelf-starter-1');
 assert.deepEqual(awardedIds,[]);
 awardedIds.push(award('checkout-receipt-committed'));
 assert.equal(award('checkout-receipt-committed'),null);
 assert.equal(award('saved-checkout-receipt-opened'),'receipt-1');
 awardedIds.push(award('saved-checkout-receipt-opened'));
 assert.equal(award('saved-checkout-receipt-opened'),null);
 assert.equal(nextPositiveAward({enabled:true,event:'saved-checkout-receipt-opened',awardedIds:[]}), 'receipt-1');
 for(const event of ['constructor','restriction','weight-loss','nutrient-max','streak-lost','scan-1','checkout-preview',{kind:'saved-checkout-receipt-opened',household:'synthetic'}]){
  assert.equal(award(event),null);
 }
 assert.equal(nextPositiveAward({enabled:true,event:'saved-checkout-receipt-opened',awardedIds:null}),null);
});
