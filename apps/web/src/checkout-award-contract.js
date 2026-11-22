import {nextPositiveAward} from './achievement-eligibility.js';

// Not wired. Candidate adapter for app.js #confirm-finish only (never generic
// saveReceipt). Capture inventoryKey and the requestIdentity object before
// saving. On successful stock AND receipt writes, after rechecking permission,
// expose only the originally generated checkout UUID and necessary flags here.
// requestIdentity object identity fences a later login even with the same ID;
// the inventory key separately fences household switches. No member subject
// is inferred from the kitchen. The scope and operation UUID never leave this
// function. A future private store must actually deduplicate and fence writes.
export function proposeCheckoutAward({
 enabled=false, trigger, receipt, scope, currentScope, canEdit=false,
 completedOperations, awardedIds,
}={}){
 if(trigger!=='confirm-finish'||canEdit!==true||!scope?.key||!scope.identity||
    scope.key!==currentScope?.key||scope.identity!==currentScope.identity||
    !scope.identity.owner)return null;
 if(!receipt||!['shelf','shopping'].includes(receipt.mode)||
    receipt.stockSaved!==true||receipt.receiptSaved!==true||
    typeof receipt.id!=='string'||!/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(receipt.id)||
    !Array.isArray(completedOperations)||completedOperations.some(x=>typeof x!=='string')||
    completedOperations.some(x=>x.toLowerCase()===receipt.id.toLowerCase())||
    !Array.isArray(awardedIds))return null;
 return nextPositiveAward({enabled,event:'checkout-receipt-committed',awardedIds});
}
