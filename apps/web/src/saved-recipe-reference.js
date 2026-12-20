export function savedReference(recipe) {
  return {edition: recipe.edition ?? recipe.provenance?.edition ?? recipe.provenance?.releaseId ?? recipe.provenance?.sourceVersion ?? recipe.provenance?.sourceDate ??
    recipe.provenance?.personalReview?.reviewedAt ?? 'local', category: recipe.category ?? 'recipe', id: recipe.id};
}

export function resolveRecipe(recipes, ref) {
  const matches = recipes.filter(r => {
    const current = savedReference(r);
    return current.id === ref.id && current.edition === ref.edition && current.category === ref.category;
  });
  if (matches.length !== 1 || matches[0].withdrawn || ['withdrawn', 'quarantined'].includes(matches[0].status) || ['withdrawn', 'quarantined'].includes(matches[0].provenance?.status)) throw Error('The selected recipe is no longer available in this edition.');
  return matches[0];
}

export function plannedRecipe(entry, recipes) {
  if (!entry.recipeId) return undefined;
  if (!entry.reference) return recipes.find(recipe => recipe.id === entry.recipeId);
  try { return resolveRecipe(recipes, entry.reference); } catch { return undefined; }
}
