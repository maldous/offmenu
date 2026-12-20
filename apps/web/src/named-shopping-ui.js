import {t} from './i18n.js';
import {weekDates} from './menu-model.js';
import {validGTIN} from './scanner-model.js';
import {shoppingItems,plannedShoppingRows} from './integrations.js';
import {weekListId,shoppingState,shoppingList,blankList,validateShoppingLists,shoppingRow,
  stockReceiptOrigin,appendRows,removeRows,setCollected,parseShoppingLines} from './named-shopping.js';

const $=id=>document.getElementById(id);
function el(tag,content='') {const node=document.createElement(tag);node.textContent=content;return node;}
function button(label,action) {
  const node=el('button',t(label));node.type='button';node.className='outline';
  node.onclick=action;return node;
}
function field(wrap,label,node) {const holder=el('label',t(label));holder.append(node);wrap.append(holder);return node;}
function input(wrap,label,value='',type='text'){
  const node=el('input');node.type=type;node.value=value;return field(wrap,label,node);
}
function select(wrap,label,options,selected){
  const node=el('select');
  for(const [value,label] of options){const option=el('option',label);option.value=value;node.append(option);}
  if(selected!==undefined)node.value=selected;
  return field(wrap,label,node);
}
function section(wrap,title){const node=el('details');node.append(el('summary',t(title)));wrap.append(node);return node;}

