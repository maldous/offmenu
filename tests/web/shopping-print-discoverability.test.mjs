import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {buildDocument} from '../../apps/web/src/documents.js';
import {getLanguage, setLanguage, translateUI} from '../../apps/web/src/i18n.js';

const text = path => readFileSync(new URL('../../'+path, import.meta.url), 'utf8');
const index = text('apps/web/assets/index.html');
const decode = s => s.replaceAll('&amp;', '&');

test('Shopping gives the existing print route without adding a new action or modifying the list', context => {
 const hint = /<p id="shopping-print-hint" lang="en"><bdi dir="ltr">([\s\S]*?)<\/bdi><\/p>/.exec(index);
 assert.ok(hint, 'Shopping needs a visible, language-tagged print hint before its export actions');
 assert.match(hint[1], /^To print the full shopping list, open /);
 assert.match(hint[1], /Your browser shows the available print and PDF options\.$/);
 assert.doesNotMatch(hint[1], /<(?:a|button|script|img)\b|https?:/i);
 assert.ok(index.indexOf('id="shopping-add-form"') < hint.index && hint.index < index.indexOf('id="shopping-csv"'));
 const controls = [
  /<button data-view="me">(?:(?!<\/button>)[\s\S])*?<span data-i18n="([^"]+)"/,
  /<button id="documents-open">(?:(?!<\/button>)[\s\S])*?<span data-i18n="([^"]+)"/,
  /<option value="shopping" data-i18n="([^"]+)"/,
  /<button id="document-print"[^>]*data-i18n="([^"]+)"/
 ];
 const labels = [...hint[1].matchAll(/<bdi lang="en" data-i18n="([^"]+)">([^<]*)<\/bdi>/g)];
 assert.deepEqual(labels.map(x=>decode(x[1])),controls.map(pattern=>decode(pattern.exec(index)[1])));
 assert.deepEqual(labels.map(x=>decode(x[2])),labels.map(x=>decode(x[1])), 'No JS still shows the same English control labels');
 const app = text('apps/web/src/app.js');
 assert.match(app,/\$\('documents-open'\)\.onclick=\(\)=>\$\('documents-dialog'\)\.showModal\(\)/);
 assert.match(app,/\$\('document-print'\)\.onclick=[^\n]+window\.print\(\)/);

 const before=getLanguage();
 context.after(()=>setLanguage(before));
 setLanguage('ar');
 const hints=labels.map(([,key])=>({getAttribute:()=>decode(key)}));
 const controlsAsDOM=controls.map(pattern=>({getAttribute:()=>decode(pattern.exec(index)[1])}));
 const doc={documentElement:{},querySelectorAll:selector=>selector==='[data-i18n]'?[...hints,...controlsAsDOM]:[]};
 translateUI(doc);
 assert.equal(doc.documentElement.dir,'rtl');
 assert.deepEqual(hints.map(x=>[x.textContent,x.lang]),controlsAsDOM.map(x=>[x.textContent,x.lang]));
 assert.deepEqual(hints.slice(0,3).map(x=>x.lang),['ar','ar','ar']);
 assert.equal(hints[3].lang,'en');
});

test('shopping print is the full list rather than the collected or uncollected filter',()=>{
 const profile={country:'AU',plan:[],shopping:[
  {id:'generated-collected',name:'Generated collected row',amount:'1 unit',checked:true},
  {id:'generated-needed',name:'Generated needed row',amount:'2 units',checked:false}
 ]};
 const document=buildDocument('shopping',{profile,inventory:[],products:{},recipes:[],date:'2026-11-22',usePantry:false});
 assert.match(document.body,/Generated collected row/);
 assert.match(document.body,/Generated needed row/);
});
