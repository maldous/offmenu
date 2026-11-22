import {loadPriceObservations,renderSavedPriceObservations} from './saved-price-observations.js';
import {renderWasteInsight} from './integration-owner03.mjs';
import {t,renderedLanguage,setLocalizedText,apiError,getLanguage} from './i18n.js';
import {NUTRIENTS} from './menu-model.js';
import {recipeIntakeSnapshot,intakeSummary,rangeDates,milestones} from './insights-model.js';
import {shoppingItems,csv,recipeJSONLD,shoppingJSONLD} from './integrations.js';
const $=id=>document.getElementById(id),pretty=value=>Number(value.toPrecision(4)).toLocaleString(getLanguage());
const text=(tag,content,className)=>{const el=document.createElement(tag);el.textContent=content;if(renderedLanguage(content))el.lang=renderedLanguage(content);el.dir='auto';if(className)el.className=className;return el;};
export function setupInsights({getData,persist,download,today,getIdentity=()=>null,request=fetch}){
let editingLog=null;
const data=()=>getData(),scopeName=id=>id===''?'Unassigned household':id==='all'?'All recorded meals':data().profile.members?.find(m=>m.id===id)?.name||'Archived member';
function memberOptions(id,all=false){const select=$(id),old=select.value;select.replaceChildren();if(all){const option=text('option',t('All recorded meals'));option.value='all';select.append(option);}const unassigned=text('option',t('Unassigned household'));unassigned.value='';select.append(unassigned);for(const member of data().profile.members||[]){const option=text('option',member.name);option.value=member.id;select.append(option);}for(const key of new Set((data().profile.history||[]).map(m=>m.memberId).filter(Boolean))){if(!(data().profile.members||[]).some(m=>m.id===key)){const option=text('option',t('Archived member'));option.value=key;select.append(option);}}if([...select.options].some(o=>o.value===old))select.value=old;else if(all)select.value='all';}
for(const [key,name,unit]of NUTRIENTS){const option=text('option',name+' ('+unit+')');option.value=key;$('trend-nutrient').append(option);const label=text('label',t("{v0} ({v1}, consumed total)", {v0:(name),v1:(unit)}));label.htmlFor='log-'+key;const input=document.createElement('input');input.id='log-'+key;input.type='number';input.min='0';input.step='any';const wrap=document.createElement('div');wrap.append(label,input);$('manual-nutrients').append(wrap);}
$('trend-nutrient').value='sodium_mg_100g';$('history-end').value=today();$('log-date').value=today();
function render(){memberOptions('history-member',true);memberOptions('log-member');memberOptions('goal-member');const {profile,inventory}=data(),dates=rangeDates($('history-end').value||today(),Number($('history-range').value)),scope=$('history-member').value,summary=intakeSummary(profile.history||[],dates,scope);$('insight-kpis').replaceChildren();for(const [name,value,note]of [['Logged meals',summary.meals.length,'Consumption records, not plans'],['Days with records',summary.loggedDays+'/'+dates.length,'Unlogged days are unknown'],['Different dishes',summary.variety,'Variety within this period'],['Planned meals',(profile.plan||[]).filter(p=>dates.includes(p.date)).length,'Separate from consumption']]){const box=document.createElement('div');box.className='stat-widget';box.append(text('strong',value),text('span',name),text('small',note));$('insight-kpis').append(box);}
$('intake-nutrients').replaceChildren();for(const [key,name,unit]of NUTRIENTS){const n=summary.totals[key],box=document.createElement('div');box.className='stat-widget';box.append(text('strong',n.known?pretty(n.value)+' '+unit:'—'),text('span',name),text('small',t("{v0}/{v1} ingredient entries · {v2}", {v0:(n.known),v1:(n.total),v2:(n.known<n.total?'partial estimate':'logged estimate')})));$('intake-nutrients').append(box);}
const key=$('trend-nutrient').value,[,name,unit]=NUTRIENTS.find(n=>n[0]===key),scopeGoal=(profile.goals||[]).find(g=>g.memberId===scope&&g.key===key),goal=scope==='all'?null:scopeGoal;const max=Math.max(1,goal?.value||0,...summary.days.map(d=>d.totals[key].value));setLocalizedText($('trend-heading'),"{v0} by day · {v1}",{v0:(name),v1:(unit)});$('intake-chart').replaceChildren();for(const day of summary.days){const n=day.totals[key],row=document.createElement('div');row.className='chart-row';const label=text('span',day.date.slice(5)),track=document.createElement('div');track.className='chart-track';const bar=document.createElement('i');bar.style.width=n.known?Math.max(1,n.value/max*100)+'%':'0';track.append(bar);if(goal){const marker=document.createElement('b');marker.className='goal-marker';marker.style.left=Math.min(100,goal.value/max*100)+'%';track.append(marker);}row.append(label,track,text('strong',n.known?pretty(n.value)+(n.known<n.total?' *':''):'—'));row.setAttribute('aria-label',t(day.date+': '+(n.known?pretty(n.value)+' '+unit+(n.known<n.total?', partial':''):day.meals?'nutrient data unavailable':'no meals logged')));$('intake-chart').append(row);}
setLocalizedText($('trend-note'),"Blank = unknown; * = partial. Sodium uses label data when available, otherwise salt × 400 mg/g. {v0}",{v0:(goal?'Line: your daily '+goal.mode+' of '+goal.value+' '+unit+'.':'Choose a person to compare a daily goal.')});
$('goal-progress').replaceChildren();const last=intakeSummary(profile.history||[],[$('history-end').value||today()],scope);for(const g of (profile.goals||[]).filter(g=>g.memberId===scope)){const [,label,unit]=NUTRIENTS.find(n=>n[0]===g.key),n=last.totals[g.key],box=document.createElement('article');box.append(text('strong',t("{v0} · daily {v1} {v2} {v3}", {v0:(t(label)),v1:(g.mode),v2:(g.value),v3:(unit)})),text('p',n.known?t("{v0} {v1} recorded · {v2}% of {v3}{v4}", {v0:(pretty(n.value)),v1:(unit),v2:(Math.round(n.value/g.value*100)),v3:(g.mode),v4:(n.known<n.total?' · incomplete nutrient data':'')}):t('No nutrient data for selected day')));const remove=text('button',t('Remove goal'),'outline');remove.onclick=()=>{profile.goals=profile.goals.filter(x=>x!==g);persist();render();};box.append(remove);$('goal-progress').append(box);}if(!$('goal-progress').children.length)$('goal-progress').append(text('p',t('Set your own daily goals for a person or for unassigned household records. All-record totals do not combine personal goals.')));
$('food-history').replaceChildren();for(const meal of [...summary.meals].sort((a,b)=>b.date.localeCompare(a.date)||b.createdAt.localeCompare(a.createdAt))){const card=document.createElement('article');card.append(text('h3',meal.title),text('p',meal.date+' · '+meal.slot+' · '+scopeName(meal.memberId)+' · '+(meal.intakeKnown===false?'intake amount unknown':meal.servings+' consumed portions')+(meal.completion!=null?' · '+meal.completion+'% eaten of '+meal.servedPortions+' served':'')+(meal.leftovers&&meal.leftovers!=='unspecified'?' · remainder '+meal.leftovers:'')),text('small',t("{v0} · snapshots retained at logging time", {v0:(meal.source)})));const details=document.createElement('details');details.append(text('summary',t('Meal nutrients & notes')));for(const [key,label,unit]of NUTRIENTS){const n=meal.totals[key];details.append(text('p',label+': '+(n?.known?pretty(n.value)+' '+unit+(n.known<n.total?' (partial)':''):'unknown')));}if(meal.note)details.append(text('p',meal.note));const remove=text('button',t('Delete log'),'outline');remove.onclick=()=>{profile.history=profile.history.filter(m=>m.id!==meal.id);persist();render();};card.append(details,remove);$('food-history').append(card);}if(!summary.meals.length)$('food-history').append(text('p',t('Your food journal starts with the next meal. Log a recipe or enter totals from a label.')));
const completed=summary.meals.filter(m=>m.completion!=null);$('completion-kpis').replaceChildren();const waste=(profile.waste||[]).filter(w=>dates.includes(w.finishedAt.slice(0,10)));for(const [label,value]of [['Meals with completion',completed.length],['Average recorded completion',completed.length?Math.round(completed.reduce((a,m)=>a+m.completion,0)/completed.length)+'%':'—'],['Remainder saved',summary.meals.filter(m=>m.leftovers==='saved').length],['Household cleanup receipts',waste.length]]){const box=document.createElement('div');box.className='stat-widget';box.append(text('strong',value),text('span',label));$('completion-kpis').append(box);}renderWasteInsight($('completion-kpis'),data(),dates);$('completion-chart').replaceChildren();for(const meal of completed.slice(-30)){const row=document.createElement('div');row.className='chart-row';const track=document.createElement('div');track.className='chart-track';const bar=document.createElement('i');bar.style.width=meal.completion+'%';track.append(bar);row.append(text('span',meal.date.slice(5)),track,text('strong',meal.completion+'%'));row.setAttribute('aria-label',t("{v0} {v1}: {v2}% eaten", {v0:(meal.date),v1:(meal.title),v2:(meal.completion)}));row.title=t(meal.title+' · '+scopeName(meal.memberId));$('completion-chart').append(row);}if(!completed.length)$('completion-chart').append(text('p',t('Enter optional completion after a meal to start this view.')));
renderPrivateCabinet($('trophy-cabinet'),milestones(profile,inventory));renderShopping();}
function openLog(recipeId='',planEntry=null){editingLog=planEntry;memberOptions('log-member');$('log-recipe').replaceChildren();const manual=text('option',t('Custom meal / food label'));manual.value='';$('log-recipe').append(manual);for(const recipe of data().recipes){const option=text('option',recipe.title);option.value=recipe.id;$('log-recipe').append(option);}$('log-recipe').value=recipeId;$('log-date').value=planEntry?.date||today();$('log-slot').value=planEntry?.slot||'Dinner';$('log-portions').value=planEntry?.servings||1;$('log-member').value=planEntry?.memberIds?.length===1?planEntry.memberIds[0]:'';$('log-title').value='';$('log-note').value='';$('log-completion').value='';$('log-leftovers').value='unspecified';for(const [key]of NUTRIENTS)$('log-'+key).value='';setLocalizedText($('log-notice'),'');toggleManual();$('log-dialog').showModal();}
function toggleManual(){const manual=!$('log-recipe').value;$('manual-log-fields').hidden=!manual;$('log-title').required=manual;}
$('log-recipe').onchange=toggleManual;$('log-meal').onclick=()=>openLog();$('log-form').onsubmit=e=>{e.preventDefault();try{const {profile,recipes,inventory,products}=data();const completion=$('log-completion').value===''?null:Number($('log-completion').value);if(completion!=null&&(!Number.isFinite(completion)||completion<0||completion>100))throw Error(t('Completion must be between 0 and 100%.'));const common={date:$('log-date').value,slot:$('log-slot').value,servings:Number($('log-portions').value),memberId:$('log-member').value,note:$('log-note').value.trim()};if(!common.date||!Number.isFinite(common.servings)||common.servings<=0)throw Error(t('Enter a date and positive consumed portions.'));let meal;const recipe=recipes.find(r=>r.id===$('log-recipe').value);if(recipe){if((profile.batches||[]).some(b=>!b.undone&&b.recipeId===recipe.id&&b.remaining>0))throw Error(t('This recipe has a cooked batch. Use Kitchen → Serve / after meal to keep stock and intake linked.'));meal=recipeIntakeSnapshot({...common,completion,recipe,inventory,products});if(editingLog?.adjustments?.length){meal.note+=' · Planned changes: '+editingLog.adjustments.join('; ')+'. Nutrients use the original recipe; review actual meal totals.';}}else{const totals={};for(const [key]of NUTRIENTS){const input=$('log-'+key),known=input.value!=='';totals[key]={value:known?Number(input.value):0,known:known?1:0,total:1};}meal={...common,id:crypto.randomUUID(),title:$('log-title').value.trim(),recipeId:'',createdAt:new Date().toISOString(),source:'User-entered consumed totals',totals,unresolved:0};}meal.servedPortions=common.servings;meal.completion=completion;meal.leftovers=$('log-leftovers').value;profile.history||=[];profile.history.push(meal);persist();$('log-dialog').close();render();}catch(error){setLocalizedText($('log-notice'),error.message);}};
$('history-member').value='all';
for(const id of ['history-end','history-range','history-member','trend-nutrient'])$(id).onchange=render;
for(const [key,name,unit]of NUTRIENTS){const option=text('option',name+' ('+unit+')');option.value=key;$('goal-nutrient').append(option);}
$('goal-form').onsubmit=e=>{e.preventDefault();const {profile}=data(),goal={memberId:$('goal-member').value,key:$('goal-nutrient').value,value:Number($('goal-value').value),mode:$('goal-mode').value};if(!Number.isFinite(goal.value)||goal.value<=0)return;const member=(profile.members||[]).find(m=>m.id===goal.memberId);if(member&&(member.age==null||member.age<18)&&goal.key==='energy-kcal_100g'&&goal.mode==='ceiling'){setLocalizedText(document.getElementById('goal-progress'),'Energy ceilings are available only for recorded adult profiles.');return;}profile.goals=(profile.goals||[]).filter(g=>g.memberId!==goal.memberId||g.key!==goal.key);profile.goals.push(goal);persist();$('history-member').value=goal.memberId;$('trend-nutrient').value=goal.key;render();};
function items(){const {profile,recipes,inventory,products,date,usePantry}=data();return shoppingItems(profile,recipes,inventory,products,date,usePantry);}
const shoppingStatusFilter=$('shopping-status-filter');
let shoppingFilterIdentity=getIdentity(),shoppingRenderRevision=0;
function renderShopping(){
 const identity=getIdentity(),revision=++shoppingRenderRevision;
 if(identity!==shoppingFilterIdentity){shoppingFilterIdentity=identity;shoppingStatusFilter.value='all';}
 const status=shoppingStatusFilter.value;
 const {profile,date,usePantry}=data(),all=items(),list=$('shopping-checklist');
 const visible=status==='collected'?all.filter(item=>item.checked):status==='uncollected'?all.filter(item=>!item.checked):all;
 list.replaceChildren();
 for(const [index,item] of visible.entries()){
  const row=document.createElement('label');row.className='shopping-check';
  const manual=(profile.shopping||[]).find(i=>i.id===item.id);
  let expectedChecked=item.checked;
  const isCurrent=()=>{
   const current=data();
   if(revision!==shoppingRenderRevision||identity!==getIdentity()||profile!==current.profile||date!==current.date||usePantry!==current.usePantry)return false;
   if(manual)return (profile.shopping||[]).find(i=>i.id===item.id)===manual;
   const live=items().find(i=>i.id===item.id);
   return !!live&&live.name===item.name&&live.amount===item.amount&&live.quantity===item.quantity&&live.unit===item.unit&&live.checked===expectedChecked;
  };
  const check=document.createElement('input');check.type='checkbox';check.checked=item.checked;
  check.onchange=()=>{
   if(!isCurrent())return;
   const focused=document.activeElement===check;
   if(manual)manual.checked=check.checked;else profile.shoppingChecked=[...(profile.shoppingChecked||[]).filter(x=>x!==item.id),...(check.checked?[item.id]:[])];
   persist();
   expectedChecked=check.checked;
   if(status==='collected'||status==='uncollected'){renderShopping();if(focused)shoppingStatusFilter.focus();}
  };
  const amount=text('strong',item.amount);
  row.append(check,text('span',item.name),amount);list.append(row);
  if(manual){
   const remove=text('button',t("Remove {v0}", {v0:(item.name)}),'text-button');
   if(amount.textContent.trim()){
    amount.id='offmenu-shopping-remove-amount-'+revision+'-'+index;
    remove.setAttribute('aria-describedby',amount.id);
   }
   remove.onclick=()=>{if(!isCurrent())return;profile.shopping=profile.shopping.filter(i=>i.id!==item.id);persist();renderShopping();};
   list.append(remove);
  }
 }
 if(!all.length)list.append(text('p',t('Plan a meal in My week, or add a shopping item below.')));
 else if(!visible.length)list.append(text('p',status==='collected'?t('No collected shopping items.'):t('No uncollected shopping items.')));
}
shoppingStatusFilter.onchange=()=>renderShopping();
$('shopping-add-form').onsubmit=e=>{e.preventDefault();const field=$('shopping-name'),name=field.value.trim();if(!name){field.value='';field.focus();field.reportValidity();return;}const {profile}=data();profile.shopping||=[];profile.shopping.push({id:crypto.randomUUID(),name,amount:$('shopping-amount').value.trim(),checked:false});persist();field.value='';$('shopping-amount').value='';renderShopping();};
$('shopping-csv').onclick=()=>download('offmenu-shopping.csv',csv([['Ingredient','Amount','Collected'],...items().map(i=>[i.name,i.amount,i.checked?'Yes':'No'])]),'text/csv;charset=utf-8');$('shopping-jsonld').onclick=()=>download('offmenu-shopping.jsonld',JSON.stringify(shoppingJSONLD(items()),null,2),'application/ld+json');$('recipe-jsonld').onclick=()=>download('offmenu-recipes.jsonld',JSON.stringify(recipeJSONLD(data().recipes),null,2),'application/ld+json');
$('history-csv').onclick=()=>{const {profile}=data();download('offmenu-food-history.csv',csv([['Date','Meal','Person','Dish','Portions','Source',...NUTRIENTS.flatMap(([,name,unit])=>[name+' '+unit,'Coverage'])],...(profile.history||[]).map(m=>[m.date,m.slot,scopeName(m.memberId),m.title,m.servings,m.source,...NUTRIENTS.flatMap(([key])=>[m.totals[key]?.known?m.totals[key].value:'',m.totals[key]?m.totals[key].known+'/'+m.totals[key].total:'0/1'])])]),'text/csv;charset=utf-8');};
const shoppingText=()=>'offmenu shopping list\n'+items().filter(i=>!i.checked).map(i=>i.name+' — '+i.amount).join('\n');
let shoppingAction=0;
$('share-shopping').hidden=typeof navigator.share!=='function';
$('share-shopping').onclick=async()=>{
 const action=++shoppingAction;
 try{await navigator.share({title:'offmenu shopping list',text:shoppingText()});}
 catch(error){if(action===shoppingAction&&error.name!=='AbortError')setLocalizedText($('integration-notice'),'Sharing unavailable. Download the list instead.');}
};
$('copy-shopping').hidden=typeof navigator.clipboard?.writeText!=='function';
$('copy-shopping').onclick=async()=>{
 const action=++shoppingAction;
 try{
  await navigator.clipboard.writeText(shoppingText());
  if(action===shoppingAction)setLocalizedText($('integration-notice'),'Shopping list copied. Paste it into your preferred app.');
 }catch{if(action===shoppingAction)setLocalizedText($('integration-notice'),'Sharing unavailable. Download the list instead.');}
};
let priceRequest=0;
$('integration-prices').onclick=async()=>{const attempt=++priceRequest,target=$('integration-price-results');target.replaceChildren();const code=$('integration-barcode').value.trim();if(!/^\d{4,32}$/.test(code)){setLocalizedText(target,'Enter a numeric barcode.');return;}setLocalizedText(target,'Checking dated observations…');try{
 const {saved,savedError,upstreamError,upstream:v}=await loadPriceObservations({barcode:code,country:$('source-country')?.value||'',profile:data().profile,getIdentity,request});
 if(attempt!==priceRequest)return;target.replaceChildren();renderSavedPriceObservations(target,saved);
 const rows=v.items;for(const r of rows){const box=document.createElement('article');box.append(text('h3',(r.location?.osm_name||t("Shop observation #{v0}", {v0:r.location_id}))),text('strong',r.currency+' '+r.price),text('p',r.date+' · '+(r.location?.osm_display_name||r.location?.osm_address_country||'Location not supplied')),text('small',t("Open Prices · dated observation, not verified current stock{v0}", {v0:v.offmenu_stale?' · cached response':''})));target.append(box);}
 if(!saved.length&&!rows.length)target.append(text('p',t('No matching observations in the latest sample. Check the retailer directly.')));
 if(savedError)target.append(text('p',t('Some saved observations are unavailable. Retry in your current profile.')));
 if(upstreamError)target.append(text('p',t('Latest price lookup unavailable. Saved dated observations remain historical.')));
}catch(e){if(attempt===priceRequest)setLocalizedText(target,e.message);}};

function resetPrices(){priceRequest++;$('integration-price-results').replaceChildren();}
return {render,openLog,renderShopping,resetPrices};}

