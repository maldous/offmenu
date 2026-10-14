import {spawn} from 'node:child_process';
import {writeFile,readFile,mkdir} from 'node:fs/promises';
import {createHash,randomUUID} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {CONTRACTS,createMappings} from './mappings.mjs';
import {validateIdentityRuntime,validateIdentityReset} from './identity-validation.mjs';
import {createOutboundAdapter} from './adapter.mjs';
import {req,samples} from './probes.mjs';
import {operate,birth,bootId} from './runtime.mjs';

const jar=process.argv[2];if(!jar)throw Error('Pass the pinned local JAR path');
const base=fileURLToPath(new URL('.runtime/',import.meta.url));await mkdir(base,{recursive:true});
const id=randomUUID();const logPath=base+'validation-'+id+'.log';
let output='';let ready;let timer;
const child=spawn(process.execPath,[fileURLToPath(new URL('./runtime.mjs',import.meta.url)),'start','19066',jar],{stdio:['ignore','pipe','pipe']});
const exited=new Promise(done=>child.once('exit',code=>done(code)));
const readiness=new Promise((ok,bad)=>{
 timer=setTimeout(()=>bad(Error('Readiness timeout; inspect retained log, no arbitrary signals permitted')),30000);
 child.once('error',bad);child.once('exit',code=>{if(!ready)bad(Error('Runtime launcher exit '+code));});
 child.stdout.on('data',data=>{output+=data;for(const line of output.split('\n')){try{const value=JSON.parse(line);if(value.ready&&!ready){ready=value;clearTimeout(timer);ok(value);}}catch{}}});
 child.stderr.on('data',data=>{output+=data;});
});
let custody;let result;let failure;let stop;
try{
 const started=await readiness;custody=started.custody;
 const original=await readFile(custody);const record=JSON.parse(original);assert.equal(record.bootId,await bootId());assert.equal(record.birthTicks,await birth(record.pid));
 const status=await operate('status',custody);assert.equal(status.port,19066);
 const probes=[];
 for(const c of CONTRACTS.http)for(const scenario of CONTRACTS.scenarios){
  const events=[];const response=await createOutboundAdapter({wiremockOrigin:'http://127.0.0.1:19066',scenario,timeoutMs:500,onEvent:e=>events.push(e)})(req(c));
  const expected=scenario==='error'?503:scenario==='auth'?401:scenario==='rate-limit'?429:scenario==='timeout'?502:200;
  assert.equal(response.status,expected,`${c.id}/${scenario}`);assert.equal(events[0].blocked,scenario==='timeout');probes.push({contract:c.id,scenario,status:response.status});
 }
 const adapter=createOutboundAdapter({wiremockOrigin:'http://127.0.0.1:19066'});
 assert.equal((await adapter(new Request('https://example.test/unknown'))).status,502);
 assert.equal((await adapter(new Request('https://offmenu-corpus.netlify.app/common-data/unseeded'))).status,502);
 const manifest=await (await adapter(new Request(samples.corpus))).json();
 for(const file of manifest.files){const r=await adapter(new Request('https://offmenu-corpus.netlify.app/releases/fixture-wiremock/'+file.key));const bytes=Buffer.from(await r.arrayBuffer());assert.equal(bytes.length,file.bytes);assert.equal(createHash('sha256').update(bytes).digest('hex'),file.sha256);}
 const identity=await validateIdentityRuntime('http://127.0.0.1:19066');
 const before=await operate('audit',custody);assert.ok(before.unmatched.length>0);
 const reset=await operate('reset',custody);assert.equal(reset.mappings,createMappings().length);
 const identityReset=await validateIdentityReset('http://127.0.0.1:19066');
 const after=await operate('audit',custody);assert.equal(after.unmatched.length,0);
 assert.deepEqual(await readFile(custody),original);
 result={status:'passed',transport:'Java WireMock 3.13.2 bound to 127.0.0.1:19066',probes,corpusFiles:manifest.files.length,identity,identityReset,reset,preResetAudit:{receipt:before.receipt,sha256:before.sha256},postResetAudit:{receipt:after.receipt,sha256:after.sha256},custody,bootId:record.bootId,pid:record.pid,birthTicks:record.birthTicks};
}catch(e){failure=e;result={status:'failed',error:e.message,custody};}
finally{
 clearTimeout(timer);
 if(custody){try{stop=await operate('stop',custody);assert.equal(await exited,0);
   const record=JSON.parse(await readFile(custody));assert.equal(record.pid,result.pid);assert.equal(record.bootId,result.bootId);
   for(const entry of [result.preResetAudit,result.postResetAudit]){if(entry)assert.equal(createHash('sha256').update(await readFile(entry.receipt)).digest('hex'),entry.sha256);}
   if(result.status==='passed'){result.evidenceRetainedAfterStop=true;result.processAbsentAfterStop=await birth(record.pid).then(()=>false,e=>e.code==='ENOENT');assert.equal(result.processAbsentAfterStop,true);}}catch(e){failure??=e;result.status='failed';result.shutdownError=e.message;}}
 await writeFile(logPath,output,{flag:'wx'});
}
const resultPath=base+'validation-'+id+'.json';await writeFile(resultPath,JSON.stringify({...result,stop,logPath},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({status:result.status,resultPath,sha256:createHash('sha256').update(await readFile(resultPath)).digest('hex'),cases:result.probes?.length,stop}));
if(failure){console.error(failure);process.exitCode=1;}
