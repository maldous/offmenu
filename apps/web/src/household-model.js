import {restrictionEvidence,canonicalIngredient,measuredIngredient,quantified} from './ingredients.js';
import {normalize,matchMeals} from './model.js';
import {planSummary} from './menu-model.js';
import {optimizeMeasuredPantry} from './pantry-duration-optimizer.js';
export const ADVISORS=[['balanced','Balanced variety'],['high-protein','Higher protein'],['low-carb','Lower carbohydrate'],['weight-loss','Weight management'],['gluten-free','Gluten-free'],['dairy-free','Dairy-free'],['vegetarian','Vegetarian'],['vegan','Vegan']];
export const DEFAULT_LOCATIONS=[{id:'pantry-1',area:'Pantry',shelf:'Shelf 1'},{id:'fridge-1',area:'Fridge',shelf:'Shelf 1'},{id:'freezer-1',area:'Freezer',shelf:'Shelf 1'}];
const canonical=s=>normalize(s).replaceAll('cilantro','coriander').replaceAll('aubergine','eggplant');
const has=(text,term)=>new RegExp('\\b'+term.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'(?:s)?\\b').test(text);
const restrictedAdvisors = new Set(['vegan', 'vegetarian', 'gluten-free', 'dairy-free']);

function measurementChecks(recipe) {
  const checks = [];
  if (recipe.servingsUnknown || !Number.isFinite(recipe.servings) || recipe.servings <= 0) {
    checks.push('Source yield is unknown');
  }
  for (const item of recipe.ingredients) {
    if (!item.optional && !measuredIngredient(item)) checks.push('Unknown source quantity: ' + item.ingredient);
  }
  if (recipe.needsReview) checks.push('Source recipe needs review');
  return checks;
}

function assessMember(recipe, member, planning) {
  const hard = [], changes = [], checks = planning ? measurementChecks(recipe) : [];
  const diets = member.advisors || [], restrictions = member.restrictions || [];
  // These recipe rows carry culinary matches. Even personal measurement review
  // does not attest absence of an allergen or certify a dietary attribute.
  const rules = [...diets.filter(diet => restrictedAdvisors.has(diet)), ...restrictions.map(r => r.term)];
  for (const item of recipe.ingredients) {
    const evidence = restrictionEvidence(item), prohibited = [];
    if (diets.includes('gluten-free') && evidence.tags.includes('gluten')) prohibited.push('gluten ingredient');
    if ((diets.includes('dairy-free') || diets.includes('vegan')) && evidence.tags.includes('dairy')) prohibited.push('dairy');
    if ((diets.includes('vegetarian') && evidence.tags.includes('meat')) ||
        (diets.includes('vegan') && evidence.tags.includes('animal'))) prohibited.push('animal ingredient');
    for (const restriction of restrictions) {
      if (evidence.tags.includes(restriction.term) || evidence.id === canonicalIngredient(restriction.term)) {
        prohibited.push(restriction.type + ': ' + restriction.term);
      }
      if (['allergy', 'intolerance', 'religious'].includes(restriction.type)) {
        checks.push('Check package evidence for ' + restriction.term + '; certification and cross-contact are not inferred');
      }
    }
    for (const dislike of member.avoid || []) {
      if (evidence.id === canonicalIngredient(dislike)) prohibited.push('avoid ' + dislike);
    }
    for (const reason of prohibited) {
      if (item.optional) changes.push('Omit optional ' + item.ingredient + ' for ' + member.name);
      else hard.push(item.ingredient + ' (' + reason + ')');
    }
    if (!evidence.known) checks.push('Unknown ingredient evidence: ' + item.ingredient);
    if (planning && rules.length && !(item.optional && prohibited.length)) {
      checks.push('Unknown dietary evidence for ' + rules.join(', ') + ': ' + item.ingredient);
    }
    if (evidence.packageCheck && (restrictions.length || diets.some(d => ['vegan','gluten-free','dairy-free'].includes(d)))) checks.push('Check the actual ' + item.ingredient + ' package');
  }
  if (diets.includes('gluten-free')) checks.push('Check every package for gluten and cross-contact information');
  if ((member.age == null || member.age < 18) && diets.includes('weight-loss')) {
    checks.push('Adult weight-loss scoring disabled until age 18+ is recorded');
  }
  const status = hard.length ? 'blocked' : checks.length ? 'needs-check' : 'no-known-conflict';
  return {recipeId: recipe.id, memberId: member.id, name: member.name, hard: [...new Set(hard)],
    changes: [...new Set(changes)], checks: [...new Set(checks)], status,
    compatible: hard.length === 0, automaticSelection: hard.length === 0 && checks.length === 0};
}
export function memberSuitability(recipe, member) {
  return assessMember(recipe, member, true);
}
// Stock estimates use their existing culinary screen. They do not select a meal.
function pantryScreen(recipe, members) {
  return members.every(member => assessMember(recipe, member, false).automaticSelection);
}
export function groupSuitability(recipe,members){const details=members.map(m=>memberSuitability(recipe,m));return {details,compatible:details.every(d=>d.compatible),automaticSelection:details.every(d=>d.automaticSelection),changes:details.flatMap(d=>d.changes),blocked:details.filter(d=>!d.compatible).map(d=>d.name),checks:details.flatMap(d=>d.checks)};}
export function householdPortions(members,fallback=2){return members.length?members.reduce((n,m)=>n+(m.portion||1),0):fallback;}
export function rankedMenus(recipes,inventory,products,members,servings,date){const rows=matchMeals(inventory,recipes,servings,date);return rows.map(r=>{const group=groupSuitability(r,members);const summary=planSummary([{recipeId:r.id,date,servings:1}],recipes,inventory,products,[date]);let score=r.coverage*100+(group.automaticSelection?200:group.compatible?100:0);for(const member of members){const goals=member.advisors||[];const complete=k=>{const n=summary.totals[k];return n.known===n.total&&n.total>0?n.value:null;};const protein=complete('proteins_100g'),carbs=complete('carbohydrates_100g'),energy=complete('energy-kcal_100g');if(goals.includes('high-protein')&&protein!=null)score+=protein;if(goals.includes('low-carb')&&carbs!=null)score-=carbs*.2;if(goals.includes('weight-loss')&&(member.age!=null&&member.age>=18)&&energy!=null)score-=energy*.01;}return {...r,group,score};}).sort((a,b)=>b.score-a.score);}
export function householdDayDecision(recipes, inventory, products, members, date, slots = ['Dinner']) {
  const portions = householdPortions(members);
  const ranked = rankedMenus(recipes, inventory, products, members, portions, date);
  const rejected = ranked.flatMap(recipe => recipe.group.details.filter(d => !d.automaticSelection)
    .map(detail => ({recipeId: recipe.id, title: recipe.title, memberId: detail.memberId, name: detail.name,
      reasons: [...detail.hard, ...detail.checks]})));
  const choices = new Map();
  function choose(recipe, diners, servings) {
    if (!recipe) return;
    const choice = choices.get(recipe.id) || {recipeId: recipe.id, servings: 0, memberIds: [], adjustments: []};
    choice.servings += servings;
    choice.memberIds.push(...diners.map(m => m.id));
    choice.adjustments.push(...recipe.group.changes);
    choices.set(recipe.id, choice);
  }
  const eligible = recipe => quantified(recipe) && recipe.group.automaticSelection;
  const shared = ranked.find(eligible);
  if (shared) choose(shared, members, portions);
  else for (const member of members) {
    const servings = member.portion || 1;
    choose(rankedMenus(recipes, inventory, products, [member], servings, date).find(eligible), [member], servings);
  }
  const plan = slots.flatMap(slot => Array.from(choices.values(), choice => ({
    ...choice, memberIds: [...choice.memberIds], adjustments: [...choice.adjustments], date, slot, id: crypto.randomUUID()
  })));
  return {plan, rejected};
}

