// Unwired policy. All state must come from a future trusted controller:
// principal IDs, sessions and selection epochs are not caller-supplied claims.
// Neither local app account keys nor public community identity prove this scope.
const present=value=>typeof value==='string'&&value.trim().length>0;
function verifiedPrivateAdult(state){
 return state?.verified===true&&state.adult===true&&state.eligible===true&&
  state.selection?.kind==='private'&&state.selection.ownerId===state.id&&
  [state.id,state.sessionEpoch,state.selection.id,state.selection.epoch].every(present);
}
const scopeOf=p=>[p.id,p.sessionEpoch,p.selection.id,p.selection.epoch];
const same=(a,b)=>Array.isArray(a)&&a.length===b.length&&a.every((v,i)=>v===b[i]);

export function capturePrivateTrophyRead({grant, grantId, owner, recipient}={}){
 if(!verifiedPrivateAdult(owner)||!verifiedPrivateAdult(recipient)||owner.id===recipient.id||
    !present(grantId)||grant?.id!==grantId||grant.status!=='active'||
    grant.confirmed!==true||grant.consent!==true||!present(grant.revision)||
    grant.ownerId!==owner.id||grant.recipientId!==recipient.id||
    grant.ownerKitchenId!==owner.selection.id||
    !Array.isArray(grant.awardIds)||grant.awardIds.length===0||
    !grant.awardIds.every(present)||new Set(grant.awardIds).size!==grant.awardIds.length)return null;
 return Object.freeze({id:grantId, revision:grant.revision,
  owner:Object.freeze(scopeOf(owner)),recipient:Object.freeze(scopeOf(recipient)),
  awardIds:Object.freeze([...grant.awardIds])});
}

// Re-read current server authority immediately before serializing a response.
// Restore/inbox refresh must start a new read, never replay cached titles. Grant
// revisions must never be reused after revoke/regrant or policy invalidation.
export function releasePrivateTrophyTitles(ticket, current, titleById){
 if(!ticket)return null;
 const active=capturePrivateTrophyRead(current);
 if(!active||ticket.id!==active.id||ticket.revision!==active.revision||
    !same(ticket.owner,active.owner)||!same(ticket.recipient,active.recipient)||
    !same(ticket.awardIds,active.awardIds))return null;
 const titles=active.awardIds.map(id=>titleById?.get(id));
 return titles.every(present)?{titles}:null;
}
