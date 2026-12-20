import test from 'node:test';
import assert from 'node:assert/strict';
import {shoppingItems} from '../../apps/web/src/integrations.js';
import {blankList,shoppingState,appendRows,parseShoppingLines,validateShoppingLists} from '../../apps/web/src/named-shopping.js';
import {openReceivedStock} from '../../apps/web/src/received-stock-ui.js';
import {setupShopping} from '../../apps/web/src/named-shopping-ui.js';

const week='2026-11-16',nextWeek='2026-11-23';
const row=(id,checked=false)=>({id,name:'Rice',amount:'100 g',checked,quantity:100,unit:'g',notes:'Whole grain'});
test('undated legacy items and checks remain available in Previous shopping and do not cross weeks',()=>{
  const profile={shopping:[row('old',true)],shoppingChecked:['planned:rice|g']};
  const before=structuredClone(profile);
  const legacy=shoppingItems(profile,[],[],{},week,true,'legacy');
  assert.deepEqual(legacy,[row('old',true)]);
  for(const date of [week,nextWeek])assert.deepEqual(shoppingItems(profile,[],[],{},date),[]);
  assert.deepEqual(shoppingState(profile).lists[0].checks,['planned:rice|g']);
  assert.deepEqual(profile,before);
});
test('planned and manually added rows keep week-specific state',()=>{
  const list=blankList('week:'+week,'Home');list.rows.push(row('mine',true));list.checks=['planned:rice|g'];
  const profile={shoppingLists:{revision:'a',lists:[list]},plan:[week,nextWeek].map(date=>({date,recipeId:'recipe',servings:1}))};
  const recipe={id:'recipe',title:'Rice bowl',servings:1,ingredients:[{ingredient:'rice',unit:'g',quantity:3}]};
  const current=shoppingItems(profile,[recipe],[],{},week),next=shoppingItems(profile,[recipe],[],{},nextWeek);
  assert.deepEqual(current.map(r=>r.checked),[true,true]);assert.deepEqual(next.map(r=>r.checked),[false]);
  assert.equal(next[0].recipe,'Rice bowl');
});
test('multiline parsing and optional consolidation retain notes, units, measured zero and unknown',()=>{
  const list=blankList('x','Trip'),lines=parseShoppingLines('Rice\t0 g\nRice\nRice\t1 kg\nRice\t2 g\nRice\t3 g');
  appendRows(list,lines,{consolidate:true});
  assert.deepEqual(list.rows.map(r=>r.quantity),[0,undefined,1,5]);
  appendRows(list,[{...lines[3],notes:'For dinner'}],{consolidate:true});
  assert.equal(list.rows.length,5);
  assert.throws(()=>validateShoppingLists({revision:'x',lists:[{...list,rows:[row('same'),row('same')]}]}),/Duplicate/);
});