export function setupShopping({getData,canWrite=()=>false,getKitchenScope=()=>null,getKitchenName=()=>t('My kitchen'),verifyShoppingAccess=()=>false,commitShopping,reviewReceived,printShopping}){
  let selectionEpoch=0,chosen='',currentScope=null,drawn=null,draft=null,undo=null,manualBinding=null,message='';
  let query='',filter='all',group='',sort='',selected=new Set();
  const currentId=()=>chosen || weekListId(getData().date);
  function items(){
    const {profile,recipes,inventory,products,date,usePantry}=getData();
    return shoppingItems(profile,recipes,inventory,products,date,usePantry,currentId());
  }
  const state=()=>shoppingState(getData().profile);
  const name=()=>shoppingList(state(),currentId()).name;
  function capture(){
    const model=state(),listId=currentId();
    return {scope:getKitchenScope(),selectionEpoch,week:weekDates(getData().date)[0],listId,revision:model.revision,
      snapshot:JSON.stringify([model,items()])};
  }
  const isCurrent=b=>!!b && JSON.stringify(b)===JSON.stringify(capture());
  function check(binding){
    if(!canWrite()) throw Error('This kitchen is read-only.');
    if(!isCurrent(binding)) throw Error('The kitchen, list or its contents changed. Review the current list again.');
  }
  function showError(error){message=error.message;render();}
  function handle(fn){return async()=>{try{await fn();}catch(error){showError(error);}};}
  async function change(binding,apply,{after,remember=true}={}){
    check(binding);
    const allowed=await verifyShoppingAccess();
    if(allowed!==true) throw Error('Shopping access changed. Reopen an editable kitchen.');
    check(binding);
    const before=state(),next=structuredClone(before);
    let list=shoppingList(next,binding.listId);
    if(!next.lists.some(l=>l.id===list.id))next.lists.push(list);
    apply(list,next);
    next.revision=crypto.randomUUID();
    const patch={shoppingLists:validateShoppingLists(next),shopping:[],shoppingChecked:[]};
    check(binding);
    commitShopping(patch,binding);
    draft=null;manualBinding=null;selected.clear();message='';
    if(after)after();
    undo=remember?{binding:capture(),before,previous:binding.listId}:null;
    render();
  }
  function switchList(id){
    selectionEpoch++;query='';
    chosen=id.startsWith('week:')?'':id;draft=null;selected.clear();manualBinding=null;message='';undo=null;
    $('shopping-name').value='';$('shopping-amount').value='';render();
  }
  function reviewRows(rows,binding=capture(),sourceCurrent=()=>true){
    try{
      check(binding);
      if(!Array.isArray(rows)||!rows.length||rows.length>1000)throw Error('Select between 1 and 1000 items to review.');
      if(!sourceCurrent())throw Error('The source items changed. Review them again.');
      draft={binding,rows:rows.map(row=>shoppingRow(row)),consolidate:false,sourceCurrent};message='';render();
      $('shopping-confirmation')?.focus();return true;
    }catch(error){showError(error);return false;}
  }
  function renderDraft(host) {
    if(!draft)return;
    const pending=draft,box=el('section');box.id='shopping-confirmation';box.tabIndex=-1;
    box.append(el('h4',t('Review shopping items')),el('p',getKitchenName()+' · '+name()));
    for(const row of pending.rows){const line=el('p',row.name+' · '+(row.amount||t('Amount unspecified')));box.append(line);
      if(row.lotDetails)box.append(el('small',[row.lotDetails.area,row.lotDetails.shelf,row.lotDetails.expires&&t('Source lot expiry')+' '+row.lotDetails.expires].filter(Boolean).join(' · ')));
    }
    const merge=input(box,'Combine compatible measured items','','checkbox');merge.checked=pending.consolidate;
    merge.onchange=()=>{pending.consolidate=merge.checked;};
    box.append(button('Confirm add to this list',handle(()=>change(pending.binding,(list)=>{
      if(draft!==pending)throw Error('This confirmation expired. Review your items again.');
      if(!pending.sourceCurrent())throw Error('The source items changed. Review them again.');
      appendRows(list,pending.rows,{consolidate:merge.checked,stockReceipts:getData().profile.stockReceipts});
    },{after:()=>{
      $('shopping-name').value='';$('shopping-amount').value='';
    }}))),button('Cancel',()=>{draft=null;render();}));host.append(box);
  }
  function renderManagement(host,model,list,binding){
    const active=model.lists.filter(l=>!l.id.startsWith('week:')&&!l.archived);
    const week=weekListId(getData().date);
    const data=getData();
    const options=[shoppingList(model,week),...active].map(option=>{
      const lines=option.id===week?shoppingItems(data.profile,data.recipes,data.inventory,data.products,data.date,data.usePantry,week):option.rows;
      return [option.id,option.name+' · '+lines.filter(r=>r.checked).length+'/'+lines.length+' '+t('collected')];
    });
    const picker=select(host,'Shopping list',options,list.id);
    picker.onchange=()=>switchList(picker.value);
    const controls=section(host,'Manage lists'),label=input(controls,'List name');
    controls.append(button('Create list',handle(()=>{const id=crypto.randomUUID();return change(binding,(_,next)=>{
      next.lists.push(blankList(id,label.value.trim()));
    },{after:()=>{chosen=id;}});})));
    if(!list.id.startsWith('week:')){
      controls.append(button('Rename list',handle(()=>change(binding,copy=>{copy.name=label.value.trim();}))),
        button('Archive list',handle(()=>change(binding,copy=>{copy.archived=true;},{after:()=>{chosen='';}}))));
      for(const [delta,title] of [[-1,'Move list earlier'],[1,'Move list later']]){
        const target=active[active.findIndex(l=>l.id===list.id)+delta];
        const btn=button(title,handle(()=>change(binding,(copy,next)=>{
          const a=next.lists.indexOf(copy),b=next.lists.findIndex(l=>l.id===target.id);
          [next.lists[a],next.lists[b]]=[next.lists[b],next.lists[a]];
        })));btn.disabled=!target;controls.append(btn);
      }
    }
    for(const archived of model.lists.filter(l=>l.archived)) {
      const btn=button('Restore list',handle(()=>change(binding,(_,next)=>{next.lists.find(l=>l.id===archived.id).archived=false;})));
      controls.append(el('span',archived.name),btn);
    }
    if(undo && isCurrent(undo.binding)){
      const record=undo;
      controls.append(button('Undo last change',handle(()=>change(record.binding,(_,next)=>{next.lists=record.before.lists;},
        {after:()=>{chosen=record.previous.startsWith('week:')?'':record.previous;},remember:false}))));
    }
  }
  function renderSources(host,binding){
    const box=section(host,'Add from recipes, meal plans or barcodes');
    const {profile,recipes,inventory,products,date,usePantry}=getData();
    const recipe=select(box,'Recipe',[['',t('Choose a recipe')],...recipes.map(r=>[r.id,r.title])]);
    const ingredients=el('div');box.append(ingredients);
    let ingredientChoices=[];
    recipe.onchange=()=>{
      ingredients.replaceChildren();ingredientChoices=[];
      const r=recipes.find(r=>r.id===recipe.value);
      for(const i of r?.ingredients||[]){
        const node=input(ingredients,i.raw||i.ingredient,'','checkbox');node.checked=!i.optional;
        ingredientChoices.push({node,row:{name:i.ingredient||i.raw,amount:i.quantity!=null&&i.unit?i.quantity+' '+i.unit:'Review source quantity',
          ...(i.quantity!=null&&i.unit?{quantity:i.quantity,unit:i.unit}:{}),recipe:r.title,source:'Recipe'}});
      }
    };
    box.append(button('Review selected ingredients',handle(()=>{
      const id=recipe.value,source=JSON.stringify(recipes.find(r=>r.id===id));
      reviewRows(ingredientChoices.filter(c=>c.node.checked).map(c=>c.row),binding,
        ()=>source===JSON.stringify(getData().recipes.find(r=>r.id===id)));
    })));
    const dates=weekDates(date),start=input(box,'Plan start',dates[0],'date'),end=input(box,'Plan end',dates[6],'date');
    box.append(button('Review plan range',handle(()=>{
      if(!start.value||!end.value||end.value<start.value)throw Error('Choose an ordered date range.');
      const from=start.value,to=end.value;
      function readRange(){
        const data=getData();
        const days=[...new Set((data.profile.plan||[]).map(p=>p.date).filter(d=>d>=from&&d<=to))];
        return plannedShoppingRows(data.profile,data.recipes,data.inventory,data.products,days,data.usePantry);
      }
      const rangeRows=readRange(),snapshot=JSON.stringify(rangeRows);
      reviewRows(rangeRows,binding,()=>JSON.stringify(readRange())===snapshot);
    })));
    const barcode=input(box,'Saved product barcode');
    box.append(button('Review product',handle(()=>{
      const code=barcode.value.trim(),product=Object.hasOwn(products,code)?products[code]:null;
      if(!validGTIN(code)||!product?.name)throw Error('No saved product matches this barcode. Enter the item manually.');
      const productName=product.name;
      reviewRows([{name:productName,barcode:code,amount:'',source:'Barcode'}],binding,()=>getData().products[code]?.name===productName);
    })));
    const multiline=field(box,'Paste items, one per line (optional tab before amount)',el('textarea'));
    box.append(button('Review pasted items',handle(()=>reviewRows(parseShoppingLines(multiline.value),binding))));
    const hints=el('datalist');hints.id='shopping-suggestions';
    const suggestions=new Set([...inventory.map(l=>l.name),...Object.values(products).map(p=>p.name),...recipes.flatMap(r=>r.ingredients.map(i=>i.ingredient)),...state().lists.flatMap(l=>l.rows.map(r=>r.name))]);
    for(const item of [...suggestions].filter(Boolean).slice(0,1000)){const option=el('option');option.value=item;hints.append(option);}
    host.append(hints);$('shopping-name').setAttribute('list',hints.id);
  }
  function renderActions(host,list,binding,rows,model) {
    const filters=el('div');filters.className='shopping-filters';host.append(filters);
    const search=input(filters,'Search list',query,'search');
    search.oninput=()=>{query=search.value;renderRows(rows,binding);};
    for(const [label,options,current,set] of [
      ['Show',[['all','All'],['open','To collect'],['done','Collected']],filter,value=>filter=value],
      ['Group by',[['','No grouping'],['aisle','Aisle'],['recipe','Recipe'],['shop','Shop']],group,value=>group=value],
      ['Order by',[['','List order'],['name','Item name'],['aisle','Aisle'],['recipe','Recipe'],['shop','Shop']],sort,value=>sort=value],
    ]){
      const control=select(filters,label,options.map(([k,v])=>[k,t(v)]),current);
      control.onchange=()=>{set(control.value);render();};
    }
    host.append(el('p',rows.filter(r=>r.checked).length+' / '+rows.length+' '+t('collected')));
    const box=section(host,'Selected item actions');
    for(const [label,match] of [['Select all',()=>true],['Select collected',r=>r.checked],['Select none',()=>false]]){
      box.append(button(label,()=>{selected=new Set(rows.filter(match).map(r=>r.id));renderRows(rows,binding);}));
    }
    const transfer=input(box,'Transfer amounts and units','','checkbox');
    const destinations=[[weekListId(getData().date),'Week of '+binding.week],...model.lists.filter(l=>!l.archived&&!l.id.startsWith('week:')).map(l=>[l.id,l.name])].filter(([id])=>id!==list.id);
    const dest=select(box,'Destination list',destinations);
    function selectedRows(){const picked=rows.filter(r=>selected.has(r.id));if(!picked.length)throw Error('Select one or more rows.');return picked;}
    for(const [label,move] of [['Copy selected',false],['Move selected',true]])box.append(button(label,handle(()=>{
      const picked=selectedRows();
      if(!dest.value)throw Error('Choose another list.');
      return change(binding,(from,next)=>{
        const to=shoppingList(next,dest.value);
        if(!next.lists.some(l=>l.id===to.id))next.lists.push(to);
        const moved=picked.map(r=>{
          if(transfer.checked)return r;
          const {quantity,unit,...rest}=r;
          return {...rest,amount:''};
        });
        if(move){
          for(const r of moved){
            const id=from.id.startsWith('week:')&&(r.id.startsWith('planned:')||r.id.startsWith('review:'))?crypto.randomUUID():r.id;
            if(to.rows.some(other=>other.id===id))throw Error('An item with this identity already exists in the destination.');
            const receiptOrigin=stockReceiptOrigin(from.id,r);
            to.rows.push(shoppingRow({...r,receiptOrigin},id));
          }
        }else appendRows(to,moved);
        if(move)removeRows(from,new Set(picked.map(r=>r.id)));
      });
    })));
    box.append(button('Clear selected',handle(()=>{const ids=new Set(selectedRows().map(r=>r.id));return change(binding,copy=>removeRows(copy,ids));})),
      button('Clear collected',handle(()=>change(binding,copy=>removeRows(copy,new Set(rows.filter(r=>r.checked).map(r=>r.id)))))));
    if(reviewReceived) for(const [label,pick] of [['Receive selected',selectedRows],['Receive collected',()=>rows.filter(r=>r.checked)]]){
      box.append(button(label,handle(()=>{
        check(binding);const received=pick();if(!received.length)throw Error('Choose shopping items to receive.');
        return reviewReceived(received,()=>isCurrent(binding)?items().filter(r=>received.some(p=>p.id===r.id)):[],binding);
      })));
    }
    if(printShopping) host.append(button('Print this list',printShopping));
  }
  function renderRows(rows,binding) {
    const container=$('shopping-checklist');container.replaceChildren();
    const needle=query.trim().toLowerCase();
    const visible=rows.filter(r=>(filter==='all'||(filter==='done' ? r.checked:!r.checked))&&[r.name,r.aisle,r.recipe,r.shop,r.notes,r.alternative].some(s=>String(s||'').toLowerCase().includes(needle)));
    visible.sort((a,b)=>(group?String(a[group]||'').localeCompare(String(b[group]||'')):0)||(sort?String(a[sort]||'').localeCompare(String(b[sort]||'')):0));
    let last=null;
    for(const row of visible){
      if(group && (row[group]||'')!==last){last=row[group]||'';container.append(el('h4',last||t('Unassigned')));}
      const card=el('article'),line=el('div');line.className='shopping-check';
      const check=input(line,row.name,'','checkbox');check.checked=row.checked;
      check.onchange=handle(()=>change(binding,copy=>setCollected(copy,row,check.checked)));
      line.append(el('strong',row.amount));card.append(line);
      const picked=input(card,'Select '+row.name,'','checkbox');picked.checked=selected.has(row.id);
      picked.onchange=()=>{if(picked.checked)selected.add(row.id);else selected.delete(row.id);};
      const details=section(card,'Edit item');
      const fields={};
      for(const [key,label] of [['name','Item name'],['amount','Amount'],['notes','Notes'],['aisle','Aisle'],['recipe','Recipe name'],['shop','Shop'],['alternative','Alternative']]){
        fields[key]=input(details,label,row[key]||'');
      }
      if(row.notes||row.alternative||row.recipe)line.append(el('small',[row.recipe,row.notes,row.alternative].filter(Boolean).join(' · ')));
      details.append(button('Save item',handle(()=>change(binding,copy=>{
        const edited={...row,...Object.fromEntries(Object.entries(fields).map(([k,node])=>[k,node.value]))};
        if(edited.amount!==row.amount){
          delete edited.quantity;delete edited.unit;
          const parsed=parseShoppingLines('Item',edited.amount)[0];
          if(parsed.quantity!=null){edited.quantity=parsed.quantity;edited.unit=parsed.unit;}
        }
        const index=copy.rows.findIndex(r=>r.id===row.id);
        if(copy.id.startsWith('week:')&&(row.id.startsWith('planned:')||row.id.startsWith('review:'))){
          const overrides=new Set(copy.rows[index]?.overrides||[]);
          for(const key of Object.keys(fields))if((row[key]||'')!==fields[key].value)overrides.add(key);
          if(overrides.has('amount')){overrides.add('unit');overrides.add('quantity');}
          edited.overrides=[...overrides];
        }
        const updated=shoppingRow(edited,row.id);
        if(index<0)copy.rows.push(updated);else copy.rows[index]=updated;
      }))),button('Remove item',handle(()=>change(binding,copy=>removeRows(copy,new Set([row.id]))))));
      if(row.alternative)details.append(button('Choose alternative',handle(()=>change(binding,copy=>{
        const {sourceLotId,sourceKey,lotDetails,barcode,quantity,unit,...rest}=row;
        const revised=shoppingRow({...rest,name:row.alternative,alternative:row.name,source:'Chosen alternative',amount:'',checked:false},row.id);
        const index=copy.rows.findIndex(r=>r.id===row.id);
        if(copy.id.startsWith('week:')&&(row.id.startsWith('planned:')||row.id.startsWith('review:'))){
          revised.overrides=[...new Set([...(copy.rows[index]?.overrides||[]),'name','alternative','source','amount','quantity','unit','barcode','sourceKey','sourceLotId'])];
        }
        if(index===-1)copy.rows.push(revised);else copy.rows[index]=revised;
        copy.checks=copy.checks.filter(id=>id!==row.id);
      }))));
      container.append(card);
    }
    if(!visible.length)container.append(el('p',t(rows.length?'No items match this filter.':'This list is empty.')));
  }
  function render(){
    const host=$('shopping-workbench');if(!host)return;
    const scope=getKitchenScope();
    if(scope!==currentScope){
      message=draft||manualBinding?'The kitchen changed. Review your items in the current kitchen.':message;
      chosen='';draft=null;undo=null;manualBinding=null;selected.clear();currentScope=scope;query='';filter='all';group='';sort='';
      $('shopping-name').value='';$('shopping-amount').value='';
    }
    const model=state();
    if(chosen&&!model.lists.some(l=>l.id===chosen&&!l.archived))chosen='';
    const list=shoppingList(model,currentId()),binding=capture(),rows=items();
    if(drawn&&!isCurrent(drawn)){
      selected.clear();
      if(manualBinding&&!isCurrent(manualBinding)){manualBinding=null;$('shopping-name').value='';$('shopping-amount').value='';}
    }
    drawn=binding;
    if(draft&&!isCurrent(draft.binding)){draft=null;message='The list changed. Review your items again.';}
    host.replaceChildren();renderManagement(host,model,list,binding);renderSources(host,binding);
    renderDraft(host);renderActions(host,list,binding,rows,model);renderRows(rows,binding);
    const status=el('p',t(message));status.setAttribute('role','status');host.append(status);
  }
  for(const key of ['shopping-name','shopping-amount']) $(key).oninput=()=>{manualBinding??=capture();};
  $('shopping-add-form').onsubmit=e=>{e.preventDefault();try{
    reviewRows(parseShoppingLines($('shopping-name').value,$('shopping-amount').value),manualBinding??capture());
  }catch(error){showError(error);}};
  return {render,capture,isCurrent,items,name,reviewRows};
}
