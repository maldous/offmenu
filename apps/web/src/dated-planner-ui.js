import {t, setLocalizedText} from './i18n.js';
import {createTemplate, dayNumber, defaultSlots, mealFields, mealSlots, readTemplate, previewTemplate, resolveRecipe, savedReference} from './dated-planner.js';
import {planSummary} from './menu-model.js';

const byId = id => document.getElementById(id);
const value = id => byId(id).value;
function element(tag, label) {
  const node = document.createElement(tag);
  if (label !== undefined) setLocalizedText(node, label);
  return node;
}

export function setupDatedPlanner({read, save, download}) {
  const dialog = byId('planner-dialog'), fields = byId('planner-fields');
  const selected = new Map();
  let owner, rangeStart, draft = null, dialogVersion = 0;
  const rows = () => read().profile.plan || [];
  const templates = () => read().profile.menuTemplates || [];
  const slots = () => read().profile.mealSlots || defaultSlots;
  const date = () => value('plan-date');
  const status = message => setLocalizedText(byId('planner-status'), message);
  function assertScope(scope, write = false) {
    if (scope !== read().scope || (write && !read().writable)) throw Error('Open an editable kitchen and review the selection again.');
  }
  function bind(id, action) {
    byId(id).onclick = () => {
      try { assertScope(owner); action(); }
      catch (error) { status(error.message); }
    };
  }
  function reportSelection() { setLocalizedText(byId('planner-status'), '{v0} meals selected', {v0: selected.size}); }
  function select(entry, yes) {
    if (yes) selected.set(entry.id, JSON.stringify(entry));
    else selected.delete(entry.id);
  }
  function selectedRows() {
    const meals = rows().filter(p => selected.has(p.id));
    if (!meals.length || meals.length !== selected.size || meals.some(p => JSON.stringify(p) !== selected.get(p.id)))
      throw Error('Select the current meals again.');
    return meals;
  }
  function open(title, confirm, write = true) {
    const scope = owner, version = ++dialogVersion;
    assertScope(scope, write);
    fields.replaceChildren();
    byId('planner-error').textContent = '';
    setLocalizedText(byId('planner-heading'), title);
    byId('planner-confirm').hidden = !confirm;
    byId('planner-confirm').onclick = () => {
      try { if(!dialog.open || version !== dialogVersion)return; assertScope(scope, write); confirm(); dialog.close(); }
      catch (error) { setLocalizedText(byId('planner-error'), error.message); }
    };
    dialog.showModal();
  }
  function input(label, type, initial, options) {
    const wrap = element('label', label);
    const field = element(options ? 'select' : 'input');
    if (options) for (const [key, name] of options) field.add(new Option(name, key));
    else field.type = type;
    field.value = initial;
    wrap.append(field); fields.append(wrap);
    return field;
  }
  function validateCurrent(entry) {
    if (entry && !rows().some(p => p.id === entry.id && JSON.stringify(p) === JSON.stringify(entry)))
      throw Error('The planned entry changed. Open it again.');
    if (entry?.cookBatchId) throw Error('Undo cooking before editing this plan');
  }
  function recipeFor(entry) {
    const recipes = read().recipes;
    return resolveRecipe(recipes, entry.reference ?? savedReference(recipes.find(r => r.id === entry.recipeId) ?? {}));
  }
  function editor(entry, scratch = false) {
    const available = read().recipes;
    const refs = available.map(savedReference);
    let chosen, chosenContent;
    if (entry?.recipeId) {
      const existing = recipeFor(entry);
      chosen = entry.reference ?? savedReference(existing);
      chosenContent = JSON.stringify(existing);
    }
    open(scratch ? 'Add template meal' : entry ? 'Edit planned meal' : 'Add planned meal', () => {
      validateCurrent(entry);
      const data = {kind: kind.value, slot: slot.value, servings: Number(portions.value), prep: prep.value, title: title.value};
      if (kind.value === 'recipe') {
        if (!chosen) throw Error('Choose a saved recipe.');
        if (JSON.stringify(resolveRecipe(read().recipes, chosen)) !== chosenContent) throw Error('The selected recipe changed. Select it again.');
        data.recipeId = chosen.id; data.reference = chosen;
      }
      dayNumber(when.value);
      const meal = {...mealFields(data), date: when.value};
      if (scratch) { if(draft.length >= 100) throw Error('Select up to 100 meals.'); draft.push(meal); queueMicrotask(scratchMenu); return; }
      const plan = rows();
      if (!entry && plan.length >= 10000) throw Error('Invalid meal plan.');
      const updated = entry ? {...entry, ...meal, kind: meal.kind ?? 'recipe', prep: meal.prep, title: meal.title, reference: meal.reference,
        adjustments:entry.recipeId === meal.recipeId ? entry.adjustments : []} :
        {...meal, id: crypto.randomUUID()};
      save({plan: entry ? plan.map(p => p.id === entry.id ? updated : p) : [...plan, updated]});
    });
    const kind = input('Entry type', '', entry?.kind ?? 'recipe', ['recipe','prepared food','note','menu'].map(k => [k,t(k)]));
    const when = input('Meal date', 'date', entry?.date ?? date());
    const slot = input('Meal', '', entry?.slot ?? value('plan-slot'), [...new Set([...slots(), ...(entry ? [entry.slot] : [])])].map(s => [s,t(s)]));
    const portions = input('Portions', 'number', entry?.servings ?? read().profile.servings ?? 1);
    portions.step = 'any';
    const recipe = input('Browse saved recipes', '', '', [['',''],...refs.map((r,i) =>
      [String(i),available[i].title+' · '+r.category+' · '+r.edition+' · '+r.id])]);
    recipe.value = chosen ? String(refs.findIndex(r => r.id === chosen.id && r.edition === chosen.edition && r.category === chosen.category)) : '';
    const selectRecipe = element('button','Select recipe');
    const selection = element('p');
    selection.setAttribute('role','status');
    function showSelection() {
      selection.textContent = chosen ? t('Selected recipe')+' · '+chosen.id+' · '+chosen.category+' · '+chosen.edition : t('Choose a saved recipe.');
    }
    selectRecipe.onclick = () => {
      if (recipe.value === '') return;
      chosen = refs[Number(recipe.value)];
      chosenContent = JSON.stringify(available[Number(recipe.value)]);
      showSelection();
    };
    showSelection();
    fields.append(selectRecipe,selection);
    const title = input('Title','text',entry?.title ?? ''); title.maxLength = 200;
    const prep = input('Prep note','text',entry?.prep ?? ''); prep.maxLength = 1000;
    kind.onchange = () => { recipe.parentElement.hidden = selectRecipe.hidden = selection.hidden = kind.value !== 'recipe'; title.parentElement.hidden = kind.value === 'recipe'; };
    kind.onchange();
  }
  function boundMeals(meals) {
    return meals.map(p => p.recipeId ? {...p,reference:p.reference ?? savedReference(recipeFor(p))} : p);
  }
  function portable(template) {
    const checked = readTemplate(template);
    if (checked.meals.some(m => m.recipeId && (!m.reference || m.reference.edition === 'local')))
      throw Error('A shared template needs a dated recipe edition.');
    return checked;
  }
  function storeTemplate(template) {
    if (templates().length >= 100 || templates().some(item => item.name === template.name))
      throw Error('Choose a new template name.');
    save({menuTemplates:[...templates(),template]}); byId('planner-templates').value = template.name;
    setLocalizedText(byId('planner-status'),'Saved template {v0}',{v0:template.name});
  }
  function scratchMenu() {
    open('Build template from scratch', () => {
      const first = draft.map(p => p.date).sort()[0];
      storeTemplate(createTemplate(name.value, draft, first)); draft = null;
    });
    const name = input('Template name','text',value('planner-name'));
    const add = element('button','Add template meal');
    add.onclick = () => { byId('planner-name').value = name.value; dialog.close(); editor(null,true); };
    fields.append(add);
    for (const meal of draft) fields.append(element('p', describe(meal)));
  }
  function describe(p) {
    const title = p.title ?? read().recipes.find(r => r.id === p.recipeId)?.title ?? t('Recipe no longer available');
    return [p.date, p.slot, title, t('{v0} portions',{v0:p.servings}), p.prep].filter(Boolean).join(' · ');
  }
  function preview(mode) {
    const target = value('planner-target');
    const chosenTemplate = value('planner-templates');
    const prepare = () => {
      let plan = rows(), template, meals = [];
      if (mode === 'apply') {
        template = templates().find(item => item.name === chosenTemplate);
        if (!template) throw Error('Choose a template.');
      } else {
        meals = selectedRows();
        template = createTemplate('Selection', boundMeals(meals), rangeStart ?? meals.map(p=>p.date).sort()[0]);
        if (mode === 'move') {
          meals.forEach(validateCurrent);
          plan = plan.filter(p => !selected.has(p.id));
        }
      }
      const preview = previewTemplate(template,target,plan,read().recipes);
      const addedSlots = [...new Set(preview.map(p => p.meal.slot).filter(s => !slots().includes(s)))];
      if (addedSlots.length) mealSlots([...slots(), ...addedSlots]);
      return {meals, preview, addedSlots};
    };
    const before = prepare();
    open('Review target dates', () => {
      const now = prepare();
      if (JSON.stringify(now) !== JSON.stringify(before)) throw Error('The plan changed. Preview again.');
      const moved = new Map(now.meals.map((p,i) => [p.id,now.preview[i].meal.date]));
      const plan = mode === 'move' ? rows().map(p => moved.has(p.id) ? {...p,date:moved.get(p.id)} : p) :
        [...rows(), ...now.preview.map(({meal}) => ({...meal,id:crypto.randomUUID()}))];
      if (plan.length > 10000) throw Error('Invalid meal plan.');
      selected.clear(); rangeStart = null; save({plan,...(now.addedSlots.length ? {mealSlots:[...slots(), ...now.addedSlots]} : {})}); reportSelection();
    });
    if (before.addedSlots.length) fields.append(element('p',t('Add meal types: {v0}',{v0:before.addedSlots.join(', ')})));
    for (const {meal,conflict} of before.preview) fields.append(element('p',describe(meal)+(conflict?' · '+t('Meal type already occupied'):'') ));
  }
  function rangeText() { return selectedRows().map(describe).join('\n'); }
  bind('planner-new',()=>editor(null));
  bind('planner-slots',()=>{
    open('Meal types and order',()=>{
      const list = mealSlots(order.value.split(',').map(s=>s.trim()));
      if (rows().some(p => !list.includes(p.slot))) throw Error('Keep meal types used in the plan.');
      save({mealSlots:list});
    });
    const order = input('Meal types in order, separated by commas','text',slots().join(', '));
  });
  bind('planner-range',()=>{
    const from=value('planner-from'), through=value('planner-through');
    if(dayNumber(from)>dayNumber(through)) throw Error('Choose a valid date range.');
    selected.clear(); rangeStart=from;
    rows().filter(p=>p.date>=from && p.date<=through).forEach(p=>select(p,true));
    refreshChecks(); reportSelection();
  });
  bind('planner-clear',()=>{selected.clear();rangeStart=null;refreshChecks();reportSelection();});
  bind('planner-save',()=>{assertScope(owner,true);const meals=selectedRows();storeTemplate(createTemplate(value('planner-name'),boundMeals(meals),rangeStart??meals.map(p=>p.date).sort()[0]));});
  bind('planner-scratch',()=>{draft=[];scratchMenu();});
  for (const mode of ['apply','move','copy']) bind('planner-'+mode,()=>preview(mode));
  bind('planner-download-template',()=>{
    const template=templates().find(item=>item.name===value('planner-templates'));
    if(!template)throw Error('Choose a template.');
    const data=JSON.stringify({format:'offmenu-menu-template/1',template:portable(template)});
    download('offmenu-menu.json',data,'application/json');
  });
  byId('planner-import-template').onchange=async event=>{
    const scope=owner, file=event.target.files[0];
    event.target.value='';
    if(!file)return;
    try {
      assertScope(scope,true);
      if(file.size>1024*1024)throw Error('Invalid menu template.');
      const data=JSON.parse(await file.text());
      assertScope(scope,true);
      if(data.format!=='offmenu-menu-template/1')throw Error('Invalid menu template.');
      const template=portable(data.template),target=value('planner-target');
      const preview=previewTemplate(template,target,rows(),read().recipes);
      open('Save template in this kitchen',()=>{
        previewTemplate(template,target,rows(),read().recipes);
        storeTemplate(template);
      });
      fields.append(element('h4',template.name));
      for(const {meal} of preview)fields.append(element('p',describe(meal)));
    }catch(e){if(scope===read().scope)status(e.message);}
  };
  bind('planner-print',()=>{const content=rangeText();const sheet=element('pre');sheet.id='planner-print-sheet';sheet.textContent=content;document.body.append(sheet);try{window.print();}finally{sheet.remove();}});
  bind('planner-share',()=>{const text=rangeText();if(navigator.share)navigator.share({text}).catch(e=>{if(e.name!=='AbortError')status(e.message);});else download('selected-meals.txt',text,'text/plain');});
  bind('planner-list',()=>{
    const meals=selectedRows(), {recipes,inventory,products}=read();
    const summary=planSummary(meals,recipes,byId('use-pantry').checked?inventory:[],products,meals.map(p=>p.date));
    const lines=summary.missing.map(i=>[i.ingredient,i.quantity,i.unit].join(' '));
    if(summary.unresolved)lines.push(t('Review unmeasured ingredients and unavailable recipes.'));
    download('selected-shopping-list.txt',lines.join('\n'),'text/plain');
  });
  byId('planner-close').onclick=()=>dialog.close();
  function refreshChecks(){for(const box of document.querySelectorAll('[data-plan-select]'))box.checked=selected.has(box.dataset.planSelect);}
  function reset(){
    owner=read().scope; selected.clear();rangeStart=null;draft=null;
    dialogVersion++;
    if(dialog.open)dialog.close();
    fields.replaceChildren();
    for(const id of ['planner-name','planner-from','planner-through','planner-target'])byId(id).value='';
    status('');
  }
  function refresh() {
    if(owner!==read().scope)reset();
    for(const id of ['planner-from','planner-through','planner-target'])if(!value(id))byId(id).value=date();
    const saved=value('planner-templates');
    byId('planner-templates').replaceChildren(...templates().map(item=>new Option(item.name,item.name)));
    if(templates().some(item=>item.name===saved))byId('planner-templates').value=saved;
    const slot=value('plan-slot'), options=slots();
    byId('plan-slot').replaceChildren(...options.map(s=>new Option(t(s),s)));
    byId('plan-slot').value=options.includes(slot)?slot:options[0];
  }
  function controls(entry) {
    const scope=owner, box=element('label'), check=element('input');
    check.type='checkbox';check.dataset.planSelect=entry.id;check.checked=selected.has(entry.id);
    check.onchange=()=>{if(scope!==read().scope)return;select(entry,check.checked);rangeStart=null;reportSelection();};
    check.setAttribute('aria-label',t('Select')+' '+describe(entry));
    box.append(check,document.createTextNode(t('Select')));
    const edit=element('button','Edit'); edit.disabled=!read().writable||!!entry.cookBatchId;
    edit.onclick=()=>{if(scope===read().scope)try{editor(structuredClone(entry));}catch(e){status(e.message);}};
    const nodes=[box,edit];
    if(entry.recipeId){
      const openRecipe=element('button','Open recipe');
      openRecipe.onclick=()=>{
        try{assertScope(scope);const current=rows().find(p=>p.id===entry.id);if(!current)throw Error('The planned entry changed. Open it again.');
          const recipe=recipeFor(current);open(recipe.title,null,false);
          for(const instruction of recipe.instructions)fields.append(element('p',instruction));
        }catch(e){status(e.message);}
      };
      nodes.push(openRecipe);
    }
    if(entry.prep)nodes.push(element('p',entry.prep));
    return nodes;
  }
  return {controls,refresh,reset};
}
