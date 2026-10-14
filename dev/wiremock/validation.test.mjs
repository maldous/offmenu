import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {createMappings,CONTRACTS} from './mappings.mjs';
import {createOutboundAdapter,contractFor,loopbackOrigin,installBrowserAudit,validateIdentityTokenForm} from './adapter.mjs';
import {portNumber,verifyJar,birth,bootId,assertOwner} from './runtime.mjs';

import {req} from './probes.mjs';
import {samples} from './probes.mjs';

test('mapping inventory deterministic, unique, non-proxy and marked',()=>{
 const a=createMappings();assert.deepEqual(a,createMappings());assert.equal(new Set(a.map(x=>x.id)).size,a.length);
 for(const m of a){assert.equal(m.response.headers['X-OffMenu-Dev-Mock'],'wiremock');assert.ok(!('proxyBaseUrl' in m.response));assert.ok(!m.postServeActions);}
});
test('strict loopback origin and upstream URL boundaries',()=>{
 for(const s of ['https://127.0.0.1:9090','http://localhost:9090','http://127.0.0.1','http://127.0.0.1:9090/x','http://user@127.0.0.1:9090','http://127.0.0.1:9090/?x=1'])assert.throws(()=>loopbackOrigin(s));
 assert.equal(loopbackOrigin('http://127.0.0.1:9090'),'http://127.0.0.1:9090');
 for(const s of ['http://world.openfoodfacts.org/api/v2/product/0001.json','https://user@world.openfoodfacts.org/api/v2/product/0001.json','https://world.openfoodfacts.org:444/api/v2/product/0001.json'])assert.equal(contractFor(s,'GET'),undefined);
});
test('PID birth and stale custody rejected before network access',async()=>{
 assert.ok(await birth(process.pid));await assert.rejects(assertOwner({cwd:'/wrong',pid:process.pid}),/cwd differs/);
 await assert.rejects(assertOwner({cwd:process.cwd(),pid:process.pid,bootId:await bootId(),birthTicks:'0'}),/PID birth differs/);
 await assert.rejects(assertOwner({cwd:process.cwd(),pid:process.pid,bootId:'wrong-boot'}),/boot ID differs/);
 assert.throws(()=>portNumber('0'));assert.throws(()=>portNumber('1024x'));assert.equal(portNumber('9090'),9090);
 await assert.rejects(verifyJar(new URL('./contracts.json',import.meta.url)),/SHA512/);
});

