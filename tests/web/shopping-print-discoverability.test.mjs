import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {t} from '../../apps/web/src/i18n.js';

test('shopping print hint repeats the real control labels through shared locale keys, with isolated English fallbacks',()=>{
 const index=readFileSync(new URL('../../apps/web/assets/index.html',import.meta.url),'utf8');
 const hint=index.match(/<p id="shopping-print-hint">(.+?)<\/p>/)?.[1];
 assert.ok(hint);
 const decode=key=>key.replaceAll('&amp;','&');
 const key=pattern=>decode(index.match(pattern)[1]);
 const keys=[key(/<button data-view="me"[^>]*data-i18n="([^"]+)"/),
  key(/<button id="documents-open"[^>]*data-i18n="([^"]+)"/),
  key(/<option value="shopping"[^>]*data-i18n="([^"]+)"/),
  key(/<button id="document-print"[^>]*data-i18n="([^"]+)"/)];
 const labels=[...hint.matchAll(/<bdi data-i18n="([^"]+)"(.*?)>([^<]+)<\/bdi>/g)];
 assert.deepEqual(labels.map(m=>decode(m[1])),keys);
 assert.deepEqual(labels.map(m=>t(decode(m[3]),{},'ar')),['♧ حسابي','▤ مستندات للطباعة وKindle','Shopping list','Print / Save PDF ↓']);
 assert.ok(labels.slice(2).every(m=>m[2].includes('lang="en"')));
 assert.match(t('Your browser shows the available print and PDF options.',{},'en'),/browser.*available print and PDF options/);
 assert.match(t('Your browser shows the available print and PDF options.',{},'ar'),/\p{Script=Arabic}/u);
});