export function generateHouseholdDay(...args) {
  return householdDayDecision(...args).plan;
}
// Suggest a quantity that can actually be added in the manual grocery form
// (0.001 minimum, any precision); the raw shortfall remains in meal matching.
const minimumManualRestock=0.001;
export function ingredientUnlocks(recipes,inventory,servings,date,members=[]){const rows=matchMeals(inventory,recipes.filter(quantified),servings,date,{forRestock:true});const candidates=new Map();for(const r of rows){if(r.unknown.length||r.missing.length!==1||!pantryScreen(r,members))continue;const i=r.missing[0],key=i.ingredient+'|'+i.unit;const entry=candidates.get(key)||{ingredient:i.ingredient,unit:i.unit,quantity:0,recipes:[]};entry.quantity=Math.max(minimumManualRestock,entry.quantity,i.quantity);entry.recipes.push(r.title);candidates.set(key,entry);}return [...candidates.values()].sort((a,b)=>b.recipes.length-a.recipes.length);}
// Exact only within the solver's finite measured scope; otherwise a feasible
// lower bound. Neither outcome proves dietary completeness or food safety.
export function pantryDuration(recipes,inventory,members,servings,date,mealsPerDay=3,options={}){
  let usable=null;
  if(Array.isArray(recipes)&&Array.isArray(members)&&members.every(m=>m&&typeof m==='object')){
    try{
      usable=recipes.filter(r=>r&&Array.isArray(r.ingredients)&&quantified(r)&&r.ingredients.length&&r.ingredients.filter(i=>!i.optional).every(i=>Number.isFinite(i.quantity)&&i.quantity>0&&i.unit)&&pantryScreen(r,members));
    }catch{
      // Malformed household/recipe evidence cannot silently qualify a menu.
      usable=null;
    }
  }
  return optimizeMeasuredPantry(usable,inventory,servings,date,mealsPerDay,options);
}
