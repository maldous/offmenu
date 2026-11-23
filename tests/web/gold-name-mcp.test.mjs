import test from 'node:test';
import assert from 'node:assert/strict';
import {integrationRoutes} from '../../apps/web/server/integrations.mjs';
import {admittedGoldNameTool,goldNameToolResult} from '../../apps/web/server/gold-name-mcp.mjs';

const origin='https://synthetic.invalid';
const releasePin=Object.freeze({releaseId:'invented-gold-release',manifestSha256:'a'.repeat(64)});
const provenance={publisher:'Invented publisher',edition:'fixture-1',citationUrl:'https://example.invalid/reference',
 attribution:'Synthetic example',license:{label:'Test fixture',url:'https://example.invalid/license'}};
const ready={status:'ready',release:releasePin,locale:'fr',hasMore:false,matches:[
 {recordId:'fictional-1',identityScope:'source-record',name:'Échantillon',locale:'fr',nameFieldId:'fictional-name-fr',provenance}
]};
const empty={...ready,matches:[]};
const tool='search_gold_food_names';
const options={verifiedUser:async()=>null,boundedJSON:async r=>r.json(),assets:{}};
async function rpc(method,{params,binding,scopes=['data:read'],token=true,resource=origin+'/mcp',headers={}}={}) {
 const env={DB:{prepare(sql){
  assert.match(sql,/SELECT .* FROM integration_tokens/);
  return {bind(){return {async first(){return {id:'fake',user_id:'synthetic-user',name:'Fixture grant',scopes:JSON.stringify(scopes),resource};}};}};
 }}};
 const request=new Request(origin+'/mcp',{method:'POST',headers:{
  ...(token?{Authorization:'Bearer om_Fixture'}:{}),Origin:origin,...headers
 },body:JSON.stringify({jsonrpc:'2.0',id:1,method,params})});
 const res=await integrationRoutes(request,env,{...options,goldNameSearch:binding});
 return {status:res.status,body:await res.json(),cache:res.headers.get('Cache-Control')};
}
const call=(args,opts={})=>rpc('tools/call',{...opts,params:{name:tool,arguments:args}});

test('default token, wrong scope and unpinned reader do not acquire the optional tool',async()=>{
 let reads=0;
 const binding={releasePin,lookupName:async()=>{reads++;return ready;}};
 assert.deepEqual((await rpc('tools/list')).body.result.tools.map(x=>x.name),['get_unified_records']);
 assert.deepEqual((await rpc('tools/list',{binding,scopes:['history:read']})).body.result.tools.map(x=>x.name),['get_food_history']);
 assert.deepEqual((await rpc('tools/list',{binding:{...binding,releasePin:null}})).body.result.tools.map(x=>x.name),['get_unified_records']);
 assert.equal((await call({q:'test',locale:'fr'},{binding,scopes:['history:read']})).body.error.code,-32602);
 assert.equal((await call({q:'test',locale:'fr'},{binding,token:false})).status,401);
 assert.equal((await call({q:'test',locale:'fr'},{binding,resource:origin+'/api/v1'})).status,401);
 assert.equal((await call({q:'test',locale:'fr'},{binding,headers:{Origin:'https://invalid.example'}})).status,403);
 assert.equal(reads,0);
});

test('one scoped tool projects exactly the injected normalized response and distinguishes qualified empty',async()=>{
 const observed=[];
 const binding={releasePin,lookupName:async input=>{observed.push(input);return input.q==='Absent'?empty:ready;}};
 const listing=await rpc('tools/list',{binding});
 assert.deepEqual(listing.body.result.tools.map(x=>x.name),['get_unified_records',tool]);
 assert.deepEqual(listing.body.result.tools[1].inputSchema.required,['q','locale']);
 assert.equal(listing.body.result.tools[1].inputSchema.additionalProperties,false);
 const querySchema=listing.body.result.tools[1].inputSchema.properties.q;
 assert.equal(querySchema.maxLength,384);
 assert.equal(querySchema.minLength,undefined);
 const padded=' '.repeat(97)+'ÉCHANTILLON';
 assert.ok(padded.length>96&&padded.length<=querySchema.maxLength);
 assert.equal(observed.length,0);
 for(const [q,want] of [[' ÉCHANTILLON ',ready],[padded,ready],['Absent',empty]]){
  const result=await call({q,locale:'fr'},{binding});
  assert.equal(result.cache,'no-store');
  assert.equal(result.body.result.isError,false);
  assert.deepEqual(result.body.result.structuredContent,want);
  assert.deepEqual(JSON.parse(result.body.result.content[0].text),want);
 }
 assert.deepEqual(observed,[{q:' ÉCHANTILLON ',locale:'fr'},{q:padded,locale:'fr'},{q:'Absent',locale:'fr'}]);
});

test('rejects routing selectors, sanitizes failures, and refuses wrong release or locale',async()=>{
 let reads=0;
 const binding={releasePin,lookupName:async()=>{reads++;return ready;}};
 for(const field of ['source','provider','releaseId','manifestSha256','market','fields']){
  const r=await call({q:'valid',locale:'fr',[field]:'unrelated'},{binding});
  assert.deepEqual(r.body.result,goldNameToolResult({status:'invalid_request'}));
 }
 assert.equal(reads,0);
 for(const [lookupName,status] of [
  [async()=>({...ready,release:{...releasePin,manifestSha256:'b'.repeat(64)}}),'unavailable'],
  [async()=>({...ready,locale:'en'}),'unavailable'],
  [async()=>{throw new Error('private path and operator details');},'unavailable'],
  [async()=>({status:'unsupported_locale',internal:'do not emit'}),'unsupported_locale'],
  [async()=>({status:'invalid_request'}),'invalid_request']
 ]){
  const r=await call({q:'valid',locale:'fr'},{binding:{releasePin,lookupName}});
  assert.deepEqual(r.body.result,goldNameToolResult({status}));
 }
 assert.equal(admittedGoldNameTool({lookupName:binding.lookupName}),null);
});
