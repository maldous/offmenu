// Detached contract. The injected backend must offer durable linearizable
// read/CAS on one private Guest record. A LocalStorage get/set pair is not CAS.
const id = x => typeof x === 'string' && /^[a-zA-Z0-9._:-]{1,128}$/.test(x);
const revision = x => Number.isSafeInteger(x) && x >= 0;
const digest = x => typeof x === 'string' && /^[0-9a-f]{64}$/.test(x);
const copy = structuredClone;
const result = (status, rev) => rev === undefined ? {status} : {status, revision:rev};
const RECEIPT_LIMIT = 128;

export function createGuestRecipeAuthority({owner, store, scopeIsCurrent, normalize, fingerprint}) {
 if(!id(owner?.scope) || owner.kind!=='guest' || !id(owner.epoch)) throw TypeError('A verified Guest actor is required');
 const bound=Object.freeze({kind:'guest',scope:owner.scope,epoch:owner.epoch});
 const current=()=>scopeIsCurrent(bound)===true;

 function validRecord(record){
  if(!record || record.version!==1 || record.scope!==bound.scope || !revision(record.revision) ||
     !record.state || !Array.isArray(record.receipts)||record.receipts.length>RECEIPT_LIMIT)return false;
  const seen=new Set();
  let previous=0;
  for(const receipt of record.receipts){
   if(!id(receipt.operation)||seen.has(receipt.operation)||!id(receipt.epoch)||
      !digest(receipt.digest)||!revision(receipt.revision)||receipt.revision<=previous||receipt.revision>record.revision)return false;
   seen.add(receipt.operation);previous=receipt.revision;
  }
  return record.revision===0?record.receipts.length===0:previous===record.revision;
 }

 async function prepare(command){
  if(!current())return {failure:result('scope-changed')};
  if(!id(command?.operation)||!revision(command.expectedRevision)||command.expectedRevision===Number.MAX_SAFE_INTEGER)
   return {failure:result('invalid-request')};
  try {
   // normalize must admit only explicit, validated local Guest operations and return
   // plain canonical data; fingerprint must bind its exact canonical bytes.
   const payload=copy(normalize(command.payload,bound));
   const hash=await fingerprint(payload);
   if(!digest(hash))return {failure:result('invalid-request')};
   return {operation:command.operation,expectedRevision:command.expectedRevision,payload,hash};
  } catch {return {failure:result('invalid-request')};}
 }

 function match(record,op){
  const previous=record.receipts.find(r=>r.operation===op.operation);
  if (!previous) return null;
  return previous.digest===op.hash && previous.epoch===bound.epoch && previous.revision===op.expectedRevision+1
   ? result('committed',previous.revision) : result('operation-conflict');
 }

 async function read(){
  try {const record=await store.read(bound.scope);return validRecord(record)?record:null;}
  catch {return null;}
 }

 async function reconcile(command){
  const op=await prepare(command);
  if(op.failure)return op.failure;
  const state=await read();
  if(!current())return result('scope-changed');
  if(!state)return result('unverified');
  // Absence is never permission to retry: the original can still be pending,
  // or the bounded receipt may have aged out.
  return match(state,op)??result('unverified');
 }

 async function commit(command,reduce){
  const op=await prepare(command);
  if(op.failure)return op.failure;
  if(!current())return result('scope-changed');
  const before=await read();
  if(!current())return result('scope-changed');
  if(!before)return result('unverified');
  const existing=match(before,op);
  if(existing)return existing;
  if(before.revision!==op.expectedRevision)return result('stale');
  let nextState;
  try {nextState=copy(reduce(copy(before.state),op.payload,bound));}
  catch {return result('invalid-request');}
  if(!nextState||!current())return result(current()?'invalid-request':'scope-changed');
  const after={version:1,scope:bound.scope,revision:before.revision+1,state:nextState,receipts:[
    ...before.receipts.slice(-(RECEIPT_LIMIT-1)),
    {operation:op.operation,epoch:bound.epoch,digest:op.hash,revision:before.revision+1},
  ]};
  let decision;
  try {decision=await store.compareAndCommit(bound.scope,before.revision,after);}
  catch {decision='unknown';}
  if(!current())return result('scope-changed');
  if(decision==='aborted')return result('not-committed');
  // Even a positive acknowledgment needs exact scoped readback. Do not replay.
  const checked=await read();
  if(!current())return result('scope-changed');
  if(!checked)return result('unverified');
  return match(checked,op)??result(decision==='conflict'?'stale':'unverified');
 }
 return Object.freeze({commit,reconcile});
}