class Element {
  constructor(tag){this.tag=tag;this.style={};this.children=[];this.textContent='';this.value='';this.checked=false;this.dataset={};}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=[...children];}
  add(option){this.append(option);}
  showModal(){this.open=true;}
  close(){this.open=false;}
  setAttribute(key,value){this[key]=value;}
  *walk(){yield this;for(const child of this.children)yield* child.walk();}
  find(tag,label){return [...this.walk()].find(n=>n.tag===tag && n.textContent===label);}
}
function ui(t,options={}){
  const ids=new Map(['shopping-name','shopping-amount','shopping-add-form','shopping-workbench','shopping-checklist'].map(id=>[id,new Element('div')]));
  const old=globalThis.document;
  globalThis.document={getElementById:id=>ids.get(id),createElement:tag=>new Element(tag)};
  t.after(()=>{globalThis.document=old;});
  const list=blankList('week:'+week,'Week');list.rows=[row('a'),row('b')];
  const other=blankList('other','Other');
  const context={scope:'private',writable:true,verify:async()=>true,fail:false,
    data:{profile:{shoppingLists:{revision:'initial',lists:[list,other]}},date:week,inventory:[],products:{},recipes:[],usePantry:true}};
  const shopping=setupShopping({...options,getData:()=>context.data,canWrite:()=>context.writable,getKitchenScope:()=>context.scope,
    getKitchenName:()=>context.scope,verifyShoppingAccess:()=>context.verify(),commitShopping(patch){
      if(context.fail)throw Error('Storage full.');Object.assign(context.data.profile,patch);
    }});
  shopping.render();
  const host=ids.get('shopping-workbench'),checklist=ids.get('shopping-checklist');
  return {shopping,context,host,checklist,ids,confirm:()=>host.find('button','Confirm add to this list').onclick()};
}
test('manual confirmation is explicit, single-use, rejects changed sources and leaves failed saves untouched',async t=>{
  const {shopping,context,host,confirm}=ui(t);
  const before=structuredClone(context.data);
  let valid=true;
  assert.ok(shopping.reviewRows([{name:'Milk',amount:'1 l'}],shopping.capture(),()=>valid));
  assert.deepEqual(context.data,before);
  valid=false;await confirm();assert.deepEqual(context.data,before);
  valid=true;context.fail=true;await confirm();assert.deepEqual(context.data,before);assert.ok(host.find('p','Storage full.'));
  context.fail=false;const stale=host.find('button','Confirm add to this list');await stale.onclick();
  await stale.onclick();assert.equal(shopping.items().length,3);
  assert.deepEqual(context.data.inventory,[]);
  assert.equal(shopping.reviewRows([{name:'',amount:''}],shopping.capture()),false);assert.equal(shopping.items().length,3);
});
test('stale kitchen, lost access, replaced list and detached row event cannot change committed state',async t=>{
  const {shopping,context,host,checklist,confirm}=ui(t);
  const before=structuredClone(context.data);
  shopping.reviewRows([{name:'Limes'}],shopping.capture());context.scope='shared';await confirm();
  assert.deepEqual(context.data,before);assert.ok(host.find('p','The kitchen changed. Review your items in the current kitchen.'));
  shopping.reviewRows([{name:'Limes'}],shopping.capture());context.verify=async()=>false;await confirm();assert.deepEqual(context.data,before);
  context.verify=async()=>true;
  const staleRemove=checklist.find('button','Remove item');
  const picker=host.find('label','Shopping list').children[0];picker.value='other';picker.onchange();
  await staleRemove.onclick();assert.deepEqual(context.data,before);
  shopping.reviewRows([{name:'Tea'}],shopping.capture());context.data.profile.shoppingLists.revision='remote';await confirm();
  assert.deepEqual(shopping.items(),[]);
});
test('duplicate row labels, copy without amounts, group filters, and revision-bound undo use stable row identities',async t=>{
  const {shopping,context,host,checklist}=ui(t);
  const second=checklist.children[1],check=second.find('label','Rice').children[0];check.checked=true;await check.onchange();
  assert.deepEqual(shopping.items().map(r=>[r.id,r.checked]),[['a',false],['b',true]]);
  const moveRevision=shopping.capture().revision;
  await host.find('button','Select collected').onclick();
  const dest=host.find('label','Destination list').children[0];dest.value='other';
  await host.find('button','Copy selected').onclick();
  const copied=context.data.profile.shoppingLists.lists.find(l=>l.id==='other').rows[0];
  assert.equal(copied.quantity,undefined);assert.equal(copied.amount,'');assert.equal(copied.notes,'Whole grain');assert.notEqual(copied.id,'b');
  await host.find('button','Undo last change').onclick();
  assert.deepEqual(context.data.profile.shoppingLists.lists.find(l=>l.id==='other').rows,[]);
  assert.notEqual(shopping.capture().revision,moveRevision);
  const detached=checklist.children[0].find('button','Remove item');
  context.data.profile.shoppingLists.revision='remote';await detached.onclick();assert.equal(shopping.items().length,2);
});
test('named lists support create, rename, reorder, archive and restore without affecting weekly records',async t=>{
  const {shopping,context,host}=ui(t);
  host.find('label','List name').children[0].value='Weekend';
  await host.find('button','Create list').onclick();
  assert.equal(shopping.name(),'Weekend');const id=shopping.capture().listId;
  host.find('label','List name').children[0].value='Market';
  await host.find('button','Rename list').onclick();assert.equal(shopping.name(),'Market');
  await host.find('button','Move list earlier').onclick();
  const state=()=>context.data.profile.shoppingLists;
  assert.deepEqual(state().lists.filter(l=>!l.id.startsWith('week:')).map(l=>l.name),['Market','Other']);
  await host.find('button','Archive list').onclick();assert.equal(shopping.capture().listId,'week:'+week);
  assert.equal(state().lists.find(l=>l.id===id).archived,true);
  await host.find('button','Restore list').onclick();
  const picker=host.find('label','Shopping list').children[0];picker.value=id;picker.onchange();
  assert.deepEqual(shopping.items(),[]);assert.equal(shopping.name(),'Market');
});
test('a deferred membership check cannot authorize a changed kitchen or a canceled preview',async t=>{
  const {shopping,context,host,confirm}=ui(t);
  const before=structuredClone(context.data);
  for(const cancel of [true,false]){
    let resolve;context.verify=()=>new Promise(r=>{resolve=r;});
    shopping.reviewRows([{name:'Tea'}],shopping.capture());
    const pending=confirm();
    if(cancel)await host.find('button','Cancel').onclick();else context.scope='next';
    resolve(true);await pending;assert.deepEqual(context.data,before);
  }
});
test('adding a note to a generated row keeps its measured deficit live as pantry stock changes',async t=>{
  const {shopping,context,checklist}=ui(t);
  context.data.recipes=[{id:'meal',title:'Soup',servings:1,ingredients:[{ingredient:'onion',quantity:100,unit:'g'}]}];
  context.data.profile.plan=[{date:week,recipeId:'meal',servings:1}];shopping.render();
  const card=checklist.children[0];card.find('label','Notes').children[0].value='For tonight';
  await card.find('button','Save item').onclick();
  context.data.inventory=[{id:'stock',name:'Onion',ingredient:'onion',quantity:25,unit:'g'}];
  const line=shopping.items()[0];assert.equal(line.quantity,75);assert.equal(line.amount,'75 g');assert.equal(line.notes,'For tonight');
});
test('a package with unknown contents cannot reduce a measured count deficit',()=>{
 const recipe={id:'egg-bowl',title:'Egg bowl',servings:1,ingredients:[{ingredient:'egg',quantity:2,unit:'count'}]};
 const profile={plan:[{recipeId:recipe.id,servings:1,date:week}]};
 const lot={id:'carton',barcode:'1234',ingredient:'egg',quantity:1,unit:'count',amountBasis:'package',needsReview:false};
 assert.equal(shoppingItems(profile,[recipe],[lot],{},week)[0].quantity,2);
 assert.equal(shoppingItems(profile,[recipe],[{...lot,amountBasis:'manual'}],{},week)[0].quantity,1);
});

