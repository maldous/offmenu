import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {runInNewContext} from 'node:vm';
import {setupServices} from '../../apps/web/src/services-ui.js';

const html = await readFile(new URL('../../apps/web/assets/index.html', import.meta.url), 'utf8');
const css = await readFile(new URL('../../apps/web/assets/style.css', import.meta.url), 'utf8');
const app = await readFile(new URL('../../apps/web/src/app.js', import.meta.url), 'utf8');

test('the landing and footer link to a script-independent notice before sign-in', () => {
  const header = html.match(/<header class="site-header">([\s\S]*?)<\/header>/)[1];
  const footer = html.match(/<div class="legal-footer">([\s\S]*?)<\/div>/)[1];
  const entry = '<a href="#entry-privacy" lang="en" dir="ltr">Privacy &amp; cookies</a>';
  assert.ok(header.includes(entry) && header.includes('class="header-more-menu"'));
  const landingFooter = html.match(/<footer class="landing-footer">([\s\S]*?)<\/footer>/)[1];
  assert.ok(landingFooter.includes(entry));
  assert.ok(footer.includes(entry));
  assert.match(footer, /Open Food Facts · ODbL \/ DbCL/);
  assert.match(footer, /Open Prices · ODbL/);
  const notice = html.match(/<section class="entry-privacy"([\s\S]*?)<\/section>/)[1];
  assert.match(notice, /data-offmenu-privacy-entry aria-labelledby="entry-privacy"/);
  assert.match(notice, /<div lang="en" dir="ltr" data-offmenu-english-privacy-notice>/);
  assert.match(notice, /id="entry-privacy" tabindex="-1"/);
  assert.match(notice, /Guest without signing in/);
  assert.match(notice, /not a choice to allow optional tracking/);
  assert.match(notice, /<p>This is a short notice about this entry screen, not OffMenu’s full privacy policy\.<\/p>/);
  assert.doesNotMatch(notice, /<(?:script|link|iframe|img|form|input)\b|\b(?:src|href)=/i);
  const dialog = html.match(/<dialog id="account-dialog"([\s\S]*?)<\/dialog>/)[1];
  assert.match(dialog, /not a choice to allow optional tracking[\s\S]+id="auth-controls"/);
  assert.match(dialog, /href="#third-party-services">Privacy preferences/);
  assert.match(dialog, /<p lang="en" dir="ltr">You can use Guest[^<]+<\/p><p class="entry-privacy-preferences" lang="en" dir="ltr"><a href="#third-party-services"/);
});

