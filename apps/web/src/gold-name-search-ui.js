// Browser consumer of the reserved UIF-1310 names-only contract. This module does
// not select a source, grant release admission, fall back, or write food records.
const ENDPOINT='/api/gold/v1/names';
const AVAILABLE_LOCALES=new Set(['en','fr']);
const text=value=>typeof value==='string'&&value.trim().length>0;
const record=value=>value&&typeof value==='object'&&!Array.isArray(value);
const exact=(value,keys)=>record(value)&&Object.keys(value).length===keys.length&&keys.every(key=>Object.hasOwn(value,key));
const unavailable=()=>({status:'unavailable'});

function safeLink(value){
 if(!text(value))return false;
 try{const url=new URL(value);return url.protocol==='https:'&&!url.username&&!url.password;}catch{return false;}
}

function validReady(value,locale){
 if(!exact(value,['status','release','locale','matches','hasMore'])||value.status!=='ready'||value.locale!==locale||
   !exact(value.release,['releaseId','manifestSha256'])||typeof value.release.releaseId!=='string'||typeof value.release.manifestSha256!=='string'||
   !/^[A-Za-z0-9.-]{1,128}$/.test(value.release.releaseId)||
   !/^[0-9a-f]{64}$/.test(value.release.manifestSha256)||
   !Array.isArray(value.matches)||value.matches.length>24||typeof value.hasMore!=='boolean'||
   value.hasMore&&value.matches.length===0)return false;
 const ids=new Set();
 for(const item of value.matches){
  if(!exact(item,['recordId','identityScope','name','locale','nameFieldId','provenance'])||item.identityScope!=='source-record'||item.locale!==locale||
    !text(item.recordId)||ids.has(item.recordId)||!text(item.name)||!text(item.nameFieldId))return false;
  ids.add(item.recordId);
  const p=item.provenance;
  if(!exact(p,['publisher','edition','citationUrl','attribution','license'])||!text(p.publisher)||!text(p.edition)||!text(p.attribution)||!safeLink(p.citationUrl)||
    !exact(p.license,['label','url'])||!text(p.license.label)||!safeLink(p.license.url))return false;
 }
 return true;
}

export async function readGoldNames({q,locale,signal},fetcher=fetch){
 if(!AVAILABLE_LOCALES.has(locale))return {status:'unsupported_locale'};
 try{
  const limit=AbortSignal.timeout(8000);
  const requestSignal=signal?AbortSignal.any([signal,limit]):limit;
  const response=await fetcher(ENDPOINT+'?'+new URLSearchParams({q,locale}),{
   method:'GET',mode:'same-origin',redirect:'error',credentials:'omit',cache:'no-store',signal:requestSignal
  });
  if(![200,400,503].includes(response.status))return unavailable();
  const data=await response.json();
  if(response.status===200)return validReady(data,locale)?data:unavailable();
  if(response.status===400&&exact(data,['status'])&&['unsupported_locale','invalid_request'].includes(data.status))return {status:data.status};
  return unavailable();
 }catch{return unavailable();}
}

export function mountGoldNameSearch({root=document,setLocalizedText,getLanguage,read=readGoldNames}){
 const el=id=>root.getElementById(id);
 const form=el('gold-name-search'),query=el('gold-name-query'),language=el('gold-name-language');
 const status=el('gold-name-status'),result=el('gold-name-results'),edition=el('gold-name-edition');
 const release=el('gold-name-release'),digest=el('gold-name-digest');
 // Older cached workspace HTML has no search controls. Leave its private tools available.
 if([form,query,language,status,result,edition,release,digest].some(element=>!element))return;
 let scope=0,controller;
 form.hidden=false;label('');
 function label(message){if(status.dataset.message===message)return;status.dataset.message=message;setLocalizedText(status,message);}
 function clear(){
  const ticket=++scope;
  controller?.abort();result.replaceChildren();result.setAttribute('aria-busy','false');edition.hidden=true;
  release.textContent='';digest.textContent='';
  return ticket;
 }
 const node=(tag,value)=>{const n=root.createElement(tag);if(value!==undefined)n.textContent=value;return n;};
 const localized=(tag,key)=>{const n=node(tag);setLocalizedText(n,key);return n;};
 const bdi=(value,lang)=>{const n=node('bdi',value);n.dir='auto';if(lang)n.lang=lang;return n;};
 function renderItem(item){
  const row=node('li'),heading=node('h3'),details=node('p'),credit=node('p'),links=node('p'),identity=node('small');
  heading.append(bdi(item.name,item.locale));
  details.append(bdi(item.provenance.publisher),root.createTextNode(' · '),bdi(item.provenance.edition));
  credit.append(bdi(item.provenance.attribution));
  const original=localized('a','Original source'),license=node('a');
  original.href=item.provenance.citationUrl;original.rel='noopener noreferrer';
  license.href=item.provenance.license.url;license.rel='noopener noreferrer';
  license.append(bdi(item.provenance.license.label));
  links.className='data-workspace-actions';links.append(original,license);
  identity.append(localized('span','Source record'),root.createTextNode(': '),bdi(item.recordId));
  row.append(heading,details,credit,links,identity);
  return row;
 }
 function onChange(){clear();label('');}
 query.addEventListener('input',onChange);language.addEventListener('change',onChange);
 form.addEventListener('submit',async event=>{
  event.preventDefault();
  const ticket=clear(),q=query.value,locale=language.value==='ui'?getLanguage():language.value;
  // Known barcode-only input is a separate unsupported action, never a miss.
  if(/^\d{4,32}$/.test(q.trim())){label('Barcode lookup is not supported here. Search by food name.');return;}
  if(!AVAILABLE_LOCALES.has(locale)){label('Choose English or French to search food names.');return;}
  controller=new AbortController();
  result.setAttribute('aria-busy','true');label('Searching food names…');
  let data;
  try{data=await read({q,locale,signal:controller.signal});}catch{data=unavailable();}
  if(ticket!==scope)return;
  result.setAttribute('aria-busy','false');
  if(data?.status==='invalid_request'){label('Enter a food name from 2 to 96 characters.');return;}
  if(data?.status==='unsupported_locale'){label('Choose English or French to search food names.');return;}
  if(!validReady(data,locale)){label('Lookup unavailable.');return;}
  release.textContent=data.release.releaseId;digest.textContent=data.release.manifestSha256;
  edition.hidden=false;
  result.replaceChildren(...data.matches.map(renderItem));
  label(data.matches.length
   ? data.hasMore?'More names match. Try a more specific search.':'Food names found.'
   : 'No name matches in this edition.');
 });
}
