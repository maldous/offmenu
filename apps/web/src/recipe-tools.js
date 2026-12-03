import {portionAmount} from './recipe-portions.js';
import {getLanguage,t} from './i18n.js';
import {composeRecipeLabel,ingredientFacts} from './recipe-label.js';
import {parseNutrientCell} from './unified-data.js';
import {recipeEdition} from './recipe-edition.js';
const field = id => document.getElementById(id);
function text(tag, value) {
  const node = document.createElement(tag);
  node.textContent = value;
  return node;
}
export function setupRecipeTools({getData,store}) {
  let recipe, key, editing = null;
  const read = () => store.read().recipeTools?.[key] || {};
  function save(patch) {
    const state = store.read();
    store.write({...state, recipeTools:{...state.recipeTools,[key]:{...read(),...patch}}});
  }
  function label() {
    const {inventory,products,profile} = getData();
    const portions = portionAmount(field('cook-servings').value);
    const facts = ingredientFacts(recipe, inventory, products, read().facts || {});
    const perServing = field('label-per-serving').checked;
    const rows = composeRecipeLabel(recipe,facts,perServing && portions>0 ? 1 : portions);
    const target = field('recipe-label');
    const country = profile.country || '';
    target.replaceChildren(text('h3',perServing?t('Nutrition per serving'):t('Whole recipe nutrition')),
      text('p',t('Portions: {count} · Locale: {locale}',{count:recipe.servingsUnknown || !(portions>0) ? t('Unavailable') : portions, locale:getLanguage()+(country?' · '+country:'')})),
      text('p',t('Estimates assume linear scaling of the listed ingredients. Optional ingredients are excluded.')));
    if (!rows.length) target.append(text('p',t('Nutrition unavailable')));
    const format = value => value.toLocaleString(getLanguage(),{maximumSignificantDigits:5});
    for (const row of rows) {
      const section = document.createElement('section');
      section.append(text('h4',row.form),text('p',(row.known ? t('Calculated subtotal')+' · '+format(row.subtotal)+' '+row.unit : t('Unavailable'))+
        ' · '+t('{known}/{total} ingredient contributions',{known:row.known,total:row.total})+(row.conflict?' · '+t('Conflicting facts'):'')));
      for (const note of row.notes) {
        const basis = note.basis;
        const ref = Number.isFinite(basis?.amount) && basis.amount>0 && basis.unit ? basis.amount+' '+basis.unit : t('Reference quantity unavailable');
        const value = note.qualifier === 'less-than' && Number.isFinite(note.limit) ? '<'+note.limit : note.value ?? t('Unavailable');
        section.append(text('p',note.ingredient+' · '+t('Structured fact')+' · '+value+' '+note.unit+' / '+ref+' · '+note.qualifier+' · '+note.source));
        if (note.reported != null) section.append(text('p',t('Reported text')+' · '+note.reported));
        if (note.sourceAmount != null) section.append(text('p',t('Reported amount')+' · '+note.sourceAmount+' '+(note.sourceUnit || '')));
      }
      const reference = (read().daily || []).find(r=>r.region===country && r.form===row.form && r.unit===row.unit);
      if (field('label-dv').checked && reference && row.known===row.total && !row.conflict) {
        section.append(text('p',format(row.subtotal/reference.amount*100)+'% · '+country+' · '+reference.source));
      }
      target.append(section);
    }
  }
  function manual() {
    const target = field('manual-facts');
    target.replaceChildren();
    const facts = read().facts || {};
    for (const [index,entries] of Object.entries(facts)) for (const [position,fact] of entries.entries()) {
      const edit = text('button',t('Edit')+' · '+recipe.ingredients[index].ingredient+' · '+fact.form);
      edit.type='button';
      edit.onclick=()=>{
        editing={index,position};
        for(const [id,value] of Object.entries({ingredient:index,form:fact.form,amount:fact.reported,unit:fact.unit,
          basis:fact.basis?.amount,'basis-unit':fact.basis?.unit,source:fact.source})) field('fact-'+id).value=value??'';
        field('fact-form').focus();
      };
      target.append(edit);
    }
  }
  field('fact-save').onclick=()=>{
    const form=field('fact-form').value.trim(),unit=field('fact-unit').value.trim(),source=field('fact-source').value.trim();
    const index=field('fact-ingredient').value, reported=field('fact-amount').value;
    if(!form||!unit||!source){field('fact-status').textContent=t('Enter the nutrient form, unit and source.');return;}
    let parsed;
    try { parsed=parseNutrientCell(reported); } catch(e){field('fact-status').textContent=e.message;return;}
    const amount=field('fact-basis').valueAsNumber,basisUnit=field('fact-basis-unit').value;
    if(field('fact-basis').value && (!(amount>0)||!basisUnit)){field('fact-status').textContent=t('Choose a positive reference quantity and unit.');return;}
    const basis=amount>0 && basisUnit?{amount,unit:basisUnit}:null;
    const facts=read().facts || {};
    if(editing) facts[editing.index].splice(editing.position,1);
    (facts[index] ||= []).push({form,unit,source,reported,basis,...parsed});
    save({facts});
    editing=null;
    field('fact-status').textContent=t('Fact saved');
    manual();label();
  };
  field('dv-save').onclick=()=>{
    const country=getData().profile.country, amount=field('dv-amount').valueAsNumber;
    const form=field('dv-form').value.trim(),unit=field('dv-unit').value.trim(),source=field('dv-source').value.trim();
    if(!country||!(amount>0)||!Number.isFinite(amount)||!form||!unit||!source){field('fact-status').textContent=t('A country, nutrient form, unit, positive daily value and source are required.');return;}
    const daily=(read().daily || []).filter(r=>r.region!==country||r.form!==form||r.unit!==unit);
    save({daily:[...daily,{region:country,form,unit,amount,source}]});label();
  };
  field('label-per-serving').onchange=field('label-dv').onchange=label;
  function substitutions() {
    const target=field('cook-substitutions');
    target.replaceChildren();
    for(const change of read().substitutions || []) target.append(text('li',
      change.original+' → '+change.replacement+' · '+change.reason+' · '+change.effect));
  }
  const suggestions = new Map([
    ['lemon juice',['lime juice','Both supply acidity.','Lime changes the citrus flavour. Adjust to taste.']],
    ['carrot',['parsnip','Both are root vegetables.','Parsnip tastes sweeter. Check tenderness while cooking.']],
    ['spinach',['kale','Both are leafy greens.','Remove tough stems and allow extra cooking time.']]
  ]);
  field('sub-suggest').onclick=()=>{
    const item=recipe.ingredients[Number(field('sub-ingredient').value)];
    const suggestion=suggestions.get(item?.ingredient);
    if(!suggestion){field('sub-status').textContent=t('No suggestion for this ingredient. Enter your own if desired.');return;}
    for(const [i,id] of ['sub-name','sub-reason','sub-effect'].entries())field(id).value=t(suggestion[i]);
    field('sub-status').textContent=t('Review the replacement, reason and effect before confirming.');
  };
  field('sub-save').onclick=()=>{
    const item=recipe.ingredients[Number(field('sub-ingredient').value)];
    const replacement=field('sub-name').value.trim(),reason=field('sub-reason').value.trim(),effect=field('sub-effect').value.trim();
    if(!item||!replacement||!reason||!effect) {field('sub-status').textContent=t('Enter a replacement, reason and effect.');return;}
    if(!confirm(t('Save this substitution as a separate cooking note? Verify package and dietary restrictions.'))) return;
    save({substitutions:[...(read().substitutions || []),{original:item.raw || item.ingredient,replacement,reason,effect}]});
    substitutions();field('sub-status').textContent=t('Saved as a note. Stock and nutrition use the original recipe.');
  };
  field('recipe-print').onclick=()=>{
    const sheet=field('print-receipt-sheet');
    sheet.replaceChildren(text('h1',field('cook-title').textContent),text('p',t('Portions')+' · '+(recipe.servingsUnknown?t('Unavailable'):field('cook-servings').value)));
    for(const [heading,id] of [['Ingredients','cook-ingredients'],['Directions','cook-steps'],['Substitutions','cook-substitutions']]){
      const items=Array.from(field(id).children,item=>text('li',item.textContent));
      if(items.length){const list=document.createElement(id==='cook-steps'?'ol':'ul');list.append(...items);sheet.append(text('h2',t(heading)),list);}
    }
    sheet.append(text('p',[recipe.source,recipe.attribution,recipe.license].filter(Boolean).join(' · ')));
    if(field('print-nutrition').checked) sheet.append(...Array.from(field('recipe-label').children,child=>child.cloneNode(true)));
    window.print();
  };
  return {
    open(selected) {
      recipe=selected;key=JSON.stringify([recipe.id,recipeEdition(recipe)]);editing=null;
      for(const id of ['fact-ingredient','sub-ingredient'])field(id).replaceChildren(...recipe.ingredients.map((item,i)=>new Option(item.raw||item.ingredient,String(i))));
      for(const id of ['fact-form','fact-amount','fact-unit','fact-source','fact-basis','sub-name','sub-reason','sub-effect','dv-amount','dv-unit','dv-form','dv-source'])field(id).value='';
      field('dv-region').textContent=getData().profile.country || t('Country unavailable');
      field('fact-status').textContent=field('sub-status').textContent='';
      manual();substitutions();label();
    },label
  };
}
