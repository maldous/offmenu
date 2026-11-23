import {strictJSON} from './source-barcode-api/strict-json.mjs';

// Deliberately unmounted. A pin and read callback are supplied by a separately
// qualified caller, never by an HTTP query, environment switch, or provider.
export const GOLD_NAME_SEARCH_PATH='/api/gold/v1/names';

const LANGUAGES=['en','fr'];
const MAX_MATCHES=24;
const MAX_RECORDS=10_000;
const MAX_MEMBER_BYTES=8*1024*1024;
const MAX_MANIFEST_BYTES=4096;
const SHA=/^[0-9a-f]{64}$/;
const ID=/^[A-Za-z0-9][A-Za-z0-9._:/#-]{0,191}$/;
const NON_TEXT=/[\p{Cc}\p{Cs}\p{Bidi_Control}]/u;
const readers=new WeakSet();

function exactObject(value,keys) {
 if(!value||typeof value!=='object'||Array.isArray(value))return false;
 const prototype=Object.getPrototypeOf(value);
 return (prototype===Object.prototype||prototype===null)
  && Object.keys(value).length===keys.length
  && keys.every(key=>Object.hasOwn(value,key));
}

function ownData(value,keys) {
 try {
  if(!exactObject(value,keys)||Reflect.ownKeys(value).length!==keys.length)return null;
  const descriptors=Object.getOwnPropertyDescriptors(value);
  if(keys.some(key=>!descriptors[key].enumerable||!Object.hasOwn(descriptors[key],'value')))return null;
  return Object.fromEntries(keys.map(key=>[key,descriptors[key].value]));
 } catch {
  return null;
 }
}

const validId=value=>typeof value==='string'&&ID.test(value);
const validSha=value=>typeof value==='string'&&SHA.test(value);
const text=(value,max)=>typeof value==='string'&&value.length>0&&value.length<=max
 && value===value.trim()&&!NON_TEXT.test(value);
const ordered=(a,b)=>a===b?0:a<b?-1:1;
const fold=value=>value.normalize('NFC').trim().replace(/\s+/gu,' ').toLowerCase().normalize('NFC');
const status=value=>({status:value});
const must=condition=>{if(!condition)throw Error('invalid_gold_name_release');};

function safeCitation(value) {
 if(!text(value,2048)||!value.startsWith('https://'))return false;
 try {
  const url=new URL(value);
  return url.protocol==='https:'&&!!url.hostname&&!url.username&&!url.password
   && !/[\s\\]/u.test(value);
 } catch {
  return false;
 }
}

function parseQuery(request) {
 const input=ownData(request,['q','locale']);
 if(!input||typeof input.q!=='string'||input.q.length>384||NON_TEXT.test(input.q)||typeof input.locale!=='string'){
  return status('invalid_request');
 }
 const q=fold(input.q);
 const length=[...q].length;
 if(length<2||length>96)return status('invalid_request');
 if(!LANGUAGES.includes(input.locale))return status('unsupported_locale');
 return {q,locale:input.locale};
}

async function checkedJSON(readArtifact,member,expected,maxBytes) {
 const raw=await readArtifact(member);
 // Copy a bounded byte view before the asynchronous digest; a SharedArrayBuffer
 // or mutation of caller-owned bytes cannot alter what is subsequently parsed.
 must(raw instanceof Uint8Array&&raw.byteLength>0&&raw.byteLength<=maxBytes);
 const bytes=Uint8Array.from(raw);
 const digest=new Uint8Array(await globalThis.crypto.subtle.digest('SHA-256',bytes));
 const hex=Array.from(digest,b=>b.toString(16).padStart(2,'0')).join('');
 must(hex===expected);
 const source=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);
 return strictJSON(source,()=>{},maxBytes===MAX_MANIFEST_BYTES?100:550_000);
}

const manifestKeys=['schema','releaseId','languages','recordCount','namesSha256','noticeSha256'];
const bindingKeys=['recordId','locale','nameFieldId','attributionId'];
const attributionKeys=['id','publisher','edition','citationUrl','attribution','license'];
const tuple=(id,locale)=>id+'\0'+locale;

function checkAttribution(item) {
 must(exactObject(item,attributionKeys)&&validId(item.id)&&text(item.publisher,180)
  && text(item.edition,180)&&safeCitation(item.citationUrl)&&text(item.attribution,1024)
  && exactObject(item.license,['label','url'])&&text(item.license.label,160)&&safeCitation(item.license.url));
}

