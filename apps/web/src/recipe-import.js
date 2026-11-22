import {t, formatNumber} from './i18n.js';
import {validateRecipes} from './model.js';

// Compare JSON values, not object-key order. Array order remains meaningful.
function recipeIdentity(value) {
  return JSON.stringify(value, (_key, entry) =>
    entry && typeof entry === 'object' && !Array.isArray(entry)
      ? Object.fromEntries(Object.keys(entry).sort().map(key => [key, entry[key]]))
      : entry);
}

function analyzeImport(existing, imported) {
  const known = new Map(existing.map(recipe => [recipe.id, recipe]));
  const additions = [];
  for (const recipe of imported) {
    if (!known.has(recipe.id)) {
      known.set(recipe.id, recipe);
      additions.push(recipe);
    } else if (recipeIdentity(known.get(recipe.id)) !== recipeIdentity(recipe)) {
      return null;
    }
  }
  return additions;
}

export function setupRecipeImport({input, status, titles, save, cancel, getDestination, store}) {
  let generation = 0;
  let prepared = null;

  function clearPreview() {
    generation++;
    prepared = null;
    status.textContent = '';
    titles.replaceChildren();
    save.hidden = true;
    cancel.hidden = true;
  }

  function reset() {
    clearPreview();
    input.value = '';
  }

  input.oncancel = reset;
  cancel.onclick = () => { reset(); input.focus(); };
  input.onchange = async () => {
    clearPreview();
    const file = input.files[0];
    if (!file) return;
    const current = generation;
    cancel.hidden = false;
    status.textContent = t('Loading…');
    try {
      if (file.size > 2_000_000) throw Error(t('File must be under 2 MB.'));
      const destination = getDestination();
      const text = await file.text();
      if (current !== generation) return;
      const live = getDestination();
      if (live.key !== destination.key || live.raw !== destination.raw) {
        throw Error(t('The recipe library changed. Choose the file again.'));
      }
      const records = validateRecipes(JSON.parse(text));
      const additions = analyzeImport(destination.records, records);
      const sample = records.slice(0, 5).map(recipe => {
        const item = titles.ownerDocument.createElement('li');
        item.dir = 'auto';
        item.textContent = recipe.title;
        return item;
      });
      titles.replaceChildren(...sample);
      status.textContent = t('Recipes in file: {count}. Showing {shown}.', {
        count: formatNumber(records.length), shown: formatNumber(sample.length)
      });
      if (additions === null) {
        status.textContent = t('The file contains a conflicting recipe ID. Nothing will be changed.');
        return;
      }
      if (records.length && !additions.length) {
        status.textContent = t('These recipes are already in your library. Nothing will be changed.');
        return;
      }
      prepared = {additions, destination};
      save.hidden = !additions.length;
    } catch (error) {
      if (current !== generation) return;
      reset();
      status.textContent = error.message;
    }
  };

  save.onclick = () => {
    if (!prepared) return;
    try {
      const live = getDestination();
      if (live.key !== prepared.destination.key || live.raw !== prepared.destination.raw) {
        reset();
        throw Error(t('The recipe library changed. Choose the file again.'));
      }
      store(prepared.additions, live);
      reset();
      status.textContent = t('Recipes imported.');
      input.focus();
    } catch (error) {
      status.textContent = error.message;
    }
  };
  return reset;
}
