import {stockReceiptOrigin} from './named-shopping.js';
import {pantrySummary, receivedLot, confirmReceived} from './pantry-workflow.js';

const $ = id => document.getElementById(id);
function field(parent, label, type, initial='', required=false) {
  const wrap = document.createElement('label');
  wrap.textContent = label;
  const input = document.createElement(Array.isArray(type) ? 'select' : 'input');
  if (Array.isArray(type)) {
    for (const value of type) input.add(new Option(value || 'Choose unit',value));
  } else input.type = type;
  input.value = initial;
  input.required = required;
  if (type === 'number') { input.min='0'; input.step='any'; }
  wrap.append(input);
  parent.append(wrap);
  return input;
}

export function openReceivedStock({rows, readCurrentRows, binding, state, current, verifyWrite, commit, saved}) {
  if (!rows.length || !current()) throw Error('Select rows from the current list and kitchen.');
  const dialog=$('stock-intake'), controls=$('stock-intake-fields'), preview=$('stock-intake-preview');
  const submit=$('stock-intake-submit'), back=$('stock-intake-back'), status=$('stock-intake-status');
  const reviewed=JSON.stringify(rows), forms=[], listId=binding.listId;
  const form=$('stock-intake-form');
  function check() {
    if (form.onsubmit!==submitReview || !dialog.open || !current() || JSON.stringify(readCurrentRows())!==reviewed)
      throw Error('The list, selection or kitchen changed. Open a new stock review.');
  }
  let entries=null, busy=false;
  function edit() {
    entries=null; controls.hidden=false; preview.replaceChildren(); back.hidden=true;
    submit.textContent='Preview received stock'; status.textContent='';
  }
  controls.replaceChildren(); edit();
  for (const row of rows) {
    const group=document.createElement('fieldset'), legend=document.createElement('legend');
    legend.textContent=row.name+(row.amount?' · requested '+row.amount:''); group.append(legend);
    const origin=stockReceiptOrigin(listId,row);
    const prior=state().profile.stockReceipts?.find(item => item.listId===origin.listId && item.rowId===origin.rowId);
    if (prior) {
      const p=document.createElement('p'); p.textContent='Already received · '+prior.lot.quantity+' '+prior.lot.unit;
      group.append(p); controls.append(group); continue;
    }
    forms.push({row, origin, id:crypto.randomUUID(), fields:{
      name:field(group,'Received item','text',row.name,true),
      ingredient:field(group,'Recipe ingredient (optional)','text'),
      quantity:field(group,'Amount received','number','',true),
      unit:field(group,'Measured unit',['','g','ml','count'],'',true),
      area:field(group,'Storage area','text','',true),shelf:field(group,'Shelf or container','text','',true),
      acquiredOn:field(group,'Acquired on (optional)','date'),expires:field(group,'Entered expiry (optional)','date')
    }});
    controls.append(group);
  }
  submit.disabled=!forms.length;
  if (!forms.length) status.textContent='Every selected row has already been received.';
  back.onclick=edit; $('stock-intake-cancel').onclick=()=>dialog.close();
  async function submitReview(event){
    event.preventDefault();
    if (busy) return;
    try {
      check();
      if (!entries) {
        entries=forms.map(({row,origin,id,fields})=>({id:JSON.stringify([origin.listId,origin.rowId]),...origin,
          lot:receivedLot(row,Object.fromEntries(Object.entries(fields).map(([k,input])=>[k,input.value.trim()])),id)}));
        const pre=document.createElement('p'); pre.style.whiteSpace='pre-line';
        pre.textContent=pantrySummary(entries.map(e=>e.lot)); preview.replaceChildren(pre);
        controls.hidden=true; back.hidden=false; submit.textContent='Confirm received stock'; return;
      }
      busy=true; submit.disabled=true;
      if (!await verifyWrite()) throw Error('This kitchen cannot accept stock changes.');
      check();
      const updated=confirmReceived(state(),entries);
      if (updated.added) commit(updated);
      dialog.close(); saved(updated.added);
    } catch(error) { if(form.onsubmit===submitReview)status.textContent=error.message; }
    finally {busy=false;if(form.onsubmit===submitReview)submit.disabled=!forms.length;}
  }
  form.onsubmit=submitReview;
  dialog.showModal();
}
