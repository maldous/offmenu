import {NUTRIENTS} from './menu-model.js';

// Keep the reported form, unit, denominator and qualifier on every fact.
// Only identical forms and units contribute to the same subtotal.
export function composeRecipeLabel(recipe, facts, portions) {
  const groups = new Map();
  const ingredients = recipe.ingredients.filter(item => !item.optional);
  const scale = !recipe.servingsUnknown && recipe.servings > 0 && portions > 0 ? portions / recipe.servings : null;
  for (const [index, item] of recipe.ingredients.entries()) {
    if (item.optional) continue;
    const byForm = new Map();
    for (const fact of facts[index] || []) {
      const key = JSON.stringify([fact.form, fact.unit]);
      if (!byForm.has(key)) byForm.set(key, []);
      byForm.get(key).push(fact);
    }
    for (const [key, observations] of byForm) {
      const fact = observations[0];
      const row = groups.get(key) || {form:fact.form,unit:fact.unit,known:0,total:ingredients.length,subtotal:null,notes:[]};
      groups.set(key,row);
      const amounts = new Set();
      let allQualified = true;
      for (const observation of observations) {
        const basis = observation.basis;
        const valid = !recipe.needsReview && observation.source && Number.isFinite(observation.value) && observation.value >= 0 &&
          ['measured','measured-or-source','source'].includes(observation.qualifier) &&
          Number.isFinite(basis?.amount) && basis.amount > 0 && basis.unit === item.unit &&
          ['g','ml','count'].includes(item.unit) && Number.isFinite(item.quantity) && item.quantity >= 0 &&
          !String(item.ingredient).startsWith('review:') && scale !== null;
        const contribution = valid ? observation.value * (item.quantity / basis.amount) * scale : NaN;
        if (Number.isFinite(contribution)) amounts.add(contribution);
        else allQualified = false;
        row.notes.push({ingredient:item.raw || item.ingredient, ...observation});
      }
      if (allQualified && amounts.size === 1) {
        row.known++;
        row.subtotal = (row.subtotal ?? 0) + [...amounts][0];
      } else if (amounts.size > 1 || observations.length > 1 && !allQualified) row.conflict = true;
    }
  }
  return [...groups.values()];
}

export function ingredientFacts(recipe, inventory, products, manual) {
  return recipe.ingredients.map((item,index) => {
    const facts = [...(Array.isArray(item.nutritionFacts) ? item.nutritionFacts.filter(f=>f && typeof f.form==='string' && typeof f.unit==='string') : []), ...(manual[index] || [])];
    const seen = new Set();
    for (const lot of inventory) {
      if (!lot.ingredient || lot.needsReview || lot.quantity <= 0 || lot.ingredient !== item.ingredient || lot.unit !== item.unit) continue;
      const product = products[lot.barcode];
      const origin = product?.nutritionProvenance;
      const profile = origin?.nutrientProfile;
      if (!profile?.nutrients) {
        if (origin || !product?.nutriments || seen.has(lot.barcode)) continue;
        seen.add(lot.barcode);
        const unit = {'100g':'g','100ml':'ml'}[product.nutrition_data_per];
        for (const [field,form] of NUTRIENTS) {
          const rawKey = field === 'sodium_mg_100g' ? 'sodium_100g' : field;
          if (!Object.hasOwn(product.nutriments,rawKey)) continue;
          const value = product.nutriments[rawKey];
          facts.push({form, unit:rawKey === 'energy-kcal_100g' ? 'kcal' : 'g',
            value:Number.isFinite(value) ? value : null, qualifier:'source', source:lot.barcode+' · '+rawKey,
            reported:typeof value === 'string' ? value : null,basis:unit ? {amount:100,unit} : null});
        }
        continue;
      }
      const identity = JSON.stringify([profile.id, origin.revisionId, profile.basis, profile.nutrients]);
      if (seen.has(identity)) continue;
      seen.add(identity);
      for (const [name, n] of Object.entries(profile.nutrients)) {
        // The value and unit used here are the normalized pair. Source wording
        // and raw units are retained alongside them for inspection.
        facts.push({form:n.nutrientForm || n.sourceName || name,unit:n.unit,value:n.value,
          qualifier:n.qualifier || (n.method === 'derived-from-salt' ? 'derived-from-salt' : 'source'),
          source:profile.id,basis:Object.hasOwn(n,'basis') ? n.basis : profile.basis,
          reported:n.reportedText ?? n.raw ?? null,sourceAmount:n.sourceAmount,sourceUnit:n.sourceUnit,limit:n.limit});
      }
    }
    return facts;
  });
}
