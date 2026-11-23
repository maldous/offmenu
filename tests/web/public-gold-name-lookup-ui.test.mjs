import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {mountGoldNameSearch,readGoldNames} from '../../apps/web/src/gold-name-search-ui.js';

const release={releaseId:'synthetic-edition-v1',manifestSha256:'a'.repeat(64)};
const match=(id='one',locale='fr')=>({
 recordId:'invented:'+id,identityScope:'source-record',
 name:locale==='fr'?'Épi rôti':'Roasted ear',locale,nameFieldId:'invented-field-'+id,
 provenance:{publisher:'Invented publisher',edition:'Invented edition '+id,
  citationUrl:'https://example.invalid/record/'+id,attribution:'Exact invented credit '+id,
  license:{label:'Invented licence '+id,url:'https://example.invalid/licence/'+id}}
});
const ready=(locale='fr',matches=[match('one',locale)],hasMore=false)=>({status:'ready',release,locale,matches,hasMore});
const response=(status,body)=>({status,json:async()=>body});
function fixture(read,{ui='en'}={}){
 const node=(tag='div')=>({tag,children:[],dataset:{},attrs:{},listeners:{},textContent:'',hidden:false,value:'',
  append(...parts){this.children.push(...parts);},replaceChildren(...parts){this.children=parts;},
  setAttribute(a,v){this.attrs[a]=v;},addEventListener(type,run){this.listeners[type]=run;}});
 const ids=new Map();
 const get=id=>{if(!ids.has(id))ids.set(id,node());return ids.get(id);};
 const root={getElementById:get,createElement:tag=>node(tag),createTextNode:textContent=>({tag:'#text',textContent,children:[]})};
 get('gold-name-language').value='ui';
 let interactions=0;
 mountGoldNameSearch({root,read,getLanguage:()=>ui,setLocalizedText:(n,key)=>{n.textContent=key;n.lang=key==='Lookup unavailable.'&&ui==='ar'?'ar':'en';}});
 return {get,root,
  submit:()=>get('gold-name-search').listeners.submit({preventDefault(){interactions++;}}),
  invalidations:()=>interactions};
}
const flatten=n=>[n,...n.children.flatMap(flatten)];
const display=f=>f.get('gold-name-status').textContent;

test('only the canonical GET has the explicit name and language query, without provider, edition, credentials or fallback',async()=>{
 const calls=[], q=' '.repeat(188)+'Épi rôti'+' '.repeat(188);
 assert.equal(q.length,384);
 const out=await readGoldNames({q,locale:'fr',signal:new AbortController().signal},async(path,init)=>{
  calls.push({path,init});return response(200,ready());
 });
 assert.deepEqual(out,ready());
 assert.equal(calls.length,1);
 const url=new URL(calls[0].path,'https://example.invalid');
 assert.equal(url.pathname,'/api/gold/v1/names');
 assert.deepEqual([...url.searchParams],[['q',q],['locale','fr']]);
 assert.equal(calls[0].init.method,'GET');
 assert.equal(calls[0].init.mode,'same-origin');
 assert.equal(calls[0].init.redirect,'error');
 assert.equal(calls[0].init.credentials,'omit');
 assert.equal(calls[0].init.cache,'no-store');
});

test('missing route, offline, foreign or malformed envelope, and mismatched locale are unavailable, never empty',async()=>{
 let calls=0;
 const cases=[()=>response(404,{status:'ready',matches:[]}),()=>{throw Error('synthetic offline');},
  ()=>response(503,ready()),()=>response(200,ready('en',[])),()=>response(200,ready('fr',[],true)),
  ()=>response(200,{...ready('fr',[]),release:{manifestSha256:'a'.repeat(64)}}),
  ()=>response(200,{...ready(),provider:'invented'}),
  ()=>response(200,ready('fr',[{...match(),provenance:{...match().provenance,citationUrl:'http://example.invalid'}}])),
  ()=>({status:200,json:async()=>{throw Error('synthetic malformed');}})];
 for(const make of cases){
  const result=await readGoldNames({q:'épi',locale:'fr'},async()=>{calls++;return make();});
  assert.deepEqual(result,{status:'unavailable'});
 }
 assert.equal(calls,cases.length);
});

test('only successful, qualified zero results say no name matches and retain exact edition',async()=>{
 const f=fixture(async()=>ready('en',[]));
 f.get('gold-name-query').value='Unknown invented name';
 await f.submit();
 assert.equal(f.invalidations(),1);
 assert.equal(display(f),'No name matches in this edition.');
 assert.equal(f.get('gold-name-release').textContent,release.releaseId);
 assert.equal(f.get('gold-name-digest').textContent,release.manifestSha256);
 assert.equal(f.get('gold-name-edition').hidden,false);
 assert.equal(f.get('gold-name-results').children.length,0);
});

