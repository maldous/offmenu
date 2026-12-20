import test from 'node:test';
import assert from 'node:assert/strict';
import {memberSuitability,generateHouseholdDay,householdDayDecision} from '../../apps/web/src/household-model.js';

test('an unknown ingredient stays review-required for an unrestricted household member',()=>{
 const members=[
  {id:'synthetic-a',name:'Synthetic A',portion:.5,advisors:['vegan'],avoid:[],restrictions:[]},
  {id:'synthetic-b',name:'Synthetic B',portion:1.5,advisors:['balanced'],avoid:[],restrictions:[]}
 ];
 const before=JSON.stringify(members);
 const recipe={id:'synthetic-unmapped',title:'Generated unmapped ingredient',servings:1,ingredients:[{ingredient:'unmapped sauce W62',quantity:20,unit:'g'}]};
 const fit=memberSuitability(recipe,members[1]);
 assert.equal(fit.status,'needs-check');
 assert.equal(fit.automaticSelection,false);
 assert.ok(fit.checks.some(x=>x.includes('Unknown ingredient evidence: unmapped sauce W62')));
 assert.deepEqual(generateHouseholdDay([recipe],[],{},members,'2026-10-26'),[]);
 const known={...recipe,id:'synthetic-known',ingredients:[{ingredient:'rice',quantity:20,unit:'g'}]};
 assert.equal(memberSuitability(known,members[1]).automaticSelection,true);
 assert.equal(JSON.stringify(members),before);
});

test('generation explains both unreviewed labels for the affected diner across shared and separate menus', () => {
 const restricted = {id:'alex', name:'Alex', portion:1, advisors:['dairy-free']};
 const unrestricted = {id:'kit', name:'Kit', portion:1};
 for (const label of ['rice', 'unmapped blend']) {
  const recipe = {id:'sample', title:'Synthetic catalogue item', servings:1,
   ingredients:[{ingredient:label, quantity:20, unit:'g', foodMatchStatus:'unreviewed'}]};
  for (const members of [[restricted], [unrestricted,restricted]]) {
   const {plan,rejected} = householdDayDecision([recipe], [], {}, members, '2026-11-22');
   assert.ok(!plan.some(row => row.memberIds.includes(restricted.id)));
   const row = rejected.find(row => row.memberId === restricted.id);
   assert.equal(row.recipeId, recipe.id);
   assert.ok(row.reasons.includes('Unknown dietary evidence for dairy-free: ' + label));
   if (label === 'rice' && members.length === 2) assert.deepEqual(plan[0].memberIds, ['kit']);
  }
 }
});

test('missing yield stays attributable when a measured alternative is selected on two days', () => {
 const diner = {id:'kit', name:'Kit', portion:1};
 const base = {id:'sample', title:'Unknown yield', servings:1, servingsUnknown:true,
  ingredients:[{ingredient:'rice', quantity:20, unit:'g'}]};
 const alternative = {...base, id:'alternative', title:'Measured alternative', servingsUnknown:false};
 for (const date of ['2026-11-22','2026-11-23']) {
  const {plan,rejected} = householdDayDecision([base,alternative], [], {}, [diner], date);
  assert.deepEqual(plan.map(row => [row.date,row.recipeId,row.memberIds]), [[date,'alternative',['kit']]]);
  assert.deepEqual(rejected, [{recipeId:'sample',title:'Unknown yield',memberId:'kit',name:'Kit',reasons:['Source yield is unknown']}]);
 }
});
