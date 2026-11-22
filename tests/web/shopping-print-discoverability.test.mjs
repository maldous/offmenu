import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {t} from '../../apps/web/src/i18n.js';

test('shopping copy exposes the existing browser print path without adding an action or shortcut',()=>{
 const index=readFileSync(new URL('../../apps/web/assets/index.html',import.meta.url),'utf8');
 const app=readFileSync(new URL('../../apps/web/src/app.js',import.meta.url),'utf8');
 const hint=index.match(/<p id="shopping-print-hint" data-i18n="([^"]+)">([^<]+)<\/p>/);
 assert.ok(hint);
 assert.equal(hint[1],hint[2]);
 const key=hint[1].replaceAll('&amp;','&');
 assert.match(key,/Me, then Printable documents & Kindle.*Shopping list.*Print \/ Save PDF.*browser/);
 assert.match(t(key,{},'ar'),/\p{Script=Arabic}/u);
 assert.ok(index.indexOf(hint[0])<index.indexOf('id="shopping-csv"'));
 assert.match(index,/<button id="documents-open"[^>]*>/);
 assert.match(index,/<option value="shopping"[^>]*>Shopping list<\/option>/);
 assert.match(index,/<button id="document-print"[^>]*>Print \/ Save PDF/);
 assert.match(app,/\$\('document-print'\)\.onclick[^\n]+window\.print\(\)/);
});