test('two exact same names remain distinct, with exact French text, edition, credits and sources',async()=>{
 const f=fixture(async({q,locale})=>{
  assert.equal(q,'épi');assert.equal(locale,'fr');return ready('fr',[match('one'),match('two')],true);
 },{ui:'ar'});
 f.get('gold-name-query').value='épi';f.get('gold-name-language').value='fr';
 await f.submit();
 const rows=f.get('gold-name-results').children;
 assert.equal(rows.length,2);
 assert.equal(display(f),'More names match. Try a more specific search.');
 for(const [i,id] of ['one','two'].entries()){
  const nodes=flatten(rows[i]);
  assert.ok(nodes.some(n=>n.tag==='bdi'&&n.dir==='auto'&&n.lang==='fr'&&n.textContent==='Épi rôti'));
  for(const text of ['Invented edition '+id,'Exact invented credit '+id,'Invented licence '+id,'invented:'+id])
   assert.ok(nodes.some(n=>n.textContent===text));
  assert.deepEqual(nodes.filter(n=>n.tag==='a').map(n=>[n.href,n.rel]),[
   ['https://example.invalid/record/'+id,'noopener noreferrer'],['https://example.invalid/licence/'+id,'noopener noreferrer']]);
 }
});

test('Arabic search locale is explicitly unsupported and does not reach transport',async()=>{
 let calls=0;
 const f=fixture(async()=>{calls++;return ready();},{ui:'ar'});
 f.get('gold-name-query').value='أرز';await f.submit();
 assert.equal(display(f),'Choose English or French to search food names.');
 assert.equal(calls,0);
 assert.equal(f.get('gold-name-edition').hidden,true);
});

test('release IDs accept exact API punctuation and 192-character boundary',async()=>{
 const boundary='A'+'._:/#-'.repeat(31)+'abcde';
 assert.equal(boundary.length,192);
 for(const releaseId of ['gold:edition_v1',boundary]){
  const expected={...ready('en',[]),release:{...release,releaseId}};
  const result=await readGoldNames({q:'rice',locale:'en'},async()=>response(200,expected));
  assert.deepEqual(result,expected,releaseId);
 }
});

test('ready results with invalid leading release character or overlong ID stay unavailable',async()=>{
 const overlong='A'+'0'.repeat(192);
 assert.equal(overlong.length,193);
 for(const releaseId of ['.invalid-leading',overlong]){
  const wire={...ready('en',[]),release:{...release,releaseId}};
  const result=await readGoldNames({q:'rice',locale:'en'},async()=>response(200,wire));
  assert.deepEqual(result,{status:'unavailable'},releaseId);
 }
});

test('digits and leading zeroes in a literal name use just the names route unchanged',async()=>{
 const raw='0001234567890',hits=[];
 const exact={...match('numeric','en'),name:raw};
 const f=fixture(args=>readGoldNames(args,async(path,init)=>{
  hits.push({path,method:init.method});
  return response(200,ready('en',[exact]));
 }));
 f.get('gold-name-query').value=raw;
 await f.submit();
 assert.deepEqual(hits,[{path:'/api/gold/v1/names?q='+raw+'&locale=en',method:'GET'}]);
 assert.equal(display(f),'Food names found.');
 assert.ok(flatten(f.get('gold-name-results')).some(n=>n.tag==='bdi'&&n.textContent===raw));
});

test('edit and repeat abort the prior search; stale ready data cannot resurrect results or edition',async()=>{
 const pending=[];
 const f=fixture(args=>new Promise(resolve=>pending.push({args,resolve})));
 const query=f.get('gold-name-query');
 query.value='early';const early=f.submit();
 query.value='later';query.listeners.input();
 assert.equal(pending[0].args.signal.aborted,true);
 const later=f.submit();
 pending[1].resolve({status:'unavailable'});await later;
 pending[0].resolve(ready('en'));await early;
 assert.equal(display(f),'Lookup unavailable.');
 assert.equal(f.get('gold-name-results').attrs['aria-busy'],'false');
 assert.equal(f.get('gold-name-results').children.length,0);
 assert.equal(f.get('gold-name-edition').hidden,true);
});

test('input error does not render no-match or scope metadata',async()=>{
 const f=fixture(async()=>({status:'invalid_request'}));
 f.get('gold-name-query').value='x';await f.submit();
 assert.equal(display(f),'Enter a food name from 2 to 96 characters.');
 assert.equal(f.get('gold-name-edition').hidden,true);
});

test('older cached workspace mounts no search and does not interrupt private-tool setup',()=>{
 assert.doesNotThrow(()=>mountGoldNameSearch({root:{getElementById:()=>null},read:()=>assert.fail('no route'),getLanguage:()=>assert.fail('no language lookup'),setLocalizedText:()=>assert.fail('no DOM write')}));
});

test('Data workspace mounts one accessible name form with separate unchanged private controls',()=>{
 const h=readFileSync(new URL('../../apps/web/assets/data-workspace.html',import.meta.url),'utf8');
 const j=readFileSync(new URL('../../apps/web/src/data-workspace.js',import.meta.url),'utf8');
 assert.equal((h.match(/\bid="gold-name-search"/g)||[]).length,1);
 assert.match(h,/<form id="gold-name-search" role="search" aria-describedby="gold-name-scope" hidden>/);
 assert.match(h,/role="status" id="gold-name-status" aria-atomic="true"/);
 assert.match(h,/<input id="gold-name-query"[^>]*maxlength="384"/);
 assert.match(h,/Search food names\. Barcode and nutrition lookup are not supported here\./);
 assert.doesNotMatch(h,/<select[^>]+(?:provider|source|edition)[^>]*>/i);
 for(const id of ['save-basket','save-health','health-history','evaluate','save-settings'])
  assert.ok(h.includes('id="'+id+'"'),id);
 assert.match(j,/mountGoldNameSearch\(\{setLocalizedText,getLanguage\}\);/);
});
