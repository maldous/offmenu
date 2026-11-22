// Personal history keeps only the serving facts, never another kitchen's stock or allocations.
function historyOccurrence(row){
  return {batchId:row.batchId,id:row.id,recipeId:row.recipeId,title:row.title.trim(),
    portions:row.servedPortions,eaten:row.completion===null?null:row.servedPortions*row.completion/100,
    memberId:row.memberId,date:row.date,slot:row.slot,remainder:row.leftovers};
}

export function checkedOccurrence(row,original){
  const expected=historyOccurrence(row);
  if(!original||typeof expected.batchId!=='string'||
     Object.keys(expected).some(key=>original[key]!==expected[key])||
     row.intakeKnown!==(expected.eaten!==null)||row.servings!==(expected.eaten??0)){
    throw Error('Invalid serving event');
  }
  return expected;
}

function servingIndex(batches){
  const byId=new Map((batches??[]).map(batch=>[batch.id,batch]));
  const events=new Map();
  return row=>{
    const batch=byId.get(row.batchId);
    if(batch&&!events.has(batch.id))events.set(batch.id,new Map(batch.events.map(event=>[event.id,event])));
    return {batch,event:events.get(row.batchId)?.get(row.id)};
  };
}

export function batchServingOccurrence(row,batch,event){
  return checkedOccurrence(row,{batchId:batch.id,recipeId:batch.recipeId,title:batch.title.trim(),
    id:event.id,portions:event.portions,eaten:event.eaten,memberId:event.memberId,
    date:event.date,slot:event.slot,remainder:event.remainder});
}

export function retainServingHistory(profile){
  const lookup=servingIndex(profile.batches);
  return profile.history.map(row=>{
    if(!Object.hasOwn(row,'batchId')||row.servingOccurrence)return row;
    const {batch,event}=lookup(row);
    if(!event||event.type==='inventory-removal')return row;
    return {...row,servingOccurrence:batchServingOccurrence(row,batch,event)};
  });
}

export function validateServingLinks(history,batches){
  const lookup=servingIndex(batches);
  for(const row of history??[]){
    if(!Object.hasOwn(row,'batchId')&&!Object.hasOwn(row,'servingOccurrence'))continue;
    const {batch,event}=lookup(row);
    if(event&&event.type!=='inventory-removal'){
      batchServingOccurrence(row,batch,event);
      if(row.servingOccurrence)checkedOccurrence(row,row.servingOccurrence);
      continue;
    }
    const original=checkedOccurrence(row,row.servingOccurrence);
    if(!batch)continue;
    const saved=original.remainder==='saved'&&original.eaten!==null?original.portions-original.eaten:0;
    const draw=original.portions-saved;
    if(batch.recipeId!==original.recipeId||batch.title.trim()!==original.title||
       (event ? event.reason!=='serving'||event.quantity!==draw||event.draw!==draw||event.date!==original.date
              : draw!==0))throw Error('Invalid serving event');
  }
}
