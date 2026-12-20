// Persisted lists contain explicit edits. Weekly plan requirements are projected at read time.
import {weekDates} from './menu-model.js';

const limits = {name:200, amount:100, notes:500, aisle:100, shop:100, recipe:200, alternative:200,
  barcode:32, source:200, sourceLotId:300, sourceKey:400, unit:50};
const uuid = () => crypto.randomUUID();
function string(value, max, required=false) {
  if (typeof value !== 'string' || value.length > max || (required && !value.trim())) throw Error('Invalid shopping text.');
  return value.trim();
}
function unique(values) {
  if (new Set(values).size !== values.length) throw Error('Duplicate shopping identity.');
  return values;
}
export function shoppingRow(input, id=uuid()) {
  const row = {id:string(id,500,true), name:string(input.name,200,true), amount:string(input.amount ?? '',100), checked:input.checked ?? false};
  if (typeof row.checked !== 'boolean') throw Error('Invalid collected state.');
  for (const [key,max] of Object.entries(limits)) {
    if (!['name','amount'].includes(key) && input[key] != null && input[key] !== '') row[key]=string(input[key],max);
  }
  if (input.receiptOrigin != null) {
    row.receiptOrigin = {
      listId:string(input.receiptOrigin.listId,100,true),
      rowId:string(input.receiptOrigin.rowId,500,true)
    };
  }
  if(input.overrides!=null){
    const editable=['name','notes','aisle','shop','recipe','alternative','amount','quantity','unit','source','sourceLotId','sourceKey','barcode'];
    if(!Array.isArray(input.overrides)||input.overrides.some(key=>!editable.includes(key))) throw Error('Invalid planned item edits.');
    row.overrides=unique([...input.overrides]);
  }
  if (input.lotDetails != null) {
    if(!input.lotDetails || typeof input.lotDetails!=='object' || Array.isArray(input.lotDetails)) throw Error('Invalid pantry lot details.');
    row.lotDetails={};
    for(const key of ['area','shelf','expires','acquiredOn','checkedAt','amountBasis']){
      if(input.lotDetails[key]!=null)row.lotDetails[key]=string(input.lotDetails[key],200);
    }
  }
  if (input.quantity != null) {
    if (!Number.isFinite(input.quantity) || input.quantity < 0 || !row.unit) throw Error('Supply a measured amount and unit.');
    row.quantity=input.quantity;
  }
  return row;
}
export function blankList(id,name) { return {id,name,archived:false,rows:[],hidden:[],checks:[]}; }
export function validateShoppingLists(value) {
  if (!value || !Array.isArray(value.lists) || value.lists.length > 500) throw Error('Invalid shopping lists.');
  let size=0;
  const lists=value.lists.map(list=>{
    const next=blankList(string(list.id,100,true),string(list.name,200,true));
    if (typeof list.archived !== 'boolean' || !Array.isArray(list.rows) || !Array.isArray(list.hidden) || !Array.isArray(list.checks)) throw Error('Invalid shopping list.');
    size+=list.rows.length+list.hidden.length+list.checks.length;
    if(size>10000) throw Error('Shopping list capacity exceeded.');
    next.archived=list.archived;
    next.rows=list.rows.map(row=>shoppingRow(row,string(row.id,500,true)));
    unique(next.rows.map(r=>r.id));
    for(const field of ['hidden','checks']) next[field]=unique(list[field].map(id=>string(id,500,true)));
    return next;
  });
  unique(lists.map(l=>l.id));
  return {revision:string(value.revision,200,true),lists};
}
export const weekListId=date=>'week:'+weekDates(date)[0];
export function shoppingState(profile) {
  const state=profile.shoppingLists ? structuredClone(profile.shoppingLists) : {revision:'initial',lists:[]};
  if(profile.shopping?.length || profile.shoppingChecked?.length) {
    let previous=state.lists.find(l=>l.id==='legacy');
    if(!previous){previous=blankList('legacy','Previous shopping');state.lists.push(previous);}
    previous.checks=[...new Set([...previous.checks,...(profile.shoppingChecked||[])])];
    for(const item of profile.shopping||[]) if(!previous.rows.some(r=>r.id===item.id)) previous.rows.push(shoppingRow(item,item.id));
  }
  return state;
}
export function shoppingList(state,id) {
  const list=state.lists.find(l=>l.id===id);
  if(list) return list;
  if(id.startsWith('week:')) return blankList(id,'Week of '+id.slice(5));
  throw Error('Shopping list unavailable.');
}
export function projectRows(list,planRows) {
  const edits=new Map(list.rows.map(row=>[row.id,row])),plannedIds=new Set(planRows.map(row=>row.id));
  const rows=planRows.filter(row=>!list.hidden.includes(row.id)).map(row=>{
    const edit=edits.get(row.id),result={...row};
    if(edit?.overrides) {
      for(const key of edit.overrides) {
        if(Object.hasOwn(edit,key))result[key]=edit[key];else delete result[key];
      }
    }else if(edit) Object.assign(result,edit);
    result.checked=list.checks.includes(row.id) || !!edit?.checked;
    return result;
  });
  return rows.concat(list.rows.filter(row=>!plannedIds.has(row.id)&&(!list.id.startsWith('week:')||!isPlanned(row.id))));
}
export function isPlanned(id){return id.startsWith('planned:')||id.startsWith('review:');}
export function removeRows(list,ids) {
  list.rows=list.rows.filter(r=>!ids.has(r.id));
  list.checks=list.checks.filter(id=>!ids.has(id));
  list.hidden=[...new Set([...list.hidden,...[...ids].filter(isPlanned)])];
}
export function setCollected(list,row,checked) {
  const stored=list.rows.find(r=>r.id===row.id);
  if(stored) stored.checked=checked;
  if(isPlanned(row.id)) list.checks=[...list.checks.filter(id=>id!==row.id),...(checked?[row.id]:[])];
}
export function stockReceiptOrigin(listId,row) {
  return row.receiptOrigin ?? {listId,rowId:row.id};
}

