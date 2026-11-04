/** Fixed, finite publisher SOURCE. Installation/host isolation remain adoption holds.
 * Legacy invocation: no arguments/stdin. Native mode accepts one fixed flag
 * and a bounded sealed-identity request, never callbacks, commands or key paths.
 * Root owner supplies protected config + admitted plan/evidence and installs this
 * exact source under /opt/offmenu-publisher. No daemon, setup or scheduling here.
 * Host sudo ALL/NOPASSWD means UID/key custody alone is NOT full isolation.
 */
import * as fs from 'node:fs';
import {createHash} from 'node:crypto';
import {execFile} from 'node:child_process';
import {promisify,isDeepStrictEqual} from 'node:util';
import {fileURLToPath} from 'node:url';
import {dirname,join} from 'node:path';
import {reviewWireBytes} from './integration-gateway.mjs';

const INSTALL='/opt/offmenu-publisher';
const CONFIG='/etc/offmenu-publisher/config.json';
const KEY='/etc/offmenu-publisher/github-app-private-key.pem';
const CLAIM='/var/lib/offmenu-publisher/integration';
const LIMIT=1024*1024;
const ROOT='/repos/maldous/offmenu';
const fail=()=>{throw Error('publisher-held');};
const check=x=>{if(!x) fail();};
const hex=(s,n=64)=>typeof s==='string' && new RegExp(`^[0-9a-f]{${n}}$`).test(s);
const positive=n=>Number.isSafeInteger(n)&&n>0;
const same=isDeepStrictEqual;
const hash=b=>createHash('sha256').update(b).digest('hex');
const objectHash=(type,b)=>createHash('sha1').update(`${type} ${b.length}\0`).update(b).digest('hex');
const exact=(o,keys)=>o && Object.getPrototypeOf(o)===Object.prototype &&
  same(Object.keys(o).sort(),[...keys].sort());
