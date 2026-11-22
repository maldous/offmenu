// Unwired, pure protocol model. The future trusted adapter supplies the active
// release, its two expected lookup identities and evidence verification flags.
// No status or confirmation from callers alone establishes that authority.
const present=v=>typeof v==='string'&&v.trim().length>0;
function validIntent(intent){
 return typeof intent?.code==='string'&&/^\d{4,32}$/.test(intent?.code??'')&&present(intent?.generation)&&typeof intent.scope==='object'&&intent.scope!==null;
}
function sameIntent(intent,current){
 return validIntent(intent)&&intent.code===current?.code&&intent.generation===current.generation&&intent.scope===current.scope;
}
function pinned(active){
 return active?.verified===true&&present(active.releaseId)&&/^[a-f0-9]{64}$/i.test(active.manifestSha256??'')&&
  Array.isArray(active.lookupIds)&&active.lookupIds.length===2&&active.lookupIds.every(present)&&
  new Set(active.lookupIds).size===2;
}

export function manualBarcodeOutcome({intent,current,active,results}={}){
 // No stale result should change UI for a newer search.
 if(!sameIntent(intent,current))return null;
 const unavailable={status:'unavailable',code:intent.code};
 if(!pinned(active)||!Array.isArray(results)||results.length!==2||new Set(results.map(r=>r?.lookupId)).size!==2)return unavailable;
 if(!results.every(r=>r?.verified===true&&r.generation===intent.generation&&r.code===intent.code&&
    r.releaseId===active.releaseId&&r.manifestSha256===active.manifestSha256&&active.lookupIds.includes(r.lookupId)))return unavailable;
 if(results.every(r=>r.outcome==='miss'&&r.matchId===undefined))
  return {status:'exact-miss',code:intent.code};
 if(results.every(r=>r.outcome==='match'&&present(r.matchId)&&r.matchId===results[0].matchId))
  return {status:'matched',code:intent.code,matchId:results[0].matchId};
 return unavailable;
}

// An explicit later action yields an intent only, never a draft or stock
// effect. Re-evaluate pinned evidence immediately before honoring it.
export function confirmManualLabel({confirmation,...input}={}){
 const outcome=manualBarcodeOutcome(input);
 if(outcome?.status!=='exact-miss'||confirmation?.action!=='confirm-manual-label'||
    !sameIntent(input.intent,confirmation)||confirmation.releaseId!==input.active.releaseId||
    confirmation.manifestSha256!==input.active.manifestSha256||!present(confirmation.label))return null;
 return {kind:'confirmed-manual-label',code:outcome.code,label:confirmation.label.trim()};
}