test('English fallback is explicit and the local preferences link waits for existing controls', () => {
  const block = html.match(/<div lang="en" dir="ltr" data-offmenu-english-privacy-notice>([\s\S]*?)<\/div>/)[1];
  assert.doesNotMatch(block, /data-i18n/);
  assert.equal((block.match(/<p>/g) || []).length, 3);
  assert.match(html, /aria-labelledby="entry-privacy" lang="en" dir="ltr"/);
  assert.match(html, /<p>This privacy notice is available in English only\.<\/p>/);
  assert.doesNotMatch(html, /id="privacy-preferences"/);
  assert.match(html, /<section id="third-party-services" tabindex="-1" aria-live="polite"><\/section>/);
  assert.match(css, /\.entry-privacy-preferences\{display:none\}/);
  assert.match(css, /\.account-dialog:has\(#third-party-services form\) \.entry-privacy-preferences\{display:block\}/);
});

test('a Guest session presents the privacy entry without any optional network request', () => {
  const notice = html.match(/<section class="entry-privacy"([\s\S]*?)<\/section>/)[1];
  assert.match(notice, /You can use Guest without signing in\. Continuing as Guest or signing in is not a choice to allow optional tracking\./);
  assert.match(notice, /<div lang="en" dir="ltr" data-offmenu-english-privacy-notice>/);
  assert.doesNotMatch(notice, /<(?:script|link|iframe|img|form|input)\b|\b(?:src|href)=/i);
  assert.doesNotMatch(notice, /data-offmenu-service=/);
  const dialog = html.match(/<dialog id="account-dialog"([\s\S]*?)<\/dialog>/)[1];
  assert.match(dialog, /<div id="auth-controls" hidden>/);
  assert.match(dialog, /<p class="entry-privacy-preferences" lang="en" dir="ltr"><a href="#third-party-services">Privacy preferences<\/a><\/p><div id="auth-controls" hidden>/);
});

test('blocked preference controls stay closed for a Guest and reopen after local service controls exist', () => {
  assert.match(html, /<section id="third-party-services" tabindex="-1" aria-live="polite"><\/section>/);
  assert.doesNotMatch(html, /<section id="third-party-services"[^>]*>(?:(?!<\/section>)[\s\S])*<form\b/i);
  assert.match(css, /\.entry-privacy-preferences\{display:none\}/);
  assert.match(css, /\.account-dialog:has\(#third-party-services form\) \.entry-privacy-preferences\{display:block\}/);
});

test('continuing as Guest waits for startup, then opens local workspace without a request', async () => {
  const start = app.indexOf("$('continue-guest').onclick=async()=>");
  const end = app.indexOf(";$('open-pantry').onclick=", start);
  assert.ok(start >= 0 && end > start, 'Guest handler must remain separately testable');
  const events = [], nodes = {
    'continue-guest': {},
    'account-dialog': {close: () => events.push('close')},
  };
  let finishStartup;
  const startup = new Promise(resolve => { finishStartup = () => { events.push('startup'); resolve(); }; });
  let requests = 0;
  const handler = runInNewContext(`${app.slice(start, end)}; $('continue-guest').onclick`, {
    $: id => nodes[id],
    startup,
    openWorkspace: () => events.push('workspace'),
    request: () => { requests++; },
  });
  const continuing = handler();
  assert.deepEqual(events, []);
  assert.equal(requests, 0);
  finishStartup();
  await continuing;
  assert.deepEqual(events, ['startup', 'close', 'workspace']);
  assert.equal(requests, 0);
});

const storage = () => {
  const values = new Map();
  return {getItem: key => values.get(key) || null, setItem: (key, value) => values.set(key, value), removeItem: key => values.delete(key)};
};

function serviceDocument() {
  const node = tagName => ({
    tagName: tagName.toUpperCase(), dataset: {}, style: {}, children: [],
    append(...children) { this.children.push(...children); },
    appendChild(child) { this.append(child); },
    replaceChildren(...children) { this.children = children; },
    addEventListener() {}, setAttribute() {},
  });
  const root = node('section');
  return {
    root, head: node('head'), defaultView: {addEventListener() {}, removeEventListener() {}},
    createElement: node, createTextNode: text => ({textContent: text}),
    querySelector: selector => selector === '#third-party-services' ? root : null,
    querySelectorAll: () => [], addEventListener() {}, removeEventListener() {},
  };
}

test('Guest-local service controls reappear on render without activating optional services', async () => {
  const document = serviceDocument(), requests = [];
  const services = setupServices({
    getDocument: () => document,
    storage: storage(),
    authFetch: async (path, init) => {
      requests.push({path, init});
      return new Response(JSON.stringify({schemaVersion: 1, client: {}, services: [], links: {}}));
    },
  });
  await services.refresh();
  const firstForm = document.root.children.find(child => child.tagName === 'FORM');
  assert.ok(firstForm, 'local controls render only after the local service configuration is available');
  assert.equal(document.root.children.some(child => child.tagName === 'SCRIPT'), false);
  assert.deepEqual(requests.map(request => request.path), ['/api/services']);
  services.render();
  const secondForm = document.root.children.find(child => child.tagName === 'FORM');
  assert.ok(secondForm);
  assert.notEqual(secondForm, firstForm, 'the local controls are restored after their container is re-rendered');
  assert.equal(document.root.children.some(child => child.tagName === 'SCRIPT'), false);
  assert.deepEqual(requests.map(request => request.path), ['/api/services']);
});
