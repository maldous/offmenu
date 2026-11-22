import assert from 'node:assert/strict';
import test from 'node:test';
import {serveBatch} from '../../apps/web/src/cooking-model.js';
import {createPantryBackup,restorePantryBackup} from '../../apps/web/src/pantry-backup.js';

function backup(completion){
  const batch={id:'batch-a',recipeId:'recipe-a',title:'Dinner',servings:1,remaining:1,
    undone:false,allocations:[],events:[],totals:{}};
  const served=serveBatch({batch,inventory:[{cookBatchId:batch.id,quantity:1}],
    portions:1,completion,date:'2026-11-22',eventId:'event-a'});
  return createPantryBackup({inventory:served.inventory,
    profile:{servings:1,batches:[served.batch],history:[served.log]}});
}

for(const completion of [null,0,50]){
  test(`serving history round-trips and rejects altered occurrence fields at completion ${completion}`,()=>{
    const original=backup(completion);
    const {profile}=restorePantryBackup(original).state;
    const eaten=completion===null?null:completion/100;
    assert.equal(profile.batches[0].events[0].eaten,eaten);
    assert.equal(profile.history[0].servedPortions,1);
    assert.equal(profile.history[0].servings,eaten??0);
    assert.equal(profile.history[0].intakeKnown,completion!==null);
    for(const change of [{servedPortions:2},{slot:'Lunch'},{batchId:'missing'},{id:'missing'},
      {date:'2026-11-23'},{memberId:'other'},{recipeId:'other'},{title:'Other dish'},
      {completion:25},{intakeKnown:completion===null},{servings:1},{leftovers:'saved'},
      {batchId:null},{leftovers:'invalid'}]){
      const altered=structuredClone(original);
      Object.assign(altered.profile.history[0],change);
      assert.throws(()=>restorePantryBackup(altered),/Invalid serving event/,JSON.stringify(change));
    }
  });
}

test('a different batch containing the matching event cannot satisfy the original link',()=>{
  const value=backup(50);
  const [batch]=value.profile.batches;
  value.profile.batches.push({...structuredClone(batch),id:'batch-b'});
  batch.events[0].slot='Lunch';
  assert.throws(()=>restorePantryBackup(value),/serving event/);
  batch.events[0]={...batch.events[0],slot:'Dinner',type:'inventory-removal',quantity:1};
  assert.throws(()=>restorePantryBackup(value),/serving event/);
});

test('manual and legacy unlinked rows need no cooking event',()=>{
  const value=backup(50);
  const [row]=value.profile.history;
  delete row.batchId;
  const manual={...row,id:'manual',source:'Manual entry'};
  delete manual.completion;
  delete manual.intakeKnown;
  delete manual.servedPortions;
  value.profile.history.push(manual);
  delete value.profile.batches;
  const restored=restorePantryBackup(value).state.profile.history;
  assert.deepEqual(restored.map(entry=>entry.id),['event-a','manual']);
  assert.ok(restored.every(entry=>!Object.hasOwn(entry,'batchId')));
});
