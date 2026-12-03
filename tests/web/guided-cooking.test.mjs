import test from 'node:test';
import assert from 'node:assert/strict';
import {cookingTimers} from '../../apps/web/src/cooking-timers.js';
import {composeRecipeLabel,ingredientFacts} from '../../apps/web/src/recipe-label.js';
import {normalizeOFF,normalizeCSV,asOffNutriments} from '../../apps/web/src/unified-data.js';
import {recipeEdition,plannedRecipe} from '../../apps/web/src/recipe-edition.js';
import {planSummary} from '../../apps/web/src/menu-model.js';
import {buildDocument} from '../../apps/web/src/documents.js';

function clock() {
  let time=0, serial=0, stored=[], changes=0;
  const callbacks=[],finished=[];
  function load() {
    return cookingTimers({read:()=>structuredClone(stored),save:rows=>{stored=structuredClone(rows);},
      changed:()=>changes++,finished:timer=>finished.push(timer.name), now:()=>time,newId:()=>String(++serial),
      schedule:callback=>{callbacks.push(callback);return callbacks.length;},unschedule(){}});
  }
  return {load,callbacks,finished,rows:()=>structuredClone(stored), changes:()=>changes, advance:ms=>{time+=ms;}};
}

test('bounds, invalid replacement, superseded callback, and repeated stop/finish',()=>{
  const c=clock(), timers=c.load();
  assert.ok(timers.start('Sauce',1));
  const original=c.rows()[0];
  for(const minutes of [NaN,0,0.5,241,Infinity]) assert.equal(timers.start('Sauce',minutes,original.id),false);
  assert.deepEqual(c.rows(),[original]);
  assert.ok(timers.start('Sauce',240,original.id));
  const replacement=c.rows()[0];
  c.advance(60000);
  c.callbacks[0]();
  assert.deepEqual(c.rows(),[replacement]);
  timers.change(original.id,'stop');
  assert.deepEqual(c.rows(),[replacement]);
  c.advance(239*60000);
  c.callbacks[1]();c.callbacks[1]();
  assert.deepEqual(c.finished,['Sauce']);
  timers.change(replacement.id,'stop');
  const updates=c.changes();
  timers.change(replacement.id,'stop');c.callbacks[1]();
  assert.equal(c.changes(),updates);assert.deepEqual(c.rows(),[]);
});

test('two named timers restore deadlines after suspension and paused time survives reload',()=>{
  const c=clock(), timers=c.load();
  timers.start('Rice',1);timers.start('Stew',2);
  c.advance(30000);timers.change('2','pause');
  c.advance(60000);
  const resumed=c.load();resumed.restore();
  assert.deepEqual(c.finished,['Rice']);
  assert.equal(c.rows()[1].remaining,90000);
  resumed.change('2','resume');assert.equal(c.rows()[1].deadline,180000);
  c.advance(90000);c.callbacks.at(-1)();assert.deepEqual(c.finished,['Rice','Stew']);
});

const source={id:'fixture',name:'Fixture',license:'Synthetic'};
const recipe={id:'r',source:'fixture',version:'2026-a',license:'Synthetic',title:'Partial recipe',instructions:['Stir.'],servings:2,
  ingredients:[{ingredient:'beans',quantity:50,unit:'g'},{ingredient:'spice',quantity:null,unit:null,raw:'a pinch to taste'}]};
