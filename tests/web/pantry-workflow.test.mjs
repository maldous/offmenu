import test from 'node:test';
import assert from 'node:assert/strict';
import {validateLot} from '../../apps/web/src/model.js';
import {confirmReceived,editLot,pantryRows,pantrySummary,receivedLot,replenishmentRows} from '../../apps/web/src/pantry-workflow.js';

const lot=validateLot({id:'peas',barcode:'local:peas',name:'Peas',ingredient:'peas',
  amountBasis:'full-pack',quantity:300,unit:'g',expires:'2026-11-25',
  location:{area:'Freezer',shelf:'Top'},checkedAt:'2026-10-01',notes:'Garden peas',aisle:'Frozen'});
test('rename and numeric-equivalent edits preserve the basis, measured unit, identity and entered dates',()=>{
  assert.deepEqual(editLot(lot,{name:'Garden peas',quantity:'300.0'}),{...lot,name:'Garden peas'});
  assert.equal(editLot(lot,{quantity:299}).amountBasis,'manual');
  assert.equal(editLot(lot,{unit:'count'}).amountBasis,'manual');
  const {amountBasis,...historical}=lot;
  assert.equal(Object.hasOwn(editLot(historical,{name:'Frozen peas'}),'amountBasis'),false);
});
test('search and stock, expiry and aisle filters distinguish unmeasured packages and unknown aisles',()=>{
  const zero={...lot,id:'zero',quantity:0,amountBasis:'manual',expires:'2026-11-01'};
  const unknown={...zero,id:'unknown',amountBasis:'package',aisle:'',expires:null};
  const lots=[unknown,zero,lot];
  assert.deepEqual(pantryRows(lots,{filter:'zero'}),[zero]);
  assert.deepEqual(pantryRows(lots,{filter:'expired',day:'2026-11-22'}),[zero]);
  assert.deepEqual(pantryRows(lots,{area:'Freezer',query:'garden',filter:'selected',selected:new Set(['peas'])}),[lot]);
  assert.equal(pantryRows(lots,{sort:'aisle'}).at(-1),unknown);
  assert.equal(replenishmentRows([zero])[0].quantity,undefined);
  assert.deepEqual(replenishmentRows([unknown,zero,lot],true).map(r=>r.quantity),[undefined,0,undefined]);
  assert.match(pantrySummary(lots),/Quantity unknown/);
  assert.match(pantrySummary(lots),/0 g/);
  assert.equal(replenishmentRows([lot])[0].notes,'Garden peas');
});
test('receipt review records entered facts and replay cannot refill consumed stock',()=>{
  const row={id:'item',name:'Peas',quantity:300,unit:'g',notes:'Garden peas',aisle:'Frozen'};
  const fields={area:'Freezer',shelf:'Top',name:'Peas',ingredient:'peas',unit:'g',acquiredOn:'2026-11-22',quantity:'200'};
  assert.throws(()=>receivedLot(row,{...fields,quantity:''},'abc'));
  const received=receivedLot(row,fields,'abc'), listId='week:2026-11-16',rowId=row.id;
  const entry={id:JSON.stringify([listId,rowId]),listId,rowId,lot:received}, prior={profile:{},inventory:[lot]};
  assert.equal(received.quantity,200);
  assert.equal(received.notes,'Garden peas');
  assert.equal(received.acquiredOn,'2026-11-22');
  const saved=confirmReceived(prior,[entry]);
  assert.deepEqual(prior,{profile:{},inventory:[lot]});
  assert.equal(saved.inventory.length,2);
  const consumed={...saved,inventory:[lot]};
  assert.deepEqual(confirmReceived(consumed,[entry]).inventory,[lot]);
  assert.throws(()=>confirmReceived(consumed,[{...entry,lot:{...received,quantity:400}}]),/different stock receipt/);
  assert.deepEqual(consumed.inventory,[lot]);
});

test('intake dialog previews, rechecks scope after permission lookup and retries a failed save',async t=>{
  const {openReceivedStock}=await import('../../apps/web/src/received-stock-ui.js');
  class Node {
    constructor(){this.children=[];this.style={};this.value='';}
    append(...nodes){this.children.push(...nodes);}
    add(option){this.append(option);}
    replaceChildren(...nodes){this.children=nodes;}
    showModal(){this.open=true;}
    close(){this.open=false;}
  }
  const nodes=new Map(), oldDocument=globalThis.document, oldOption=globalThis.Option;
  const get=id=>{if(!nodes.has(id))nodes.set(id,new Node());return nodes.get(id);};
  globalThis.document={createElement:()=>new Node(),getElementById:get};
  globalThis.Option=Node;
  t.after(()=>{globalThis.document=oldDocument;globalThis.Option=oldOption;});
  const rows=[{id:'a',name:'Beans',amount:'5 kg',checked:true}],binding={listId:'week:2026-11-16'};
  let data={profile:{},inventory:[]},scopeValid=true,verify=async()=>true,failing=false,commits=0;
  const options={rows,readCurrentRows:()=>rows,binding,state:()=>data,current:()=>scopeValid,
    verifyWrite:()=>verify(),commit(updated){if(failing)throw Error('Storage full');data=updated;commits++;},saved(){}};
  openReceivedStock(options);
  const refs=get('stock-intake-fields').children[0].children;
  const input=label=>refs.find(el=>el.textContent===label).children[0];
  assert.equal(input('Amount received').value,'');
  input('Amount received').value='100';input('Measured unit').value='g';
  input('Storage area').value='Freezer';input('Shelf or container').value='Drawer';
  const submit=()=>get('stock-intake-form').onsubmit({preventDefault(){}});
  await submit();
  assert.match(get('stock-intake-preview').children[0].textContent,/100 g/);
  assert.equal(commits,0);
  verify=async()=>{scopeValid=false;return true;};
  await submit();assert.equal(commits,0);assert.match(get('stock-intake-status').textContent,/changed/);
  scopeValid=true;verify=async()=>false;
  await submit();assert.equal(commits,0);assert.match(get('stock-intake-status').textContent,/cannot accept/);
  verify=async()=>true;failing=true;
  await submit();assert.equal(commits,0);assert.match(get('stock-intake-status').textContent,/Storage full/);
  failing=false;await submit();assert.equal(commits,1);assert.equal(data.inventory[0].quantity,100);
  openReceivedStock(options);
  assert.equal(get('stock-intake-submit').disabled,true);
  assert.match(get('stock-intake-status').textContent,/already been received/);
  assert.equal(commits,1);
});
