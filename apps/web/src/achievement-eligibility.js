// Unwired catalogue slice. Event kinds are semantic tokens from local product
// call sites, not untrusted input or evidence of a live event integration.
export const POSITIVE_AWARD_IDS = Object.freeze({
 'checkout-receipt-committed': 'kitchen-shelf-starter-1',
 'saved-checkout-receipt-opened': 'receipt-1',
});

// This does not aggregate household data or persist/transmit anything. Callers
// must supply the current private scope's prior awards and invoke only after
// the underlying action succeeds. Store changes require a separate review.
export function nextPositiveAward({enabled=false,event,awardedIds=[]}={}){
 if(enabled!==true||typeof event!=='string'||!Object.hasOwn(POSITIVE_AWARD_IDS,event))return null;
 if(!Array.isArray(awardedIds)||awardedIds.some(id=>typeof id!=='string'))return null;
 const id=POSITIVE_AWARD_IDS[event];
 return awardedIds.includes(id)?null:id;
}
