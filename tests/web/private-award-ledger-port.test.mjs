import test from 'node:test';
import assert from 'node:assert/strict';
import {recordCheckoutAward} from '../../apps/web/src/private-award-ledger-port.js';

test('private transaction contract denies revoked or switched scope and deduplicates retries after reload',async()=>{
 const scope={key:'fictional kitchen',identity:{owner:'fictional actor'}};
 const a={scope,consent:true};
 const storage=new Map(); // shared only by synthetic re-openings, not a durable implementation
 const scopeKey=JSON.stringify([scope.identity.owner,scope.key]);
 let rejectCommit=false;
 const open=()=>({async transact(expected,fn){
  if(a.scope.identity!==expected.identity||a.scope.key!==expected.key||a.consent!==true)return null;
  const provisional=[...(storage.get(scopeKey)||[])];
  const result=fn({currentScope:a.scope,consent:a.consent,canEdit:true,
   completedOperations:()=>provisional.map(x=>x.checkoutId),
   awardedIds:()=>provisional.map(x=>x.awardId),
   insert:row=>provisional.push(row)});
  if(rejectCommit)throw Error('synthetic durable commit failure');
  storage.set(scopeKey,provisional);
  return result;
 }});
 const checkoutId='8a8a8a8a-0000-4000-8000-000000000001';
 const receipt={id:checkoutId,mode:'shelf',stockSaved:true,receiptSaved:true,notes:'never stored'};
 const action={scope,trigger:'confirm-finish',receipt};
 a.consent=false;
 assert.equal(await recordCheckoutAward(open(),action),null);
 a.consent=true;
 a.scope={...scope,identity:{...scope.identity}};
 assert.equal(await recordCheckoutAward(open(),action),null);
 a.scope={...scope,key:'another kitchen'};
 assert.equal(await recordCheckoutAward(open(),action),null);
 a.scope=scope;
 rejectCommit=true;
 await assert.rejects(recordCheckoutAward(open(),action),/synthetic durable commit failure/);
 assert.equal(storage.size,0);
 rejectCommit=false;
 assert.equal(await recordCheckoutAward(open(),action),'kitchen-shelf-starter-1');
 assert.equal(await recordCheckoutAward(open(),action),null);
 assert.equal(await recordCheckoutAward(open(),{...action,receipt:{...receipt,id:checkoutId.replace(/1$/,'2')}}),null);
 assert.deepEqual(storage.get(scopeKey),[{checkoutId,awardId:'kitchen-shelf-starter-1'}]);
});
