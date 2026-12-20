import {localizedField,localizedRecipe,showLocalized} from './content-locale.js';
import {t,renderedLanguage,setLocalizedText,getLanguage} from './i18n.js';
import {duplicatePersonalRecipe,matchRecipeStock,personallyReviewedRecipe,recipeJSONLD} from './recipe-library-model.js';
import {createRecipeDiscovery,recipeDiscoveryView} from './recipe-discovery-client.js';
const $=id=>document.getElementById(id),el=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;if(renderedLanguage(text))n.lang=renderedLanguage(text);n.dir='auto';return n;};
export function setupRecipeLibrary({actor=()=>null,inventory,saveRecipe,download,today=()=>new Date().toISOString().slice(0,10)}){
 let manifest,library=[],review,loaded=false,nextCursor=null,query='',generation=0,controller,timer;
 const discovery=createRecipeDiscovery(),records=new Map();
 // A result button belongs to the request that drew it and its exact record.
 function isCurrent(result){
  return loaded && result && result.generation===generation && records.get(result.record.id)===result.record;
 }
 function beginBrowse(){
  generation++;
  controller?.abort();
  review=undefined;
  const dialog=$('world-recipe-dialog');
  if(dialog.open)dialog.close();
  for(const field of ['title','source','steps','edits','review-status']){
   $('world-recipe-'+field).replaceChildren();
  }
  $('world-recipe-confirm').checked=false;
  $('world-recipe-yield').value='';
  return generation;
 }
 async function load(more=false){
  clearTimeout(timer);const requested=$('world-recipe-query').value.trim();
  if(more&&(!loaded||!nextCursor||requested!==query))return;
  const ticket=beginBrowse();controller=new AbortController();
  const cursor=more?nextCursor:'';
  if(!more){query=requested;loaded=false;library=[];records.clear();nextCursor=null;$('world-recipe-results').replaceChildren();}
  setLocalizedText($('world-recipe-status'),'Searching shared recipes…');
  try{
   const page=await discovery.search({query:requested,cursor,signal:controller.signal});
   if(ticket!==generation)return;
   if(!manifest){
    manifest=page.document;const all=el('option',t('All languages'));all.value='';$('world-recipe-language').replaceChildren(all);
    for(const language of manifest.library.languages){const option=el('option',new Intl.DisplayNames([getLanguage()],{type:'language'}).of(language));option.value=language;$('world-recipe-language').append(option);}
   }
   if(page.records.some(r=>records.has(r.id)))throw Error(t('Recipe page repeats an earlier result'));
   // Keep every validated incoming record; evict only older list/cache rows.
   const evicted=library.splice(0,Math.max(0,library.length+page.records.length-200));
   for(const r of evicted)records.delete(r.id);
   for(const r of page.records){records.set(r.id,r);library.push(recipeDiscoveryView(r));}
   nextCursor=page.nextCursor;loaded=true;draw();
  }catch(e){if(ticket===generation){if(loaded)draw();setLocalizedText($('world-recipe-status'),t('Shared recipe search failed. {reason}',{reason:e.message}));}}
 }
 function schedule(){beginBrowse();loaded=false;$('world-recipe-results').replaceChildren();setLocalizedText($('world-recipe-status'),'Searching shared recipes…');clearTimeout(timer);timer=setTimeout(()=>load(),300);}
 function open(result){
  if(!isCurrent(result))return;
  const selected=result.record;
  try{const d=selected.data;const view=localizedRecipe(selected);showLocalized($('world-recipe-title'),view.title);$('world-recipe-source').replaceChildren();const a=el('a',t('Original source'));a.href=selected.provenance.url;a.target='_blank';a.rel='noopener noreferrer';$('world-recipe-source').append(a,document.createTextNode(t(' · '+selected.provenance.attribution+' · '+selected.provenance.license)));$('world-recipe-steps').replaceChildren(...view.directions.value.map((s,index)=>{const item=el('li','');showLocalized(item,view.directions.items?.[index]||{...view.directions,value:s});return item;}));$('world-recipe-yield').value=d.yield?.value||'';$('world-recipe-confirm').checked=false;$('world-recipe-edits').replaceChildren();for(const [index,item] of d.ingredients.entries()){const row=el('div','');row.className='recipe-review-line';const statement=el('p','');showLocalized(statement,view.ingredients[index].originalText.value?view.ingredients[index].originalText:view.ingredients[index].name);row.append(statement);if(item.scaling&&item.scaling!=='linear')row.append(el('p',t('Source scaling: {rule}. Your personal recipe uses linear quantities.',{rule:t(item.scaling)})));const name=el('input','');name.value=item.ingredientId||item.name;name.setAttribute('aria-label',t('Ingredient in my kitchen'));name.dataset.field='name';const amount=el('input','');amount.type='number';amount.min='0.000001';amount.step='any';amount.value=item.amount??'';amount.dataset.field='amount';amount.setAttribute('aria-label',t('Reviewed quantity'));const unit=el('select','');unit.dataset.field='unit';unit.setAttribute('aria-label',t('Reviewed unit'));for(const [value,label]of [['','Choose unit'],['g','g'],['ml','ml'],['count','count']]){const o=el('option',t(label));o.value=value;unit.append(o);}unit.value=item.unit||'';const optional=el('input','');optional.type='checkbox';optional.checked=item.optional;optional.dataset.field='optional';const label=el('label',t('Optional'));label.prepend(optional);row.append(name,amount,unit,label);$('world-recipe-edits').append(row);}setLocalizedText($('world-recipe-review-status'),d.sourcePublisher==='smithsonian-archive'?t('Historical OCR candidate: the ingredient list is incomplete. Read the source text; pantry matching and personal recipe saving are disabled until complete transcription.'):d.historical?t('Historical source; measurements and text may require correction.'):d.limitations);$('world-recipe-dialog').showModal();review={...result,actor:actor()};}catch(e){setLocalizedText($('world-recipe-status'),e.message);}}
 function draw(){if(!loaded)return;const language=$('world-recipe-language').value,pantry=$('world-recipe-pantry').checked,stock=inventory();let matches=library.filter(r=>(!language||r.languages.includes(language))).map(r=>({...r,match:matchRecipeStock(r,stock,{today:today()})}));if(pantry)matches=matches.filter(r=>r.match.presence>0);matches.sort((a,b)=>Number(b.match.quantitiesAvailable)-Number(a.match.quantitiesAvailable)||b.match.coverage-a.match.coverage||a.name.localeCompare(b.name));setLocalizedText($('world-recipe-status'),"{v0} shown from {v1} loaded search results · {v2} published recipes, including OCR candidates. Continue browsing for later results; this list keeps the latest 200. Language and pantry filters apply to loaded results. Pantry matches are hints needing review; quantities compare the source batch.",{v0:matches.length.toLocaleString(getLanguage()),v1:library.length.toLocaleString(getLanguage()),v2:manifest.records.toLocaleString(getLanguage())});const target=$('world-recipe-results');target.replaceChildren();for(const recipe of matches){const box=el('article','');const title=el('h3','');showLocalized(title,localizedField(recipe));box.append(title,el('p',recipe.languages.join(', ')+' · '+recipe.publisher+(recipe.historical?' · historical':'')),el('p',(recipe.match.incomplete?'Historical OCR ingredient list needs transcription':recipe.match.presence+'/'+recipe.match.required+' ingredients in your kitchen')+(recipe.match.quantitiesAvailable?' · source quantities available':recipe.match.unknown.length?' · '+recipe.match.unknown.length+' quantities need measurement':' · additional measured ingredients needed')));box.append(el('p',localizedRecipe(recipe).ingredients.map(i=>i.name.value).join('; ')));const button=el('button',t('Read recipe & review quantities'));const result={generation,record:records.get(recipe.id)};button.onclick=()=>open(result);box.append(button);target.append(box);}if(nextCursor){const button=el('button',t('Show next recipes'));button.onclick=()=>load(true);target.append(button);}}
 $('world-recipe-load').onclick=()=>load();$('world-recipe-query').oninput=schedule;$('world-recipe-language').onchange=draw;const menuSearch=$('menu-search');menuSearch?.addEventListener('input',()=>{$('world-recipe-query').value=menuSearch.value;schedule();});$('world-recipe-pantry').onchange=draw;$('world-recipe-close').onclick=()=>$('world-recipe-dialog').close();$('world-recipe-save').onclick=()=>{if(!isCurrent(review)||review.actor!==actor())return;try{const ingredients=[...$('world-recipe-edits').children].map(row=>({name:row.querySelector('[data-field=name]').value,amount:row.querySelector('[data-field=amount]').value===''?null:Number(row.querySelector('[data-field=amount]').value),unit:row.querySelector('[data-field=unit]').value||null,optional:row.querySelector('[data-field=optional]').checked}));const recipe=personallyReviewedRecipe(review.record,{servings:Number($('world-recipe-yield').value),ingredients,confirmed:$('world-recipe-confirm').checked});saveRecipe(recipe);setLocalizedText($('world-recipe-review-status'),'Your reviewed recipe is saved in this kitchen.');}catch(e){setLocalizedText($('world-recipe-review-status'),e.message);}};
 $('world-recipe-jsonld').onclick=()=>isCurrent(review)&&download('offmenu-recipe.jsonld',JSON.stringify(recipeJSONLD(review.record),null,2),'application/ld+json');
 return {reportContext(){
  if(!isCurrent(review))return {};
  const selected=review.record;
  return {resourceId:selected.id,sourceId:selected.provenance.sourceId,sourceVersion:String(selected.provenance.sourceDate||manifest?.releaseId||''),observed:selected.data.title||selected.data.name||''};
 },refresh:draw};
}

export function appendPersonalRecipeActions(card, original, save, reportError) {
 const editor = document.createElement('details');
 const summary = document.createElement('summary');
 setLocalizedText(summary, 'Edit or duplicate personal recipe');
 const label = document.createElement('label');
 setLocalizedText(label, 'Recipe name');
 const name = document.createElement('input');
 name.value = original.title;
 label.append(name);
 editor.append(summary, label);
 for (const duplicate of [false, true]) {
  const action = document.createElement('button');
  setLocalizedText(action, duplicate ? t('Save as new personal variant') : t('Save name'));
  action.onclick = () => {
   try {
    const title = name.value.trim();
    if (!title) throw Error(t('Enter a recipe name.'));
    const recipe = duplicate ? duplicatePersonalRecipe(original) : {...original};
    save({...recipe, title}, original);
   } catch (error) { reportError(error.message); }
  };
  editor.append(action);
 }
 card.append(editor);
}
