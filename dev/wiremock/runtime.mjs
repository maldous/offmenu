import {readFile,writeFile,mkdir,realpath} from 'node:fs/promises';
import {createHash,randomUUID} from 'node:crypto';
import {spawn} from 'node:child_process';
import {createServer} from 'node:net';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createMappings} from './mappings.mjs';
const base=fileURLToPath(new URL('.runtime/',import.meta.url)).replace(/\/$/,'');
const cwd=fileURLToPath(new URL('../../',import.meta.url)).replace(/\/$/,'');
const lock=JSON.parse(await readFile(new URL('./runtime-lock.json',import.meta.url),'utf8'));
const digest=value=>createHash('sha256').update(value).digest('hex');
export function portNumber(value){const n=Number(value);if(!/^\d+$/.test(String(value))||!Number.isInteger(n)||n<1024||n>65535)throw Error('Explicit unprivileged port 1024–65535 required');return n;}
export async function bootId(){return (await readFile('/proc/sys/kernel/random/boot_id','utf8')).trim();}
export async function birth(pid){const raw=await readFile(`/proc/${pid}/stat`,'utf8');return raw.slice(raw.lastIndexOf(')')+2).split(' ')[19];}
export async function verifyJar(path){const data=await readFile(path);if(createHash('sha512').update(data).digest('hex')!==lock.sha512)throw Error('WireMock JAR does not match runtime-lock.json SHA512');}
export async function assertOwner(record){
 if(record.cwd!==cwd)throw Error('Custody cwd differs');
 if(await bootId()!==record.bootId)throw Error('Linux boot ID differs; refusing stale custody');
 if(await birth(record.pid)!==record.birthTicks)throw Error('PID birth differs; refusing stale custody');
 const argv=(await readFile(`/proc/${record.pid}/cmdline`,'utf8')).split('\0');
 if(!argv.includes(record.jar)||argv[argv.indexOf('--root-dir')+1]!==record.root||argv[argv.indexOf('--port')+1]!==String(record.port)||argv[argv.indexOf('--bind-address')+1]!=='127.0.0.1')throw Error('Runtime command does not match custody');
 const r=await fetch(`http://127.0.0.1:${record.port}/__offmenu_fixture_health`,{redirect:'error',signal:AbortSignal.timeout(1000)});
 if(!r.ok||(await r.json()).custodyToken!==record.token)throw Error('Runtime health token differs');
}
async function admin(record,path,method='GET'){
 await assertOwner(record);
 const r=await fetch(`http://127.0.0.1:${record.port}/__admin/${path}`,{method,redirect:'error',signal:AbortSignal.timeout(5000)});
 if(!r.ok)throw Error(`WireMock admin ${path}: ${r.status}`);return r;
}
function mappings(token){return createMappings().map(m=>m.request.urlPath==='/__offmenu_fixture_health'?{...m,response:{...m.response,jsonBody:{...m.response.jsonBody,custodyToken:token}}}:m);}
async function receipt(record,operation,result){
 const value={schemaVersion:1,operation,at:new Date().toISOString(),custody:record,result};
 const bytes=JSON.stringify(value,null,2)+'\n';const path=resolve(record.root,`${operation}-${randomUUID()}.json`);
 await writeFile(path,bytes,{flag:'wx',mode:0o400});return {receipt:path,sha256:digest(bytes),...result};
}
async function freePort(port){await new Promise((ok,bad)=>{const s=createServer();s.once('error',bad);s.listen(port,'127.0.0.1',()=>s.close(ok));});}
export async function start(port,jar){
 port=portNumber(port);jar=await realpath(resolve(jar));await verifyJar(jar);await freePort(port);
 await mkdir(base,{recursive:true});const root=resolve(base,`run-${port}-${randomUUID()}`);await mkdir(root,{mode:0o700});
 const token=randomUUID();await mkdir(resolve(root,'mappings'));
 const all=mappings(token);for(const m of all)await writeFile(resolve(root,'mappings',m.id+'.json'),JSON.stringify(m),{flag:'wx'});
 const child=spawn('java',['-jar',jar,'--bind-address','127.0.0.1','--port',String(port),'--root-dir',root,'--disable-http2-plain'],{cwd,stdio:'inherit'});
 let failure;child.once('error',e=>{failure=e;});
 const exited=new Promise(done=>{child.once('exit',(code,signal)=>done({code,signal}));child.once('error',()=>done({code:-1}));});
 if(!child.pid)throw Error('Java spawn failed; retained run root '+root);
 const record={schemaVersion:2,pid:child.pid,bootId:await bootId(),birthTicks:await birth(child.pid),port,jar,jarSha512:lock.sha512,root,cwd,token,version:lock.version,mappingsSha256:digest(JSON.stringify(all)),startedAt:new Date().toISOString()};
 const custody=resolve(root,'custody.json');const bytes=JSON.stringify(record,null,2)+'\n';await writeFile(custody,bytes,{flag:'wx',mode:0o400});
 for(let i=0;i<150;i++){
  if(failure||child.exitCode!==null){await receipt(record,'startup-failure',{error:failure?.message||'Java exited before readiness'});throw failure||Error('WireMock exited before readiness; custody retained at '+custody);}
  try{await assertOwner(record);}catch(e){if(i===149){await receipt(record,'startup-failure',{error:e.message});throw e;}await new Promise(r=>setTimeout(r,100));continue;}
  console.log(JSON.stringify({ready:true,custody,sha256:digest(bytes),pid:record.pid,bootId:record.bootId,birthTicks:record.birthTicks,port}));
  console.log(JSON.stringify(await receipt(record,'exit',await exited)));return;
 }
 throw Error('Readiness deadline exceeded; inspect retained run directory before any cleanup');
}
async function audit(record){const journal=await (await admin(record,'requests')).json();const unmatched=await (await admin(record,'requests/unmatched')).json();return receipt(record,'audit',{port:record.port,requests:journal.requests,unmatched:unmatched.requests});}
export async function operate(command,custodyPath){
 const path=await realpath(resolve(custodyPath));const root=dirname(path);
 if(!root.startsWith(base+'/run-')||path!==resolve(root,'custody.json'))throw Error('Custody path outside this worker runtime roots');
 const record=JSON.parse(await readFile(path,'utf8'));if(record.root!==root)throw Error('Custody root differs');
 if(command==='status'){await assertOwner(record);return receipt(record,'status',{pid:record.pid,bootId:record.bootId,birthTicks:record.birthTicks,port:record.port,version:record.version});}
 if(command==='reset'){
  const previous=await audit(record); // Preserve immutable journal before clearing it.
  await admin(record,'mappings/reset','POST');await admin(record,'scenarios/reset','POST');await admin(record,'requests','DELETE');
  const result=await (await admin(record,'mappings')).json();const expected=mappings(record.token);
  if(result.mappings.length!==expected.length||new Set(result.mappings.map(m=>m.id)).size!==expected.length||expected.some(m=>!result.mappings.find(r=>r.id===m.id))||result.mappings.some(m=>m.response?.proxyBaseUrl||m.postServeActions))throw Error('Mapping inventory differs after reset');
  return receipt(record,'reset',{reset:true,mappings:result.mappings.length,previousAudit:previous.receipt,previousAuditSha256:previous.sha256});
 }
 if(command==='audit')return audit(record);
 if(command==='stop'){
  const previous=await audit(record);await admin(record,'shutdown','POST');
  for(let i=0;i<100;i++){try{if(await bootId()!==record.bootId||await birth(record.pid)!==record.birthTicks)break;}catch(e){if(e.code==='ENOENT')break;throw e;}if(i===99)throw Error('Shutdown not confirmed; all custody retained');await new Promise(r=>setTimeout(r,100));}
  return receipt(record,'stop',{stopped:true,pid:record.pid,bootId:record.bootId,birthTicks:record.birthTicks,port:record.port,previousAudit:previous.receipt,previousAuditSha256:previous.sha256});
 }
 throw Error('Unknown runtime command');
}
if(process.argv[1]===fileURLToPath(import.meta.url)){
 const [command,value,jar]=process.argv.slice(2);
 try{if(command==='start'){if(!jar)throw Error('Supply the SHA512-verified JAR path');await start(value,jar);}else console.log(JSON.stringify(await operate(command,value),null,2));}
 catch(e){console.error(e.message);process.exitCode=1;}
}
