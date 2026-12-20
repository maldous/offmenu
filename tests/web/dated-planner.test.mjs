import test from 'node:test';
import assert from 'node:assert/strict';
import {calendarDays, createTemplate, dayNumber, mealFields, previewTemplate, readTemplate, resolveRecipe, savedReference} from '../../apps/web/src/dated-planner.js';
import {validateState} from '../../apps/web/server/state.mjs';
import {applyKitchen} from '../../apps/web/src/sync-model.js';

const recipe = {id:'rice',title:'Rice',edition:'2026-10',category:'saved',servings:2,
  source:'Fixture kitchen',license:'Synthetic',ingredients:[{ingredient:'rice',quantity:50,unit:'g'}],instructions:[]};
const first = {id:'one',recipeId:recipe.id,reference:savedReference(recipe),date:'2026-10-06',slot:'Dinner',servings:1.5,prep:'Soak rice',
  memberIds:['person'],adjustments:['personal'],cookBatchId:'actual',sourceEvidence:{history:'private'}};
const last = {id:'two',kind:'note',title:'Market day',date:'2026-10-08',slot:'Lunch',servings:1};
const state = {profile:{servings:2,units:'metric',plan:[first,last]},inventory:[],products:{},recipes:[recipe],selections:[]};

test('calendar includes empty days and uses civil dates across leap days and month ends',()=>{
  assert.deepEqual(calendarDays('2024-02-29','day'),['2024-02-29']);
  const month=calendarDays('2024-02-29','month');
  assert.equal(month.length,29); assert.equal(month[0],'2024-02-01'); assert.equal(month.at(-1),'2024-02-29');
  const week=calendarDays('2026-11-01','week');
  assert.equal(week[0],'2026-10-26'); assert.equal(week.at(-1),'2026-11-01');
  assert.throws(()=>dayNumber('2025-02-29')); assert.throws(()=>dayNumber(''));
});

test('selected range preserves gaps, portions, references and prep while filtering actual and personal fields',()=>{
  const original=structuredClone(state);
  const template=createTemplate('Market week',[first,last],'2026-10-05');
  const persisted=validateState({...state,profile:{...state.profile,mealSlots:['Lunch','Dinner'],menuTemplates:[template]}});
  assert.deepEqual(persisted.profile.menuTemplates,[template]);
  assert.deepEqual(persisted.profile.mealSlots,['Lunch','Dinner']);
  const incoming=readTemplate(JSON.parse(JSON.stringify(template)));
  const proposal=previewTemplate(incoming,'2026-11-30',[{date:'2026-12-01',slot:'Dinner'}],[recipe]);
  assert.deepEqual(proposal.map(r=>[r.meal.date,r.conflict]),[['2026-12-01',true],['2026-12-03',false]]);
  assert.deepEqual(proposal[0].meal,{recipeId:'rice',slot:'Dinner',servings:1.5,reference:savedReference(recipe),prep:'Soak rice',date:'2026-12-01'});
  assert.equal(proposal[1].meal.title,'Market day'); assert.deepEqual(state,original);
  assert.throws(()=>previewTemplate(template,'2026-11-30',[],[]));
  assert.equal(applyKitchen(persisted,{...state,profile:{plan:[]}}).profile.menuTemplates,undefined);
});

test('confirmation resolves the selected edition, category and ID against current saved recipes',()=>{
  const ref=savedReference(recipe),other={...recipe,category:'other'};
  assert.equal(resolveRecipe([other,recipe],ref),recipe);
  for(const candidate of [[],[other],[{...recipe,edition:'next'}],[{...recipe,withdrawn:true}],
    [{...recipe,provenance:{status:'withdrawn'}}],[recipe,recipe]]) assert.throws(()=>resolveRecipe(candidate,ref));
  for(const servings of [0,-1,Infinity,NaN])assert.throws(()=>mealFields({...first,servings}));
  assert.throws(()=>validateState({...state,profile:{...state.profile,plan:[{...first,date:'2026-02-30'}]}}));
});

test('a replaced catalogue edition contributes no ingredient or nutrient estimates',async()=>{
  const {planSummary}=await import('../../apps/web/src/menu-model.js');
  const summary=planSummary([first],[{...recipe,edition:'next'}],[],{},[first.date]);
  assert.deepEqual(summary.requirements,[]); assert.equal(summary.unresolved,1);
  assert.equal(summary.portions,1.5);
});
