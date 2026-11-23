import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createGoldNameSearch,createGoldNameSearchHandler,GOLD_NAME_SEARCH_PATH} from '../../apps/web/server/gold-name-search.mjs';

const edition='invented-name-release-v1';
const origin='https://local.test';
const unavailable={status:'unavailable'};
const invalid={status:'invalid_request'};
const unsupported={status:'unsupported_locale'};
const credit={id:'invented-credit-a',publisher:'Invented Press',edition:'Invented 7',
 citationUrl:'https://publisher.invalid/edition/7',attribution:'Invented credit, original spelling.',
 license:{label:'Invented test notice',url:'https://publisher.invalid/terms'}};
const other={...credit,id:'invented-credit-b',publisher:'Other Invented Publisher',edition:'Invented 8'};
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const encode=value=>Buffer.from(JSON.stringify(value),'utf8');

function row(id,en,fr,attributionId=credit.id){
 return {recordId:id,identityScope:'source-record',names:{
  en:{name:en,nameFieldId:id+'#name.en',attributionId},
  fr:{name:fr,nameFieldId:id+'#name.fr',attributionId},
 }};
}
function pack({records=[row('invented:food:a','Invented peach','Pêche inventée'),row('invented:food:b','Invented plum','Prune inventée',other.id)],change=()=>{}}={}){
 const used=new Set(records.flatMap(r=>Object.values(r.names).map(f=>f.attributionId)));
 const names={schema:'offmenu-gold-names/v1',releaseId:edition,records};
 const notice={schema:'offmenu-gold-name-notice/v1',releaseId:edition,attributions:[credit,other].filter(x=>used.has(x.id)).map(x=>structuredClone(x)),
  bindings:records.flatMap(r=>Object.entries(r.names).map(([locale,f])=>({recordId:r.recordId,locale,nameFieldId:f.nameFieldId,attributionId:f.attributionId})))};
 const manifest={schema:'offmenu-gold-name-search-manifest/v1',releaseId:edition,languages:['en','fr'],recordCount:records.length,
  namesSha256:'',noticeSha256:''};
 change({names,notice,manifest});
 const members={names:encode(names),notice:encode(notice)};
 manifest.namesSha256=sha(members.names);manifest.noticeSha256=sha(members.notice);
 members.manifest=encode(manifest);
 return {members,pin:{releaseId:edition,manifestSha256:sha(members.manifest)}};
}
function harness(bundle=pack(),pin=bundle.pin){
 const reads=[];
 const lookup=createGoldNameSearch({releasePin:pin,readArtifact:async name=>{reads.push(name);return bundle.members[name];}});
 return {lookup,reads,pin};
}
const request=(q='Pêche',locale='fr')=>({q,locale});

test('missing, malformed, or accessor-backed release pin returns unavailable before any artifact access',async()=>{
 for(const pin of [null,{}, {releaseId:edition,manifestSha256:'bad'}, {releaseId:edition,manifestSha256:'a'.repeat(64),source:'invented'}]){
  const h=harness(pack(),pin);
  assert.deepEqual(await h.lookup(request()),unavailable);
  assert.deepEqual(h.reads,[]);
 }
 const h=harness(pack(),Object.defineProperties({},{
  releaseId:{enumerable:true,value:edition},
  manifestSha256:{enumerable:true,get(){assert.fail('pin getter invoked');}},
 }));
 assert.deepEqual(await h.lookup(request()),unavailable);
 assert.deepEqual(h.reads,[]);
 assert.deepEqual(await createGoldNameSearch()(request()),unavailable);
});

test('wrong manifest hash or wrong manifest edition opens no names or notice',async()=>{
 const b=pack();
 for(const p of [{...b.pin,manifestSha256:'0'.repeat(64)},{...b.pin,releaseId:'another-invented-edition'}]){
  const h=harness(b,p);
  assert.deepEqual(await h.lookup(request()),unavailable);
  assert.deepEqual(h.reads,['manifest']);
 }
});

test('invalid or provider-shaped requests and unsupported locale do not open the locally scoped release',async()=>{
 const h=harness();
 for(const req of [null,{}, {q:'x',locale:'en'}, {q:'x'.repeat(97),locale:'en'}, {q:'fruit\u0000',locale:'en'},
  {q:'fruit',locale:'en',source:'invented'}, {q:'fruit',locale:'en',provider:'invented'}, {q:'fruit',locale:'en',releaseId:edition}]){
  assert.deepEqual(await h.lookup(req),invalid);
 }
 assert.deepEqual(await h.lookup(request('fruit','ar')),unsupported);
 assert.deepEqual(await h.lookup(request('fruit','en-AU')),unsupported);
 assert.deepEqual(h.reads,[]);
});

test('one exact language result carries only its own stable name, credit and release',async()=>{
 const h=harness();
 const r=await h.lookup(request('  PE\u0302CHE   INVE  '));
 const {id:ignored,...provenance}=credit;
 assert.deepEqual(r,{status:'ready',release:h.pin,locale:'fr',hasMore:false,matches:[{
  recordId:'invented:food:a',identityScope:'source-record',name:'Pêche inventée',locale:'fr',
  nameFieldId:'invented:food:a#name.fr',provenance,
 }]});
 assert.deepEqual(h.reads,['manifest','names','notice']);
 assert.deepEqual((await h.lookup(request('Peche'))).matches,[],'no accent stripping');
 assert.deepEqual((await h.lookup(request('Invented peach','fr'))).matches,[],'no implicit other language');
 const e=await h.lookup(request('invented peach','en'));
 assert.equal(e.matches[0].recordId,r.matches[0].recordId);
 assert.notEqual(e.matches[0].nameFieldId,r.matches[0].nameFieldId);
 e.matches[0].provenance.license.label='local mutation must not escape';
 assert.equal((await h.lookup(request('peach','en'))).matches[0].provenance.license.label,credit.license.label);
 assert.deepEqual(h.reads,['manifest','names','notice']);
});

