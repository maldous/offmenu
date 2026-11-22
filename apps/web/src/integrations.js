import {projectRows,shoppingList,shoppingState,weekListId} from './named-shopping.js';
import {SOURCES} from './sources.js';
import {planSummary,weekDates} from './menu-model.js';
export const CONNECTORS=SOURCES.map(s=>({...s,region:s.countries.join(', ')||'Global',detail:s.notes}));
const shoppingAmount=quantity=>{const rounded=Number(quantity.toPrecision(4));return Number.isFinite(rounded)&&rounded>0?rounded:quantity;};
export function plannedShoppingRows(profile,recipes,inventory,products,dates,usePantry=true) {
  const plan=(profile.plan||[]).filter(p=>dates.includes(p.date));
  const summary=planSummary(plan,recipes,usePantry?inventory:[],products,dates);
  const names=new Map();
  const unknown=new Map();
  for(const meal of plan){
    const recipe=recipes.find(r=>r.id===meal.recipeId);
    if(!recipe||meal.cookBatchId) continue;
    for(const item of recipe.ingredients.filter(i=>!i.optional)){
      const unmeasured=item.quantity==null||!item.unit;
      const key=unmeasured?(item.raw||item.ingredient):item.ingredient;
      const map=unmeasured?unknown:names;
      if(!map.has(key)) map.set(key,new Set());
      map.get(key).add(recipe.title);
    }
  }
  return [...(usePantry?summary.missing:summary.requirements).map(i=>({
    id:'planned:'+i.ingredient+'|'+i.unit,name:i.ingredient,amount:shoppingAmount(i.quantity)+' '+i.unit,
    quantity:i.quantity,unit:i.unit,checked:false,recipe:[...(names.get(i.ingredient)||[])].join(', '),source:'Meal plan',
  })),...Array.from(unknown,([name,titles])=>({id:'review:'+name,name,amount:'Review source quantity',checked:false,recipe:[...titles].join(', '),source:'Meal plan'}))];
}
export function shoppingItems(profile,recipes,inventory,products,date,usePantry=true,listId=weekListId(date)){
  const list=shoppingList(shoppingState(profile),listId);
  return projectRows(list,listId.startsWith('week:')?plannedShoppingRows(profile,recipes,inventory,products,weekDates(listId.slice(5)),usePantry):[]);
}
export function csv(rows){return rows.map(row=>row.map(x=>{let value=String(x??'');if(/^[=+@\-\t\r]/.test(value))value="'"+value;return '"'+value.replaceAll('"','""')+'"';}).join(',')).join('\r\n');}
export function recipeJSONLD(recipes){return {'@context':'https://schema.org','@graph':recipes.map(r=>({'@type':'Recipe','@id':r.id,name:r.title,recipeYield:r.servingsUnknown?'Unknown':r.servings+' portions',recipeIngredient:r.ingredients.map(i=>i.raw||[i.quantity,i.unit,i.ingredient].filter(x=>x!=null).join(' ')),recipeInstructions:r.instructions.map(text=>({'@type':'HowToStep',text})),isBasedOn:r.source,license:r.license,creditText:r.attribution||r.source}))};}
export function shoppingJSONLD(items){return {'@context':'https://schema.org','@type':'ItemList',name:'offmenu household shopping list',numberOfItems:items.length,itemListElement:items.map((i,index)=>({'@type':'ListItem',position:index+1,item:{'@type':'Thing',name:i.name,description:i.amount}}))};}
