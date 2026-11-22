import {setupRecipeImport} from '../../../apps/web/src/recipe-import.js';
import {setupRecipeCopies} from '../../../apps/web/src/recipe-copy-ui.js';

export const noWrite = () => { throw Error('Review only. Nothing was saved.'); };
export function mountImportReview({
  root = document, onPrivateConfirm = () => {}, onPortableConfirm = () => {}
} = {}) {
  const byId = id => root.getElementById(id);
  const identity = Object.freeze({});
  const library = Object.freeze([]);
  const confirm = observe => records => {
    observe(records);
    noWrite();
  };
  const resetPrivate = setupRecipeImport({
    input: byId('recipe-import'), status: byId('recipe-import-status'), titles: byId('recipe-import-titles'),
    save: byId('recipe-import-save'), cancel: byId('recipe-import-cancel'),
    getDestination: () => ({key:'review-only-private-library', raw:null, records:library}),
    store: confirm(onPrivateConfirm)
  });
  const portable = setupRecipeCopies({
    identity: () => identity,
    available: () => true,
    onlineAccount: () => null,
    recipes: () => library,
    save: confirm(onPortableConfirm),
    download: noWrite,
    request: noWrite,
    receiveOnly: true,
    readFile: async input => {
      const file = input.files[0];
      if (!file) return null;
      if (file.size > 2_000_000) throw Error('File must be under 2 MB.');
      return JSON.parse(await file.text());
    }
  });
  const dialog = byId('account-dialog');
  const panel = byId('recipe-copies');
  dialog.addEventListener('close', resetPrivate);
  panel.dispatchEvent(new Event('toggle'));
  return {resetPrivate, resetPortable: portable.reset};
}

if (typeof document !== 'undefined' && document.getElementById('review-title')) mountImportReview();
