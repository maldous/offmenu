import {Response as WorkerResponse} from 'miniflare';
import {CONTRACTS} from './mappings.mjs';
import {ACTORS} from './fixtures.mjs';
export function loopbackOrigin(value){const u=new URL(value);if(u.protocol!=='http:'||!['127.0.0.1','[::1]'].includes(u.hostname)||!u.port||u.username||u.password||u.pathname!=='/'||u.search||u.hash)throw Error('WireMock must use an explicit loopback HTTP origin/port.');return u.origin;}
export function contractFor(url,method){const u=new URL(url);if(u.protocol!=='https:'||u.username||u.password||(u.port&&u.port!=='443'))return undefined;return CONTRACTS.http.find(c=>(c.hosts?.includes(u.hostname)||c.hostPattern&&new RegExp(c.hostPattern).test(u.hostname))&&c.methods.includes(method.toUpperCase())&&c.paths.some(p=>new RegExp(p).test(u.pathname)));}
export function validateIdentityTokenForm(body,type){
 const reject=(message,status=401)=>{const e=new Error(message);e.identityStatus=status;throw e;};
 if(type.split(';')[0].trim().toLowerCase()!=='application/x-www-form-urlencoded')reject('Identity token requires form encoding',400);
 const p=new URLSearchParams(body||'');
 if([...p.keys()].some(k=>p.getAll(k).length!==1))reject('Ambiguous Identity token fields',400);
 const grant=p.get('grant_type');
 if(grant!=='password'&&grant!=='refresh_token')reject('Unsupported Identity grant');
 const required=grant==='password'?['grant_type','username','password']:['grant_type','refresh_token'];
 if([...p.keys()].some(k=>!required.includes(k)))reject('Ambiguous or unsupported Identity fields',400);
 if(required.some(k=>!p.get(k)))reject('Missing Identity credential');
 if(grant==='password'&&(!Object.values(ACTORS).some(a=>a.email===p.get('username'))||p.get('password')!=='fixture-password'))reject('Unknown synthetic credential');
 if(grant==='refresh_token'&&!Object.values(ACTORS).some(a=>a.refreshToken===p.get('refresh_token')))reject('Unknown synthetic credential');
 return new URLSearchParams(required.map(k=>[k,p.get(k)])).toString();
}
function syntheticOnly(url,headers,body,contract){
 if(headers.has('cookie')||headers.has('proxy-authorization'))throw Error('Ambient credentials refused.');
 const expected={api_key:'fixture-usda',app_id:'fixture-edamam-id',app_key:'fixture-edamam-key'};
 for(const [name,value] of url.searchParams)if(/key|token|secret|password/i.test(name)&&value!==expected[name])throw Error('Non-fixture query credential refused.');
 const auth=headers.get('authorization');if(auth&&!Object.values(ACTORS).some(a=>auth==='Bearer '+a.token)&&auth!=='Bearer fixture-ai'&&auth!=='Bearer fixture-invalid')throw Error('Non-fixture authorization refused.');
 if(headers.has('api-key')&&headers.get('api-key')!=='fixture-brevo')throw Error('Non-fixture email key refused.');
 if(headers.has('x-api-key'))throw Error('Uncontracted credential header refused.');
 const sentry=headers.get('x-sentry-auth');if(sentry&&(!/(?:^|,\s*)sentry_key=0{32}(?:,|$)/.test(sentry)||sentry.split(',').filter(v=>v.trim().startsWith('sentry_key=')).length!==1))throw Error('Non-fixture diagnostics key refused.');
 if(contract.id==='identity'&&url.pathname==='/.netlify/identity/token')return validateIdentityTokenForm(body,headers.get('content-type')||'');
 if(contract.id==='identity'&&body){const type=headers.get('content-type')||'';let data;if(type.includes('json')){data=JSON.parse(body);}else data=Object.fromEntries(new URLSearchParams(body));for(const name of ['email','username'])if(data[name]&&!/^(alice|bob|admin)@example\.test$/.test(data[name]))throw Error('Identity accepts synthetic actors only.');if(data.password&&data.password!=='fixture-password')throw Error('Identity accepts fixture-password only.');if(data.refresh_token&&!Object.values(ACTORS).some(a=>a.refreshToken===data.refresh_token))throw Error('Non-fixture refresh token refused.');}
 if(contract.id==='brevo'&&body){const payload=JSON.parse(body);const addresses=[payload.sender,...(payload.to||[])];if(addresses.some(x=>!x?.email?.endsWith('@example.test')))throw Error('Email accepts synthetic recipients only.');}
 return body;
}
export function createOutboundAdapter({wiremockOrigin,scenario='success',overrides={},timeoutMs=2000,onEvent=()=>{}}){
 const origin=loopbackOrigin(wiremockOrigin);if(!CONTRACTS.scenarios.includes(scenario)||Object.values(overrides).some(s=>!CONTRACTS.scenarios.includes(s)))throw Error('Unknown fixture scenario.');
 return async request=>{
  const u=new URL(request.url),contract=contractFor(u,request.method),event={host:u.hostname,path:u.pathname,method:request.method,contract:contract?.id||null};
  try{
   if(!contract)throw Error('Uncontracted outbound request; live passthrough is disabled.');
   const headers=new Headers(request.headers);let body=['GET','HEAD'].includes(request.method)?undefined:await request.text();body=syntheticOnly(u,headers,body,contract);
   const local=new URL(u.pathname+u.search,origin);const forwarded=new Headers();for(const name of ['content-type','accept','authorization','api-key','x-api-version','x-sentry-auth'])if(headers.has(name))forwarded.set(name,headers.get(name));
   forwarded.set('X-OffMenu-Upstream-Host',u.hostname);forwarded.set('X-OffMenu-Scenario',overrides[contract.id]||scenario);
   const response=await fetch(local,{method:request.method,headers:forwarded,body,redirect:'manual',signal:AbortSignal.timeout(timeoutMs)});
   if(response.headers.get('X-OffMenu-Dev-Mock')!=='wiremock')throw Error('Known dependency has no seeded WireMock mapping.');
   if(response.status>=300&&response.status<400)throw Error('Mock redirects refused.');
   onEvent({...event,status:response.status,blocked:false});return new WorkerResponse(await response.arrayBuffer(),{status:response.status,headers:response.headers});
  }catch(error){onEvent({...event,status:error.identityStatus||502,blocked:true,error:error.message});return WorkerResponse.json({error:'Development mock failure: '+error.message},{status:error.identityStatus||502,headers:{'X-OffMenu-Dev-Mock':error.identityStatus?'wiremock':'blocked','Cache-Control':'no-store'}});}
 };
}
// Playwright BrowserContext adapter: install before any navigation.
export async function installBrowserAudit(context,{appOrigin,wiremockOrigin,scenario='success',onEvent=()=>{}}){
 const app=new URL(appOrigin);if(app.protocol!=='http:'||app.username||app.password||!app.port||app.pathname!=='/'||app.search||app.hash||!['127.0.0.1','[::1]'].includes(app.hostname))throw Error('Browser audit requires a local app.');
 if(context.serviceWorkers?.().length)throw Error('Existing service workers bypass browser audit; create context with serviceWorkers: block.');
 if(typeof context.routeWebSocket!=='function')throw Error('Browser audit requires WebSocket routing support.');
 await context.routeWebSocket('**/*',socket=>{onEvent({blocked:true,error:'Development WebSocket blocked'});socket.close();});
 const adapter=createOutboundAdapter({wiremockOrigin,scenario,onEvent});
 await context.route('**/*',async route=>{
  const r=route.request(),u=new URL(r.url());if(u.origin===app.origin)return route.continue();
  const contract=contractFor(u,r.method());if(!contract||!['browser','both'].includes(contract.kind)){onEvent({host:u.hostname,path:u.pathname,method:r.method(),blocked:true,error:'Uncontracted browser request'});return route.fulfill({status:502,contentType:'text/plain',body:'External development request blocked; no live passthrough.'});}
  const response=await adapter(new Request(r.url(),{method:r.method(),headers:r.headers(),...(['GET','HEAD'].includes(r.method())?{}:{body:r.postData()||''})}));
  return route.fulfill({status:response.status,headers:Object.fromEntries(response.headers),body:Buffer.from(await response.arrayBuffer())});
 });
}