const bytesJSON=o=>{const b=Buffer.from(JSON.stringify(o));check(b.length<=LIMIT);return b;};
// Match Python Controller fingerprint for the restricted JSON wire used here.
export function fingerprint(o) {
  function ordered(v) {
    if(Array.isArray(v)) return v.map(ordered);
    if(v && typeof v==='object') return Object.fromEntries(Object.keys(v).sort().map(k=>[k,ordered(v[k])]));
    check(v===null || typeof v==='string' || typeof v==='boolean' || Number.isSafeInteger(v));
    return v;
  }
  // Python's canonical serializer escapes non-ASCII, including UTF-16 pairs.
  return hash(JSON.stringify(ordered(o)).replace(/[\u007f-\uffff]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0')));
}

/** Synthetic filesystem/identity injection is an in-process test boundary only.
 * Open descriptor metadata is compared with lstat to close final-component races.
 * All ancestor directories must be canonical and root-owned, except publisher
 * state directories explicitly checked separately. No key path comes from JSON.
 */
export function protectedRead(path,{uid=0,gid,mode=0o440,max=LIMIT,io=fs}={}) {
  check(typeof path==='string' && path.startsWith('/') && !path.includes('/../') &&
    io.realpathSync(path)===path);
  for(let parent=dirname(path);;parent=dirname(parent)) {
    const s=io.lstatSync(parent);
    check(s.isDirectory() && s.uid===0 && (s.mode&0o022)===0);
    if(parent==='/') break;
  }
  const before=io.lstatSync(path);
  check(before.isFile() && before.nlink===1 && before.uid===uid &&
    (gid===undefined || before.gid===gid) && (before.mode&0o7777)===mode && before.size>0 && before.size<=max);
  const fd=io.openSync(path,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
  try {
    const after=io.fstatSync(fd);
    check(after.isFile() && after.nlink===1 && after.ino===before.ino && after.dev===before.dev &&
      after.uid===before.uid && after.gid===before.gid && after.mode===before.mode && after.size===before.size);
    const b=io.readFileSync(fd);check(b.length===after.size && b.length<=max);return b;
  } finally {io.closeSync(fd);}
}
export function validateConfig(c, identity) {
  const optional=['integration_admission','nativeContinuation','native_policy'].filter(k=>Object.hasOwn(c,k));
  check(exact(c,['version','appId','installationId','repositoryId','publisherUid','publisherGid',
    'logicalOwner','sourceHead','codePins','pythonSha256','binding','snapshot','plan','workspace',...optional]));
  check([1,2].includes(c.version) && [c.appId,c.installationId,c.publisherUid,c.publisherGid].every(positive) &&
    ![0,1000].includes(c.publisherUid) && ![0,1000].includes(c.publisherGid) &&
    c.repositoryId===1416253963 && identity.uid===c.publisherUid && identity.euid===c.publisherUid &&
    identity.gid===c.publisherGid && identity.egid===c.publisherGid &&
    typeof c.logicalOwner==='string' && c.logicalOwner.length>0 &&
    c.binding.owner===c.logicalOwner && c.binding.repository==='maldous/offmenu' &&
    hex(c.sourceHead,40) && hex(c.pythonSha256) &&
    (c.version===2 ? c.binding.version===3 && c.binding.kind==='release-promotion-v1' &&
      same(c.plan,{kind:'release-promotion-v1'}) &&
      c.snapshot.qualification_sha256===fingerprint(c.binding.qualification) :
      c.binding.version===2 && c.binding.pr_number===null &&
      c.binding.publication.plan_sha256===fingerprint(c.plan) &&
      c.binding.publication.qualification_sha256===fingerprint(c.snapshot)));
  const required=['tools/delivery/github-app-publisher.mjs','tools/delivery/github-app-adapter.mjs',
    'tools/delivery/integration-gateway.mjs','src/offmenu/delivery/integration.py',
    'src/offmenu/delivery/engine.py','src/offmenu/__init__.py','src/offmenu/delivery/__init__.py'];
  if(c.version===2) required.push('tools/delivery/native_harness_contract.py','contracts/schemas/delivery-handoff-v1.schema.json','tools/delivery/release_qualification.py');
  if(c.version===1 && Object.hasOwn(c.binding,'source_projection')) required.push('src/offmenu/delivery/identity_source_projection.py');
  check(c.codePins && required.every(p=>hex(c.codePins[p])) &&
    Object.entries(c.codePins).every(([p,h])=>required.includes(p)&&hex(h)) &&
    typeof c.workspace==='string' && c.workspace.startsWith('/') && !c.workspace.includes('/../') &&
    (c.version===2 || /^(feature|bugfix)\/[a-z0-9][a-z0-9/-]{0,159}$/.test(c.binding.head_branch) &&
    !c.binding.head_branch.includes('//') && !c.binding.head_branch.endsWith('/')));
  bytesJSON(c);
  if(Object.hasOwn(c,'native_policy')) qualifyNativePolicy(c);
  qualifySourceProjection(c);
  qualifyIntegrationAdmission(c);
  qualifyNativeContinuation(c);
  return c;
}

export function qualifyJavascriptProfile(v) {
  check(exact(v,['issue_id','project_id','source','scope','input_paths','test_paths','output_paths','tap_tests']));
  const uuid=x=>typeof x==='string' && x.length===36 && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(x);
  check(uuid(v.issue_id) && uuid(v.project_id) && exact(v.source,['repository','head','tree','branch']) &&
    v.source.repository==='maldous/offmenu' && hex(v.source.head,40) && v.source.head.length===40 && hex(v.source.tree,40) && v.source.tree.length===40 &&
    typeof v.source.branch==='string' && /^(?:feature|bugfix)\/[a-z0-9][a-z0-9/-]{0,159}$/.test(v.source.branch) &&
    !v.source.branch.endsWith('/') && !v.source.branch.includes('//') && !/[\r\n]/.test(v.source.branch));
  const sorted=a=>[...new Set(a)].sort((a,b)=>Buffer.compare(Buffer.from(a),Buffer.from(b)));
  for(const [key,min,max] of [['scope',1,4],['input_paths',0,6],['test_paths',1,4],['output_paths',1,4]]) {
    const a=v[key];
    check(Array.isArray(a) && a.length>=min && a.length<=max && a.every(x=>typeof x==='string') && same(a,sorted(a)) &&
      a.every(x=>!x.includes('\\') && !x.startsWith('/') && (x.endsWith('.js')||x.endsWith('.mjs')) &&
        ['src','apps','tests'].includes(x.split('/')[0]) && x.split('/').every(p=>p && !p.startsWith('.'))));
  }
  check(v.test_paths.every(x=>!/[\r\n]/.test(x) && /^tests\/(?:web|edge|compat)\/[A-Za-z0-9_-]+\.test\.(?:mjs|js)$/.test(x)) &&
    v.output_paths.every(x=>v.scope.includes(x)) && v.test_paths.every(x=>[...v.scope,...v.input_paths].includes(x)) &&
    new Set([...v.scope,...v.input_paths]).size<=6 && Number.isSafeInteger(v.tap_tests) && v.tap_tests>=1 && v.tap_tests<=10000);
  return v;
}

export function qualifyWebContractImpact(v) {
  check(exact(v,['version','kind','contract','review','input_binding']) && v.version===1 && v.kind==='optional-ingredient-metadata-v1');
  const pins={contract:'51e8daac153d91fa21eefc4d7b38158ea645af64a3307fc427a413d099b7830b',
    review:'7c09fe56b11011c761f376f9d264f0cca0bdf31c2cc1db2c9cf392720a8e8da2',
    input_binding:'6376b3f7912d50672f6155f884fc6969d5a53fe25305bc5c4f7061a8429f7504'};
  for(const [k,pin] of Object.entries(pins)) {
    const r=v[k];check(exact(r,['path','sha256']) && r.sha256===pin && typeof r.path==='string' &&
      /^\/[a-zA-Z0-9_./-]{1,511}$/.test(r.path) && !/[\r\n]/.test(r.path) && !r.path.includes('//') &&
      !r.path.split('/').some(x=>x==='.'||x==='..'));
  }
  return v;
}

export function qualifyWebIntakePolicy(value,pins,projects) {
  check(exact(value,['version','roles']) && value.version===1 && value.roles && !Array.isArray(value.roles) &&
    Object.keys(value.roles).length>0 && Object.keys(value.roles).length<=16);
  const uuid=x=>typeof x==='string' && x.length===36 && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(x) && !/^0{8}-0{4}-0{4}-0{4}-0{12}$/.test(x);
  const paths=(a,min,max)=>Array.isArray(a) && a.length>=min && a.length<=max && a.every(x=>typeof x==='string') &&
    same(a,[...new Set(a)].sort()) && a.every(x=>x.length<=256 && !/[\r\n]/.test(x) &&
      /^(?:apps\/web\/(?:src|server)|src|tests\/(?:web|edge|compat))\/[A-Za-z0-9_./-]+\.(?:js|mjs)$/.test(x) &&
      x.split('/').every(v=>v && !v.startsWith('.')));
  for(const [name,r] of Object.entries(value.roles)) {
    check(/^[a-z][a-z0-9-]{0,63}$/.test(name) && !/[\r\n]/.test(name) &&
      exact(r,['project_id','team_id','allowed_files','test_paths','tap_tests','resources','timeout_seconds','acceptance','rights','producer',
        ...(Object.hasOwn(r,'contract_impact')?['contract_impact']:[])]) &&
      uuid(r.project_id) && uuid(r.team_id) && projects.includes(r.project_id) && paths(r.allowed_files,1,16) && paths(r.test_paths,1,4) &&
      r.test_paths.every(x=>r.allowed_files.includes(x) && /^tests\/(?:web|edge|compat)\/[A-Za-z0-9_-]+\.test\.(?:js|mjs)$/.test(x)) &&
      Number.isSafeInteger(r.tap_tests) && r.tap_tests>=1 && r.tap_tests<=10000);
    if(Object.hasOwn(r,'contract_impact')) {
      qualifyWebContractImpact(r.contract_impact);
      check(['stokowski_web_intake','contract_impact','native_harness_adoption','native_harness_contract',
        'protected_owner_install','protected_publisher_install'].every(n=>hex(pins['tools/delivery/'+n+'.py'])));
      check(same(r.allowed_files,['apps/web/server/state.mjs','apps/web/src/model.js','apps/web/src/recipe-review.js',
        'apps/web/src/record-policy.js','tests/web/collection.test.mjs','tests/web/core.test.mjs']) &&
        same(r.test_paths,['tests/web/collection.test.mjs','tests/web/core.test.mjs']) && r.tap_tests===23);
    }
    const a=r.resources;
    check(exact(a,['cpu_millis','memory_bytes','io_slots','output_bytes']) &&
      ['cpu_millis','memory_bytes','output_bytes'].every(k=>Number.isSafeInteger(a[k]) && a[k]>=(k==='output_bytes'?0:1)) &&
      Number.isFinite(a.io_slots) && a.io_slots>=.125 && Number.isSafeInteger(a.io_slots*8) &&
      Number.isSafeInteger(r.timeout_seconds) && r.timeout_seconds>=1 && r.timeout_seconds<=600 && r.rights==='source-only-synthetic' &&
      Array.isArray(r.acceptance) && r.acceptance.length>0 && r.acceptance.length<=7 && new Set(r.acceptance).size===r.acceptance.length &&
      r.acceptance.every(x=>typeof x==='string' && x.trim().length>0 && x.trim().length<=1024) &&
      exact(r.producer,['kind','source_path','source_sha256']) && r.producer.kind==='agent' &&
      r.producer.source_path==='tools/delivery/stokowski_worker.py' && hex(r.producer.source_sha256) &&
      pins[r.producer.source_path]===r.producer.source_sha256);
  }
  return value;
}

export function qualifyWebIntakePublication(c,v,proof) {
  const p=qualifyNativePolicy(c),b=c.binding,o=c.integration_admission.native_origin;
  check(exact(proof,['version','role','role_sha256','qualification_sha256','source_ref','admission',
    ...(Object.hasOwn(proof,'qualification_origin')?['qualification_origin']:[])]) && proof.version===1 &&
    typeof proof.role==='string' && hex(proof.role_sha256) && hex(proof.qualification_sha256));
  const roles=p.web_intake?.roles??{},role=roles[proof.role];
  check(role && fingerprint(role)===proof.role_sha256);
  if(Object.hasOwn(role,'contract_impact') || v.scope.some(p=>['apps/web/src/model.js','apps/web/src/recipe-review.js'].includes(p)))
    qualifyWebContractAlignment(c,v,proof,role);
  const matches=Object.entries(roles).filter(([name,r])=>r.project_id===v.project_id && r.team_id===role.team_id &&
    [...v.scope,...v.input_paths].every(x=>r.allowed_files.includes(x)) && same(v.test_paths,r.test_paths));
  check(matches.length===1 && matches[0][0]===proof.role && v.tap_tests===role.tap_tests && same(v.output_paths,v.scope));
  const ref=r=>exact(r,['path','sha256']) && hex(r.sha256) && typeof r.path==='string' &&
    /^\/[a-zA-Z0-9_./-]{1,511}$/.test(r.path) && !/[\r\n]/.test(r.path) && !r.path.includes('//') &&
    !r.path.split('/').some(x=>x==='.'||x==='..');
  const native=o.native_receipt.path;
  const sources=c.snapshot.web_intake_qualification_sources;
  check((exact(sources,['spec','authority','intent','result','output']) ||
    exact(sources,['spec','authority','intent','result','output','origin_policy'])) && Object.values(sources).every(ref));
  if(Object.hasOwn(sources,'origin_policy')) {
    // Root's prepare reader transferred these exact nonsecret bytes after
    // custody/current-grant checks. This verifier never opens owner files.
    const q=proof.qualification_origin;
    check(exact(q,['version','policy','current_policy','policy_raw','current_policy_raw','admission_raw']) && q.version===1 &&
      ref(q.policy) && ref(q.current_policy) && same(q.policy,sources.origin_policy));
    const parsed=[];
    for(const [r,raw] of [[q.policy,q.policy_raw],[q.current_policy,q.current_policy_raw]]) {
      check(typeof raw==='string' && Buffer.byteLength(raw)<=262144 &&
        createHash('sha256').update(raw,'utf8').digest('hex')===r.sha256);
      parsed.push(JSON.parse(raw));
    }
    const [old,now]=parsed;
    check(parsed.every(x=>x.schema==='offmenu-owner-policy-intake/1' && x.owner===p.owner &&
      x.coordinator_runtime===p.controller_runtime && same(x.web_intake?.roles?.[proof.role],role) &&
      x.provider_requirements && typeof x.provider_requirements==='object' && !Array.isArray(x.provider_requirements) &&
      Object.keys(x.provider_requirements).length>0 && x.workclass?.resources && typeof x.workclass.resources==='object' &&
      !Array.isArray(x.workclass.resources) && Number.isSafeInteger(x.workclass.timeout_seconds)) &&
      now.source_head===p.source_head && typeof old.source_head==='string' && /^[0-9a-f]{40}$/.test(old.source_head) &&
      same(old.workclass.resources,now.workclass.resources) && old.workclass.timeout_seconds===now.workclass.timeout_seconds &&
      same(old.provider_requirements,now.provider_requirements) && now.workclass.project_ids.includes(v.project_id) &&
      now.project_source && same(now.project_source,p.project_source));
    const route=x=>Object.fromEntries(Object.entries(x??{}).filter(([k])=>k!=='seed'));
    check(same(route(old.project_source),route(now.project_source)) && typeof q.admission_raw==='string' &&
      Buffer.byteLength(q.admission_raw)<=262144 && createHash('sha256').update(q.admission_raw,'utf8').digest('hex')===proof.admission.sha256);
    const admission=JSON.parse(q.admission_raw);
    check(admission.inputs && typeof admission.inputs==='object' && !Array.isArray(admission.inputs) &&
      [...Object.values(sources),q.current_policy,proof.source_ref].every(r=>admission.inputs[r.path]===r.sha256));
  } else check(!Object.hasOwn(proof,'qualification_origin'));
  check(ref(proof.source_ref) && ref(proof.admission) && /\/attempts\/UIF-[1-9][0-9]*\/receipt\.json$/.test(native) &&
    proof.admission.path===native.replace(/\/attempts\/UIF-[1-9][0-9]*\/receipt\.json$/,'/current-admission.json') &&
    v.source.repository===b.repository && v.source.head===b.base);
  return v;
}

function qualifyWebContractAlignment(c,profile,proof,role) {
  // Mirror the one Python phase projection over already-qualified transferred
  // DATA. UID984 never reopens the owner's private authority/acquisition files.
  qualifyWebContractImpact(role.contract_impact);
  const s=c.snapshot,b=c.binding,i=s.web_intake_contract_alignment_inputs;
  check(exact(i,['identifier','source','details','authority','context','candidate','validation','review']));
  const {source,details:d,authority:a,context,candidate:x,validation,review}=i;
  check(exact(d,['contract','javascript_profile','role','role_sha256','qualification_sha256','source_ref','qualification_refs','admission']) &&
    same(d.javascript_profile,profile) && ['role','role_sha256','qualification_sha256','source_ref','admission'].every(k=>same(d[k],proof[k])) &&
    same(d.qualification_refs,s.web_intake_qualification_sources));
  check(exact(a,['contract','review','input_binding']) &&
    fingerprint(a.contract)==='85ecd800cfbbd6b2b299b8e3405ecb155079e383d4dd3e421dfc3ef039738893' &&
    fingerprint(a.review)==='cb704a5fde3204464baa7f1350d99490996c600c0b552914c1dd417aeab7da43' &&
    fingerprint(a.input_binding)==='7463bf8afea6b5b9b1b177a20632e7d1e6dc0906a72294b3057548e73a19810c');
  const descriptor=role.contract_impact,semantic=a.contract,selected=a.input_binding.proposedNormalBinding,k=d.contract;
  check(same(a.review.reviewedPacket,descriptor.contract) && same(a.input_binding.immutableContract,descriptor.contract) &&
    a.input_binding.review.sha256===descriptor.review.sha256 &&
    exact(source,['repository','head','tree','branch','checkout','accepted','ref']) && source.repository==='maldous/offmenu' &&
    same(source.ref,proof.source_ref) && exact(source.accepted,['branch','head','tree','evidence']) && source.accepted.branch==='develop' &&
    source.accepted.head===source.head && source.accepted.tree===source.tree &&
    same(profile.source,Object.fromEntries(['repository','head','tree','branch'].map(k=>[k,source[k]]))) &&
    same(profile.scope,k.scope) && same(profile.input_paths,k.input_paths) && profile.issue_id===k.issue_id && profile.project_id===k.project_id);
  const original=Object.fromEntries(semantic.sourcePins.map(p=>[p.path,{sha256:p.sha256,bytes:p.bytes}]));
  const names=Object.keys(original).sort(),validContext=v=>exact(v,names) && Object.values(v).every(p=>exact(p,['sha256','bytes']) &&
    hex(p.sha256) && Number.isSafeInteger(p.bytes) && p.bytes>=0 && p.bytes<=1048576);
  check(names.length===18 && validContext(context) && exact(x,['checkout','head','base','tree','branch','outputs','context']) &&
    validContext(x.context) && x.base===source.head && ['head','base','tree','outputs'].every(k=>same(x[k],b[k])) &&
    x.branch===b.head_branch && x.checkout===review.source.root &&
    same(Object.keys(x.outputs).sort(),selected.scope) && Object.entries(x.outputs).every(([p,h])=>x.context[p].sha256===h));
  check(names.filter(p=>!selected.scope.includes(p)).every(p=>same(context[p],original[p]) && same(x.context[p],context[p])) &&
    exact(validation,['operation_key','receipt']) && validation.operation_key===b.validation_operation_key &&
    review.origin==='native-readonly-review-v1' && review.verdict==='accept' && same(review.findings,[]) &&
    same(review.receipt,s.review.evidence_source) && fingerprint(review.unit_binding)===s.native_runtime.unit_sha256 &&
    ['head','base','tree','branch','outputs'].every(k=>same(review.source[k],x[k])));
  const originalBinding=k.source_outcome.contract_alignment;
  const current={schema:{kind:descriptor.kind,version:descriptor.version,semantics:semantic.fieldContract},
    source:{repository:source.repository,head:source.head,tree:source.tree,branch:source.branch,acquisition:source.ref,context},
    scope_permissions:{project:k.project_id,team:k.source_outcome.team_id,rights:role.rights,allowed_files:role.allowed_files,scope:k.scope,inputs:k.input_paths,
      full_issue_contract:k.source_outcome.full_issue_contract},
    validation:{test_paths:profile.test_paths,declared_tests:profile.tap_tests,role_test_paths:role.test_paths,role_declared_tests:role.tap_tests},
    review_publication:{authority:descriptor,scope:'contract-review-only',candidate_review:'independent-exact-source-required'},
    outputs:{paths:profile.output_paths},recovery:{issue:i.identifier,issue_id:k.issue_id,qualification:d.qualification_sha256,
      qualification_refs:d.qualification_refs,rules:semantic.recovery}};
  let required=structuredClone(current);
  Object.assign(required.scope_permissions,{project:role.project_id,team:role.team_id,rights:'source-only-synthetic',
    allowed_files:selected.validation_scope,scope:selected.scope,inputs:selected.input_paths,full_issue_contract:false});
  required.validation={test_paths:selected.test_paths,declared_tests:selected.tap_tests,role_test_paths:selected.test_paths,role_declared_tests:selected.tap_tests};
  required.outputs={paths:selected.output_paths};
  function checkedProjection(phase,actual,required,after) {
    // A publication reader only accepts the unchanged, resolved single current
    // consumer. It cannot supply a resolution or invent a new semantic grant.
    check(same(actual,required));
    const id='web-material-'+phase,axes=['schema','source','scope_permissions','validation','review_publication','outputs','recovery'].sort();
    const request={version:1,kind:'consumed-contract-impact-v1',before_source:semantic.baseline.acceptedProduct,after_source:after,
      contracts:{'optional-ingredient-metadata':{before:descriptor.contract.sha256,after:descriptor.input_binding.sha256,axes}},
      records:[{id,issue:i.identifier,owner:'native-web-owner',kind:'current',phase,reference:descriptor.input_binding,
        consumes:{'optional-ingredient-metadata':descriptor.contract.sha256},current:structuredClone(actual),required:structuredClone(required)}]};
    const assessment={version:1,kind:'consumed-contract-impact-assessment-v1',request_sha256:fingerprint(request),
      rows:[{id,issue:i.identifier,owner:'native-web-owner',phase,reference:descriptor.input_binding,classification:'unaffected',
        changed_axes:axes,transformations:[],missing:[],immutable:false}]};
    const receipt={version:1,kind:'consumed-contract-alignment-v1',assessment_sha256:fingerprint(assessment),resolutions:{}};
    return {request,receipt,binding:{version:1,kind:'web-material-contract-alignment-v1',phase,
      request_sha256:fingerprint(request),assessment_sha256:fingerprint(assessment),receipt_sha256:fingerprint(receipt),
      selected:[id],records:{[id]:descriptor.input_binding.sha256}}};
  }
  const admission=checkedProjection('admission',current,required,source.head);
  check(same(originalBinding,admission.binding));
  const facts=Object.fromEntries(['head','base','tree','branch','outputs'].map(k=>[k,x[k]]));
  Object.assign(current.source,{candidate:facts,context:x.context});
  Object.assign(current.validation,{operation_key:validation.operation_key,receipt_sha256:fingerprint(validation.receipt)});
  Object.assign(current.review_publication,{verdict:review.verdict,finding_count:review.findings.length,findings_sha256:fingerprint(review.findings),receipt:review.receipt,
    policy:review.policy,admission:d.admission,original_alignment:admission.binding});
  current.outputs={paths:Object.keys(x.outputs).sort(),hashes:x.outputs};
  Object.assign(current.recovery,{status:validation.receipt.status,stopped:validation.receipt.child_tree_gone,
    reconcile_required:validation.receipt.reconcile_required,exit_code:validation.receipt.exit_code});
  required=structuredClone(current);Object.assign(required.review_publication,{verdict:'accept',finding_count:0,findings_sha256:fingerprint([])});
  Object.assign(required.recovery,{status:'succeeded',stopped:true,reconcile_required:false,exit_code:0});
  check(same(s.web_intake_contract_alignment,checkedProjection('publication',current,required,x.head)));
}

export function qualifyJavascriptPublication(c) {
  const p=qualifyNativePolicy(c),n=c.snapshot.native_runtime,b=c.binding,o=c.integration_admission.native_origin;
  check(o.profile==='delivery-javascript-focused');
  const supplied=qualifyJavascriptProfile(o.javascript_profile);
  if(Object.hasOwn(o,'web_intake')) {
    const v=qualifyWebIntakePublication(c,supplied,o.web_intake);
    check(v.issue_id===n.issue_id && v.project_id===n.project_id && same(Object.keys(b.outputs).sort(),[...v.output_paths].sort()));
    return v;
  }
  const matches=Object.values(p.javascript_validation?.contracts??{}).filter(v=>v.issue_id===n.issue_id && v.project_id===n.project_id);
  check(matches.length===1 && same(o.javascript_profile,matches[0]));
  const v=matches[0];
  check(v.source.repository===b.repository && v.source.head===b.base &&
    same(Object.keys(b.outputs).sort(),[...v.output_paths].sort()));
  return v;
}

export function qualifyNativePolicy(c) {
  const p=c.native_policy;
  const extra=['project_source','javascript_validation','web_intake'].filter(k=>Object.hasOwn(p??{},k));
  check(c.version===1 && exact(p,['version','kind','owner','project_ids','controller_runtime',
    'source_head','source_sha256','owner_python_sha256','profiles','automatic_integration_enabled',...extra]) && p.version===1 &&
    p.kind==='native-source-publication-policy-v1' && p.owner===c.logicalOwner && p.automatic_integration_enabled===true &&
    Array.isArray(p.project_ids) && p.project_ids.length>0 && p.project_ids.length<=2 &&
    new Set(p.project_ids).size===p.project_ids.length && p.project_ids.every(v=>
      ['ce60c1ab-a732-4a71-8471-14c9dc393886','ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0'].includes(v)) &&
    p.source_head===c.sourceHead && hex(p.owner_python_sha256) &&
    typeof p.controller_runtime==='string' && /^\/home\/user\/src\/offmenu\/\.delivery\/stokowski\/[a-zA-Z0-9_./-]+$/.test(p.controller_runtime) &&
    !p.controller_runtime.includes('//') && !p.controller_runtime.split('/').some(v=>v==='.'||v==='..') &&
    p.source_sha256 && Object.keys(p.source_sha256).length>0 && Object.keys(p.source_sha256).length<=128 &&
    Object.entries(p.source_sha256).every(([n,h])=>/^(?:tools\/delivery|src\/offmenu\/delivery)\/[a-zA-Z0-9_./-]+$/.test(n) &&
      !n.split('/').some(v=>v==='.'||v==='..') && hex(h)) &&
    p.profiles && Object.keys(p.profiles).length>0 && Object.keys(p.profiles).length<=3 &&
    Object.entries(p.profiles).every(([n,s])=>['enrichment-resilience-focused','delivery-unit-focused','delivery-javascript-focused'].includes(n) &&
      exact(s,['allowed_paths']) && Array.isArray(s.allowed_paths) && s.allowed_paths.length>0 && s.allowed_paths.length<=(n==='delivery-javascript-focused'?384:16) &&
      new Set(s.allowed_paths).size===s.allowed_paths.length && s.allowed_paths.every(v=>typeof v==='string' &&
        (n==='delivery-javascript-focused'||/^(?:(?:tools\/delivery|tests\/delivery|src\/offmenu\/delivery|tests\/web)\/[a-zA-Z0-9_.-]+|docs\/development\/project-aware-intake\.md)$/.test(v)) &&
        (n!=='delivery-unit-focused'||v.endsWith('.py')||v==='docs/development/project-aware-intake.md'))));
  const js=p.javascript_validation;
  check(Object.hasOwn(p.profiles,'delivery-javascript-focused')===['javascript_validation','web_intake'].some(k=>Object.hasOwn(p,k)));
  const outputs=new Set();
  if(js!==undefined) {
    check(exact(js,['version','contracts']) && js.version===1 && js.contracts && !Array.isArray(js.contracts) &&
      Object.keys(js.contracts).length>0 && Object.keys(js.contracts).length<=32);
    const ids=new Set();
    for(const [issue,value] of Object.entries(js.contracts)) {
      check(/^UIF-[1-9][0-9]*$/.test(issue));qualifyJavascriptProfile(value);
      check(p.project_ids.includes(value.project_id) && !ids.has(value.issue_id));ids.add(value.issue_id);
      value.output_paths.forEach(v=>outputs.add(v));
    }
  }
  if(Object.hasOwn(p,'web_intake')) {
    qualifyWebIntakePolicy(p.web_intake,p.source_sha256,p.project_ids);check(Object.hasOwn(p,'project_source'));
    Object.values(p.web_intake.roles).forEach(r=>r.allowed_files.forEach(x=>outputs.add(x)));
  }
  if(Object.hasOwn(p.profiles,'delivery-javascript-focused'))check(same(p.profiles['delivery-javascript-focused'].allowed_paths,
    [...outputs].sort((a,b)=>Buffer.compare(Buffer.from(a),Buffer.from(b)))));
  if(Object.hasOwn(p,'project_source')) {
    const s=p.project_source;
    check(exact(s,['repository','branch','origin','source_repository','seed','accepted_facts_path']) &&
      s.repository==='maldous/offmenu' && s.branch==='develop' && s.origin==='git@github.com:maldous/offmenu.git' &&
      s.source_repository==='/home/user/src/offmenu' &&
      s.accepted_facts_path==='/var/lib/offmenu-publisher/accepted-sources/latest.json' &&
      exact(s.seed,['head','tree']) && hex(s.seed.head,40) && hex(s.seed.tree,40));
  }
  return p;
}

/** Root-sealed permission and original review association, not future API facts. */
export function qualifyIntegrationAdmission(c) {
  if(!Object.hasOwn(c,'integration_admission')) return null;
  const a=c.integration_admission,p=qualifySourceProjection(c),n=c.snapshot.native_runtime;
  if (!p) return qualifyNativeSourceAdmission(c);
  check(p && exact(a,['version','kind','binding_sha256','unit_sha256','review_sha256',
    'permission_sha256','automatic_integration_enabled']) && a.version===1 &&
    a.kind==='native-reviewed-integration-v1' && a.binding_sha256===fingerprint(c.binding) &&
    a.unit_sha256===n.unit_sha256 && a.unit_sha256===p.unit_sha256 &&
    a.review_sha256===p.review_sha256 && a.review_sha256===c.snapshot.review.evidence_source?.sha256 &&
    hex(a.review_sha256) && hex(a.permission_sha256) &&
    a.automatic_integration_enabled===true && c.snapshot.review.independent===true &&
    c.snapshot.review.verdict==='accept' && same(c.snapshot.review.findings,[]) &&
    typeof c.snapshot.review.evidence_id==='string' && c.snapshot.review.evidence_id.length>0);
  return a;
}

function qualifyNativeSourceAdmission(c) {
  const b=c.binding,s=c.snapshot,a=c.integration_admission,n=s.native_runtime,o=a?.native_origin;
  const delegated=Object.hasOwn(c,'native_policy') && a?.permission_sha256===fingerprint(qualifyNativePolicy(c));
  const ref=r=>exact(r,['path','sha256']) && hex(r.sha256) && typeof r.path==='string' &&
    /^\/[a-zA-Z0-9_./-]{1,511}$/.test(r.path) && !r.path.includes('//') &&
    !r.path.split('/').some(v=>v==='.'||v==='..');
  check(c.version===1 && b.version===2 && !Object.hasOwn(b,'source_projection') &&
    exact(a,['version','kind','binding_sha256','unit_sha256','review_sha256',
      'permission_sha256','automatic_integration_enabled','native_origin']) && a.version===1 &&
    a.kind==='native-source-reviewed-integration-v1' && a.binding_sha256===fingerprint(b) &&
    hex(a.permission_sha256) && a.automatic_integration_enabled===true &&
    exact(n,['issue_id','project_id','owner','unit_sha256','packet_sha256','source']) &&
    n.owner===b.owner && n.issue_id===b.issue_id && (!b.project_id || n.project_id===b.project_id) &&
    [n.issue_id,n.project_id].every(v=>typeof v==='string' &&
      /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(v)) &&
    hex(n.unit_sha256) && hex(n.packet_sha256) && a.unit_sha256===n.unit_sha256 &&
    same(n.source,{repository:b.repository,branch:b.head_branch,base:b.base,head:b.head,
      tree:b.tree,target:'develop',policy_sha256:n.source?.policy_sha256}) && hex(n.source.policy_sha256) &&
    exact(o,['version','kind','profile','source_sha256','packet_sha256','validation_operation_key',
      'outputs','native_receipt','validation_receipt',...(o?.profile==='delivery-javascript-focused'?['javascript_profile',...(Object.hasOwn(o,'web_intake')?['web_intake']:[])]:[])]) && o.version===1 && o.kind==='native-v1' &&
    (o.profile==='enrichment-resilience-focused' || (delegated && c.native_policy.profiles[o.profile])) && o.source_sha256===fingerprint(n.source) &&
    o.packet_sha256===n.packet_sha256 && o.validation_operation_key===b.validation_operation_key &&
    same(o.outputs,b.outputs) && Object.keys(b.outputs).length>0 &&
    Object.entries(b.outputs).every(([p,h])=>pathOK(p) && hex(h) &&
      (delegated ?
        c.native_policy.project_ids.includes(n.project_id) && a.permission_sha256===fingerprint(c.native_policy) &&
        c.native_policy.profiles[o.profile]?.allowed_paths.includes(p) :
        !['docs/development/','tools/delivery/','tests/delivery/','src/offmenu/delivery/'].some(v=>p.startsWith(v)))) &&
    ref(o.native_receipt) && ref(o.validation_receipt) &&
    same(o.native_receipt,s.native_receipt_source) && same(o.validation_receipt,s.validation_receipt_source) &&
    same(s.validation,{operation_key:b.validation_operation_key,status:'succeeded',head:b.head,base:b.base,
      outputs:b.outputs,capacity_policy_sha256:b.capacity_policy_sha256,child_tree_gone:true,reconcile_required:false}) &&
    s.publisher_owner===b.owner && s.source_tree===b.tree && s.source_clean===true &&
    s.policy_sha256===b.policy_sha256 && s.capacity_policy_sha256===b.capacity_policy_sha256 &&
    s.publication_triggers_actions===false && !s.cancel_requested && same(s.unresolved_findings,[]) &&
    s.review.head===b.head && s.review.base===b.base && same(s.review.outputs,b.outputs) &&
    s.review.independent===true && s.review.verdict==='accept' && same(s.review.findings,[]) &&
    typeof s.review.evidence_id==='string' && s.review.evidence_id.length>0 &&
    typeof s.review.reviewer==='string' && s.review.reviewer.length>0 &&
    s.review.author===b.owner && s.review.reviewer!==s.review.author &&
    ['model','provider','requested_model','requested_provider'].every(k=>
      typeof s.review[k]==='string' && s.review[k].length>0) &&
    ((s.review.resolution_status==='unknown' && s.review.resolved_model===null) ||
      (s.review.resolution_status==='observed' && typeof s.review.resolved_model==='string' && s.review.resolved_model.length>0)) &&
    ref(s.review.evidence_source) && a.review_sha256===s.review.evidence_source.sha256 &&
    s.review.evidence_sha256===fingerprint(Object.fromEntries(Object.entries(s.review).filter(([k])=>k!=='evidence_sha256'))));
  if(o.profile==='delivery-javascript-focused')qualifyJavascriptPublication(c);
  return a;
}

export function qualifyNativeContinuation(c) {
  if(!Object.hasOwn(c,'nativeContinuation')) return null;
  const a=c.nativeContinuation,n=c.snapshot.native_runtime;
  // Completed epochs and original receipt custody remain owner/helper checks.
  const origin=qualifySourceProjection(c) || qualifyIntegrationAdmission(c);
  check(origin && exact(a,['version','operation_id','unit_sha256','packet_sha256',
    'claim_sha256','previous_selection_sha256','previous_capability','previous_record_sha256','receipts']) &&
    a.version===1 && a.operation_id===fingerprint(c.binding) && a.unit_sha256===n.unit_sha256 &&
    a.packet_sha256===n.packet_sha256 && hex(a.packet_sha256) &&
    [a.claim_sha256,a.previous_selection_sha256,a.previous_record_sha256].every(v=>hex(v)) &&
    exact(a.previous_capability,['version','closure_sha256','host_confirmation_sha256']) &&
    a.previous_capability.version===1 && hex(a.previous_capability.closure_sha256) &&
    hex(a.previous_capability.host_confirmation_sha256) && Array.isArray(a.receipts) &&
    a.receipts.length>0 && a.receipts.length<=128 &&
    a.receipts.every(r=>exact(r,['invocation_id','closure_sha256','receipt_sha256']) &&
      /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(r.invocation_id) &&
      hex(r.closure_sha256) && hex(r.receipt_sha256)) &&
    new Set(a.receipts.map(r=>r.invocation_id)).size===a.receipts.length);
  return a;
}

function qualifyFreshIntegrationFacts(c,facts) {
  const b=c.binding;
  check(exact(facts,['head','base','reviews','findings','qualification']) &&
    facts.head===b.head && facts.base===b.base &&
    facts.qualification==='facts-only-requires-independent-owner-review-and-thread-resolution' &&
    Array.isArray(facts.findings) && facts.findings.length===0 && Array.isArray(facts.reviews) &&
    facts.reviews.every(r=>exact(r,['id','reviewer_id','state','head']) && positive(r.id) &&
      positive(r.reviewer_id) && r.head===b.head && ['APPROVED','COMMENTED','DISMISSED'].includes(r.state)));
}

/** Optional sealed association: original reviewed commit, distinct API target.
 * Git/Journal/unit proof qualification remains with the authenticated owner.
 * This never relabels the original validation or manufactures a new candidate.
 */
export function qualifySourceProjection(c) {
  const b=c.binding;
  if(!Object.hasOwn(b,'source_projection')) return null;
  const p=b.source_projection,s=p?.source,t=p?.target,n=c.snapshot.native_runtime;
  check(c.version===1 && exact(p,['version','profile','source','target','merge_tree','outputs',
    'unit_sha256','operation_key','receipt','review_sha256']) && p.version===1 &&
    p.profile==='identity-client-focused' && exact(s,['head','base','tree','branch']) &&
    exact(t,['base','tree']) && [s.head,s.base,s.tree,t.base,t.tree,p.merge_tree].every(v=>hex(v,40)) &&
    s.head===b.head && s.tree===b.tree && s.branch===b.head_branch && t.base===b.base &&
    same(p.outputs,b.outputs) && p.outputs && Object.getPrototypeOf(p.outputs)===Object.prototype &&
    Object.entries(p.outputs).length>0 && Object.entries(p.outputs).every(([path,pin])=>
      pathOK(path) && hex(pin) && !['docs/development/','tools/delivery/','tests/delivery/',
        'src/offmenu/delivery/'].some(prefix=>path.startsWith(prefix))) &&
    hex(p.unit_sha256) && hex(p.review_sha256) &&
    hex(p.operation_key) && p.operation_key===b.validation_operation_key &&
    exact(p.receipt,['path','sha256']) && hex(p.receipt.sha256) &&
    typeof p.receipt.path==='string' && /^\/[a-zA-Z0-9_./-]{1,511}$/.test(p.receipt.path) &&
    !p.receipt.path.includes('//') && !p.receipt.path.split('/').some(v=>v==='.'||v==='..') &&
    n?.unit_sha256===p.unit_sha256 && n.source?.base===s.base &&
    n.source?.head===s.head && n.source?.tree===s.tree && n.source?.branch===s.branch &&
    c.snapshot.source_tree===s.tree &&
    c.snapshot.validation?.head===s.head && c.snapshot.validation?.base===s.base &&
    c.snapshot.validation?.operation_key===p.operation_key &&
    same(c.snapshot.validation?.outputs,p.outputs) &&
    c.snapshot.review?.head===s.head && c.snapshot.review?.base===s.base &&
    c.snapshot.review?.independent===true && c.snapshot.review?.verdict==='accept' &&
    same(c.snapshot.review?.findings,[]));
  return p;
}
export function loadProtectedConfig({io=fs,identity={uid:process.getuid(),euid:process.geteuid(),
  gid:process.getgid(),egid:process.getegid()}}={}) {
  check(![0,1000].includes(identity.uid) && identity.uid===identity.euid);
  const c=validateConfig(JSON.parse(protectedRead(CONFIG,{io}).toString('utf8')),identity);
  const d=io.lstatSync('/etc/offmenu-publisher');
  check(d.isDirectory() && d.uid===0 && d.gid===c.publisherGid && (d.mode&0o7777)===0o750);
  const s=io.lstatSync(CONFIG);check(s.gid===c.publisherGid);
  return c;
}
export function loadProtectedKey(c,{io=fs}={}) {
  // Fixed path only. Tests never call the real filesystem at this path.
  const d=io.lstatSync('/etc/offmenu-publisher');
  check(d.isDirectory() && d.uid===0 && d.gid===c.publisherGid && (d.mode&0o7777)===0o750);
  return protectedRead(KEY,{gid:c.publisherGid,io,max:65536});
}

function nativeStateRead(c,name,{io=fs,key=fingerprint(c.binding)}={}) {
  check(hex(key) && ['native-config.json','native-objects.json'].includes(name));
  for(let parent=dirname(CLAIM);;parent=dirname(parent)) {
    const st=io.lstatSync(parent);check(st.isDirectory() && st.uid===0 && (st.mode&0o022)===0);
    if(parent==='/') break;
  }
  const directory=`${CLAIM}/transaction-${key}`,path=`${directory}/${name}`;
  for(const part of [CLAIM,directory]) {
    const s=io.lstatSync(part);check(io.realpathSync(part)===part && s.isDirectory() &&
      s.uid===c.publisherUid && s.gid===c.publisherGid && (s.mode&0o7777)===0o700);
  }
  const s=io.lstatSync(path);check(io.realpathSync(path)===path && s.isFile() && s.nlink===1 &&
    s.uid===c.publisherUid && s.gid===c.publisherGid && (s.mode&0o7777)===0o600 && s.size>0 && s.size<=LIMIT);
  const fd=io.openSync(path,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
  try {
    const after=io.fstatSync(fd);check(after.ino===s.ino && after.dev===s.dev && after.size===s.size &&
      after.uid===s.uid && after.gid===s.gid && after.mode===s.mode && after.nlink===1);
    const raw=io.readFileSync(fd);check(raw.length===s.size);return JSON.parse(raw.toString('utf8'));
  } finally {io.closeSync(fd);}
}

export function selectNativeConfig(base,request,{readAdmission}={}) {
  if(request.operation_id===fingerprint(base.binding)) return base;
  const policy=qualifyNativePolicy(base);check(hex(request.operation_id));
  const value=readAdmission ? readAdmission(request.operation_id) :
    nativeStateRead(base,'native-config.json',{key:request.operation_id});
  const names=Object.keys(base).filter(k=>k!=='nativeContinuation');
  check(exact(value,names));
  const mutable=['binding','snapshot','plan','workspace','integration_admission','nativeContinuation'];
  check(Object.entries(base).every(([k,v])=>mutable.includes(k)||same(value[k],v)) &&
    fingerprint(value.binding)===request.operation_id && value.workspace===`${CLAIM}/transaction-${request.operation_id}` &&
    policy.project_ids.includes(value.snapshot.native_runtime.project_id) &&
    value.integration_admission.permission_sha256===fingerprint(policy));
  validateConfig(value,{uid:base.publisherUid,euid:base.publisherUid,gid:base.publisherGid,egid:base.publisherGid});
  qualifyNativeRequest(value,request);
  return value;
}

export async function qualifyPreparedObjects(c,objects) {
  check(c.workspace===`${CLAIM}/transaction-${fingerprint(c.binding)}` && objects && typeof objects==='object');
  const readObject=async(type,key)=>{
    const o=objects[key];check(exact(o,['type','content']) && o.type===type && typeof o.content==='string');
    const raw=Buffer.from(o.content,'base64');check(raw.toString('base64')===o.content && raw.length<=LIMIT);
    return raw;
  };
  return qualifyCandidate(c,{branchHead:c.binding.head,readObject,readChangedFile:async path=>{
    check(Object.hasOwn(c.binding.outputs,path));
    for(const [key,o] of Object.entries(objects)) if(o.type==='blob') {
      const raw=await readObject('blob',key);if(hash(raw)===c.binding.outputs[path]) return raw;
    }
    fail();
  }});
}

function pathOK(path) {
  return typeof path==='string' && path.length<=512 && /^[a-zA-Z0-9_.@+/-]+$/.test(path) &&
    !path.startsWith('/') && !path.split('/').some(p=>!p || p==='.' || p==='..' || p==='.git') &&
    !path.startsWith('.github/workflows/');
}
function parseTree(raw) {
  const entries=[];
  for(let i=0;i<raw.length;) {
    const space=raw.indexOf(32,i), nul=raw.indexOf(0,space+1);
    check(space>i && nul>space && nul+21<=raw.length);
    const mode=raw.subarray(i,space).toString(), nameBytes=raw.subarray(space+1,nul);
    const name=nameBytes.toString('utf8');
    check(Buffer.from(name).equals(nameBytes) && pathOK(name) && !name.includes('/') &&
      ['100644','100755','40000'].includes(mode));
    entries.push({path:name,mode:mode==='40000'?'040000':mode,type:mode==='40000'?'tree':'blob',
      sha:raw.subarray(nul+1,nul+21).toString('hex')});i=nul+21;
  }
  check(new Set(entries.map(e=>e.path)).size===entries.length);
  return entries;
}
function parseCommit(raw) {
  const text=raw.toString('utf8');check(Buffer.from(text).equals(raw));
  const split=text.indexOf('\n\n');check(split>0);
  const headers=text.slice(0,split).split('\n');
  check(headers.length===4 && /^tree [0-9a-f]{40}$/.test(headers[0]) &&
    /^parent [0-9a-f]{40}$/.test(headers[1])); // signed/merge/encoding/extension headers held
  function identity(line,role) {
    const m=new RegExp(`^${role} ([^<>\\n]+) <([^<>\\s]+)> ([0-9]+) ([+-])([0-9]{2})([0-9]{2})$`).exec(line);
    check(m);const epoch=Number(m[3]), minutes=Number(m[5])*60+Number(m[6]);
    check(Number.isSafeInteger(epoch) && minutes<=14*60 && Number(m[6])<60);
    const date=new Date((epoch+(m[4]==='+'?1:-1)*minutes*60)*1000).toISOString().slice(0,19)+m[4]+m[5]+':'+m[6];
    return {name:m[1],email:m[2],date};
  }
  const message=text.slice(split+2);check(message && message.endsWith('\n'));
  return {message,tree:headers[0].slice(5),parents:[headers[1].slice(7)],
    author:identity(headers[2],'author'),committer:identity(headers[3],'committer')};
}
const objectOperation=(kind,expected,body)=>({kind,method:'POST',path:`${ROOT}/git/${{blob:'blobs',tree:'trees',commit:'commits'}[kind]}`,
  body,readPath:`${ROOT}/git/${{blob:'blobs',tree:'trees',commit:'commits'}[kind]}/${expected}`,expected});

/** Read only Git object qualification; never executes candidate code/hooks/filter.
 * Inject readObject/readChangedFile only in trusted tests. Production uses fixed
 * cat-file types+SHAs, no arbitrary revision, command, executable or shell.
 */
export async function qualifyCandidate(c,{readObject,readChangedFile,branchHead}) {
  const b=c.binding;
  const projection=qualifySourceProjection(c),sourceBase=projection?.source.base ?? b.base;
  check(branchHead===b.head && exact(c.plan,['operations','changedFiles']) &&
    Array.isArray(c.plan.operations) && c.plan.operations.length<=128);
  const object=async(type,id)=>{
    check(['commit','tree','blob'].includes(type)&&hex(id,40));
    const raw=await readObject(type,id);check(Buffer.isBuffer(raw)&&raw.length<=LIMIT&&objectHash(type,raw)===id);return raw;
  };
  const commit=parseCommit(await object('commit',b.head));
  check(commit.tree===b.tree && same(commit.parents,[sourceBase]));
  // Base headers can be signed/merge commits; only its immutable tree is needed.
  const baseRaw=await object('commit',sourceBase);
  const baseTree=/^tree ([0-9a-f]{40})\n/.exec(baseRaw.toString('utf8'))?.[1];check(baseTree);
  if(projection) {
    const target=await object('commit',b.base);
    check(/^tree ([0-9a-f]{40})\n/.exec(target.toString('utf8'))?.[1]===projection.target.tree);
  }
  const operations=[],changedFiles={},seen=new Set();
  const add=operation=>{if(!seen.has(operation.expected)){seen.add(operation.expected);operations.push(operation);}};
  async function trees(head,base,prefix='',depth=0) {
    check(depth<32);if(head===base) return;
    const entries=parseTree(await object('tree',head));
    const previous=base ? parseTree(await object('tree',base)) : [];
    const old=new Map(previous.map(e=>[e.path,e]));
    // Deletions and mode/type changes have no regular changed-file bytes: hold.
    check(previous.every(e=>entries.some(n=>n.path===e.path && n.mode===e.mode && n.type===e.type)));
    for(const entry of entries) {
      const prior=old.get(entry.path);if(prior?.sha===entry.sha) continue;
      const path=prefix+entry.path;check(pathOK(path));
      if(entry.type==='tree') await trees(entry.sha,prior?.sha,path+'/',depth+1);
      else {
        const raw=await object('blob',entry.sha),local=await readChangedFile(path);
        check(Buffer.isBuffer(local) && local.equals(raw));changedFiles[path]=hash(raw);
        add(objectOperation('blob',entry.sha,{content:raw.toString('base64'),encoding:'base64'}));
      }
    }
    add(objectOperation('tree',head,{tree:entries}));
  }
  await trees(commit.tree,baseTree);
  check(Object.keys(changedFiles).length>0 && same(changedFiles,c.plan.changedFiles) &&
    Object.entries(b.outputs).every(([p,h])=>changedFiles[p]===h) &&
    (!projection || same(changedFiles,b.outputs)));
  operations.push(objectOperation('commit',b.head,commit));
  const tail=c.plan.operations.slice(operations.length);
  check(tail.length>=2 && tail.length<=3 && tail[0].kind==='ref' && tail[1].kind==='create-pr' &&
    (tail.length===2 || (tail[2].kind==='update-pr' &&
      tail[2].path===`${ROOT}/pulls/{canonical}` && tail[2].readPath===tail[2].path)));
  // Full exact operation validation also runs in the API adapter before the key.
  check(same(operations,c.plan.operations.slice(0,operations.length)) &&
    c.binding.publication.plan_sha256===fingerprint(c.plan));
  bytesJSON(c.plan);
  return c.plan;
}

function canonicalObject(operation,result) {
  if(!result || result.sha!==operation.expected) return false;
  if(operation.kind==='blob') {
    if(result.encoding!=='base64' || typeof result.content!=='string') return false;
    const raw=Buffer.from(result.content.replace(/\n/g,''),'base64');
    return objectHash('blob',raw)===operation.expected && raw.toString('base64')===operation.body.content;
  }
  if(operation.kind==='tree') {
    if(result.truncated!==false || !Array.isArray(result.tree)) return false;
    return same(result.tree.map(e=>({path:e.path,mode:e.mode,type:e.type,sha:e.sha})),operation.body.tree);
  }
  // Verify exact author/committer identity and raw-object SHA returned by GitHub.
  return result.tree?.sha===operation.body.tree &&
    same(result.parents?.map(p=>p.sha),operation.body.parents) && typeof result.message==='string' &&
    result.message.replace(/\n?$/, '\n')===operation.body.message.replace(/\n?$/, '\n') &&
    ['author','committer'].every(role=>result[role]?.name===operation.body[role].name &&
      result[role]?.email===operation.body[role].email &&
      Date.parse(result[role]?.date)===Date.parse(operation.body[role].date));
}
export function canonicalPublication(operation,result,binding,number) {
  if(['blob','tree','commit'].includes(operation.kind)) return canonicalObject(operation,result);
  if(operation.kind==='ref') return result?.ref===`refs/heads/${binding.head_branch}` &&
    result.object?.type==='commit' && result.object.sha===binding.head;
  const list=operation.kind==='create-pr'?result:[result];
  if(!Array.isArray(list)||list.length!==1) return false;
  const p=list[0];
  return positive(p?.number) && (number===null || number===undefined || p.number===number) &&
    p.base?.repo?.id===1416253963 && p.base.repo.full_name==='maldous/offmenu' &&
    p.head?.repo?.id===1416253963 && p.head.repo.full_name==='maldous/offmenu' &&
    p.base.ref==='develop' && p.base.sha===binding.base && p.head.ref===binding.head_branch &&
    p.head.sha===binding.head && p.title===operation.body.title && p.body===operation.body.body &&
    p.state==='open' && p.draft===false && p.merged_at===null;
}

/** Execute at most one typed mutation per invocation. Unknown effects are GET
 * only on every restart. Root can invoke again after canonical verification.
 * `controller` is the fixed Python bridge in normal use, never a JSON callback.
 */
export async function publicationStep({config:c,controller,adapterFactory,qualify,readOnly=false}) {
  await qualify();
  let state=await controller(readOnly?'observe':'prepare');
  const pub=state.publication;check(pub && pub.next<c.plan.operations.length);
  if(readOnly && pub.effect==='ready') return {status:state.status};
  let operation=structuredClone(c.plan.operations[pub.next]); const index=pub.next;
  if(operation.kind==='update-pr') {
    check(positive(pub.pr_number) && operation.path===`${ROOT}/pulls/{canonical}` &&
      operation.readPath===operation.path);
    operation.path=operation.readPath=`${ROOT}/pulls/${pub.pr_number}`;
  }
  check(operation.kind!=='update-pr' || positive(pub.pr_number));
  // The admitted metadata template acquires its exact URL only from the frozen PR.
  const adapter=await adapterFactory({operation,index,number:pub.pr_number});
  let result=await adapter.readPublication(0);
  if(canonicalPublication(operation,result,c.binding,pub.pr_number)) {
    if(pub.effect==='ready') state=await controller('intent',{index,action:operation});
  } else {
    if(readOnly || pub.effect!=='ready') return {status:'publication-reconciliation-required'};
    // Immutable objects and create-ref/PR can proceed only on authoritative
    // absence. Ref updates require exactly the admitted old commit; no force.
    if(operation.kind==='ref' && operation.expected!==null) {
      check(result?.ref===`refs/heads/${c.binding.head_branch}` && result.object?.type==='commit' &&
        result.object.sha===operation.expected);
    } else if(operation.kind==='create-pr') check(Array.isArray(result)&&result.length===0);
    else if(operation.kind==='update-pr') {
      check(result?.number===pub.pr_number && result.head?.sha===c.binding.head &&
        result.base?.sha===c.binding.base && result.base?.ref==='develop' &&
        result.head?.ref===c.binding.head_branch && result.head?.repo?.id===1416253963 &&
        result.base?.repo?.id===1416253963 && result.state==='open' && result.draft===false);
    } else check(result===null);
    state=await controller('intent',{index,action:operation});
    // Durable consume happens in adapter authorizeIntent immediately before HTTP.
    await adapter.mutatePublication(0);
    result=await adapter.readPublication(0);
    if(!canonicalPublication(operation,result,c.binding,pub.pr_number))
      return {status:'publication-reconciliation-required'};
  }
  if(operation.kind==='create-pr') await controller('freeze-pr',{index,action:operation,number:result[0].number});
  state=await controller('reconcile',{index,action:operation,canonical:fingerprint(operation),
    final:index===c.plan.operations.length-1});
  return {status:state.status};
}

/** Post-publication uses the existing gateway and original Controller merge flow.
 * The tracker writer remains separate; this helper never supplies Linear auth.
 * Root-admitted exact review facts must still match fresh canonical API facts.
 */
export async function integrationStep({config:c,controller,adapterFactory,advanceIntegration,readOnly=false}) {
  const admission=qualifyIntegrationAdmission(c);
  const state=await controller(readOnly?'observe':'status');
  const number=state.publication?.pr_number;
  check(state.publication?.effect==='verified' && positive(number));
  const b=c.binding;
  const action={kind:'merge-pr',repository:b.repository,pr_number:number,
    expected_head_sha:b.head,expected_head_branch:b.head_branch,expected_base_sha:b.base,
    merge_method:'merge',bypass_protection:false,
    operation_key:fingerprint({binding:fingerprint(b),action:'merge'})};
  const github=await adapterFactory({
    config:{appId:c.appId,installationId:c.installationId,repositoryId:c.repositoryId,publisherUid:c.publisherUid},
    binding:{repository:b.repository,prNumber:number,headSha:b.head,baseSha:b.base,
      headBranch:b.head_branch,intentSha256:fingerprint(action)},
    authorizeIntent:async intent=>(await controller('consume',{intent})).authorized===true});
  async function observe() {
    const p=await github.getPullRequest(b.repository,number);
    const snapshot={...structuredClone(c.snapshot),observed_at:Date.now()/1000,
      github:{repository:b.repository,number,merged:p.merged,state:p.merged?'closed':'open',
        head:p.head_sha,base:p.base_sha,head_branch:p.head,base_branch:p.base,
        draft:p.draft,mergeable:p.mergeable}};
    // No whole-issue completion is synthesized by this GitHub-only helper.
    delete snapshot.linear;delete snapshot.full_issue_acceptance;
    if(p.merged) {
      check(hex(p.merge_commit_sha,40));
      const facts=await github.readCanonicalFacts(p.merge_commit_sha);
      snapshot.github.merge_commit_sha=p.merge_commit_sha;
      snapshot.merge_commit=facts.merge_commit;
      snapshot.develop_contains_merge=facts.develop_contains_merge;
    } else {
      const facts=await github.readExactHeadReviewFacts();
      if(admission) {
        qualifyFreshIntegrationFacts(c,facts);
        snapshot.github_review_facts=structuredClone(facts);
        snapshot.github_review_facts_sha256=fingerprint(facts);
        snapshot.integration_admission_sha256=fingerprint(admission);
        snapshot.automatic_integration_enabled=admission.automatic_integration_enabled;
      } else {
        check(hex(c.snapshot.github_review_facts_sha256) &&
          fingerprint(facts)===c.snapshot.github_review_facts_sha256);
      }
    }
    return snapshot;
  }
  if(readOnly) return await controller('step',{observation:await observe()});
  const result=await advanceIntegration({
    controller:{step:observation=>controller('step',{observation}),
      outcome:(kind,outcome)=>controller('outcome',{kind,outcome})},github,observe,
    linear:{completeIssue:async()=>fail()}});
  return {status:result.status};
}

/** Existing fixed credential invocation, separately admitted frozen release. */
export async function releaseStep({config:c,controller,adapterFactory,advanceRelease,readOnly=false}) {
  check(c.version===2 && c.binding.version===3);
  const b=c.binding,s=b.candidate.source;
  // Python constructor validates candidate/policy and immutable authority before auth.
  await controller(readOnly?'observe':'status');
  const github=await adapterFactory({
    config:{appId:c.appId,installationId:c.installationId,repositoryId:c.repositoryId,publisherUid:c.publisherUid},
    binding:{repository:b.repository,prNumber:b.pr_number,headSha:s.head,baseSha:b.main_base,
      headBranch:`release/candidate-${fingerprint(b.candidate)}`,intentSha256:fingerprint(b.authority)},
    release:{candidateSha256:fingerprint(b.candidate),authoritySha256:fingerprint(b.authority),tag:b.tag},
    authorizeIntent:async intent=>(await controller('consume',{intent})).authorized===true});
  async function observe() {
    const p=await github.getPullRequest(b.repository,b.pr_number);
    const observation={...structuredClone(c.snapshot),observed_at:Date.now()/1000,
      github:{repository:b.repository,number:b.pr_number,merged:p.merged,state:p.merged?'closed':'open',
        head:p.head_sha,base:p.base_sha,head_branch:p.head,base_branch:p.base,
        draft:p.draft,mergeable:p.mergeable},tag:await github.readReleaseTag()};
    if(p.merged) {
      const facts=await github.readCanonicalFacts(p.merge_commit_sha);
      observation.github.merge_commit_sha=p.merge_commit_sha;
      observation.merge_commit=facts.merge_commit;
      observation.main_contains_merge=facts.main_contains_merge;
    } else {
      const facts=await github.readExactHeadReviewFacts();
      check(hex(c.snapshot.github_review_facts_sha256) &&
        fingerprint(facts)===c.snapshot.github_review_facts_sha256);
    }
    return observation;
  }
  if(readOnly) return await controller('step',{observation:await observe()});
  return await advanceRelease({controller:{step:observation=>controller('step',{observation})},github,observe});
}

const nativeKeys=['version','mode','operation_id','issue_id','project_id','owner',
  'unit_sha256','packet_sha256','source_sha256'];
export function parseNativeRequest(raw) {
  check(typeof raw==='string' && Buffer.byteLength(raw)<=16384);
  // Requests are flat JSON scalars. Decode every lexical key before checking
  // duplicates, including escaped spellings; no last-key-wins authority.
  const keys=[...raw.matchAll(/("(?:[^"\\]|\\.)*")\s*:/g)].map(m=>JSON.parse(m[1]));
  check(keys.length===nativeKeys.length && new Set(keys).size===keys.length);
  const request=JSON.parse(raw);reviewWireBytes(request);
  check(exact(request,nativeKeys) && request.version===1 && ['observe','step','publish'].includes(request.mode));
  return request;
}
export function qualifyNativeRequest(c,request) {
  reviewWireBytes(request);check(exact(request,nativeKeys) && request.version===1 &&
    ['observe','step','publish'].includes(request.mode));
  const n=c.snapshot.native_runtime,b=c.binding,s=n?.source;
  const projection=qualifySourceProjection(c);
  if(request.mode==='publish') check(qualifyIntegrationAdmission(c)?.kind==='native-source-reviewed-integration-v1');
  check(exact(n,['issue_id','project_id','owner','unit_sha256','packet_sha256','source']) &&
    hex(n.unit_sha256) && hex(n.packet_sha256) &&
    n.owner===c.logicalOwner && n.owner===b.owner && n.issue_id===b.issue_id &&
    (!b.project_id || n.project_id===b.project_id) &&
    [n.issue_id,n.project_id].every(v=>typeof v==='string' &&
      /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(v)) &&
    s && s.repository===b.repository &&
    (c.version===2 ? same(s,b.candidate.source) && s.branch==='develop' && s.target==='main' :
      s.branch===b.head_branch && s.base===(projection?.source.base ?? b.base) &&
      s.head===b.head && s.tree===b.tree && s.target==='develop'));
  const identity={operation_id:fingerprint(b),issue_id:n.issue_id,project_id:n.project_id,owner:n.owner,
    unit_sha256:n.unit_sha256,packet_sha256:n.packet_sha256,source_sha256:fingerprint(s)};
  check(Object.entries(identity).every(([key,value])=>request[key]===value));
  return {...identity,phase:c.version===2?'release':'integration'};
}
export function nativeJournalStatus(view,release=false,native=false) {
  check(exact(view,['state','claim_current','claim_available']) &&
    typeof view.claim_current==='boolean' && typeof view.claim_available==='boolean');
  const s=view.state;check(s && typeof s.status==='string');
  if(!view.claim_available || ['authority-refused','quarantined','disabled','cancelled','stale-candidate'].includes(s.status)) return 'denied';
  if(['repair-required','metadata-repair-required','release-readback-mismatch','immutable-tag-conflict'].includes(s.status)) return 'failed';
  if(release) {
    if(s.status==='release-verified' && s.release_effect==='verified' && s.tag_effect==='verified') return 'verified';
    if(s.tag_effect==='unknown' || s.release_effect==='unknown') return 'unknown';
    if(s.tag_effect==='pending') return s.action?.kind==='create-release-tag' &&
      same(s.action,s.tag_intent)?'ready':'pending';
    if(s.release_effect==='pending') return 'pending';
  } else {
    if(s.status==='merge-verified' && s.merge_effect==='verified') return 'verified';
    if(s.merge_effect==='unknown' || s.publication?.effect==='unknown') return 'unknown';
    if(s.merge_effect==='pending') return s.helper_consumed?'unknown':
      native && s.status==='merge-intent' && s.publication?.effect==='verified'?'ready':'pending';
    if(s.publication?.effect==='pending') return 'pending';
  }
  return ['prepared','publication-ready','publication-verified','release-tag-intent'].includes(s.status)?'ready':'pending';
}

/** Fixed installed entry, no packet-selected executable/config/key/callback.
 * Trusted injection below is only for in-process synthetic tests. Normal main
 * supplies the fixed Python bridge, Git reader and repository App adapter.
 */
export async function nativePublisherRequest({config:c,request,controller,adapterFactory,qualify}) {
  const identity=qualifyNativeRequest(c,request);
  const release=c.version===2;
  const native=c.integration_admission?.kind==='native-source-reviewed-integration-v1';
  const publicationOnly=request.mode==='publish';
  let view=await controller('observe');
  let status=nativeJournalStatus(view,release,native);
  const reconcile=request.mode==='observe' || status!=='ready';
  async function controlled(op,data) {
    if(op==='observe') return (await controller('observe')).state;
    if(!reconcile) return controller(op,data);
    check(view.claim_current && ['step','reconcile','freeze-pr'].includes(op));
    return controller('observe-'+op,data);
  }
  const factory=async options=>{
    const adapter=await adapterFactory({...options,...(reconcile?{authorizeIntent:async()=>false}:{})});
    if(!reconcile) return adapter;
    const refused=async()=>fail();
    return {...adapter,mergePullRequest:refused,createReleaseTag:refused,mutatePublication:refused};
  };
  const publicationFactory=({operation,number})=>factory({
    config:{appId:c.appId,installationId:c.installationId,repositoryId:c.repositoryId,publisherUid:c.publisherUid},
    binding:{repository:c.binding.repository,prNumber:number,headSha:c.binding.head,baseSha:c.binding.base,
      headBranch:c.binding.head_branch,intentSha256:fingerprint(operation)},publicationPlan:[operation],
    authorizeIntent:async intent=>(await controlled('consume',{intent})).authorized===true});
  if(!['denied','failed'].includes(status) && (!reconcile || view.claim_current)) {
    const {advanceIntegration,advanceRelease}=await import('./integration-gateway.mjs');
    if(release && (!reconcile || view.state.release_effect || view.state.tag_effect)) {
      if(!reconcile) await qualify();
      await releaseStep({config:c,controller:controlled,adapterFactory:factory,advanceRelease,readOnly:reconcile});
    } else if(!release && view.state.publication?.effect==='verified' &&
        (!reconcile || view.state.merge_effect)) {
      if(!reconcile) await qualify();
      await integrationStep({config:c,controller:publicationOnly ?
        ((op,data)=>controlled(op==='step'?'observe-step':op,data)):controlled,
        adapterFactory:factory,advanceIntegration,readOnly:reconcile || publicationOnly});
    } else if(!release && (!reconcile || ['pending','unknown'].includes(view.state.publication?.effect))) {
      await publicationStep({config:c,controller:controlled,adapterFactory:publicationFactory,
        qualify:reconcile?async()=>{}:qualify,readOnly:reconcile});
    }
    view=await controller('observe');status=nativeJournalStatus(view,release,native);
  }
  // Process cleanup is intentionally absent: the caller must wait/reap the
  // fixed child and establish that fact independently of this JSON response.
  return {version:1,kind:'native-publisher-response-v1',request_sha256:fingerprint(request),...identity,status};
}
function readNativeStdin() {
  const chunks=[];let size=0;
  while(true) {
    const chunk=Buffer.alloc(4096),used=fs.readSync(0,chunk,0,chunk.length,null);
    if(!used) break;
    size+=used;check(size<=16384);chunks.push(chunk.subarray(0,used));
  }
  const bytes=Buffer.concat(chunks),raw=bytes.toString('utf8');check(Buffer.from(raw).equals(bytes));
  return parseNativeRequest(raw);
}

async function fixedGit(c,args) {
  const {stdout}=await promisify(execFile)('/usr/bin/git',[
    '--no-optional-locks','-c',`safe.directory=${c.workspace}`,'-c','core.hooksPath=/dev/null',
    '-c','core.fsmonitor=false','-C',c.workspace,...args],{
    env:{PATH:'/usr/bin:/bin',LANG:'C.UTF-8',GIT_CONFIG_NOSYSTEM:'1',GIT_CONFIG_GLOBAL:'/dev/null',
      GIT_NO_REPLACE_OBJECTS:'1',GIT_TERMINAL_PROMPT:'0'},timeout:10000,maxBuffer:LIMIT,encoding:'buffer'});
  return stdout;
}
function checkedWorkspace(c) {
  check(fs.realpathSync(c.workspace)===c.workspace);
  for(let p=c.workspace;p!=='/';p=dirname(p)) check(fs.lstatSync(p).isDirectory()&&!fs.lstatSync(p).isSymbolicLink());
}
function checkedChangedFile(c,path) {
  check(pathOK(path));const full=join(c.workspace,path);check(fs.realpathSync(full)===full);
  const s=fs.lstatSync(full);check(s.isFile()&&s.nlink===1&&s.size<=LIMIT);
  const fd=fs.openSync(full,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
  try {const f=fs.fstatSync(fd);check(f.isFile()&&f.ino===s.ino&&f.dev===s.dev&&f.nlink===1&&f.size<=LIMIT);
    const b=fs.readFileSync(fd);check(b.length<=LIMIT);return b;} finally{fs.closeSync(fd);}
}
function installedTree(path,depth=0) {
  check(depth<24);const s=fs.lstatSync(path);
  check(s.uid===0 && (s.mode&0o022)===0 && !s.isSymbolicLink());
  if(s.isDirectory()) for(const name of fs.readdirSync(path)) installedTree(join(path,name),depth+1);
  else check(s.isFile()&&s.nlink===1);
}
async function fixedController(c,op,data={},native=false) {
  // Fixed program and isolated Python import path; no user site/cwd/environment.
  // Python's bridge independently reloads protected config and exact claim state.
  const code=`import sys; sys.path.insert(0, '${INSTALL}/src'); sys.path.insert(0, '${INSTALL}/tools/delivery'); from offmenu.delivery.integration import publisher_main; publisher_main()`;
  return await new Promise((resolve,reject)=>{
    const child=execFile(`${INSTALL}/venv/bin/python`,['-I','-B','-c',code],{
      cwd:INSTALL,env:{PATH:'/usr/bin:/bin',LANG:'C.UTF-8',LANGSMITH_TRACING:'false',LANGCHAIN_TRACING_V2:'false'},
      timeout:10000,maxBuffer:LIMIT,encoding:'utf8'},(error,stdout)=>{
      if(error) return reject(Error('publisher-held'));
      try {resolve(JSON.parse(stdout));}catch{reject(Error('publisher-held'));}
    });
    child.stdin.on('error',()=>{});child.stdin.end(bytesJSON({op,...data,...(native?{
      native_binding_sha256:fingerprint(c.binding),native_runtime_sha256:fingerprint(c.snapshot.native_runtime)}:{})}));
  });
}

export async function main() {
  const native=process.argv.length===3 && process.argv[2]==='--native-rpc';
  check((process.argv.length===2 || native) && fileURLToPath(import.meta.url)===`${INSTALL}/tools/delivery/github-app-publisher.mjs`);
  check(!process.env.NODE_OPTIONS && !process.env.NODE_PATH);
  process.umask(0o077);
  const request=native?readNativeStdin():null;
  const base=loadProtectedConfig();
  const c=native?selectNativeConfig(base,request):base;
  installedTree(INSTALL); // no writable code, Python packages, native extension or import path
  for(const [path,pin] of Object.entries(c.codePins))
    check(hash(protectedRead(`${INSTALL}/${path}`,{mode:0o444}))===pin);
  // Installed interpreter is canonical (no symlink interpreter selected by JSON).
  check(hash(protectedRead(`${INSTALL}/venv/bin/python`,{mode:0o555,max:32*LIMIT}))===c.pythonSha256);
  // Verify protected state custody before the Python bridge reads it.
  for(let path=dirname(CLAIM);;path=dirname(path)) {
    const s=fs.lstatSync(path);check(s.isDirectory()&&s.uid===0&&(s.mode&0o022)===0);
    if(path==='/') break;
  }
  for(const path of [CLAIM]) {
    check(fs.realpathSync(path)===path);const s=fs.lstatSync(path);
    check(s.isDirectory()&&s.uid===c.publisherUid&&s.gid===c.publisherGid&&(s.mode&0o7777)===0o700);
  }
  const {createRepositoryGitHubAppAdapter}=await import('./github-app-adapter.mjs');
  checkedWorkspace(c);
  if(native) {
    const qualify=async()=>{
      if(c!==base) return qualifyPreparedObjects(c,nativeStateRead(c,'native-objects.json'));
      if(c.version===2) {
        const source=c.binding.candidate.source;
        const raw=await fixedGit(c,['cat-file','commit',source.head]);
        check(objectHash('commit',raw)===source.head && raw.toString().startsWith(`tree ${source.tree}\n`));
        return;
      }
      return qualifyCandidate(c,{
        branchHead:(await fixedGit(c,['rev-parse','--verify',`refs/heads/${c.binding.head_branch}`])).toString().trim(),
        readObject:(type,id)=>fixedGit(c,['cat-file',type,id]),
        readChangedFile:async path=>checkedChangedFile(c,path)});
    };
    return nativePublisherRequest({config:c,request,controller:(op,data)=>fixedController(c,op,data,true),qualify,
      adapterFactory:options=>createRepositoryGitHubAppAdapter({...options,loadPrivateKey:async()=>loadProtectedKey(c)})});
  }
  if(c.version===2) {
    const s=c.binding.candidate.source;
    const raw=await fixedGit(c,['cat-file','commit',s.head]);
    check(objectHash('commit',raw)===s.head && raw.toString().startsWith(`tree ${s.tree}\n`));
    const {advanceRelease}=await import('./integration-gateway.mjs');
    return releaseStep({config:c,controller:(op,data)=>fixedController(c,op,data),
      adapterFactory:options=>createRepositoryGitHubAppAdapter({...options,
        loadPrivateKey:async()=>loadProtectedKey(c)}),advanceRelease});
  }
  const qualify=async()=>qualifyCandidate(c,{
    branchHead:(await fixedGit(c,['rev-parse','--verify',`refs/heads/${c.binding.head_branch}`])).toString().trim(),
    readObject:(type,id)=>fixedGit(c,['cat-file',type,id]),
    readChangedFile:async path=>checkedChangedFile(c,path)});
  // No request/operation, source, PR or key selectors are accepted on stdin/argv.
  await qualify();
  const state=await fixedController(c,'prepare');
  if(state.publication.effect==='verified') {
    const {advanceIntegration}=await import('./integration-gateway.mjs');
    return integrationStep({config:c,controller:(op,data)=>fixedController(c,op,data),
      adapterFactory:options=>createRepositoryGitHubAppAdapter({...options,
        loadPrivateKey:async()=>loadProtectedKey(c)}),advanceIntegration});
  }
  return publicationStep({config:c,controller:(op,data)=>fixedController(c,op,data),qualify,
    adapterFactory:async({operation,number})=>createRepositoryGitHubAppAdapter({
      config:{appId:c.appId,installationId:c.installationId,repositoryId:c.repositoryId,publisherUid:c.publisherUid},
      binding:{repository:c.binding.repository,prNumber:number,headSha:c.binding.head,baseSha:c.binding.base,
        headBranch:c.binding.head_branch,intentSha256:fingerprint(operation)},publicationPlan:[operation],
      loadPrivateKey:async()=>loadProtectedKey(c),
      authorizeIntent:async action=>(await fixedController(c,'consume',{intent:action})).authorized===true})});
}
if(process.argv[1] && fileURLToPath(import.meta.url)===process.argv[1]) {
  main().then(result=>process.stdout.write(JSON.stringify(result)+'\n')).catch(()=>{
    process.stderr.write('publisher-held\n');process.exitCode=1;
  });
}