test('ready emptiness and deterministic bounded distinct same-name matches are separate',async()=>{
 const records=Array.from({length:27},(_,i)=>row('invented:food:'+String(26-i).padStart(2,'0'),'Invented fruit','Fruit inventé'));
 const h=harness(pack({records}));
 const empty=await h.lookup(request('different','en'));
 assert.deepEqual(empty,{status:'ready',release:h.pin,locale:'en',matches:[],hasMore:false});
 const r=await h.lookup(request('invented','en'));
 assert.equal(r.matches.length,24);
 assert.equal(r.matches[0].recordId,'invented:food:00');
 assert.equal(r.matches.at(-1).recordId,'invented:food:23');
 assert.equal(new Set(r.matches.map(x=>x.recordId)).size,24);
 assert.equal(r.hasMore,true);
});

test('implicit or incomplete evidence, extra fields, and cross-field credit replay fail closed',async()=>{
 for(const change of [
  ({manifest})=>{manifest.languages=['en'];},
  ({manifest})=>{manifest.recordCount++;},
  ({names})=>{delete names.records[0].names.fr;},
  ({names})=>{names.records[0].nutrient=1;},
  ({names})=>{names.records[0].names.fr.attributionId=other.id;},
  ({notice})=>{notice.bindings[0].recordId='invented:food:unrelated';},
  ({notice})=>{notice.bindings[1].nameFieldId=notice.bindings[0].nameFieldId;},
  ({notice})=>{notice.attributions[0].citationUrl='javascript:untrusted';},
  ({notice})=>{notice.attributions[0].license.url='https://username:password@publisher.invalid/terms';},
  ({notice})=>{notice.releaseId='another-invented-edition';},
 ]){
  const h=harness(pack({change}));
  assert.deepEqual(await h.lookup(request('no such text')),unavailable,'bad input is not a qualified empty');
 }
});

test('bad member bytes, duplicate JSON names, and mutation cannot substitute for exact pins',async()=>{
 for(const key of ['names','notice']){
  const b=pack();
  b.members[key]=Buffer.from('{}');
  const h=harness(b);
  assert.deepEqual(await h.lookup(request()),unavailable);
  assert.deepEqual(h.reads,key==='names'?['manifest','names']:['manifest','names','notice']);
 }
 const b=pack();
 b.members.manifest=Buffer.from('{"releaseId":"invented-name-release-v1",'+b.members.manifest.toString().slice(1));
 const h=harness(b,{...b.pin,manifestSha256:sha(b.members.manifest)});
 assert.deepEqual(await h.lookup(request()),unavailable);
 assert.deepEqual(h.reads,['manifest']);
});

test('concurrent consumers share a single outcome for one immutable release',async()=>{
 const h=harness();
 const [fr,en]=await Promise.all([h.lookup(request()),h.lookup(request('invented','en'))]);
 assert.equal(fr.status,'ready');assert.equal(en.status,'ready');
 assert.deepEqual(fr.release,en.release);
 assert.deepEqual(h.reads,['manifest','names','notice']);
});

test('reserved HTTP adapter is exact, no-store and closed to query routing and unsupported methods',async()=>{
 const h=harness();
 const serve=createGoldNameSearchHandler(h.lookup);
 assert.equal(GOLD_NAME_SEARCH_PATH,'/api/gold/v1/names');
 const make=(suffix='',method='GET')=>new Request(origin+GOLD_NAME_SEARCH_PATH+suffix,{method});
 assert.equal(await serve(new Request(origin+GOLD_NAME_SEARCH_PATH+'/extra')),null);
 for(const url of ['?q=fruit&locale=en&source=invented','?q=fruit&q=again&locale=en','?q=fruit&locale=en&locale=fr','?q=fruit','?locale=en']){
  const r=await serve(make(url));
  assert.equal(r.status,400);assert.deepEqual(await r.json(),invalid);
 }
 const off=await serve(make('?q=fruit&locale=ar'));
 assert.equal(off.status,400);assert.deepEqual(await off.json(),unsupported);
 const post=await serve(make('?q=fruit&locale=en','POST'));
 assert.equal(post.status,405);assert.equal(post.headers.get('Allow'),'GET');
 assert.deepEqual(h.reads,[]);
 const r=await serve(make('?q=peach&locale=en'));
 assert.equal(r.status,200);assert.equal(r.headers.get('Cache-Control'),'no-store');
 assert.deepEqual(await r.json(),await h.lookup(request('peach','en')));
 const closed=await createGoldNameSearchHandler(createGoldNameSearch())(make('?q=peach&locale=en'));
 assert.equal(closed.status,503);assert.equal(closed.headers.get('Cache-Control'),'no-store');
 assert.deepEqual(await closed.json(),unavailable);
});