export function renderPrivateCabinet(cabinet,rewards){
 const make=(tag,value='')=>{const node=cabinet.ownerDocument.createElement(tag);node.textContent=value;return node;};
 const earned=rewards.filter(reward=>reward.earned);
 const available=rewards.filter(reward=>!reward.earned);
 const intro=make('p',t('These kitchen trophies stay private. They do not appear on your public profile.'));
 const group=(title,items,empty)=>{
  const heading=make('h4',title);
  if(!items.length)return [heading,make('p',empty)];
  const list=make('ul');list.className='trophy-cabinet trophy-list';
  for(const reward of items){
   const item=make('li');item.className='trophy'+(reward.earned?' earned':'');
   const icon=make('span',reward.icon);icon.className='trophy-icon';icon.setAttribute('aria-hidden','true');
   item.append(icon,make('h5',t(reward.title)),make('p',t(reward.description)),make('strong',
    reward.earned?t('✓ Achieved'):`${Math.min(reward.value,reward.target)} / ${reward.target}`));
   list.append(item);
  }
  return [heading,list];
 };
 cabinet.replaceChildren(intro,...group(t('Earned trophies'),earned,t('No trophies earned yet. Pick a milestone below to get started.')),
  ...group(t('Trophies to earn'),available,t('You have earned all the kitchen trophies shown here.')));
}
