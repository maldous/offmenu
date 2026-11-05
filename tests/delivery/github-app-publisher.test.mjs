import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtemp,writeFile,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {spawn,execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {fileURLToPath} from 'node:url';
import {createRepositoryGitHubAppAdapter} from '../../tools/delivery/github-app-adapter.mjs';
import {advanceIntegration,advanceRelease} from '../../tools/delivery/integration-gateway.mjs';
import {fingerprint,validateConfig,qualifyNativeIntegrationBinding,protectedRead,loadProtectedConfig,loadProtectedKey,qualifyWebContractImpact,
  qualifyNativePolicy,qualifyIntegrationAdmission,qualifyJavascriptPublication,qualifyCandidate,canonicalPublication,publicationStep,integrationStep,releaseStep,
  parseNativeRequest,qualifyNativeRequest,nativeJournalStatus,nativePublisherRequest} from '../../tools/delivery/github-app-publisher.mjs';

// Synthetic identities, credentials, objects and transport ONLY. Fixed host paths
// below are handled by fake metadata/readers, never real /etc or home probes.
const ROOT='/repos/maldous/offmenu', perms={contents:'write',pull_requests:'write',metadata:'read'};
const repo={id:1416253963,full_name:'maldous/offmenu'};
const epoch=Date.parse('2026-10-31T00:00:00Z')/1000;
const digest=b=>createHash('sha256').update(b).digest('hex');
const gitHash=(type,b)=>createHash('sha1').update(`${type} ${b.length}\0`).update(b).digest('hex');
const codePaths=['tools/delivery/github-app-publisher.mjs','tools/delivery/github-app-adapter.mjs',
  'tools/delivery/integration-gateway.mjs','src/offmenu/delivery/integration.py',
  'src/offmenu/delivery/engine.py','src/offmenu/__init__.py','src/offmenu/delivery/__init__.py'];
const clone=structuredClone;
const objectOp=(kind,sha,body)=>({kind,method:'POST',path:`${ROOT}/git/${{blob:'blobs',tree:'trees',commit:'commits'}[kind]}`,
  body,readPath:`${ROOT}/git/${{blob:'blobs',tree:'trees',commit:'commits'}[kind]}/${sha}`,expected:sha});
function fixture() {
  const objects=new Map(), raw=Buffer.from('synthetic candidate\n');
  const add=(type,b)=>{const sha=gitHash(type,b);objects.set(sha,{type,raw:b});return sha;};
  const blob=add('blob',raw), empty=add('tree',Buffer.alloc(0));
  const identity=`Dummy <dummy@example.invalid> ${epoch} +0000`;
  const base=add('commit',Buffer.from(`tree ${empty}\nauthor ${identity}\ncommitter ${identity}\n\nbase\n`));
  const srcTree=add('tree',Buffer.concat([Buffer.from('100644 fixture.js\0'),Buffer.from(blob,'hex')]));
  const tree=add('tree',Buffer.concat([Buffer.from('40000 src\0'),Buffer.from(srcTree,'hex')]));
  const head=add('commit',Buffer.from(`tree ${tree}\nparent ${base}\nauthor ${identity}\ncommitter ${identity}\n\nreviewed candidate\n`));
  const who={name:'Dummy',email:'dummy@example.invalid',date:'2026-10-31T00:00:00+00:00'};
  const binding={version:1,kind:'native-integration-binding-v1',repository:repo.full_name,pr_number:null,
    issue_id:'8daac134-01ab-4a02-a4d2-c0c417d0bd32',owner:'synthetic-owner',
    project_id:'ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0',unit_sha256:'a'.repeat(64),packet_sha256:'b'.repeat(64),full_issue_acceptance_sha256:null,
    head_branch:'feature/synthetic-publisher',head,base,tree,policy_sha256:'d'.repeat(64),
    capacity_policy_sha256:'e'.repeat(64),validation_operation_key:'f'.repeat(64),outputs:{'src/fixture.js':digest(raw)}};
  const snapshot={publisher_owner:binding.owner,policy_sha256:binding.policy_sha256,
    capacity_policy_sha256:binding.capacity_policy_sha256,
    validation:{operation_key:binding.validation_operation_key,status:'succeeded',head,base,
      capacity_policy_sha256:binding.capacity_policy_sha256,outputs:binding.outputs,
      child_tree_gone:true,reconcile_required:false},
    review:{head,base,independent:true,evidence_id:'synthetic-review',verdict:'accept',findings:[]},
    unresolved_findings:[],source_tree:tree,source_clean:true,publication_triggers_actions:false,
    automatic_integration_enabled:true};
  const operations=[objectOp('blob',blob,{content:raw.toString('base64'),encoding:'base64'}),
    objectOp('tree',srcTree,{tree:[{path:'fixture.js',mode:'100644',type:'blob',sha:blob}]}),
    objectOp('tree',tree,{tree:[{path:'src',mode:'040000',type:'tree',sha:srcTree}]}),
    objectOp('commit',head,{message:'reviewed candidate\n',tree,parents:[base],author:who,committer:who}),
    {kind:'ref',method:'POST',path:`${ROOT}/git/refs`,body:{ref:`refs/heads/${binding.head_branch}`,sha:head},
      readPath:`${ROOT}/git/ref/heads/${binding.head_branch}`,expected:null},
    {kind:'create-pr',method:'POST',path:`${ROOT}/pulls`,
      body:{title:'Reviewed fixture',body:'synthetic metadata',base:'develop',head:binding.head_branch},
      readPath:`${ROOT}/pulls?state=all&head=maldous:${binding.head_branch}&base=develop`,expected:head},
    {kind:'update-pr',method:'PATCH',path:`${ROOT}/pulls/{canonical}`,
      body:{title:'Reviewed fixture updated',body:'synthetic updated metadata',base:'develop'},
      readPath:`${ROOT}/pulls/{canonical}`,expected:head}];
  const plan={operations,changedFiles:{'src/fixture.js':digest(raw)}};
  const profile={issue_id:binding.issue_id,project_id:binding.project_id,
    source:{repository:repo.full_name,head:base,tree:'9'.repeat(40),branch:'bugfix/original-source'},
    scope:['src/fixture.js'],input_paths:['tests/web/fixture.test.mjs'],test_paths:['tests/web/fixture.test.mjs'],
    output_paths:['src/fixture.js'],tap_tests:1};
  const native_policy={version:1,kind:'native-source-publication-policy-v1',owner:binding.owner,
    project_ids:[binding.project_id],controller_runtime:'/home/user/src/offmenu/.delivery/stokowski/synthetic',
    source_head:'1'.repeat(40),source_sha256:{'tools/delivery/native_publisher_invocation.py':'2'.repeat(64)},
    owner_python_sha256:'3'.repeat(64),automatic_integration_enabled:true,
    profiles:{'delivery-javascript-focused':{allowed_paths:['src/fixture.js']}},
    javascript_validation:{version:1,contracts:{'UIF-142':profile}}};
  binding.policy_sha256=fingerprint(native_policy);snapshot.policy_sha256=binding.policy_sha256;
  const nativeReceipt={path:'/synthetic/original-native.json',sha256:'a'.repeat(64)};
  const validationReceipt={path:'/synthetic/original-validation.json',sha256:'b'.repeat(64)};
  Object.assign(snapshot.review,{outputs:binding.outputs,reviewer:'independent-reviewer',author:binding.owner,
    evidence_source:{path:'/synthetic/original-review.json',sha256:'c'.repeat(64)},model:'unknown',provider:'unknown',
    requested_model:'fixture',requested_provider:'fixture',resolution_status:'unknown',resolved_model:null});
  snapshot.review.evidence_sha256=fingerprint(snapshot.review);
  Object.assign(snapshot,{native_receipt_source:nativeReceipt,validation_receipt_source:validationReceipt,
    native_runtime:{issue_id:binding.issue_id,project_id:binding.project_id,owner:binding.owner,
      unit_sha256:binding.unit_sha256,packet_sha256:binding.packet_sha256,
      source:{repository:repo.full_name,branch:binding.head_branch,base,head,tree,target:'develop',policy_sha256:'d'.repeat(64)}}});
  binding.publication={plan_sha256:fingerprint(plan),qualification_sha256:fingerprint(snapshot)};
  const integration_admission={version:1,kind:'native-source-reviewed-integration-v1',binding_sha256:fingerprint(binding),
    unit_sha256:binding.unit_sha256,review_sha256:snapshot.review.evidence_source.sha256,
    permission_sha256:fingerprint(native_policy),automatic_integration_enabled:true,
    native_origin:{version:1,kind:'native-v1',profile:'delivery-javascript-focused',
      source_sha256:fingerprint(snapshot.native_runtime.source),packet_sha256:binding.packet_sha256,
      validation_operation_key:binding.validation_operation_key,outputs:binding.outputs,
      native_receipt:nativeReceipt,validation_receipt:validationReceipt,javascript_profile:profile}};
  const config={version:1,kind:'native-publisher-unit-config-v1',appId:12,installationId:34,repositoryId:repo.id,publisherUid:2345,publisherGid:3456,
    logicalOwner:binding.owner,sourceHead:'1'.repeat(40),codePins:Object.fromEntries(codePaths.map(p=>[p,'2'.repeat(64)])),
    pythonSha256:'3'.repeat(64),binding,snapshot,plan,workspace:'/synthetic/candidate',native_policy,integration_admission};
  return {config,objects,raw,qualify:()=>qualifyCandidate(config,{branchHead:head,
    readObject:async(type,id)=>{assert.equal(objects.get(id)?.type,type);return objects.get(id).raw;},
    readChangedFile:async path=>{assert.equal(path,'src/fixture.js');return raw;}})};
}
function platformFixture() {
  const c=fixture().config;
  return {version:1,kind:'native-publisher-platform-config-v1',appId:c.appId,installationId:c.installationId,
    repositoryId:c.repositoryId,publisherUid:c.publisherUid,publisherGid:c.publisherGid,logicalOwner:c.logicalOwner,
    sourceHead:c.sourceHead,codePins:c.codePins,pythonSha256:c.pythonSha256,native_policy:c.native_policy};
}
function metadataIO(config) {
  const files=new Map([['/etc/offmenu-publisher/config.json',Buffer.from(JSON.stringify(config))],
    ['/etc/offmenu-publisher/github-app-private-key.pem',Buffer.from('DUMMY-SYNTHETIC-KEY')]]);
  const changes=new Map(),opened=[];
  const stat=path=>Object.assign({uid:0,gid:3456,mode:files.has(path)?0o100440:0o40750,
    nlink:1,size:files.get(path)?.length??0,ino:files.has(path)?5:6,dev:7,
    isFile:()=>files.has(path),isDirectory:()=>!files.has(path)},changes.get(path));
  return {changes,opened,files,realpathSync:p=>p,lstatSync:stat,
    openSync:(path,flags)=>{opened.push({path,flags});return path;},fstatSync:stat,
    readFileSync:fd=>files.get(fd),closeSync:()=>{}};
}
const uid={uid:2345,euid:2345,gid:3456,egid:3456};
test('one canonical V1 binding refuses historical shapes and unsupported identity fields',async()=>{
  const f=fixture(),b=f.config.binding;
  assert.equal(qualifyNativeIntegrationBinding(b),b);
  for(const change of [{version:2},{version:3},{version:true},{kind:'historical-binding'},
    {pr_number:true},{pr_number:0},{source_projection:{}},{project_id:null},{unit_sha256:'wrong'},{packet_sha256:null},
    {full_issue_acceptance_sha256:true}])
    assert.throws(()=>qualifyNativeIntegrationBinding({...b,...change}));
  const missing=clone(b);delete missing.full_issue_acceptance_sha256;assert.throws(()=>qualifyNativeIntegrationBinding(missing));
  const release={...clone(f.config),binding:{version:1,kind:'release-promotion-v1'}};
  assert.throws(()=>validateConfig(release,uid));
  assert.throws(()=>qualifyNativeRequest(release,nativeAdmission(f)));
  let releaseEffects=0;
  await assert.rejects(()=>releaseStep({config:release,controller:async()=>{releaseEffects++;},
    adapterFactory:async()=>{releaseEffects++;},advanceRelease:async()=>{releaseEffects++;}}));
  assert.equal(releaseEffects,0);
  for(const version of [2,3,true])assert.throws(()=>validateConfig({...f.config,version},uid));
  for(const version of [2,3]) {
    let calls=0;
    await assert.rejects(()=>publicationStep({config:{...f.config,binding:{...b,version}},
      controller:async()=>{calls++;},adapterFactory:async()=>{calls++;},qualify:async()=>{calls++;}}));
    assert.equal(calls,0);
  }
  const existing={...b,pr_number:145};assert.equal(qualifyNativeIntegrationBinding(existing),existing);
  let effects=0;
  await assert.rejects(()=>publicationStep({config:{...f.config,binding:existing},controller:async()=>{effects++;},
    adapterFactory:async()=>{effects++;},qualify:async()=>{effects++;}}));
  assert.equal(effects,0);
  await assert.rejects(()=>integrationStep({config:{...f.config,binding:existing},
    controller:async()=>({publication:{effect:'verified',pr_number:146}}),
    adapterFactory:async()=>{effects++;},advanceIntegration:async()=>{effects++;}}));
  assert.equal(effects,0);
  const current={config:{...f.config,binding:existing}},request=nativeAdmission(current);
  await assert.rejects(()=>nativePublisherRequest({config:current.config,request,
    controller:async()=>({state:{status:'merge-verified',merge_effect:'verified',publication:{pr_number:146,effect:'verified'}},
      claim_current:true,claim_available:true}),adapterFactory:async()=>{effects++;},qualify:async()=>{effects++;}}));
  assert.equal(effects,0);
});
test('normal protected config/key loader uses only fixed paths and synthetic metadata',()=>{
  const {config}=fixture(),io=metadataIO(config);
  const platformIO=metadataIO(platformFixture());
  assert.equal(loadProtectedConfig({io:platformIO,identity:uid}).appId,12);
  assert.equal(loadProtectedKey(config,{io}).toString(),'DUMMY-SYNTHETIC-KEY');
  assert.deepEqual([...platformIO.opened,...io.opened].map(x=>x.path),['/etc/offmenu-publisher/config.json',
    '/etc/offmenu-publisher/github-app-private-key.pem']);
  for(const path of ['/etc/offmenu-publisher/config.json','/etc/offmenu-publisher/github-app-private-key.pem']) {
    for(const change of [{uid:1000},{nlink:2},{mode:0o100640},{size:2**21},{isFile:()=>false}]) {
      const bad=metadataIO(config);bad.changes.set(path,change);
      assert.throws(()=>path.endsWith('config.json')?loadProtectedConfig({io:bad,identity:uid}):loadProtectedKey(config,{io:bad}),/publisher-held/);
      assert.equal(bad.opened.length,0);
    }
  }
  for(const change of [{uid:1000},{mode:0o40770},{gid:1}]) {
    const bad=metadataIO(config);bad.changes.set('/etc/offmenu-publisher',change);
    assert.throws(()=>loadProtectedKey(config,{io:bad}),/publisher-held/);
  }
  const symlink=metadataIO(config);symlink.realpathSync=()=>'/foreign';
  assert.throws(()=>protectedRead('/etc/offmenu-publisher/config.json',{io:symlink}));
  const race=metadataIO(config);race.fstatSync=p=>({...race.lstatSync(p),ino:99});
  assert.throws(()=>loadProtectedKey(config,{io:race}));
});
test('direct platform config observes policy without a unit and refuses key or effect access',async()=>{
  const python=process.env.OFFMENU_DELIVERY_TEST_PYTHON || fileURLToPath(new URL('../../.venv-delivery/bin/python',import.meta.url));
  const {stdout}=await promisify(execFile)(python,['-B','-c',
    'import json; from test_native_publisher_invocation import platform_fixture; print(json.dumps(platform_fixture()))'],
    {env:{...process.env,PYTHONDONTWRITEBYTECODE:'1',PYTHONPATH:[resolve('tools/delivery'),resolve('tests/delivery')].join(':')}});
  const c=JSON.parse(stdout),identity={uid:984,euid:984,gid:976,egid:976};
  assert.equal(validateConfig(c,identity),c);assert.ok(!Object.hasOwn(c,'binding'));
  const io=metadataIO(c);assert.throws(()=>loadProtectedKey(c,{io}));assert.equal(io.opened.length,0);
  let effects=0;
  await assert.rejects(()=>publicationStep({config:c,controller:async()=>{effects++;},
    adapterFactory:async()=>{effects++;},qualify:async()=>{effects++;}}));
  assert.equal(effects,0);
  for(const extra of [{binding:{}},{nativeContinuation:{}},{workspace:'/invented'}])
    assert.throws(()=>validateConfig({...c,...extra},identity));
});
test('actual config/identity guards reject unknown IDs, root/coding IDs, foreign scope and hooks',()=>{
  const {config}=fixture();validateConfig(config,uid);
  for(const change of [{appId:null},{installationId:0},{repositoryId:1},{publisherUid:1000},
    {publisherGid:0},{logicalOwner:'foreign'},{loadPrivateKey:'/tmp/key'},{workspace:'relative'},
    {sourceHead:null},{codePins:{}}]) assert.throws(()=>validateConfig({...config,...change},uid));
  for(const change of [{uid:0},{uid:1000},{euid:0},{gid:1000},{egid:0}])
    assert.throws(()=>loadProtectedConfig({io:metadataIO(config),identity:{...uid,...change}}));
});
test('qualifies exact local Git object identity and changed regular-file bytes',async()=>{
  const f=fixture();assert.equal(await f.qualify(),f.config.plan);
  const c=clone(f.config);c.plan.operations.find(op=>op.kind==='commit').body.committer.name='rewritten';
  c.binding.publication.plan_sha256=fingerprint(c.plan);
  await assert.rejects(()=>qualifyCandidate(c,{branchHead:c.binding.head,
    readObject:async(type,id)=>f.objects.get(id).raw,readChangedFile:async()=>f.raw}));
  await assert.rejects(()=>qualifyCandidate(f.config,{branchHead:'0'.repeat(40),readObject:async()=>Buffer.alloc(0)}));
  await assert.rejects(()=>qualifyCandidate(f.config,{branchHead:f.config.binding.head,
    readObject:async(type,id)=>f.objects.get(id).raw,readChangedFile:async()=>Buffer.from('tamper')}));
  const head=f.objects.get(f.config.binding.head);head.raw=Buffer.from('unsafe signed commit');
  await assert.rejects(f.qualify);
});

async function actualController(t,f,{standaloneRelease=false}={}) {
  const temp=await mkdtemp(join(tmpdir(),'offmenu-publisher-'));t.after(()=>rm(temp,{recursive:true,force:true}));
  const configPath=join(temp,'synthetic-config.json');
  await writeFile(configPath,JSON.stringify(f.config));
  const invoke=async(op,data={})=>new Promise((resolvePromise,reject)=>{
    const code=standaloneRelease ?
      `import json,sys; from pathlib import Path; from offmenu.delivery.integration import ReleaseController,release_controller_request,fingerprint; c=json.load(open(sys.argv[1])); root=Path(sys.argv[2]); controller=ReleaseController(root/('transaction-'+fingerprint(c['binding'])),c['binding'],root); r=release_controller_request(controller,c['snapshot'],json.load(sys.stdin)); print(json.dumps(r))` :
      `import json,sys; from pathlib import Path; from offmenu.delivery.integration import _publisher_transaction_request; c=json.load(open(sys.argv[1])); r=_publisher_transaction_request(c,json.load(sys.stdin),Path(sys.argv[2])); print(json.dumps(r))`;
    const child=spawn(process.env.OFFMENU_DELIVERY_TEST_PYTHON || fileURLToPath(new URL('../../.venv-delivery/bin/python',import.meta.url)),['-B','-c',code,configPath,temp],
      {cwd:resolve('.'),env:{PATH:'/usr/bin:/bin',PYTHONPATH:[resolve('src'),resolve('tools/delivery'),process.env.PYTHONPATH].filter(Boolean).join(':'),LANG:'C.UTF-8',PYTHONDONTWRITEBYTECODE:'1'},
        stdio:['pipe','pipe','pipe']});
    let out='',size=0;const timer=setTimeout(()=>child.kill('SIGKILL'),10000);
    child.stdout.on('data',b=>{size+=b.length;if(size>1048576)child.kill('SIGKILL');else out+=b;});
    child.stderr.on('data',b=>{size+=b.length;if(size>1048576)child.kill('SIGKILL');});
    child.on('error',reject);child.on('close',code=>{clearTimeout(timer);if(code)reject(Error('fixture-controller-held'));else {
      try{resolvePromise(JSON.parse(out));}catch(e){reject(e);}}});child.stdin.end(JSON.stringify({op,...data,...(f.config.snapshot.native_runtime?{
    native_binding_sha256:fingerprint(f.config.binding),native_runtime_sha256:fingerprint(f.config.snapshot.native_runtime)}:{})}));
  });
  invoke.state=()=>readFile(join(temp,'transaction-'+fingerprint(f.config.binding),'state.json'),'utf8').then(JSON.parse);
  invoke.config=async()=>writeFile(configPath,JSON.stringify(f.config));
  invoke.temp=temp;
  return invoke;
}
function syntheticHTTP(f,controller) {
  const remote=new Map(), calls=[];let pr=null, lost=false, failRead=false;
  const prValue=(body,number=247)=>({number,merged:false,merged_at:null,draft:false,state:'open',mergeable:true,
    title:body.title,body:body.body,head:{sha:f.config.binding.head,ref:f.config.binding.head_branch,repo},
    base:{sha:f.config.binding.base,ref:'develop',repo}});
  async function http(url,options) {
    const u=new URL(url),path=u.pathname+u.search;calls.push({path,method:options.method});
    assert.equal(u.origin,'https://api.github.com');assert.equal(options.redirect,'error');
    const body=options.body?JSON.parse(options.body):null;
    let status=200,data;
    if(path==='/app') data={id:12,permissions:perms};
    else if(path==='/app/installations/34') data={id:34,app_id:12,repository_selection:'selected',suspended_at:null,permissions:perms};
    else if(path==='/app/installations/34/access_tokens') {status=201;data={token:'DUMMY-ONLY-token',
      expires_at:new Date((epoch+3600)*1000).toISOString(),permissions:perms,repositories:[repo]};}
    else if(path==='/installation/repositories') data={total_count:1,repositories:[repo]};
    else if(path===`${ROOT}/pulls/247/reviews`||path===`${ROOT}/pulls/247/comments`) data=[];
    else if(path===`${ROOT}/pulls/247/merge`) {
      assert.equal(options.method,'PUT');pr.merged=true;pr.state='closed';pr.merge_commit_sha='4'.repeat(40);
      data={merged:true,sha:pr.merge_commit_sha};
      if(lost) throw Error('DUMMY-ONLY-secret');
    } else if(path.startsWith(`${ROOT}/commits/`)) {
      const id=path.slice(path.lastIndexOf('/')+1);data={sha:id,commit:{tree:{sha:f.config.binding.tree}},
        parents:(id===f.config.binding.head?[f.config.binding.base]:[f.config.binding.base,f.config.binding.head]).map(sha=>({sha}))};
    } else if(path.startsWith(`${ROOT}/compare/`)) data={status:'ahead',base_commit:{sha:'4'.repeat(40)},merge_base_commit:{sha:'4'.repeat(40)}};
    else if(options.method==='GET') {
      if(failRead) throw Error('DUMMY-ONLY-secret');
      if(path.includes('/pulls?')) data=pr?[pr]:[];
      else if(path===`${ROOT}/pulls/247`) data=pr;
      else data=remote.get(path)??null;
      if(data===null) status=404;
    } else {
      const state=await controller.state();
      assert.equal(state.publication.effect,'unknown','real durable consumption precedes mutation');
      const operation=state.publication.action;assert.equal(operation.path,path);
      assert.deepEqual(body,operation.body);
      status=options.method==='POST'?201:200;
      if(operation.kind==='blob') data={sha:operation.expected,encoding:'base64',content:body.content};
      else if(operation.kind==='tree') data={sha:operation.expected,truncated:false,tree:body.tree};
      else if(operation.kind==='commit') data={...body,sha:operation.expected,tree:{sha:body.tree},parents:body.parents.map(sha=>({sha}))};
      else if(operation.kind==='ref') data={ref:`refs/heads/${f.config.binding.head_branch}`,object:{type:'commit',sha:body.sha}};
      else if(operation.kind==='create-pr') {pr=prValue(body);data=pr;}
      else {Object.assign(pr,{title:body.title,body:body.body});data=pr;}
      if(!operation.kind.endsWith('-pr')) remote.set(operation.readPath,data);
      if(lost) throw Error('DUMMY-ONLY-secret');
    }
    return new Response(JSON.stringify(data),{status,headers:{'content-type':'application/json'}});
  }
  const factory=async({operation,index,number})=>createRepositoryGitHubAppAdapter({
    config:{appId:12,installationId:34,repositoryId:repo.id,publisherUid:2345},
    binding:{repository:repo.full_name,prNumber:number,headSha:f.config.binding.head,baseSha:f.config.binding.base,
      headBranch:f.config.binding.head_branch,intentSha256:fingerprint(operation)},
    publicationPlan:[operation],getUid:()=>2345,now:()=>epoch*1000,http,
    loadPrivateKey:async()=>Buffer.from('DUMMY-ONLY-key'),sign:async()=>Buffer.from('DUMMY-ONLY-signature'),
    authorizeIntent:async intent=>(await controller('consume',{intent})).authorized===true});
  return {factory,http,calls,remote,get pr(){return pr;},set pr(v){pr=v;},prValue,
    set lost(v){lost=v;},set failRead(v){failRead=v;},
    step:()=>publicationStep({config:f.config,controller,adapterFactory:factory,qualify:f.qualify})};
}

test('real Controller pending state drives synthetic blob/tree/commit/ref/PR create/update with canonical freeze',async t=>{
  const f=fixture(),ctl=await actualController(t,f),net=syntheticHTTP(f,ctl);
  for(let i=0;i<f.config.plan.operations.length;i++) await net.step();
  const state=await ctl.state();assert.equal(state.publication.effect,'verified');assert.equal(state.publication.pr_number,247);
  assert.equal(net.pr.title,'Reviewed fixture updated');
  assert.equal(f.config.binding.pr_number,null);
  assert.equal(net.calls.filter(c=>c.method==='POST'&&c.path===`${ROOT}/pulls`).length,1);
  assert.equal(net.calls.filter(c=>c.method==='PATCH').length,1);
  assert.ok((await readFile(join(ctl.temp,'transaction-'+fingerprint(f.config.binding),'graph.sqlite'))).length>0);
  const claim=await readFile(join(ctl.temp,'repository-claim.json'),'utf8');
  await ctl('status');assert.equal(await readFile(join(ctl.temp,'repository-claim.json'),'utf8'),claim);
  assert.ok(!JSON.stringify(state).includes('DUMMY-ONLY'));
});
test('lost blob/ref/PR replies reconcile by GET without second mutation after restart',async t=>{
  for(const kind of ['blob','ref','create-pr']) {
    const f=fixture(),ctl=await actualController(t,f),net=syntheticHTTP(f,ctl);
    const target=f.config.plan.operations.findIndex(operation=>operation.kind===kind);
    assert.ok(target>=0);
    for(let i=0;i<target;i++) await net.step();
    net.lost=true;net.failRead=false;
    // Mutation succeeds remotely, reply lost; immediate canonical read may finish.
    await net.step();const mutations=net.calls.filter(c=>['POST','PATCH'].includes(c.method)&&!c.path.endsWith('access_tokens')).length;
    net.lost=false;await net.step();
    assert.equal(net.calls.filter(c=>['POST','PATCH'].includes(c.method)&&!c.path.endsWith('access_tokens')).length,mutations+1);
    // The +1 is the NEXT admitted object, never the lost operation replay.
    const path=f.config.plan.operations[target].path;
    assert.equal(net.calls.filter(c=>c.path===path&&c.method===f.config.plan.operations[target].method).length,1);
  }
});
test('pending/unknown consume is single use, refuses tamper, and absent readback remains held',async t=>{
  const f=fixture(),ctl=await actualController(t,f),net=syntheticHTTP(f,ctl);
  await ctl('prepare');const action=f.config.plan.operations[0];await ctl('intent',{index:0,action});
  await assert.rejects(()=>ctl('consume',{intent:{...action,path:'/repos/foreign/repo/git/blobs'}}));
  const consume=await Promise.allSettled([ctl('consume',{intent:action}),ctl('consume',{intent:action})]);
  assert.equal(consume.filter(r=>r.status==='fulfilled').length,1);
  await assert.rejects(()=>ctl('consume',{intent:action}));
  assert.deepEqual(await net.step(),{status:'publication-reconciliation-required'});
  assert.equal(net.calls.filter(c=>c.path===action.path&&c.method==='POST').length,0);
  await assert.rejects(()=>ctl('reconcile',{index:0,action,canonical:'0'.repeat(64),final:false}));
  await assert.rejects(()=>ctl('intent',{index:1,action:f.config.plan.operations[1]}));
});
test('foreign repo/ref/protected branch/arbitrary endpoint fail before key or HTTP',async()=>{
  for(const change of [o=>o.path='/repos/foreign/repo/git/blobs',o=>o.readPath='https://evil.invalid',
    o=>{o.kind='ref';o.method='PATCH';o.path=`${ROOT}/git/refs/heads/develop`;o.body={sha:'a'.repeat(40),force:true};},
    o=>{o.kind='create-pr';o.path=`${ROOT}/pulls`;o.body={title:'x',body:'',base:'main',head:'feature/foreign'};}]) {
    const f=fixture(),operation=clone(f.config.plan.operations[0]);change(operation);let effects=0;
    await assert.rejects(()=>createRepositoryGitHubAppAdapter({
      config:{appId:12,installationId:34,repositoryId:repo.id,publisherUid:2345},
      binding:{repository:repo.full_name,prNumber:null,headSha:f.config.binding.head,baseSha:f.config.binding.base,
        headBranch:f.config.binding.head_branch,intentSha256:'d'.repeat(64)},publicationPlan:[operation],
      getUid:()=>2345,loadPrivateKey:async()=>{effects++;},authorizeIntent:async()=>false,http:async()=>{effects++;}}));
    assert.equal(effects,0);
  }
});
test('PR creation canonical readback rejects wrong head/base/repo/metadata and duplicates',()=>{
  const f=fixture(),op=f.config.plan.operations.find(op=>op.kind==='create-pr');
  const p={number:247,state:'open',draft:false,merged_at:null,title:op.body.title,body:op.body.body,
    head:{ref:f.config.binding.head_branch,sha:f.config.binding.head,repo},
    base:{ref:'develop',sha:f.config.binding.base,repo}};
  assert.equal(canonicalPublication(op,[p],f.config.binding,null),true);
  for(const bad of [{...p,number:0},{...p,title:'other'},{...p,head:{...p.head,sha:'0'.repeat(40)}},
    {...p,base:{...p.base,ref:'main'}},{...p,head:{...p.head,repo:{id:1,full_name:'foreign/repo'}}}])
    assert.equal(canonicalPublication(op,[bad],f.config.binding,null),false);
  assert.equal(canonicalPublication(op,[p,p],f.config.binding,null),false);
});

for(const fullIssue of [false,true]) test(`published actual PR preserves admitted full-issue proof=${fullIssue}; lost merge reply reconciles without replay or Done`,async t=>{
  const f=fixture();
  const proof={version:1,issue_id:f.config.binding.issue_id,project_id:f.config.binding.project_id,
    owner:f.config.binding.owner,decision:'accepted',scope:'full-issue',evidence_id:'synthetic-independent-full-issue-proof'};
  if(fullIssue) {
    // Synthetic independently admitted static evidence; never supplied by HTTP.
    f.config.snapshot.full_issue_acceptance=clone(proof);
    f.config.binding.full_issue_acceptance_sha256=fingerprint(proof);
  }
  f.config.snapshot.github_review_facts_sha256=fingerprint({head:f.config.binding.head,base:f.config.binding.base,
    reviews:[],findings:[],qualification:'facts-only-requires-independent-owner-review-and-thread-resolution'});
  f.config.binding.publication.qualification_sha256=fingerprint(f.config.snapshot);
  f.config.integration_admission.binding_sha256=fingerprint(f.config.binding);
  const ctl=await actualController(t,f),net=syntheticHTTP(f,ctl);
  for(let i=0;i<f.config.plan.operations.length;i++) await net.step();
  const factory=options=>createRepositoryGitHubAppAdapter({...options,
    http:net.http,now:()=>epoch*1000,getUid:()=>2345,
    loadPrivateKey:async()=>Buffer.from('DUMMY-ONLY-key'),sign:async()=>Buffer.from('DUMMY-ONLY-signature')});
  net.lost=true;
  const observations=[];
  const observedController=async(op,data)=>{
    if(op==='step') {
      observations.push(clone(data.observation));
      assert.deepEqual(data.observation.full_issue_acceptance,fullIssue?proof:undefined);
      assert.equal(data.observation.linear,undefined);
      if(fullIssue) assert.equal(fingerprint(data.observation.full_issue_acceptance),f.config.binding.full_issue_acceptance_sha256);
    }
    return ctl(op,data);
  };
  const result=await integrationStep({config:f.config,controller:observedController,adapterFactory:factory,advanceIntegration});
  assert.equal(result.status,'merge-verified');
  await integrationStep({config:f.config,controller:observedController,adapterFactory:factory,advanceIntegration});
  assert.ok(observations.length>=2);
  assert.equal(net.calls.filter(c=>c.method==='PUT').length,1);
  const state=await ctl.state();assert.equal(state.merge_effect,'verified');
  assert.notEqual(state.status,'accepted');assert.notEqual(state.linear_effect,'pending');
  const changed=clone(observations.at(-1));
  if(fullIssue) {
    delete changed.full_issue_acceptance;
    await assert.rejects(()=>ctl('step',{observation:changed}));
    changed.full_issue_acceptance={...proof,evidence_id:'unadmitted-replacement'};
  } else changed.full_issue_acceptance=proof;
  await assert.rejects(()=>ctl('step',{observation:changed}));
});

test('Git Data GET fixtures normalize one terminal message newline without weakening identity',()=>{
  const f=fixture(),op=f.config.plan.operations.find(op=>op.kind==='commit');
  const response={...clone(op.body),sha:op.expected,message:'reviewed candidate',
    tree:{sha:op.body.tree},parents:op.body.parents.map(sha=>({sha})),
    url:'https://api.github.com/repos/maldous/offmenu/git/commits/'+op.expected,
    html_url:'https://github.com/maldous/offmenu/commit/'+op.expected,
    verification:{verified:false,reason:'unsigned',signature:null,payload:null,verified_at:null}};
  assert.equal(canonicalPublication(op,response,f.config.binding),true);
  for(const change of [{message:'reviewed candidate\n\n'},{message:'reviewed candidate altered'},
    {sha:'0'.repeat(40)},{tree:{sha:'0'.repeat(40)}},{parents:[{sha:'0'.repeat(40)}]},
    {author:{...op.body.author,name:'different'}}])
    assert.equal(canonicalPublication(op,{...response,...change},f.config.binding),false);
});

test('finite release gateway consumes typed promotion and tag phases without repeated effects',async()=>{
  const head='a'.repeat(40),base='b'.repeat(40),merged='c'.repeat(40);
  const branch='release/candidate-'+'1'.repeat(64);
  let phase=0,merges=0,tags=0;
  const github={getPullRequest:async()=>({merged:false,head_sha:head,base_sha:base,
    head:branch,base:'main',draft:false,mergeable:true}),
    mergePullRequest:async args=>{assert.equal(args.expected_head_sha,head);merges++;phase=1;},
    createReleaseTag:async sha=>{assert.equal(sha,merged);tags++;phase=2;}};
  const controller={step:async()=>phase===0?{status:'release-intent',action:{kind:'promote-release',
    repository:repo.full_name,pr_number:248,expected_head_sha:head,expected_base_sha:base,expected_head_branch:branch}}:
    phase===1?{status:'release-tag-intent',action:{kind:'create-release-tag',commit_sha:merged}}:
    {status:'release-verified',action:null}};
  const run=()=>advanceRelease({controller,github,observe:async()=>({})});
  assert.equal((await run()).status,'release-tag-intent');assert.equal(merges,1);assert.equal(tags,0);
  assert.equal((await run()).status,'release-verified');assert.equal(merges,1);assert.equal(tags,1);
  await run();assert.equal(merges,1);assert.equal(tags,1);
  phase=0;github.getPullRequest=async()=>({head_sha:'0'.repeat(40)});
  assert.equal((await run()).status,'release-reconciliation-required');assert.equal(merges,1);
});

async function actualReleaseFixture(t) {
  const evidence=await mkdtemp(join(tmpdir(),'offmenu-release-evidence-'));
  t.after(()=>rm(evidence,{recursive:true,force:true}));
  // Reuse synthetic raw runner fixtures; production candidate/schema/aggregation
  // and Controller validation all run normally, with no mocked success gate.
  const code=`import importlib.util,json,shutil,sys
from offmenu.delivery.integration import fingerprint
spec=importlib.util.spec_from_file_location('release_fixture','tests/delivery/test_integration_controller.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
f=module.NativeReleaseTests();f.setUp()
try:
 shutil.copytree(f.root,sys.argv[1],dirs_exist_ok=True)
 b=f.binding;b['qualification']['evidence_root']=sys.argv[1]
 q=fingerprint(b['qualification']);b['authority']['qualification_sha256']=q
 f.snapshot['qualification_sha256']=q
 print(json.dumps(dict(binding=b,snapshot=f.snapshot)))
finally:f.doCleanups()`;
  const python=process.env.OFFMENU_DELIVERY_TEST_PYTHON || fileURLToPath(new URL('../../.venv-delivery/bin/python',import.meta.url));
  const {stdout}=await promisify(execFile)(python,['-B','-c',code,evidence],{cwd:resolve('.'),timeout:10000,
    maxBuffer:1048576,env:{PATH:'/usr/bin:/bin',LANG:'C.UTF-8',PYTHONDONTWRITEBYTECODE:'1',
      PYTHONPATH:[resolve('src'),resolve('tools/delivery'),process.env.PYTHONPATH].filter(Boolean).join(':')}});
  const {binding,snapshot}=JSON.parse(stdout);
  assert.equal(binding.version,1);assert.equal(binding.kind,'release-promotion-v1');
  assert.equal(Object.keys(binding).length,13);
  snapshot.github_review_facts_sha256=fingerprint({head:binding.candidate.source.head,base:binding.main_base,
    reviews:[],findings:[],qualification:'facts-only-requires-independent-owner-review-and-thread-resolution'});
  // Trusted standalone data, never a publisher config/unit or a retagged body.
  return {binding,snapshot,app:{appId:12,installationId:34,repositoryId:repo.id,publisherUid:2345}};
}
function actualReleaseHTTP(f,controller,{adapterFactory:admittedAdapterFactory}={}) {
  const b=f.binding,s=b.candidate.source,merge='2'.repeat(40),calls=[];
  const pr={number:b.pr_number,merged:false,state:'open',draft:false,mergeable:true,
    head:{sha:s.head,ref:'release/candidate-'+fingerprint(b.candidate),repo},base:{sha:b.main_base,ref:'main',repo}};
  let tag=null,hideTag=false,loseTag=false;
  async function http(url,options) {
    const path=new URL(url).pathname;calls.push({path,method:options.method});
    let data,status=options.method==='POST'?201:200;
    if(path==='/app') data={id:12,permissions:perms};
    else if(path==='/app/installations/34') data={id:34,app_id:12,repository_selection:'selected',suspended_at:null,permissions:perms};
    else if(path==='/app/installations/34/access_tokens') data={token:'DUMMY-RELEASE-token',
      expires_at:new Date((epoch+3600)*1000).toISOString(),permissions:perms,repositories:[repo]};
    else if(path==='/installation/repositories') data={total_count:1,repositories:[repo]};
    else if(path===`${ROOT}/pulls/${b.pr_number}`) data=pr;
    else if(path.endsWith('/reviews')||path.endsWith('/comments')) data=[];
    else if(path===`${ROOT}/pulls/${b.pr_number}/merge`) {
      assert.equal((await controller.state()).release_effect,'unknown','consumed durable promotion precedes HTTP');
      Object.assign(pr,{merged:true,state:'closed',merge_commit_sha:merge});data={merged:true,sha:merge};
    } else if(path===`${ROOT}/git/refs`) {
      assert.equal((await controller.state()).tag_effect,'unknown','consumed durable tag precedes HTTP');
      assert.equal(options.method,'POST');
      assert.deepEqual(JSON.parse(options.body),{ref:'refs/tags/'+b.tag,sha:merge});
      tag={ref:'refs/tags/'+b.tag,object:{type:'commit',sha:merge}};data=tag;
      if(loseTag) throw Error('synthetic lost tag reply');
    } else if(path===`${ROOT}/git/ref/tags/${b.tag}`) {
      data=hideTag?null:tag;if(data===null) status=404;
    } else if(path.startsWith(`${ROOT}/commits/`)) {
      const id=path.split('/').at(-1);data={sha:id,commit:{tree:{sha:s.tree}},
        parents:(id===merge?[b.main_base,s.head]:[s.base]).map(sha=>({sha}))};
    } else if(path===`${ROOT}/compare/${merge}...main`) data={status:'identical',base_commit:{sha:merge},merge_base_commit:{sha:merge}};
    else assert.fail('unexpected synthetic release endpoint '+path);
    return new Response(JSON.stringify(data),{status,headers:{'content-type':'application/json'}});
  }
  const adapterFactory=options=>createRepositoryGitHubAppAdapter({...options,http,getUid:()=>2345,now:()=>epoch*1000,
    loadPrivateKey:async()=>Buffer.from('DUMMY-RELEASE-key'),sign:async()=>Buffer.from('DUMMY-RELEASE-signature')});
  async function run(readOnly=false) {
    // Existing standalone constructor/request API validates full candidate,
    // policy and immutable authority before any auth or HTTP in this fixture.
    await controller('status');
    const github=await (admittedAdapterFactory || adapterFactory)({config:f.app,
      binding:{repository:b.repository,prNumber:b.pr_number,headSha:s.head,baseSha:b.main_base,
        headBranch:`release/candidate-${fingerprint(b.candidate)}`,intentSha256:fingerprint(b.authority)},
      release:{candidateSha256:fingerprint(b.candidate),authoritySha256:fingerprint(b.authority),tag:b.tag},
      authorizeIntent:async intent=>(await controller('consume',{intent})).authorized===true});
    const observe=async()=>{
      const p=await github.getPullRequest(b.repository,b.pr_number);
      const snapshot={...clone(f.snapshot),observed_at:Date.now()/1000,
        github:{repository:b.repository,number:b.pr_number,merged:p.merged,state:p.merged?'closed':'open',
          head:p.head_sha,base:p.base_sha,head_branch:p.head,base_branch:p.base,draft:p.draft,mergeable:p.mergeable},
        tag:await github.readReleaseTag()};
      delete snapshot.linear;
      if(p.merged) {
        const facts=await github.readCanonicalFacts(p.merge_commit_sha);
        snapshot.github.merge_commit_sha=p.merge_commit_sha;snapshot.merge_commit=facts.merge_commit;
        snapshot.main_contains_merge=facts.main_contains_merge;
      } else assert.equal(fingerprint(await github.readExactHeadReviewFacts()),f.snapshot.github_review_facts_sha256);
      return snapshot;
    };
    if(readOnly) return controller('step',{observation:await observe()});
    return advanceRelease({controller:{step:observation=>controller('step',{observation})},github,observe,
      linear:{completeIssue:()=>assert.fail('standalone release never completes Linear')}});
  }
  return {run:()=>run(),observe:()=>run(true),
    mutations:()=>calls.filter(c=>c.method==='PUT'||c.path===`${ROOT}/git/refs`&&c.method==='POST'),
    set hideTag(v){hideTag=v;},set loseTag(v){loseTag=v;}};
}

test('standalone13 Controller + finite gateway resumes unconsumed tag and never replays uncertain writes',async t=>{
  for(const lost of [false,true]) {
    const f=await actualReleaseFixture(t),controller=await actualController(t,{config:f},{standaloneRelease:true}),net=actualReleaseHTTP(f,controller);
    const promoted=await net.run();assert.equal(promoted.status,'release-tag-intent');
    assert.equal(net.mutations().length,1,'one promotion, tag remains unconsumed');
    net.loseTag=lost;net.hideTag=lost;
    const tagged=await net.run();
    assert.equal(tagged.status,lost?'tag-reconciliation-required':'release-verified');
    assert.equal(net.mutations().length,2,'one create-only tag follows promotion on next invocation');
    await net.run();assert.equal(net.mutations().length,2,'unknown absence never repeats tag or merge');
    net.hideTag=false;
    assert.equal((await net.run()).status,'release-verified');assert.equal(net.mutations().length,2);
  }
});

test('standalone13 status-only preflight persists prepared state before a fresh candidate rotates',async t=>{
  const f=await actualReleaseFixture(t),controller=await actualController(t,{config:f},{standaloneRelease:true});
  const preflight=actualReleaseHTTP(f,controller,{adapterFactory:async()=>{
    throw Error('synthetic auth preflight stopped');}}).run;
  await assert.rejects(preflight,/synthetic auth preflight stopped/);
  assert.equal((await controller.state()).status,'prepared');
  const first=join(controller.temp,'transaction-'+fingerprint(f.binding),'state.json');
  const original=await readFile(first,'utf8');
  f.binding.tag='release/next';f.binding.authority.tag='release/next';await controller.config();
  await assert.rejects(preflight,/synthetic auth preflight stopped/);
  assert.equal((await controller.state()).status,'prepared');
  assert.equal(await readFile(first,'utf8'),original,'historical prepared state remains intact');
  const claim=JSON.parse(await readFile(join(controller.temp,'active-owner.json'),'utf8'));
  assert.equal(claim.binding_sha256,fingerprint(f.binding));
});

function nativeAdmission(f,mode='observe') {
  const c=f.config,b=c.binding;
  const source=c.snapshot.native_runtime?clone(c.snapshot.native_runtime.source):b.kind==='release-promotion-v1'?clone(b.candidate.source):{repository:b.repository,branch:b.head_branch,
    base:b.base,head:b.head,tree:b.tree,target:'develop',policy_sha256:b.policy_sha256};
  const n={issue_id:b.issue_id,project_id:b.project_id??'ce60c1ab-a732-4a71-8471-14c9dc393886',owner:b.owner,
    unit_sha256:b.unit_sha256??'8'.repeat(64),packet_sha256:b.packet_sha256??'9'.repeat(64),source};
  c.snapshot.native_runtime=n;
  if(b.publication) b.publication.qualification_sha256=fingerprint(c.snapshot);
  return {version:1,mode,operation_id:fingerprint(b),issue_id:n.issue_id,project_id:n.project_id,
    owner:n.owner,unit_sha256:n.unit_sha256,packet_sha256:n.packet_sha256,source_sha256:fingerprint(source)};
}
function repositoryFactory(http) {
  return options=>createRepositoryGitHubAppAdapter({...options,http,now:()=>epoch*1000,getUid:()=>2345,
    loadPrivateKey:async()=>Buffer.from('DUMMY-NATIVE-key'),sign:async()=>Buffer.from('DUMMY-NATIVE-signature')});
}

test('native wire rejects duplicate/extra selectors and mismatched sealed identities before RPC or credentials',async()=>{
  const f=fixture(),request=nativeAdmission(f);
  assert.deepEqual(parseNativeRequest(JSON.stringify(request)),request);
  assert.equal(qualifyNativeRequest(f.config,request).operation_id,fingerprint(f.config.binding));
  for(const raw of [JSON.stringify({...request,command:'anything'}),
    JSON.stringify(request).replace('"mode":"observe"','"mode":"step","mode":"observe"'),
    JSON.stringify(request).replace('"mode":"observe"','"\\u006dode":"step","mode":"observe"'),
    ' '.repeat(16385),'{"version":1}']) assert.throws(()=>parseNativeRequest(raw));
  for(const change of [{operation_id:'0'.repeat(64)},{owner:'foreign'},{unit_sha256:'0'.repeat(64)},
    {packet_sha256:'0'.repeat(64)},{source_sha256:'0'.repeat(64)},
    {issue_id:'00000000-0000-0000-0000-000000000001'},{project_id:'00000000-0000-0000-0000-000000000001'},
    {path:'/tmp/config'},{mode:'install'}]) {
    let calls=0;
    await assert.rejects(()=>nativePublisherRequest({config:f.config,request:{...request,...change},
      controller:async()=>{calls++;},adapterFactory:async()=>{calls++;},qualify:async()=>{calls++;}}));
    assert.equal(calls,0);
  }
  f.config.snapshot.native_runtime.source.head='0'.repeat(40);
  assert.throws(()=>qualifyNativeRequest(f.config,request));
});

test('native observe uses actual Python RPC with no state initialization, claim or credential access',async t=>{
  const f=fixture(),request=nativeAdmission(f),controller=await actualController(t,f);
  let external=0;
  const response=await nativePublisherRequest({config:f.config,request:parseNativeRequest(JSON.stringify(request)),controller,
    adapterFactory:async()=>{external++;assert.fail('observe before admission must not acquire credentials');},
    qualify:async()=>{assert.fail('readiness must not execute candidate qualification');}});
  assert.equal(response.status,'ready');assert.equal(response.operation_id,request.operation_id);
  assert.equal(response.request_sha256,fingerprint(request));assert.equal(external,0);
  assert.equal('child_tree_gone' in response,false);assert.equal('invocation_children_gone' in response,false);
  await assert.rejects(()=>readFile(join(controller.temp,'active-owner.json')),{code:'ENOENT'});
  await assert.rejects(controller.state,{code:'ENOENT'});
  await assert.rejects(()=>readFile(join(controller.temp,'transaction-'+request.operation_id,'binding.json')),{code:'ENOENT'});
});

test('native fixed transaction step consumes once and observe GET-reconciles unknown publication without claim writes',async t=>{
  const f=fixture(),request=nativeAdmission(f,'step'),controller=await actualController(t,f),net=syntheticHTTP(f,controller);
  const run=mode=>nativePublisherRequest({config:f.config,request:{...request,mode},controller,
    adapterFactory:repositoryFactory(net.http),qualify:f.qualify});
  assert.equal((await run('step')).status,'ready');
  assert.equal((await controller.state()).publication.next,1);
  const action=f.config.plan.operations[1];await controller('intent',{index:1,action});
  await controller('consume',{intent:action});
  const claim=await readFile(join(controller.temp,'active-owner.json'),'utf8');
  const before=net.calls.filter(c=>['POST','PATCH','PUT'].includes(c.method)&&!c.path.endsWith('/access_tokens')).length;
  assert.equal((await run('observe')).status,'unknown');
  assert.equal((await run('step')).status,'unknown','a caller step cannot replay a consumed unknown effect');
  assert.equal(net.calls.filter(c=>['POST','PATCH','PUT'].includes(c.method)&&!c.path.endsWith('/access_tokens')).length,before);
  net.remote.set(action.readPath,{sha:action.expected,truncated:false,tree:action.body.tree});
  assert.equal((await run('observe')).status,'ready');
  assert.equal((await controller.state()).publication.next,2);
  assert.equal(await readFile(join(controller.temp,'active-owner.json'),'utf8'),claim);
  assert.equal(net.calls.filter(c=>['POST','PATCH','PUT'].includes(c.method)&&!c.path.endsWith('/access_tokens')).length,before);
});

test('standalone release read-only tag reconciliation preserves source proof and never mutates twice',async t=>{
  const f=await actualReleaseFixture(t),controller=await actualController(t,{config:f},{standaloneRelease:true});
  const net=actualReleaseHTTP(f,controller),binding=fingerprint(f.binding),proof=fingerprint(f.binding.qualification);
  assert.equal((await net.run()).status,'release-tag-intent');assert.equal(net.mutations().length,1);
  net.loseTag=true;net.hideTag=true;
  assert.equal((await net.run()).status,'tag-reconciliation-required');assert.equal(net.mutations().length,2);
  assert.equal((await net.observe()).status,'tag-reconciliation-required');
  assert.equal((await net.run()).status,'tag-reconciliation-required');assert.equal(net.mutations().length,2);
  net.hideTag=false;assert.equal((await net.observe()).status,'release-verified');assert.equal(net.mutations().length,2);
  assert.equal(fingerprint(f.binding),binding);assert.equal(fingerprint(f.binding.qualification),proof);
  const original=await readFile(join(controller.temp,'transaction-'+binding,'binding.json'),'utf8');
  // Actual standalone constructor revalidates immutable source/authority before
  // auth, even for a read-only reconciliation. No unit callback supplies proof.
  f.binding.candidate.source.head='f'.repeat(40);await controller.config();
  await assert.rejects(()=>net.observe(),/fixture-controller-held/);assert.equal(net.mutations().length,2);
  assert.equal(await readFile(join(controller.temp,'transaction-'+binding,'binding.json'),'utf8'),original);
});

test('historical release envelopes and fresh standalone13 in a unit purpose refuse before controller auth HTTP or source callbacks',async t=>{
  const release=await actualReleaseFixture(t),unit=fixture().config;
  const fresh={...clone(unit),binding:release.binding,snapshot:release.snapshot,logicalOwner:release.binding.owner};
  const historical={...clone(fresh),version:2,binding:{...clone(release.binding),version:3}};
  const request={version:1,mode:'observe',operation_id:fingerprint(release.binding),issue_id:release.binding.issue_id,
    project_id:release.binding.project_id,owner:release.binding.owner,unit_sha256:'8'.repeat(64),
    packet_sha256:'9'.repeat(64),source_sha256:fingerprint(release.binding.candidate.source)};
  const before=fingerprint(release.binding);
  for(const config of [historical,{...clone(fresh),version:2},
                       {...clone(fresh),binding:{...clone(release.binding),version:3}},fresh]) {
    let calls=0;const forbidden=async()=>{calls++;assert.fail('unadmitted release purpose crossed the boundary');};
    assert.throws(()=>validateConfig(config,uid));assert.throws(()=>qualifyNativeRequest(config,request));
    await assert.rejects(()=>releaseStep({config,controller:forbidden,adapterFactory:forbidden,advanceRelease:forbidden}));
    await assert.rejects(()=>nativePublisherRequest({config,request,controller:forbidden,
      adapterFactory:forbidden,qualify:forbidden}));
    assert.equal(calls,0);
  }
  assert.equal(fingerprint(release.binding),before);assert.equal(release.binding.version,1);
});

async function nativePublishedIntegration(t) {
  const f=fixture();
  f.config.snapshot.github_review_facts_sha256=fingerprint({head:f.config.binding.head,base:f.config.binding.base,
    reviews:[],findings:[],qualification:'facts-only-requires-independent-owner-review-and-thread-resolution'});
  const request=nativeAdmission(f,'step');
  // Finish this fresh synthetic admission before creating its Controller. The
  // review-facts snapshot above changes the binding's qualification SHA.
  f.config.integration_admission.binding_sha256=fingerprint(f.config.binding);
  assert.equal(qualifyIntegrationAdmission(f.config),f.config.integration_admission);
  const controller=await actualController(t,f),net=syntheticHTTP(f,controller);
  for(let i=0;i<f.config.plan.operations.length;i++) await net.step();
  assert.equal((await controller.state()).publication.effect,'verified');
  return {f,request,controller,net};
}

test('native integration requalifies exact source before a ready merge and rejects drift without PUT',async t=>{
  const {f,request,controller,net}=await nativePublishedIntegration(t);
  let qualified=0;
  await assert.rejects(()=>nativePublisherRequest({config:f.config,request,controller,
    adapterFactory:repositoryFactory(net.http),qualify:async()=>{qualified++;throw Error('SYNTHETIC-SOURCE-DRIFT');}}),
    /SYNTHETIC-SOURCE-DRIFT/);
  assert.equal(qualified,1);assert.equal(net.calls.filter(c=>c.method==='PUT').length,0);
  assert.equal((await controller.state()).merge_effect,undefined,'source refusal precedes merge intent');
  const result=await nativePublisherRequest({config:f.config,request,controller,
    adapterFactory:repositoryFactory(net.http),qualify:async()=>{qualified++;await f.qualify();}});
  assert.equal(result.status,'verified');assert.equal(qualified,2);
  assert.equal(net.calls.filter(c=>c.method==='PUT').length,1);
});

test('native integration reconciles a consumed unknown merge by GET even when local source now rejects',async t=>{
  const {f,request,controller,net}=await nativePublishedIntegration(t);
  let qualified=0;
  net.lost=true;
  const lostReadback=async(url,options)=>{
    try {return await net.http(url,options);}
    finally {if(options.method==='PUT') net.failRead=true;}
  };
  await assert.rejects(()=>nativePublisherRequest({config:f.config,request,controller,
    adapterFactory:repositoryFactory(lostReadback),qualify:async()=>{qualified++;await f.qualify();}}));
  assert.equal(qualified,1);assert.equal(net.calls.filter(c=>c.method==='PUT').length,1);
  assert.equal((await controller.state()).merge_effect,'unknown');
  net.failRead=false;
  const result=await nativePublisherRequest({config:f.config,request,controller,
    adapterFactory:repositoryFactory(net.http),qualify:async()=>{qualified++;throw Error('SYNTHETIC-SOURCE-DRIFT');}});
  assert.equal(result.status,'verified');assert.equal(qualified,1,'GET-only recovery must not requalify or replay');
  assert.equal(net.calls.filter(c=>c.method==='PUT').length,1);
});


test('sealed JavaScript source admission rejects payload-only profile and unknown terminal proof',async()=>{
  const python=process.env.OFFMENU_DELIVERY_TEST_PYTHON || fileURLToPath(new URL('../../.venv-delivery/bin/python',import.meta.url));
  const {stdout}=await promisify(execFile)(python,['-B','-c',
    'import json; from test_native_publisher_invocation import javascript_fixture; print(json.dumps(javascript_fixture()))'],
    {cwd:resolve('.'),env:{PATH:'/usr/bin:/bin',PYTHONPATH:resolve('tools/delivery')+':'+resolve('tests/delivery'),LANG:'C.UTF-8'}});
  const c=JSON.parse(stdout),before=clone(c);
  assert.equal(qualifyNativePolicy(c),c.native_policy);
  assert.deepEqual(qualifyJavascriptPublication(c),c.integration_admission.native_origin.javascript_profile);
  assert.equal(qualifyIntegrationAdmission(c),c.integration_admission);assert.deepEqual(c,before);
  for(const change of [
    c=>delete c.native_policy.javascript_validation,
    c=>c.native_policy.profiles['delivery-javascript-focused'].allowed_paths.push('apps/web/src/foreign.js'),
    c=>c.integration_admission.native_origin.javascript_profile.tap_tests=2,
    c=>c.snapshot.native_runtime.issue_id='00000000-0000-0000-0000-000000000001',
    c=>c.binding.outputs['apps/web/src/foreign.js']='f'.repeat(64),
    c=>c.snapshot.validation.status='unknown',
    c=>c.snapshot.validation.child_tree_gone=false,
    c=>c.snapshot.review.independent=false,
  ]) {const value=clone(before);change(value);assert.throws(()=>qualifyIntegrationAdmission(value));}
});


test('role-derived JavaScript publication enforces Root bounds and original admission',async()=>{
  const python=process.env.OFFMENU_DELIVERY_TEST_PYTHON || fileURLToPath(new URL('../../.venv-delivery/bin/python',import.meta.url));
  const {stdout}=await promisify(execFile)(python,['-B','-c',
    'import json; from test_native_publisher_invocation import web_role_fixture; print(json.dumps(web_role_fixture()))'],
    {cwd:resolve('.'),env:{PATH:'/usr/bin:/bin',PYTHONPATH:resolve('tools/delivery')+':'+resolve('tests/delivery'),LANG:'C.UTF-8'}});
  const c=JSON.parse(stdout);assert.equal(qualifyIntegrationAdmission(c),c.integration_admission);
  assert.deepEqual(qualifyJavascriptPublication(c),c.integration_admission.native_origin.javascript_profile);
  const overlap=clone(c);overlap.native_policy.web_intake.roles.overlap={...clone(overlap.native_policy.web_intake.roles['web-source']),tap_tests:2};
  assert.throws(()=>qualifyJavascriptPublication(overlap));
  for(const change of [
    c=>delete c.integration_admission.native_origin.web_intake,
    c=>c.integration_admission.native_origin.web_intake.role='payload-role',
    c=>c.integration_admission.native_origin.web_intake.role_sha256='0'.repeat(64),
    c=>c.integration_admission.native_origin.web_intake.qualification_sha256='',
    c=>c.integration_admission.native_origin.web_intake.admission.path='/other/admission.json',
    c=>c.integration_admission.native_origin.javascript_profile.test_paths=['tests/web/foreign.test.mjs'],
    c=>c.integration_admission.native_origin.javascript_profile.tap_tests=2,
    c=>c.native_policy.web_intake.roles['web-source'].producer.source_sha256='0'.repeat(64),
    c=>c.snapshot.validation.status='unknown',
  ]) {const value=clone(c);change(value);assert.throws(()=>qualifyIntegrationAdmission(value));}
});

test('continued web origin Python snapshot roundtrip is data-only and tamper-strict',async()=>{
  const python=process.env.OFFMENU_DELIVERY_TEST_PYTHON || fileURLToPath(new URL('../../.venv-delivery/bin/python',import.meta.url));
  const {stdout}=await promisify(execFile)(python,['-B','-c',
    'import json,tempfile; from pathlib import Path; from test_native_publisher_invocation import origin_web_role_fixture; '+
    't=tempfile.TemporaryDirectory(); c=origin_web_role_fixture(Path(t.name).resolve()); t.cleanup(); print(json.dumps(c))'],
    {cwd:resolve('.'),env:{PATH:'/usr/bin:/bin',PYTHONPATH:resolve('tools/delivery')+':'+resolve('tests/delivery'),LANG:'C.UTF-8'}});
  // Python's private fixture files are already removed. These actual JS
  // consumers must verify transferred data without filesystem authority.
  const c=JSON.parse(stdout),before=clone(c);
  assert.equal(qualifyIntegrationAdmission(c),c.integration_admission);
  assert.deepEqual(qualifyJavascriptPublication(c),c.integration_admission.native_origin.javascript_profile);
  assert.deepEqual(c,before);
  for(const change of [
    c=>c.snapshot.web_intake_qualification_sources.foreign={path:'/foreign',sha256:'0'.repeat(64)},
    c=>c.integration_admission.native_origin.web_intake.qualification_origin.policy.sha256='0'.repeat(64),
    c=>c.integration_admission.native_origin.web_intake.qualification_origin.policy.path='/substituted/policy.json',
    c=>c.integration_admission.native_origin.web_intake.qualification_origin.policy_raw+=' ',
    c=>c.integration_admission.native_origin.web_intake.qualification_origin.admission_raw='{}',
    c=>delete c.integration_admission.native_origin.web_intake.qualification_origin,
    c=>{
      const proof=c.integration_admission.native_origin.web_intake,q=proof.qualification_origin;
      const policy=JSON.parse(q.current_policy_raw);policy.provider_requirements.requested_effort='high';
      q.current_policy_raw=JSON.stringify(policy);
      q.current_policy.sha256=createHash('sha256').update(q.current_policy_raw).digest('hex');
      const admission=JSON.parse(q.admission_raw);admission.inputs[q.current_policy.path]=q.current_policy.sha256;
      q.admission_raw=JSON.stringify(admission);proof.admission.sha256=createHash('sha256').update(q.admission_raw).digest('hex');
    },
    c=>{
      const proof=c.integration_admission.native_origin.web_intake,q=proof.qualification_origin;
      const admission=JSON.parse(q.admission_raw);delete admission.inputs[q.policy.path];
      q.admission_raw=JSON.stringify(admission);proof.admission.sha256=createHash('sha256').update(q.admission_raw).digest('hex');
    },
  ]) {const bad=clone(c);change(bad);assert.throws(()=>qualifyIntegrationAdmission(bad));}
});

test('semantic role descriptor permits only the exact reusable Root references',async()=>{
  const v={version:1,kind:'optional-ingredient-metadata-v1',
    contract:{path:'/sealed/semantic/contract.json',sha256:'51e8daac153d91fa21eefc4d7b38158ea645af64a3307fc427a413d099b7830b'},
    review:{path:'/sealed/semantic/review.json',sha256:'7c09fe56b11011c761f376f9d264f0cca0bdf31c2cc1db2c9cf392720a8e8da2'},
    input_binding:{path:'/sealed/semantic/input-binding.json',sha256:'6376b3f7912d50672f6155f884fc6969d5a53fe25305bc5c4f7061a8429f7504'}};
  assert.equal(qualifyWebContractImpact(v),v);
  for(const change of [x=>x.version=true,x=>x.kind='worker-plan',x=>x.accepted=true,
    x=>x.contract.sha256='0'.repeat(64),x=>x.review.path='/sealed/../foreign.json',
    x=>x.input_binding.path='/sealed/input.json\n',x=>delete x.review]) {
    const bad=clone(v);change(bad);assert.throws(()=>qualifyWebContractImpact(bad));
  }
  const python=process.env.OFFMENU_DELIVERY_TEST_PYTHON || fileURLToPath(new URL('../../.venv-delivery/bin/python',import.meta.url));
  const {stdout}=await promisify(execFile)(python,['-B','-c',
    'import json; from test_native_publisher_invocation import semantic_role_fixture; print(json.dumps(semantic_role_fixture()))'],
    {cwd:resolve('.'),env:{PATH:'/usr/bin:/bin',PYTHONPATH:resolve('tools/delivery')+':'+resolve('tests/delivery'),LANG:'C.UTF-8'}});
  const c=JSON.parse(stdout),role=c.native_policy.web_intake.roles['web-source'];role.contract_impact=v;
  c.integration_admission.native_origin.web_intake.role_sha256=fingerprint(role);
  qualifyNativePolicy(c);
  assert.throws(()=>qualifyJavascriptPublication(c));
});
