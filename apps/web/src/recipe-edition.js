// Legacy private plans carry only the recipe ID. New plans also preserve the
// publisher's edition when supplied; the ID alone cannot recover a lost edition.
export function recipeEdition(recipe) {
  const provenance = recipe.provenance || {};
  return JSON.stringify([provenance.sourceId || recipe.source, provenance.recordId ?? recipe.id,
    recipe.version ?? provenance.edition ?? provenance.releaseId ?? provenance.version ?? provenance.revisionId ?? null,
    provenance.sha256 ?? null, provenance.sourceDate ?? null]);
}
export function plannedRecipe(recipes, entry) {
  return recipes.find(recipe => recipe.id === entry.recipeId &&
    (entry.recipeEdition === undefined || recipeEdition(recipe) === entry.recipeEdition));
}