async function loadNameRelease(pin,readArtifact) {
 const manifest=await checkedJSON(readArtifact,'manifest',pin.manifestSha256,MAX_MANIFEST_BYTES);
 must(exactObject(manifest,manifestKeys)&&manifest.schema==='offmenu-gold-name-search-manifest/v1'
  && manifest.releaseId===pin.releaseId&&Array.isArray(manifest.languages)
  && manifest.languages.length===2&&manifest.languages[0]==='en'&&manifest.languages[1]==='fr'
  && Number.isSafeInteger(manifest.recordCount)&&manifest.recordCount>0&&manifest.recordCount<=MAX_RECORDS
  && validSha(manifest.namesSha256)&&validSha(manifest.noticeSha256));

 const names=await checkedJSON(readArtifact,'names',manifest.namesSha256,MAX_MEMBER_BYTES);
 must(exactObject(names,['schema','releaseId','records'])&&names.schema==='offmenu-gold-names/v1'
  && names.releaseId===pin.releaseId&&Array.isArray(names.records)&&names.records.length===manifest.recordCount);

 const notice=await checkedJSON(readArtifact,'notice',manifest.noticeSha256,MAX_MEMBER_BYTES);
 must(exactObject(notice,['schema','releaseId','attributions','bindings'])&&notice.schema==='offmenu-gold-name-notice/v1'
  && notice.releaseId===pin.releaseId&&Array.isArray(notice.attributions)&&notice.attributions.length>0
  && notice.attributions.length<=manifest.recordCount*2&&Array.isArray(notice.bindings)
  && notice.bindings.length===manifest.recordCount*2);

 const attributions=new Map();
 for(const item of notice.attributions){
  checkAttribution(item);
  must(!attributions.has(item.id));
  const {id,...credit}=item;
  attributions.set(id,credit);
 }
 const bindings=new Map(),fieldIds=new Set();
 for(const item of notice.bindings){
  must(exactObject(item,bindingKeys)&&validId(item.recordId)&&LANGUAGES.includes(item.locale)
   && validId(item.nameFieldId)&&!fieldIds.has(item.nameFieldId)&&attributions.has(item.attributionId));
  const key=tuple(item.recordId,item.locale);
  must(!bindings.has(key));
  fieldIds.add(item.nameFieldId);
  bindings.set(key,item);
 }
 const recordIds=new Set(),used=new Set(),byLocale={en:[],fr:[]};
 for(const record of names.records){
  must(exactObject(record,['recordId','identityScope','names'])&&validId(record.recordId)
   && record.identityScope==='source-record'&&!recordIds.has(record.recordId)&&exactObject(record.names,LANGUAGES));
  recordIds.add(record.recordId);
  for(const locale of LANGUAGES){
   const label=record.names[locale],binding=bindings.get(tuple(record.recordId,locale));
   must(exactObject(label,['name','nameFieldId','attributionId'])&&text(label.name,512)
    && binding&&label.nameFieldId===binding.nameFieldId&&label.attributionId===binding.attributionId);
   used.add(binding.attributionId);
   byLocale[locale].push({key:fold(label.name),recordId:record.recordId,name:label.name,
    nameFieldId:label.nameFieldId,provenance:attributions.get(binding.attributionId)});
  }
 }
 must(used.size===attributions.size);
 for(const locale of LANGUAGES)byLocale[locale].sort((a,b)=>ordered(a.key,b.key)||ordered(a.recordId,b.recordId));
 return byLocale;
}

export function createGoldNameSearch(options) {
 const input=ownData(options,['releasePin','readArtifact']);
 const snapshot=ownData(input?.releasePin,['releaseId','manifestSha256']);
 const pin=snapshot&&validId(snapshot.releaseId)&&validSha(snapshot.manifestSha256)?snapshot:null;
 const readArtifact=typeof input?.readArtifact==='function'?input.readArtifact:null;
 let checked;
 async function lookupName(request){
  const parsed=parseQuery(request);
  if(parsed.status)return parsed;
  if(!pin||!readArtifact)return status('unavailable');
  // An immutable package is validated once for both consumers, including a
  // latched failure. A different admitted edition needs a new caller instance.
  checked??=loadNameRelease(pin,readArtifact).catch(()=>null);
  const byLocale=await checked;
  if(!byLocale)return status('unavailable');
  const {q,locale}=parsed,matches=[];
  let hasMore=false;
  for(const row of byLocale[locale]){
   if(!row.key.includes(q))continue;
   if(matches.length===MAX_MATCHES){hasMore=true;break;}
   const {recordId,name,nameFieldId,provenance}=row;
   matches.push({recordId,identityScope:'source-record',name,locale,nameFieldId,
    provenance:{...provenance,license:{...provenance.license}}});
  }
  return {status:'ready',release:{...pin},locale,matches,hasMore};
 }
 readers.add(lookupName);
 return lookupName;
}

function reply(result,http,headers={}) {
 return Response.json(result,{status:http,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',...headers}});
}

// For an explicitly approved mount in a separate change. No Worker dispatcher
// imports this module today, and an arbitrary resolver is not a registered reader.
export function createGoldNameSearchHandler(lookupName) {
 const read=readers.has(lookupName)?lookupName:createGoldNameSearch();
 return async request=>{
  const url=new URL(request.url);
  if(url.pathname!==GOLD_NAME_SEARCH_PATH)return null;
  if(request.method!=='GET')return reply(status('invalid_request'),405,{Allow:'GET'});
  const params=url.searchParams;
  const keys=[...params.keys()];
  if(keys.length!==2||params.getAll('q').length!==1||params.getAll('locale').length!==1){
   return reply(status('invalid_request'),400);
  }
  const result=await read({q:params.get('q'),locale:params.get('locale')});
  return reply(result,result.status==='ready'?200:result.status==='unavailable'?503:400);
 };
}
