import assert from 'node:assert/strict';
import test from 'node:test';
import {serveBatch} from '../../apps/web/src/cooking-model.js';
import {createPantryBackup,restorePantryBackup} from '../../apps/web/src/pantry-backup.js';

import {applyKitchen,kitchenProjection} from '../../apps/web/src/sync-model.js';

function backup(completion,remainder='unspecified'){
  const batch={id:'batch-a',recipeId:'recipe-a',title:'Dinner',servings:1,remaining:1,
    undone:false,allocations:[],events:[],totals:{}};
  const served=serveBatch({batch,inventory:[{id:'lot-a',barcode:'local:dinner',name:'Dinner',ingredient:'dinner',unit:'count',cookBatchId:batch.id,quantity:1}],
    portions:1,completion,remainder,date:'2026-11-22',eventId:'event-a'});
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
  delete row.servingOccurrence;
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

for(const context of ['projected','absent']){
  for(const completion of [null,0,50]){
    test(`personal serving survives ${context} batch at completion ${completion}`,()=>{
      const original=backup(completion);
      // Simulate persisted history from before private occurrence snapshots.
      delete original.profile.history[0].servingOccurrence;
      const kitchen=kitchenProjection(original);
      if(context==='absent')kitchen.profile.batches=[];
      const selected=applyKitchen(original,kitchen);
      const exported=createPantryBackup(selected);
      const restored=restorePantryBackup(JSON.parse(JSON.stringify(exported))).state;
      const row=restored.profile.history[0];
      assert.equal(row.completion,completion);
      assert.equal(row.intakeKnown,completion!==null);
      assert.equal(row.servedPortions,1);
      assert.equal(row.servings,(completion??0)/100);
      assert.deepEqual(restored.profile.batches,kitchen.profile.batches);
      const projection=kitchenProjection(restored);
      assert.ok(!Object.hasOwn(projection.profile,'history'));
      assert.deepEqual(projection.profile.batches,kitchen.profile.batches);
      const switchedAgain=applyKitchen(restored,kitchen);
      assert.deepEqual(restorePantryBackup(createPantryBackup(switchedAgain)).state,restored);
      for(const change of [{id:'different'},{batchId:'different'},{recipeId:'other'},
        {title:'Other'},{memberId:'other'},{date:'2026-11-23'},{slot:'Lunch'},
        {servedPortions:2},{completion:25,servings:.25,intakeKnown:true},{leftovers:'saved'}]){
        const altered=structuredClone(exported);
        Object.assign(altered.profile.history[0],change);
        assert.throws(()=>restorePantryBackup(altered),/Invalid serving event/);
      }
      if(context==='projected'){
        for(const change of [{quantity:2},{date:'2026-11-23'},{id:'other'},{reason:'other'}]){
          const altered=structuredClone(exported);
          Object.assign(altered.profile.batches[0].events[0],change);
          assert.throws(()=>restorePantryBackup(altered),/Invalid serving event/);
        }
      }
    });
  }
}

test('zero eaten with all stock saved survives an omitted kitchen removal',()=>{
  const original=backup(0,'saved');
  const projected=kitchenProjection(original);
  assert.deepEqual(projected.profile.batches[0].events,[]);
  const exported=createPantryBackup(applyKitchen(original,projected));
  const restored=restorePantryBackup(exported).state;
  assert.equal(restored.profile.history[0].intakeKnown,true);
  assert.equal(restored.profile.history[0].servings,0);
  assert.equal(restored.inventory[0].quantity,1);
});

test('a detached history cannot create its own missing occurrence during export',()=>{
  const original=backup(50);
  delete original.profile.history[0].servingOccurrence;
  original.profile.batches=[];
  assert.throws(()=>createPantryBackup(original),/Invalid serving event/);
  assert.throws(()=>restorePantryBackup(original),/Invalid serving event/);
});