function receivingUI(t){
  const controls=ui(t,{reviewReceived(rows,readCurrentRows,binding){
    openReceivedStock({rows,readCurrentRows,binding,state:()=>context.data,current:()=>shopping.isCurrent(binding),
      verifyWrite:async()=>true,commit:({inventory,profile})=>Object.assign(context.data,{inventory,profile}),saved(){}});
  }});
  const {shopping,context,ids}=controls;
  const originalOption=globalThis.Option;
  globalThis.Option=Element;
  t.after(()=>{globalThis.Option=originalOption;});
  for(const suffix of ['fields','form','preview','submit','back','status','cancel','']){
    ids.set(suffix?'stock-intake-'+suffix:'stock-intake',new Element('div'));
  }
  return controls;
}

for(const planned of [false,true])test('receiving a '+(planned?'weekly planned':'manual')+' row survives moving it to another list',async t=>{
  const {context,shopping,host,checklist,ids}=receivingUI(t);
  if(planned){
    context.data.recipes=[{id:'meal',title:'Soup',servings:1,ingredients:[{ingredient:'onion',quantity:100,unit:'g'}]}];
    context.data.profile.plan=[{date:week,recipeId:'meal',servings:1}];
  }
  shopping.render();
  const source=shopping.items()[0];
  function selectFirst(){
    const name=shopping.items()[0].name;
    const box=checklist.children[0].find('label','Select '+name).children[0];
    box.checked=true;box.onchange();
  }
  selectFirst();
  await host.find('button','Receive selected').onclick();
  const fields=ids.get('stock-intake-fields').children[0];
  for(const [label,value] of [['Amount received','90'],['Measured unit','g'],['Storage area','Pantry'],['Shelf or container','Shelf']]){
    fields.find('label',label).children[0].value=value;
  }
  const submit=()=>ids.get('stock-intake-form').onsubmit({preventDefault(){}});
  await submit();await submit();
  const savedLots=structuredClone(context.data.inventory), receipts=structuredClone(context.data.profile.stockReceipts);
  assert.equal(savedLots.length,1);assert.equal(receipts.length,1);
  host.find('label','Destination list').children[0].value='other';
  await host.find('button','Move selected').onclick();
  const picker=host.find('label','Shopping list').children[0];picker.value='other';picker.onchange();
  const moved=shopping.items()[0];
  assert.equal(moved.name,source.name);
  assert.equal(moved.id===source.id,!planned);
  selectFirst();
  await host.find('button','Receive selected').onclick();
  assert.equal(ids.get('stock-intake-submit').disabled,true);
  assert.match(ids.get('stock-intake-status').textContent,/already been received/);
  await submit();await submit();
  assert.deepEqual(context.data.inventory,savedLots);
  assert.deepEqual(context.data.profile.stockReceipts,receipts);
});