export function appendRows(list,rows,{consolidate=false,stockReceipts=[]}={}) {
  const receivedRows=new Set();
  if(consolidate && stockReceipts.length){
    const receiptIds=new Set(stockReceipts.map(receipt=>receipt.id));
    for(const existing of list.rows){
      const {listId,rowId}=stockReceiptOrigin(list.id,existing);
      if(receiptIds.has(JSON.stringify([listId,rowId]))) receivedRows.add(existing.id);
    }
  }
  for(const input of rows){
    const row=shoppingRow(input);
    delete row.overrides;
    delete row.receiptOrigin;
    if(row.sourceKey && list.rows.some(r=>r.sourceKey===row.sourceKey)) throw Error('This source item is already on this list.');
    // Preserve provenance, annotations and unknown quantities by keeping those rows separate.
    const compatible=consolidate && row.quantity>0 && !row.checked && !row.sourceKey && !row.sourceLotId && !row.lotDetails && list.rows.find(old=>
      !receivedRows.has(old.id) && old.quantity>0 && !old.lotDetails && !old.checked && old.unit===row.unit && old.name.toLowerCase()===row.name.toLowerCase() &&
      ['recipe','aisle','shop','notes','alternative','source','sourceKey','sourceLotId','barcode'].every(key=>old[key]===row[key]));
    if(compatible) {
      const sum=compatible.quantity+row.quantity;
      if(!Number.isFinite(sum)) throw Error('Combined quantity is too large.');
      compatible.quantity=sum;compatible.amount=sum+' '+row.unit;
    } else list.rows.push(row);
  }
}
export function parseShoppingLines(value,amount='') {
  const lines=value.split(/\r?\n/).map(s=>s.trim()).filter(Boolean);
  if(!lines.length || lines.length>100) throw Error('Enter between 1 and 100 shopping items.');
  return lines.map(line=>{
    const [name,lineAmount,...extra]=line.split('\t');
    if(extra.length) throw Error('Use an item name and one optional tab-separated amount.');
    const row={name,amount:lineAmount??amount,source:'Manual'};
    const match=/^(\d+(?:\.\d+)?)\s+(g|kg|ml|l|count)$/i.exec(row.amount.trim());
    if(match) {row.quantity=Number(match[1]);row.unit=match[2].toLowerCase();}
    return shoppingRow(row);
  });
}
