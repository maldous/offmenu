import {savedReference, resolveRecipe} from './saved-recipe-reference.js';
export {savedReference, resolveRecipe} from './saved-recipe-reference.js';
import {weekDates} from './menu-model.js';

export const defaultSlots = ['Breakfast', 'Lunch', 'Dinner', 'Snack'];
const dayLength = 86400000;
const kinds = ['recipe', 'prepared food', 'note', 'menu'];
const text = (value, max) => typeof value === 'string' && value.trim().length > 0 && value.length <= max;

export function dayNumber(date) {
  const time = Date.parse(date + 'T12:00:00Z');
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isFinite(time) ||
      new Date(time).toISOString().slice(0, 10) !== date) throw Error('Choose a valid meal date.');
  return time / dayLength;
}

function offsetDate(date, offset) {
  const result = new Date((dayNumber(date) + offset) * dayLength).toISOString().slice(0, 10);
  dayNumber(result);
  return result;
}

export function calendarDays(date, period) {
  dayNumber(date);
  if (period === 'day') return [date];
  if (period === 'week') return weekDates(date);
  const start = date.slice(0, 8) + '01';
  const days = [];
  for (let n = 0; n < 31; n++) {
    const day = offsetDate(start, n);
    if (day.slice(0, 7) !== date.slice(0, 7)) break;
    days.push(day);
  }
  return days;
}

export function mealSlots(slots) {
  if (!Array.isArray(slots) || !slots.length || slots.length > 32 ||
      slots.some(s => !text(s, 60)) || new Set(slots).size !== slots.length) throw Error('Choose unique meal types.');
  return [...slots];
}

// Only planning fields travel with a template or copy. Household members,
// dietary adjustments, history, batch identities and receipts stay at source.
export function mealFields(entry) {
  const kind = entry.kind ?? 'recipe';
  if (!kinds.includes(kind) || !text(entry.slot, 60) || !Number.isFinite(entry.servings) ||
      entry.servings <= 0) throw Error('Check meal type and portions.');
  const fields = {recipeId: kind === 'recipe' ? entry.recipeId : '', slot: entry.slot, servings: entry.servings};
  if (kind === 'recipe') {
    if (!text(entry.recipeId, 200)) throw Error('Choose a saved recipe.');
    if (entry.reference) {
      const {edition, category, id} = entry.reference;
      if (!text(edition, 300) || !text(category, 100) || id !== entry.recipeId) throw Error('Invalid saved recipe reference.');
      fields.reference = {edition, category, id};
    }
  } else {
    if (!text(entry.title, 200)) throw Error('Enter a meal title.');
    Object.assign(fields, {kind, title: entry.title.trim()});
  }
  if (entry.prep) {
    if (!text(entry.prep, 1000)) throw Error('Check the prep note.');
    fields.prep = entry.prep.trim();
  }
  return fields;
}

export function createTemplate(name, entries, start) {
  if (!text(name, 120) || !entries.length || entries.length > 100) throw Error('Name the template and select up to 100 meals.');
  const anchor = dayNumber(start);
  return {name: name.trim(), meals: entries.map(entry => {
    const offset = dayNumber(entry.date) - anchor;
    if (offset < 0 || offset > 366) throw Error('Choose meals within one year of the start.');
    return {offset, ...mealFields(entry)};
  })};
}

export function readTemplate(template) {
  if (!text(template.name, 120) || !Array.isArray(template.meals) || !template.meals.length ||
      template.meals.length > 100) throw Error('Invalid menu template.');
  return {name: template.name, meals: template.meals.map(meal => {
    if (!Number.isInteger(meal.offset) || meal.offset < 0 || meal.offset > 366) throw Error('Invalid template day.');
    return {offset: meal.offset, ...mealFields(meal)};
  })};
}

export function previewTemplate(template, start, plan, recipes) {
  const occupied = new Set(plan.map(p => JSON.stringify([p.date, p.slot])));
  return readTemplate(template).meals.map(({offset, ...meal}) => {
    const date = offsetDate(start, offset);
    if ((meal.kind ?? 'recipe') === 'recipe') {
      const current = recipes.find(r => r.id === meal.recipeId);
      if (!current) throw Error('Recipe missing from this kitchen.');
      resolveRecipe(recipes, meal.reference ?? savedReference(current));
    }
    const key = JSON.stringify([date, meal.slot]);
    const conflict = occupied.has(key);
    occupied.add(key);
    return {meal: {...meal, date}, conflict};
  });
}