test('missing OFF or CSV denominator preserves the source value without a per-100 claim',()=>{
  const profile=basis=>normalizeOFF({code:'12',nutriments:{proteins_100g:0},nutrition_data_per:basis},source)[1];
  assert.equal(asOffNutriments(profile('100g'),'g').proteins_100g,0);
  for(const basis of [undefined,'serving','100ml'])assert.throws(()=>asOffNutriments(profile(basis),'g'));
  const csv=normalizeCSV('item,Mg\nbeans,12',source,{name:'item',sodium:'Mg'})[1];
  assert.equal(csv.data.nutrients.sodium.reportedText,'12');assert.equal(csv.data.basis.amount,null);
  assert.throws(()=>asOffNutriments(csv,'g'));
});
test('form, zero, unavailable, conflict and detection limit survive partial-recipe calculation',()=>{
  const base={unit:'mg',qualifier:'measured',basis:{amount:25,unit:'g'},source:'Fixture'};
  const facts=[[{...base,form:'Iron',value:0},{...base,form:'Folate DFE',value:4},
    {...base,form:'Folic acid',value:4,basis:null},
    {...base,form:'Zinc',value:null,qualifier:'less-than',limit:0.1,reported:'<0.1'},
    {...base,form:'Salt',value:1},{...base,form:'Salt',value:2}],[]];
  const rows=composeRecipeLabel(recipe,facts,1);
  assert.deepEqual(rows.map(r=>[r.form,r.subtotal,r.known,r.total]),[
    ['Iron',0,1,2],['Folate DFE',4,1,2],['Folic acid',null,0,2],['Zinc',null,0,2],['Salt',null,0,2]]);
  assert.equal(rows[3].notes[0].reported,'<0.1');assert.equal(rows[4].conflict,true);
  assert.equal(composeRecipeLabel({...recipe,servingsUnknown:true},facts,1)[1].subtotal,null);
  const profile={id:'profile-a',basis:base.basis,nutrients:{iron:{unit:'mg',value:0,sourceName:'Iron, total',basis:null}}};
  const imported=ingredientFacts(recipe,[{ingredient:'beans',barcode:'A',unit:'g',quantity:10}],{A:{nutritionProvenance:{nutrientProfile:profile}}},{});
  assert.equal(imported[0][0].form,'Iron, total');assert.equal(composeRecipeLabel(recipe,imported,2)[0].subtotal,null);
});

test('private plan binds an edition; missing recipe remains unavailable in printed totals',()=>{
  const date='2026-11-22', entry={id:'p',date,recipeId:'r',recipeEdition:recipeEdition(recipe),slot:'Dinner',servings:2};
  const other={...recipe,version:'2026-b'};
  assert.equal(plannedRecipe([other,recipe],entry),recipe);
  assert.equal(plannedRecipe([other],entry),undefined);
  const summary=planSummary([entry],[other],[],{},[date]);
  assert.equal(summary.meals,1);assert.equal(summary.unresolved,1);assert.equal(summary.totals.fat_100g.known,0);
  const doc=buildDocument('menus',{inventory:[],profile:{plan:[entry]},recipes:[other],products:{},date,usePantry:true});
  assert.match(doc.body,/Unavailable/);assert.doesNotMatch(doc.body,/Partial recipe/);
  const excluded=buildDocument('menus',{inventory:[],profile:{plan:[entry]},recipes:[other],products:{},date,usePantry:true,includeNutrition:false});
  assert.doesNotMatch(excluded.body,/Planned food totals/);
});

test('fractional imports keep original wording and scale only compatible dimensions',async()=>{
  const {validateRecipes}=await import('../../apps/web/src/model.js');
  const {portionAmount}=await import('../../apps/web/src/recipe-portions.js');
  const [converted]=validateRecipes([{...recipe,servings:'1 1/2',ingredients:[{ingredient:'beans',quantity:'1/2',unit:'lb'}]}]);
  assert.equal(converted.servings,1.5);
  assert.equal(converted.ingredients[0].unit,'g');
  assert.equal(converted.ingredients[0].quantity,226.796185);
  assert.equal(converted.ingredients[0].raw,'1/2 lb beans');
  assert.equal(portionAmount('2 1/4'),2.25);
  assert.equal(portionAmount('1/0'),null);
  assert.throws(()=>validateRecipes([{...recipe,ingredients:[{ingredient:'beans',quantity:'1/2',unit:'handful'}]}]));
});

test('package facts retain a missing denominator without deriving sodium from salt',()=>{
  const lots=[{barcode:'fixture',ingredient:'beans',unit:'g',quantity:50}];
  const product={nutriments:{salt_100g:0,iron_100g:0.012}};
  const labels=()=>composeRecipeLabel(recipe,ingredientFacts(recipe,lots,{fixture:product},{}),1);
  assert.deepEqual(labels().map(row=>row.subtotal),[null,null]);
  product.nutrition_data_per='100g';
  assert.deepEqual(labels().map(row=>[row.form,row.subtotal,row.total]),[['Salt',0,2],['Iron',0.003,2]]);
});
