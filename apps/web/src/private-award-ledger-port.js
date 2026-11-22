import {proposeCheckoutAward} from './checkout-award-contract.js';

// Draft port, no production adapter. transact is responsible for authorizing
// and serializing the CURRENT exact actor/kitchen generation and consent with
// the ledger write. The callback is synchronous; provisional rows on a failed
// commit must roll back. Return null if scope or consent cannot be proven.
// A private ledger is separate from kitchen sync's aggregate/restore schema.
// Port input must come from the trusted committed-checkout adapter, not a client
// declaration. Only operation ID + award ID are stored *under* the private
// scope; no inventory, receipt body, diet, counters, member names or sharing.
export function recordCheckoutAward(port, {scope,trigger,receipt}={}){
 if(!scope?.key||!scope.identity?.owner)return Promise.resolve(null);
 return port.transact(scope, tx=>{
  const awardId=proposeCheckoutAward({enabled:tx.consent,trigger,receipt,scope,
   currentScope:tx.currentScope,canEdit:tx.canEdit,
   completedOperations:tx.completedOperations(),awardedIds:tx.awardedIds()});
  if(!awardId)return null;
  tx.insert({checkoutId:receipt.id.toLowerCase(),awardId});
  return awardId;
 });
}
