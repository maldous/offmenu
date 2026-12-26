import {recipeEdition} from './recipe-edition.js';
import {t, getLanguage} from './i18n.js';
import {localizedField} from './content-locale.js';
import {cookingTimers} from './cooking-timers.js';

const field = id => document.getElementById(id);
const option = (name, value) => new Option(name, value);
const recipeKey = recipe => JSON.stringify([recipe.id, recipeEdition(recipe)]);

export function setupGuide({store, recipes, openRecipe}) {
  const read = () => store.read();
  const update = patch => store.write({...read(), ...patch});
  let recipe, key, current, recognition, audio, lock, wakeGeneration = 0;
  let activeScope = store.scope?.();
  let selectedTimer = null, timerChoices = '';
  function progress() {
    return read().sessions?.[key] || {step: 0, checked: []};
  }
  function saveProgress(patch) {
    update({sessions: {...read().sessions, [key]: {...progress(), ...patch}}});
  }
  function directions() { return localizedField(recipe, 'instructions', field('cook-language').value || 'native'); }
  function renderStep() {
    const directionsField = directions();
    const steps = directionsField.value;
    current = Math.max(0, Math.min(progress().step, steps.length - 1));
    field('cook-steps').replaceChildren(...steps.map((text, index) => {
      const li = document.createElement('li');
      li.textContent = text;
      li.lang = directionsField.language;
      if (index === current) li.setAttribute('aria-current', 'step');
      return li;
    }));
    field('step-position').textContent = steps.length ? t('Step {step} of {count}', {step:current+1,count:steps.length}) : t('Directions unavailable');
    const media = field('step-media');
    media.replaceChildren();
    const photo = recipe.stepImages?.[current];
    if (photo && typeof photo.src === 'string' && typeof photo.alt === 'string' && photo.alt.trim()) {
      try {
        const url = new URL(photo.src, document.baseURI);
        if (['https:', 'http:'].includes(url.protocol) && !url.username && !url.password) {
          const img = document.createElement('img');
          img.src = url.href;
          img.alt = photo.alt;
          img.referrerPolicy = 'no-referrer';
          img.loading = 'lazy';
          media.append(img);
        }
      } catch { /* An invalid optional image leaves the direction usable. */ }
    }
    field('step-back').disabled = current === 0;
    field('step-next').disabled = current >= steps.length - 1;
    const duration = /\b(\d+(?:\.\d+)?)\s*(minutes?|mins?|hours?|hrs?)\b/i.exec(steps[current] || '');
    const minutes = duration && Number(duration[1]) * (/^h/i.test(duration[2]) ? 60 : 1);
    field('step-duration').hidden = !(minutes >= 1 && minutes <= 240);
    field('step-announcement').textContent = steps[current] || '';
    if (!field('step-duration').hidden) {
      field('step-duration').textContent = t('Use {minutes} min for timer', {minutes});
      field('step-duration').onclick = () => {
        field('timer-minutes').value = minutes;
        field('timer-name').value = field('step-position').textContent;
        field('timer-start').focus();
      };
    }
  }
  function move(delta) {
    const step = current + delta;
    if (step < 0 || step >= directions().value.length) return;
    saveProgress({step});
    renderStep();
  }
  field('step-next').onclick = () => move(1);
  field('cook-pause').onclick = () => field('cook-dialog').close();
  field('step-back').onclick = () => move(-1);
  function voices() {
    const choices = window.speechSynthesis?.getVoices() || [];
    field('cook-voice').replaceChildren(option(t('System voice'), ''), ...choices.map(v => option(v.name+' · '+v.lang, v.voiceURI)));
    field('cook-voice').value = read().voice || '';
  }
  function speak() {
    const line = directions().value[current];
    if (!line || !window.speechSynthesis || !window.SpeechSynthesisUtterance) return;
    const utterance = new SpeechSynthesisUtterance(line);
    utterance.lang = directions().language === 'und' ? getLanguage() : directions().language;
    const voice = speechSynthesis.getVoices().find(v => v.voiceURI === field('cook-voice').value);
    if (voice) utterance.voice = voice;
    speechSynthesis.cancel();
    speechSynthesis.speak(utterance);
  }
  field('cook-speak').onclick = speak;
  field('cook-voice').onchange = () => update({voice:field('cook-voice').value});
  field('cook-language').onchange = () => { update({recipeLanguage:field('cook-language').value}); renderStep(); };
  window.speechSynthesis?.addEventListener('voiceschanged', voices);
  const Recognizer = window.SpeechRecognition || window.webkitSpeechRecognition;
  const listen = field('cook-listen');
  listen.disabled = !Recognizer;
  function endListening() {
    const active = recognition;
    recognition = null;
    active?.abort();
    listen.checked = false;
  }
  listen.onchange = () => {
    if (!listen.checked) return endListening();
    const active = new Recognizer();
    recognition = active;
    active.lang = 'en';
    active.continuous = true;
    active.onresult = event => {
      if (recognition !== active) return;
      for (let i = event.resultIndex; i < event.results.length; i++) {
        if (!event.results[i].isFinal) continue;
        const command = event.results[i][0].transcript.toLowerCase().trim();
        if (command === 'next') move(1);
        if (command === 'back') move(-1);
        if (command === 'repeat') speak();
      }
    };
    active.onend = active.onerror = () => { if (recognition === active) { recognition = null; listen.checked = false; } };
    try { active.start(); } catch { endListening(); }
  };

  async function manageWake() {
    const generation = ++wakeGeneration;
    const old = lock;
    lock = null;
    if (old) await old.release().catch(() => {});
    if (generation !== wakeGeneration || !field('cook-dialog').open || !field('cook-awake').checked || document.hidden) return;
    try {
      const acquired = await navigator.wakeLock.request('screen');
      if (generation !== wakeGeneration || !field('cook-dialog').open) { await acquired.release(); return; }
      lock = acquired;
      acquired.addEventListener('release', () => {
        if (lock !== acquired) return;
        lock = null;
        field('wake-status').textContent = t('Screen lock released. Cooking progress is saved.');
      }, {once:true});
      field('wake-status').textContent = '';
    } catch { if (generation === wakeGeneration) field('wake-status').textContent = t('Keep-awake is unavailable in this browser.'); }
  }
  field('cook-awake').onchange = () => { update({awake:field('cook-awake').checked}); void manageWake(); };
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { timers.restore(); void manageWake(); } });
  function renderTimers() {
    const rows = read().timers || [];
    const choices = JSON.stringify(rows.map(r => [r.id, r.name]));
    const picker = field('timer-select');
    if (choices !== timerChoices) {
      picker.replaceChildren(option(t('Select a timer'), ''), ...rows.map(r => option(r.name, r.id)));
      timerChoices = choices;
    }
    const timer = selectedTimer === null ? rows.at(-1) : rows.find(r => r.id === selectedTimer);
    selectedTimer = timer?.id ?? selectedTimer;
    picker.value = selectedTimer || '';
    field('timer-stop').disabled = !timer;
    field('timer-pause').disabled = timer?.state !== 'running';
    field('timer-resume').disabled = timer?.state !== 'paused';
    const seconds = timer ? Math.ceil(Math.max(0, timer.state === 'running' ? timer.deadline-Date.now() : timer.remaining || 0)/1000) : 0;
    field('timer-countdown').textContent = timer ? timer.name+' · '+(timer.state === 'finished' ? t('Timer finished. Check your food.') : Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0')+(timer.state === 'paused' ? ' · '+t('Paused') : '')) : '';
  }
  const timers = cookingTimers({read:() => read().timers || [], save:timers => update({timers}), changed:renderTimers,
    finished:timer => {
      const message = timer.name+' · '+t('Timer finished. Check your food.');
      field('timer-status').textContent = message;
      field('cook-timer-notice').textContent = message;
      if (read().alerts && audio?.state === 'running') {
        const tone = audio.createOscillator();
        const gain = audio.createGain();
        gain.gain.value = 0.08;
        tone.connect(gain).connect(audio.destination);
        tone.start();
        tone.stop(audio.currentTime+0.45);
      }
    }});
  field('timer-select').onchange = event => { selectedTimer = event.target.value; renderTimers(); };
  field('timer-start').onclick = () => {
    const minutes = Number(field('timer-minutes').value);
    if (!field('timer-minutes').reportValidity() || minutes < 1 || minutes > 240) return;
    const name = field('timer-name').value.trim() || recipe.title;
    const existing = (read().timers || []).find(r => r.name === name);
    if (existing && !confirm(t('Replace this timer?'))) return;
    selectedTimer = '';
    timers.start(name, minutes, existing?.id);
    selectedTimer = (read().timers || []).find(r => r.name === name)?.id;
    field('timer-status').textContent = '';
    renderTimers();
  };
  for (const action of ['pause','resume','stop']) field('timer-'+action).onclick = () => {
    const id = selectedTimer;
    if (!id) return;
    if (action === 'stop') selectedTimer = '';
    timers.change(id, action);
  };
  field('timer-alerts').onchange = async event => {
    const enabled = event.target.checked;
    update({alerts:enabled});
    if (enabled && window.AudioContext) {
      try { audio ||= new AudioContext(); await audio.resume(); } catch { field('timer-status').textContent = t('Sound is unavailable.'); }
    }
  };
  function pins() {
    const ids = read().pins || [];
    const picker = field('cook-pins');
    picker.replaceChildren(option(t('Switch recipe'), ''), ...recipes().filter(r => ids.includes(recipeKey(r))).map(r => option(r.title, recipeKey(r))));
    field('cook-pin').checked = ids.includes(key);
  }
  field('cook-pin').onchange = event => {
    const ids = (read().pins || []).filter(x => x !== key);
    update({pins:event.target.checked ? [...ids,key] : ids});
    pins();
  };
  field('cook-pins').onchange = event => {
    const next = recipes().find(r => recipeKey(r) === event.target.value);
    if (next) openRecipe(next, read().sessions?.[recipeKey(next)]?.planId);
  };
  field('cook-dialog').addEventListener('close', () => { endListening(); window.speechSynthesis?.cancel(); void manageWake(); });
  return {
    open(value,planId) {
      recipe = value;
      key = recipeKey(recipe);
      saveProgress({planId:planId || null});
      endListening();
      window.speechSynthesis?.cancel();
      pins();
      const links = field('cook-links');
      links.replaceChildren();
      for (const ref of Array.isArray(recipe.linkedRecipes) ? recipe.linkedRecipes : []) {
        const target = recipes().find(r => r.id === (ref?.recipeId || ref) && (!ref?.recipeEdition || recipeEdition(r) === ref.recipeEdition));
        if (!target) continue;
        const link = document.createElement('button');
        link.type = 'button';
        link.textContent = target.title;
        link.onclick = () => openRecipe(target);
        links.append(link);
      }
      const languages = localizedField(recipe,'instructions').availableLanguages;
      field('cook-language').replaceChildren(option(t('Recipe language'), 'native'), ...languages.map(lang => option(lang,lang)));
      field('cook-language').value = languages.includes(read().recipeLanguage) ? read().recipeLanguage : 'native';
      field('cook-speak').disabled = !(window.speechSynthesis && window.SpeechSynthesisUtterance);
      field('cook-voice').disabled = field('cook-speak').disabled;
      field('speech-availability').textContent = [
        field('cook-speak').disabled ? t('Speech readout unavailable on this device.') : '',
        !Recognizer ? t('Voice commands unavailable. Use Back and Next.') : ''
      ].filter(Boolean).join(' ');
      voices();
      renderStep();
      field('cook-awake').checked = !!read().awake;
      field('timer-alerts').checked = !!read().alerts;
      field('timer-name').value = '';
      field('wake-status').textContent = '';
      timers.restore();
      if (read().alerts && window.AudioContext) {
        try { audio ||= new AudioContext(); void audio.resume().catch(() => {}); } catch { /* Visual alerts remain available. */ }
      }
      void manageWake();
    },
        mutationId(planId, batches) {
      const slot = planId || '';
      const operations = progress().operations || {};
      let id = operations[slot];
      if (!id || batches.some(batch=>batch.id===id && batch.undone)) {
        id = crypto.randomUUID();
        saveProgress({operations:{...operations,[slot]:id}});
      }
      return id;
    },
    newBatch() { saveProgress({operations:{...progress().operations,'':crypto.randomUUID()},step:0,checked:[]}); },
    get portions() { return progress().portions; },
    savePortions: value => saveProgress({portions:value}),
    restore() {
      const scope = store.scope?.();
      if (activeScope !== scope) {
        activeScope = scope;
        if (field('cook-dialog').open) field('cook-dialog').close();
        field('print-receipt-sheet').replaceChildren();
        field('timer-status').textContent = '';
        selectedTimer = null;
        field('cook-timer-notice').textContent = '';
      }
      timers.restore();
    },
    check(index) {
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.checked = progress().checked.includes(index);
      box.onchange = () => {
        const checked = progress().checked.filter(i => i !== index);
        if (box.checked) checked.push(index);
        saveProgress({checked});
      };
      return box;
    }
  };
}
