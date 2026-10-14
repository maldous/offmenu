import assert from 'node:assert/strict';
import {ACTORS} from './fixtures.mjs';
import {createOutboundAdapter} from './adapter.mjs';
const upstream='https://offmenu-accounts.netlify.app/.netlify/identity';
export function invalidForms(actor){
 const user=new URLSearchParams({username:actor.email}).toString();const valid=new URLSearchParams({grant_type:'password',username:actor.email,password:'fixture-password'}).toString();
 return [
  {body:`grant_type=password&${user}`,status:401},
  {body:`grant_type=password&${user}&password=`,status:401},
  {body:`grant_type=unsupported&${user}&password=fixture-password`,status:401},
  {body:`${user}&password=fixture-password`,status:401},
  {body:`grant_type=password&${user}&password=wrong`,status:401},
  {body:valid+'&password=fixture-password',status:400},
  {body:valid+'&grant_type=password',status:400},
  {body:valid+'&username='+encodeURIComponent(actor.email),status:400},
  {body:valid+'&refresh_token='+actor.refreshToken,status:400},
  {body:`grant_type=refresh_token&refresh_token=${actor.refreshToken}&password=fixture-password`,status:400},
  {body:`grant_type=refresh_token&refresh_token=${actor.refreshToken}&refresh_token=${actor.refreshToken}`,status:400},
  {body:'grant_type=refresh_token',status:401},
  {body:'grant_type=refresh_token&refresh_token=',status:401},
 ];
}
export async function validateIdentityRuntime(origin){
 let assertions=0;const check=(actual,expected,message)=>{assert.equal(actual,expected,message);assertions++;};
 const adapter=createOutboundAdapter({wiremockOrigin:origin});
 const call=(path,{method='GET',actor,body,scenario}={})=>(scenario?createOutboundAdapter({wiremockOrigin:origin,scenario}):adapter)(new Request(upstream+path,{method,headers:{...(actor?{authorization:'Bearer '+actor.token}:{}),...(body!==undefined?{'content-type':'application/x-www-form-urlencoded'}:{})},...(body!==undefined?{body}:{})}));
 const password=actor=>new URLSearchParams({grant_type:'password',username:actor.email,password:'fixture-password'}).toString();
 const refresh=actor=>new URLSearchParams({grant_type:'refresh_token',refresh_token:actor.refreshToken}).toString();
 for(const [name,actor] of Object.entries(ACTORS)){
  for(const invalid of invalidForms(actor)){
   check((await call('/token',{method:'POST',body:invalid.body})).status,invalid.status,name+' adapter rejects malformed grant');
   const direct=await fetch(origin+'/.netlify/identity/token',{method:'POST',headers:{'content-type':'application/x-www-form-urlencoded','X-OffMenu-Upstream-Host':'offmenu-accounts.netlify.app','X-OffMenu-Scenario':'success'},body:invalid.body});
   check(direct.status,401,name+' direct mapping cannot issue token for malformed grant');
  }
  let token=await call('/token',{method:'POST',body:password(actor)});check(token.status,200,name+' password valid');check((await token.json()).access_token,actor.token,name+' exact synthetic token');
  check((await call('/user',{actor})).status,200,name+' user initially valid');
  check((await call('/token',{method:'POST',body:refresh(actor)})).status,200,name+' refresh initially valid');
  check((await call('/logout',{method:'POST',actor})).status,200,name+' logout success');
  check((await call('/user',{actor})).status,401,name+' user revoked');
  check((await call('/token',{method:'POST',body:refresh(actor)})).status,401,name+' refresh revoked');
  check((await call('/user',{actor,scenario:'unknown-barcode'})).status,401,name+' revocation shared across fixture scenarios');
  check((await call('/logout',{method:'POST',actor})).status,401,name+' repeated logout denied');
  for(const invalid of invalidForms(actor))check((await call('/token',{method:'POST',body:invalid.body})).status,invalid.status,name+' invalid login cannot revive');
  check((await call('/user',{actor})).status,401,name+' still revoked after invalid login');
  for(const other of Object.values(ACTORS).filter(a=>a!==actor)){check((await call('/user',{actor:other})).status,200,name+' leaves other actor valid');check((await call('/token',{method:'POST',body:refresh(other)})).status,200,name+' leaves other refresh valid');}
  check((await call('/token',{method:'POST',body:password(actor),scenario:'error'})).status,503,name+' failed login does not revive');
  check((await call('/user',{actor})).status,401,name+' still revoked after error');
  check((await call('/token',{method:'POST',body:password(actor)})).status,200,name+' explicit password revives');
  check((await call('/user',{actor})).status,200,name+' revived user valid');
  check((await call('/token',{method:'POST',body:refresh(actor)})).status,200,name+' revived refresh valid');
 }
 check((await call('/logout',{method:'POST',actor:ACTORS.alice})).status,200,'revoke Alice for reset proof');
 check((await call('/user',{actor:ACTORS.alice})).status,401,'Alice revoked before reset');
 return {aliceRevokedForReset:true,semanticsVersion:'offmenu-identity-session/2',actors:Object.keys(ACTORS),assertions,malformedGrantCasesPerActor:13,transports:['adapter','direct Java WireMock'],logoutRevocation:true,otherActorPreservation:true,passwordRevival:true};
}

export async function validateIdentityReset(origin){
 const adapter=createOutboundAdapter({wiremockOrigin:origin});
 assert.equal((await adapter(new Request(upstream+'/user',{headers:{authorization:'Bearer '+ACTORS.alice.token}}))).status,200,'reset restores user');
 assert.equal((await adapter(new Request(upstream+'/token',{method:'POST',headers:{'content-type':'application/x-www-form-urlencoded'},body:new URLSearchParams({grant_type:'refresh_token',refresh_token:ACTORS.alice.refreshToken}).toString()}))).status,200,'reset restores refresh');
 return {assertions:2,resetRestoresRevokedActor:true};
}
