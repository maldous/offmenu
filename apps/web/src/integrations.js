import {SOURCES} from './sources.js';
import {planSummary,weekDates} from './menu-model.js';
export const CONNECTORS=SOURCES.map(s=>({...s,region:s.countries.join(', ')||'Global',detail:s.notes}));
const shoppingAmount=quantity=>{const rounded=Number(quantity.toPrecision(4));return Number.isFinite(rounded)&&rounded>0?rounded:quantity;};
export function shoppingItems(profile,recipes,inventory,products,date,usePantry=true,{labelGrossRequirements=false}={}){
  const dates=weekDates(date), plan=(profile.plan||[]).filter(p=>dates.includes(p.date));
  const summary=planSummary(plan,recipes,usePantry?inventory:[],products,dates);
  const measured=(usePantry?summary.missing:summary.requirements).map(i=>{
    const id='planned:'+i.ingredient+'|'+i.unit;
    const amount=shoppingAmount(i.quantity)+' '+i.unit;
    return {id,name:i.ingredient,amount:labelGrossRequirements&&!usePantry?amount+' (gross recipe requirement)':amount,
      quantity:i.quantity,unit:i.unit,checked:(profile.shoppingChecked||[]).includes(id)};
  });
  const unknown=[...new Set(plan.flatMap(p=>(recipes.find(r=>r.id===p.recipeId)?.ingredients||[]).filter(i=>!i.optional&&(i.quantity==null||!i.unit)).map(i=>i.raw||i.ingredient)))].map(name=>({id:'review:'+name,name,amount:'Review source quantity',checked:(profile.shoppingChecked||[]).includes('review:'+name)}));return [...measured,...unknown,...(profile.shopping||[])];}
export function csv(rows){return rows.map(row=>row.map(x=>{let value=String(x??'');if(/^[=+@\-\t\r]/.test(value))value="'"+value;return '"'+value.replaceAll('"','""')+'"';}).join(',')).join('\r\n');}
export function recipeJSONLD(recipes){return {'@context':'https://schema.org','@graph':recipes.map(r=>({'@type':'Recipe','@id':r.id,name:r.title,recipeYield:r.servingsUnknown?'Unknown':r.servings+' portions',recipeIngredient:r.ingredients.map(i=>i.raw||[i.quantity,i.unit,i.ingredient].filter(x=>x!=null).join(' ')),recipeInstructions:r.instructions.map(text=>({'@type':'HowToStep',text})),isBasedOn:r.source,license:r.license,creditText:r.attribution||r.source}))};}
export function shoppingJSONLD(items){return {'@context':'https://schema.org','@type':'ItemList',name:'offmenu household shopping list',numberOfItems:items.length,itemListElement:items.map((i,index)=>({'@type':'ListItem',position:index+1,item:{'@type':'Thing',name:i.name,description:i.amount}}))};}