test('adapter and scenario matrix over loopback fixture transport (not real WireMock)',async t=>{
 let hits=0;const seen=[];const mappings=createMappings();const timers=new Set();
 const server=createServer(async(r,s)=>{
  hits++;seen.push(r.url);let body='';for await(const part of r)body+=part;
  const path=new URL(r.url,'http://127.0.0.1').pathname;
  const m=mappings.filter(m=>m.request.method===r.method&&(m.request.urlPath===path||m.request.urlPathPattern&&new RegExp('^(?:'+m.request.urlPathPattern+')$').test(path))&&Object.entries(m.request.headers||{}).every(([k,v])=>v.equalTo?r.headers[k.toLowerCase()]===v.equalTo:new RegExp(v.matches).test(r.headers[k.toLowerCase()]||''))&&(m.request.bodyPatterns||[]).every(p=>body.includes(p.contains))).sort((a,b)=>(a.priority||5)-(b.priority||5))[0];
  if(!m){s.writeHead(404);s.end('unmatched');return;}
  const respond=()=>{s.writeHead(m.response.status,m.response.headers);s.end(m.response.base64Body?Buffer.from(m.response.base64Body,'base64'):m.response.jsonBody!==undefined?JSON.stringify(m.response.jsonBody):m.response.body||'');};
  if(m.response.fixedDelayMilliseconds){const timer=setTimeout(()=>{timers.delete(timer);respond();},m.response.fixedDelayMilliseconds);timers.add(timer);s.on('close',()=>{clearTimeout(timer);timers.delete(timer);});}else respond();
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const origin=`http://127.0.0.1:${server.address().port}`;
 try{
  for(const c of CONTRACTS.http)for(const scenario of CONTRACTS.scenarios)await t.test(`${c.id}/${scenario}`,async()=>{
   const events=[];const response=await createOutboundAdapter({wiremockOrigin:origin,scenario,timeoutMs:100,onEvent:e=>events.push(e)})(req(c));
   const expected=scenario==='error'?503:scenario==='auth'?401:scenario==='rate-limit'?429:scenario==='timeout'?502:200;
   assert.equal(response.status,expected);assert.equal(events.length,1);assert.equal(events[0].blocked,scenario==='timeout');assert.equal(events[0].contract,c.id);
   if(scenario==='rate-limit')assert.equal(response.headers.get('retry-after'),'1');
  });
  await t.test('no network for unknown host, method, cookie or real credential',async()=>{
   const adapter=createOutboundAdapter({wiremockOrigin:origin});const before=hits;
   for(const r of [new Request('https://example.com/'),new Request(samples.off,{method:'DELETE'}),new Request(samples.off,{headers:{cookie:'session=real'}}),new Request(samples.off,{headers:{authorization:'Bearer real'}}),new Request(samples.usda.replace('fixture-usda','real'))])assert.equal((await adapter(r)).status,502);
   assert.equal(hits,before);
  });
  await t.test('known unseeded path blocked; binary corpus checksums match',async()=>{
   const adapter=createOutboundAdapter({wiremockOrigin:origin});assert.equal((await adapter(new Request('https://offmenu-corpus.netlify.app/common-data/missing'))).status,502);
   const manifest=await (await adapter(new Request(samples.corpus))).json();const {createHash}=await import('node:crypto');
   for(const file of manifest.files){const r=await adapter(new Request('https://offmenu-corpus.netlify.app/releases/fixture-wiremock/'+file.key));const b=Buffer.from(await r.arrayBuffer());assert.equal(b.length,file.bytes);assert.equal(createHash('sha256').update(b).digest('hex'),file.sha256);}
  });
  assert.ok(seen.every(s=>s.startsWith('/')));
 }finally{for(const timer of timers)clearTimeout(timer);server.closeAllConnections();await new Promise(r=>server.close(r));}
});
test('unmarked success and redirects fail closed',async()=>{
 const original=globalThis.fetch;
 try{for(const response of [new Response('{}'),new Response('',{status:302,headers:{'X-OffMenu-Dev-Mock':'wiremock',location:'https://example.com'}})]){globalThis.fetch=async()=>response;assert.equal((await createOutboundAdapter({wiremockOrigin:'http://127.0.0.1:9090'})(new Request(samples.off))).status,502);}}
 finally{globalThis.fetch=original;}
});
test('browser rejects contexts lacking WebSocket audit',async()=>{
 await assert.rejects(installBrowserAudit({},{appOrigin:'http://127.0.0.1:9091',wiremockOrigin:'http://127.0.0.1:9090'}),/WebSocket/);
});

import {invalidForms} from './identity-validation.mjs';
import {ACTORS} from './fixtures.mjs';
test('W10-F2 strict grants reject malformed fields for every actor before transport',()=>{
 for(const actor of Object.values(ACTORS)){
  for(const invalid of invalidForms(actor))assert.throws(()=>validateIdentityTokenForm(invalid.body,'application/x-www-form-urlencoded'),e=>e.identityStatus===invalid.status);
  assert.equal(validateIdentityTokenForm(new URLSearchParams({password:'fixture-password',username:actor.email,grant_type:'password'}).toString(),'application/x-www-form-urlencoded'),new URLSearchParams({grant_type:'password',username:actor.email,password:'fixture-password'}).toString());
 }
 assert.throws(()=>validateIdentityTokenForm('{}','application/json'),e=>e.identityStatus===400);
});