for (const move of [false,true]) test('consolidation keeps a later purchase receivable '+
    (move?'after moving the received row':'in the original list'), async t=>{
  const {context,shopping,host,checklist,ids,confirm}=receivingUI(t);
  context.data.profile.shoppingLists.lists[0].rows=[];
  shopping.render();
  async function add(amount){
    ids.get('shopping-name').value='Rice';
    ids.get('shopping-amount').value=amount+' g';
    ids.get('shopping-add-form').onsubmit({preventDefault(){}});
    host.find('label','Combine compatible measured items').children[0].checked=true;
    await confirm();
  }
  function selectRow(index){
    const box=checklist.children[index].find('label','Select Rice').children[0];
    box.checked=true;box.onchange();
  }
  const submit=()=>ids.get('stock-intake-form').onsubmit({preventDefault(){}});
  async function receive(index,amount){
    selectRow(index);
    await host.find('button','Receive selected').onclick();
    const fields=ids.get('stock-intake-fields').children[0];
    for(const [label,value] of [['Amount received',String(amount)],['Measured unit','g'],['Storage area','Pantry'],['Shelf or container','Shelf']]){
      fields.find('label',label).children[0].value=value;
    }
    await submit();
    assert.equal(ids.get('stock-intake-submit').textContent,'Confirm received stock');
    await submit();
  }
  await add(100);
  await receive(0,100);
  const profile=()=>context.data.profile;
  const originalReceipt=structuredClone(profile().stockReceipts[0]);
  if(move){
    host.find('label','Transfer amounts and units').children[0].checked=true;
    host.find('label','Destination list').children[0].value='other';
    await host.find('button','Move selected').onclick();
    const picker=host.find('label','Shopping list').children[0];picker.value='other';picker.onchange();
  }
  await add(50);
  assert.deepEqual(shopping.items().map(row=>row.quantity),[100,50]);
  assert.deepEqual(context.data.inventory.map(lot=>lot.quantity),[100]);
  await receive(1,50);
  const receipts=structuredClone(profile().stockReceipts), lots=structuredClone(context.data.inventory);
  assert.deepEqual(lots.map(lot=>[lot.quantity,lot.unit]),[[100,'g'],[50,'g']]);
  assert.deepEqual(receipts.map(r=>r.lot),lots);
  assert.deepEqual(receipts[0],originalReceipt);
  assert.equal(receipts[1].rowId,shopping.items()[1].id);
  assert.equal(receipts[1].listId,shopping.capture().listId);
  await host.find('button','Receive selected').onclick();
  assert.equal(ids.get('stock-intake-submit').disabled,true);
  assert.match(ids.get('stock-intake-status').textContent,/already been received/);
  await submit();await submit();
  assert.deepEqual(context.data.inventory,lots);
  assert.deepEqual(profile().stockReceipts,receipts);
});
