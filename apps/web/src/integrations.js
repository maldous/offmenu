import {SOURCES} from './sources.js';
import {planSummary,weekDates} from './menu-model.js';
export const CONNECTORS=SOURCES.map(s=>({...s,region:s.countries.join(', ')||'Global',detail:s.notes}));
const shoppingAmount=quantity=>{const rounded=Number(quantity.toPrecision(4));return Number.isFinite(rounded)&&rounded>0?rounded:quantity;};
// Profile imports cap each shopping check at 300 characters. Keep the full
// review separately for exact comparison at confirmation, including long IDs.
function shoppingCheckId(review){
 if(review.length<=294)return 'dated:'+review;
 let hash=0xcbf29ce484222325n;
 for(const byte of new TextEncoder().encode(review)){
  hash=BigInt.asUintN(64,(hash^BigInt(byte))*0x100000001b3n);
 }
 return 'dated-long:'+hash.toString(16);
}
export function shoppingItems(profile,recipes,inventory,products,date,usePantry=true,{datedReview=false}={}){
 if(!datedReview)return aggregateShoppingItems(profile,recipes,inventory,products,date,usePantry);
 const rows=[];
 const checked=new Set(profile.shoppingChecked||[]);
 planSummary(profile.plan||[],recipes,usePantry?inventory:[],products,weekDates(date),occurrence=>{
  const {meal,recipe,line,ingredient,required,missing}=occurrence;
  const quantity=usePantry?missing:required;
  if(quantity===0)return;
  const measured=Number.isFinite(quantity)&&quantity>0;
  const kind=!recipe?'unavailable':measured?'planned':'review';
  const name=ingredient?(measured?ingredient.ingredient:ingredient.raw||ingredient.ingredient):meal.recipeId;
  // Capture values at display time, including edits which leave the displayed amount unchanged.
  const review=JSON.stringify([kind,meal.id,meal.date,meal.recipeId,meal.servings,meal.slot,
   meal.cookBatchId,meal.memberIds,meal.adjustments,recipe?.servings,recipe?.servingsUnknown,
   recipe?.needsReview,line,ingredient,quantity,usePantry]);
  const id=shoppingCheckId(review);
  rows.push({id,name,kind,mealId:meal.id,date:meal.date,slot:meal.slot,recipeId:meal.recipeId,title:recipe?.title,
   review,checked:checked.has(id),amount:measured?shoppingAmount(quantity)+' '+ingredient.unit:
    recipe?'Review source quantity':'Recipe no longer available',
   ...(measured?{quantity,unit:ingredient.unit}:{})});
 });
 return [...rows,...(profile.shopping||[])];
}
function aggregateShoppingItems(profile,recipes,inventory,products,date,usePantry=true){const dates=weekDates(date),plan=(profile.plan||[]).filter(p=>dates.includes(p.date));const summary=planSummary(plan,recipes,usePantry?inventory:[],products,dates);const measured=(usePantry?summary.missing:summary.requirements).map(i=>({id:'planned:'+i.ingredient+'|'+i.unit,name:i.ingredient,amount:shoppingAmount(i.quantity)+' '+i.unit,quantity:i.quantity,unit:i.unit,checked:(profile.shoppingChecked||[]).includes('planned:'+i.ingredient+'|'+i.unit)}));const unknown=[...new Set(plan.flatMap(p=>(recipes.find(r=>r.id===p.recipeId)?.ingredients||[]).filter(i=>!i.optional&&(i.quantity==null||!i.unit)).map(i=>i.raw||i.ingredient)))].map(name=>({id:'review:'+name,name,amount:'Review source quantity',checked:(profile.shoppingChecked||[]).includes('review:'+name)}));return [...measured,...unknown,...(profile.shopping||[])];}
export function csv(rows){return rows.map(row=>row.map(x=>{let value=String(x??'');if(/^[=+@\-\t\r]/.test(value))value="'"+value;return '"'+value.replaceAll('"','""')+'"';}).join(',')).join('\r\n');}
export function recipeJSONLD(recipes){return {'@context':'https://schema.org','@graph':recipes.map(r=>({'@type':'Recipe','@id':r.id,name:r.title,recipeYield:r.servingsUnknown?'Unknown':r.servings+' portions',recipeIngredient:r.ingredients.map(i=>i.raw||[i.quantity,i.unit,i.ingredient].filter(x=>x!=null).join(' ')),recipeInstructions:r.instructions.map(text=>({'@type':'HowToStep',text})),isBasedOn:r.source,license:r.license,creditText:r.attribution||r.source}))};}
export function shoppingJSONLD(items){return {'@context':'https://schema.org','@type':'ItemList',name:'offmenu household shopping list',numberOfItems:items.length,itemListElement:items.map((i,index)=>({'@type':'ListItem',position:index+1,item:{'@type':'Thing',name:i.name,description:i.amount}}))};}
