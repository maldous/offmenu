import test from 'node:test';
import assert from 'node:assert/strict';
import {capturePrivateTrophyRead,releasePrivateTrophyTitles} from '../../apps/web/src/private-trophy-entitlement.js';

test('private trophy response is title-only and fenced by fresh consent, grant revision and verified private selections', async()=>{
 const person=id=>({id,verified:true,adult:true,eligible:true,sessionEpoch:'new-login',
  selection:{kind:'private',ownerId:id,id:id+'-kitchen',epoch:'new-selection'}});
 const owner=person('A-fixture'),recipient=person('B-fixture');
 const grant={id:'share-fixture',revision:'first',status:'active',confirmed:true,consent:true,
  ownerId:owner.id,recipientId:recipient.id,ownerKitchenId:owner.selection.id,
  awardIds:['receipt-1'],householdNotes:'never disclosed'};
 const scope={grant,grantId:grant.id,owner,recipient};
 const lookup=new Map([['receipt-1','Paper trail']]);
 for(const draft of [{...scope,grant:null},{...scope,grant:{...grant,confirmed:false}},
  {...scope,grant:{...grant,consent:false}},{...scope,recipient:person('C-fixture')},
  {...scope,recipient:{...recipient,adult:false}}])assert.equal(capturePrivateTrophyRead(draft),null);
 const ticket=capturePrivateTrophyRead(scope);
 assert.ok(ticket);assert.ok(Object.isFrozen(ticket.awardIds));
 assert.deepEqual(releasePrivateTrophyTitles(ticket,scope,lookup),{titles:['Paper trail']});
 for(const changed of [
  {...scope,grant:{...grant,status:'revoked'}},
  {...scope,grant:{...grant,revision:'restored-but-different'}},
  {...scope,grant:{...grant,awardIds:['an-unselected-award']}},
  {...scope,recipient:{...recipient,sessionEpoch:'relogin'}},
  {...scope,owner:{...owner,selection:{...owner.selection,epoch:'switched-back'}}},
  {...scope,owner:{...owner,selection:{...owner.selection,kind:'shared'}}},
  {...scope,recipient:{...recipient,verified:false}},
 ]) assert.equal(releasePrivateTrophyTitles(ticket,changed,lookup),null);
 const revoked={...scope,grant:{...grant,status:'revoked'}};
 assert.equal(await Promise.resolve().then(()=>releasePrivateTrophyTitles(ticket,revoked,lookup)),null);
 assert.equal(capturePrivateTrophyRead(revoked),null);
 assert.equal(releasePrivateTrophyTitles(ticket,scope,new Map()),null);
});
