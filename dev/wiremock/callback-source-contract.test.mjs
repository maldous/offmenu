import test from 'node:test';
import assert from 'node:assert/strict';
import {ACTORS,identityToken} from './fixtures.mjs';
import {createMappings} from './mappings.mjs';
import {contractFor} from './adapter.mjs';
import {CALLBACK_SOURCE_CONTRACT,callbackSourceTokenRequest,validateCallbackSourceReply} from './callback-source-contract.mjs';
const options={httpStatus:200,localOrigin:'http://127.0.0.1:19104'};

test('all actor sources use the strict existing password grant without performing I/O',()=>{
 for(const id of Object.keys(ACTORS)){
  const r=callbackSourceTokenRequest(id);assert.equal(contractFor(r.url,r.method).id,'identity');
  assert.deepEqual(Object.fromEntries(new URLSearchParams(r.body)),{grant_type:'password',username:ACTORS[id].email,password:'fixture-password'});
  assert.equal(r.headers['content-type'],'application/x-www-form-urlencoded');assert.ok(Object.isFrozen(r));
 }
 assert.throws(()=>callbackSourceTokenRequest('real-person'),/Unknown synthetic actor/);
});
test('exact native actor/token pairs accepted with explicit non-acceptance boundaries',()=>{
 for(const id of Object.keys(ACTORS)){
  const r=validateCallbackSourceReply(id,identityToken(id),options);assert.deepEqual(r.tokenFields,identityToken(id));
  assert.equal(r.currentSessionVerified,false);assert.equal(r.providerAcceptance,false);assert.equal(r.consent,'unknown');assert.equal(r.callbackEndpointStatus,501);assert.ok(Object.isFrozen(r.tokenFields));
 }
});
test('failed grants, mixed actors, altered lifetimes and invented consent/callback fields rejected',()=>{
 for(const status of [400,401,403,500,502])assert.throws(()=>validateCallbackSourceReply('alice',identityToken('alice'),{...options,httpStatus:status}),/Successful native/);
 for(const reply of [identityToken('admin'),{...identityToken('alice'),refresh_token:ACTORS.bob.refreshToken},{...identityToken('alice'),expires_in:86400}])assert.throws(()=>validateCallbackSourceReply('alice',reply,options),/mismatch/);
 for(const name of ['state','nonce','provider','redirect_uri','consent','accessToken','id_token'])assert.throws(()=>validateCallbackSourceReply('alice',{...identityToken('alice'),[name]:'invented'},options),/Unsupported or ambiguous/);
 const missing=identityToken('alice');delete missing.refresh_token;assert.throws(()=>validateCallbackSourceReply('alice',missing,options),/Unsupported or ambiguous/);
});
test('external/credentialed/path/query callback destinations cannot become redirect targets',()=>{
 for(const localOrigin of ['https://accounts.google.com:443','http://localhost:19104','http://127.0.0.1','http://user@127.0.0.1:19104','http://127.0.0.1:19104/callback','http://127.0.0.1:19104/?redirect=https://example.com'])assert.throws(()=>validateCallbackSourceReply('alice',identityToken('alice'),{...options,localOrigin}));
});
test('existing native authorize/callback defaults remain 501 for every scenario',()=>{
 const routes=createMappings().filter(m=>/^identity-(authorize|callback)-/.test(m.name||''));assert.equal(routes.length,14);assert.ok(routes.every(r=>r.response.status===501));
 assert.equal(CALLBACK_SOURCE_CONTRACT.providerAcceptance,false);assert.ok(Object.isFrozen(CALLBACK_SOURCE_CONTRACT.fragmentAllowedKeys));
});

test('C12-01 rejects accessor replies without invoking getters or returning unchecked fields',()=>{
 for(const key of ['expires_in','access_token']){
  let reads=0;const reply=identityToken('alice');
  Object.defineProperty(reply,key,{enumerable:true,get(){reads++;return key==='expires_in'?(reads===1?3600:86400):(reads===1?ACTORS.alice.token:ACTORS.bob.token);}});
  assert.throws(()=>validateCallbackSourceReply('alice',reply,options));assert.equal(reads,0);
 }
});
test('C12-02 both exports reject coercible/boxed actors without running identity hooks',()=>{
 let coercions=0;const id={ [Symbol.toPrimitive](){return ++coercions===4?'bob':'alice';}};
 const reply={...identityToken('alice'),refresh_token:ACTORS.bob.refreshToken};
 assert.throws(()=>validateCallbackSourceReply(id,reply,options));assert.throws(()=>callbackSourceTokenRequest(id));assert.equal(coercions,0);
 for(const id of [new String('alice'),['alice'],null,()=> 'alice',Symbol('alice')]){
  assert.throws(()=>callbackSourceTokenRequest(id));assert.throws(()=>validateCallbackSourceReply(id,identityToken('alice'),options));
 }
});
test('strict own-data snapshots reject proxies/hidden fields and allow native null-prototype records',()=>{
 let traps=0;const proxy=new Proxy(identityToken('alice'),{ownKeys(target){traps++;return Reflect.ownKeys(target);},get(target,key){traps++;return target[key];},getOwnPropertyDescriptor(target,key){traps++;return Object.getOwnPropertyDescriptor(target,key);}});
 assert.throws(()=>validateCallbackSourceReply('alice',proxy,options));assert.equal(traps,0);
 for(const key of ['nonce',Symbol('hidden')]){const reply=identityToken('alice');Object.defineProperty(reply,key,{value:'hidden',enumerable:false});assert.throws(()=>validateCallbackSourceReply('alice',reply,options));}
 const reply=Object.assign(Object.create(null),identityToken('alice'));const r=validateCallbackSourceReply('alice',reply,options);reply.expires_in=86400;reply.access_token=ACTORS.bob.token;assert.deepEqual(r.tokenFields,identityToken('alice'));
});
test('metadata accessors and coercible origins cannot run hooks at the same input boundary',()=>{
 let hooks=0;const metadata={localOrigin:options.localOrigin};Object.defineProperty(metadata,'httpStatus',{enumerable:true,get(){hooks++;return 200;}});
 assert.throws(()=>validateCallbackSourceReply('alice',identityToken('alice'),metadata));assert.equal(hooks,0);
 const localOrigin={toString(){hooks++;return options.localOrigin;}};assert.throws(()=>validateCallbackSourceReply('alice',identityToken('alice'),{httpStatus:200,localOrigin}));assert.equal(hooks,0);
});
