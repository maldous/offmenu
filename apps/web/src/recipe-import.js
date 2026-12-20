import {t, formatNumber} from './i18n.js';
import {validateRecipes} from './model.js';

export function setupRecipeImport({input, status, titles, save, cancel, store}) {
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
      const text = await file.text();
      if (current !== generation) return;
      const records = validateRecipes(JSON.parse(text));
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
      prepared = records;
      save.hidden = !records.length;
    } catch (error) {
      if (current !== generation) return;
      reset();
      status.textContent = error.message;
    }
  };

  save.onclick = () => {
    if (!prepared) return;
    try {
      store(prepared);
      reset();
      status.textContent = t('Recipes imported.');
      input.focus();
    } catch (error) {
      status.textContent = error.message;
    }
  };
  return reset;
}
