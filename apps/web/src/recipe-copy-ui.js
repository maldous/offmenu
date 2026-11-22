import {t} from './i18n.js';
import {recipeCopy,previewRequests,addIndependentCopies} from './recipe-copy.js';
const PORTABLE_COPY_SCHEMA = 'offmenu.recipe-copy/1';

export function setupRecipeCopies({identity,available,onlineAccount,recipes,save,download,readFile,request,receiveOnly=false}){
 const $=id=>document.getElementById(id);
 const panel=$('recipe-copies'),controls=$('recipe-copy-controls'),preview=$('recipe-copy-preview');
 const file=$('recipe-copy-import'),dialog=$('account-dialog'),requests=previewRequests(identity);
 const status=$('recipe-copy-status'),inbox=$('recipe-copy-inbox');
 let generation=0,activeMessage=null,refreshId=0,portablePreview=false;
 const element=(tag,label)=>{const node=document.createElement(tag);node.textContent=label;return node;};
 const button=(label,click)=>{const node=element('button',label);node.type='button';node.className='outline';node.onclick=click;return node;};
 function cancel(){requests.cancel();activeMessage=null;portablePreview=false;preview.replaceChildren();file.value='';}
 function closePortable(){
  const active=document.activeElement;
  const ownsFocus=active===file||preview.contains(active);
  cancel();
  if(ownsFocus&&dialog.open&&panel.open&&!file.disabled&&available())file.focus();
 }
 function reset(){file.disabled=true;generation++;refreshId++;cancel();controls.replaceChildren();inbox.replaceChildren();status.textContent='';}
 const pref=()=> 'offmenu-recipe-notices-'+(onlineAccount()||'local');
 const notify=message=>{if(receiveOnly||localStorage.getItem(pref())!=='off')status.textContent=message;};
 async function api(path,method='GET',body){
  const response=await request('/api/kitchens'+path,{method,headers:{'Content-Type':'application/json'},body:body&&JSON.stringify(body)});
  if(!response.ok)throw Error(t('Kitchen access unavailable'));
  return response.json();
 }
 function show(items,valid,revision,recheck,close=cancel){
  if(!valid(revision)||!available()||!dialog.open||!panel.open)return;
  const list=element('ul','');
  for(const r of items)list.append(element('li',r.title));
  preview.replaceChildren(list,button(t('Import independent copy'),async()=>{
   if(!valid(revision)||!available()||!dialog.open||!panel.open)return;
   try{
    if(recheck&&!await recheck()){if(valid(revision))cancel();return;}
    if(!valid(revision)||!available()||!dialog.open||!panel.open)return;
    const old=recipes(),next=addIndependentCopies(old,items);
    if(next!==old)save(next);
    close();notify(next===old?t('Already imported'):t('Recipes imported.'));
   }catch(e){if(valid(revision)){close();status.textContent=e.message;}}
  }),button(t('Cancel'),close));
 }
 // An inline portable preview owns Escape only while its own controls have focus.
 preview.addEventListener('keydown',event=>{
  if(event.key!=='Escape'||event.defaultPrevented||event.isComposing||
     event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||
     !portablePreview||!dialog.open||!panel.open||file.disabled||!available()||
     !preview.contains(event.target)||!preview.contains(document.activeElement))return;
  event.preventDefault();
  event.stopPropagation();
  closePortable();
 });
 file.oncancel=closePortable;
 file.onchange=async()=>{
  if(!available()||!dialog.open||!panel.open)return;
  const revision=file.files[0];if(!revision){cancel();return;}
  const valid=requests.start(revision);activeMessage=null;portablePreview=true;
  preview.replaceChildren(button(t('Cancel'),closePortable));
  try{
   const data=await readFile(file);
   if(!valid(revision)||!available())return;
   if(!data||typeof data!=='object'||Array.isArray(data)||Object.keys(data).length!==2||
      !Object.hasOwn(data,'schema')||!Object.hasOwn(data,'recipes')||
      data.schema!==PORTABLE_COPY_SCHEMA||!Array.isArray(data.recipes)||!data.recipes.length)
    throw Error(t('Choose a shared OffMenu recipe copy file, not a private recipe import.'));
   show(recipeCopy(data.recipes),valid,revision,null,closePortable);
  }
  catch(e){if(valid(revision)){closePortable();status.textContent=e.message;}}
 };
 async function refreshInbox(scope){
  const refresh=++refreshId,owner=onlineAccount();
  const current=()=>scope===generation&&refresh===refreshId&&owner===onlineAccount();
  const {messages}=await api('/messages');if(!current())return;
  if(activeMessage&&!messages.some(m=>m.id===activeMessage.id&&m.revision===activeMessage.revision&&m.recipient===owner))cancel();
  inbox.replaceChildren();
  for(const m of messages){
   const path='/messages/'+m.id+'/'+m.revision;
   if(m.recipient===owner){
    inbox.append(button(t('Preview recipe copy')+' · '+m.sender,async()=>{
     if(!current())return;
     const valid=requests.start(m.revision);activeMessage=m;portablePreview=false;
     preview.replaceChildren(button(t('Cancel'),cancel));
     const live=async()=>{
      const list=await api('/messages');
      return list.messages.some(row=>row.id===m.id&&row.recipient===owner&&row.revision===m.revision);
     };
     try{
      const response=await api(path);
      if(!valid(response.revision)||response.id!==m.id||response.recipient!==owner)return;
      if(!await live()){if(valid(m.revision))cancel();return;}
      show(recipeCopy(response.recipes),valid,m.revision,live);
     }catch(e){if(valid(m.revision)){cancel();status.textContent=e.message;}}
    }));
   }else inbox.append(button(t('Revoke pending copy')+' · '+m.recipient,async()=>{
    if(!current())return;
    try{await api(path,'DELETE');if(scope===generation)await refreshInbox(scope);}
    catch(e){if(current())status.textContent=e.message;}
   }));
  }
  if(messages.some(m=>m.recipient===owner))notify(t('Recipe copies are available for review.'));
 }
 async function render(){
  reset();if(!dialog.open||!panel.open)return;
  if(!available()){status.textContent=t('Return to my private kitchen');return;}
  file.disabled=false;
  if(receiveOnly)return;
  const scope=generation,owner=onlineAccount(),current=()=>scope===generation&&available()&&dialog.open&&panel.open;
  const picker=element('select','');picker.multiple=true;picker.setAttribute('aria-label',t('Recipes to copy'));
  for(const r of recipes())picker.add(new Option(r.title,r.id));
  const all=element('input','');all.type='checkbox';
  const allLabel=element('label',t('Whole cookbook'));allLabel.prepend(all);
  const chosen=()=>{
   const ids=new Set(Array.from(picker.selectedOptions,o=>o.value));
   const items=recipeCopy(recipes().filter(r=>all.checked||ids.has(r.id)));
   if(!items.length)throw Error(t('Select recipes to copy.'));
   if(new Blob([JSON.stringify(items,null,2)]).size>2000000)throw Error(t('File must be under 2 MB.'));
   return items;
  };
  all.onchange=()=>{picker.disabled=all.checked;};
  const run=fn=>async()=>{if(!current())return;try{await fn();}catch(e){if(current()&&e.name!=='AbortError')status.textContent=e.message;}};
  const portable=()=>{
   const copy={schema:PORTABLE_COPY_SCHEMA,recipes:chosen()};
   if(new Blob([JSON.stringify(copy,null,2)]).size>2000000)throw Error(t('File must be under 2 MB.'));
   return copy;
  };
  const filename='offmenu-recipe-copy.json';
  controls.append(picker,allLabel,button(t('Download recipe copy'),run(()=>download(filename,portable()))));
  if(navigator.share)controls.append(button(t('Share recipe copy'),run(async()=>{
   const text=JSON.stringify(portable());
   const payload=new File([text],filename,{type:'application/json'});
   if(navigator.canShare?.({files:[payload]}))await navigator.share({files:[payload]});
   else await navigator.share({text});
  })));
  const notices=element('input','');notices.type='checkbox';notices.checked=localStorage.getItem(pref())!=='off';
  notices.onchange=()=>{if(current()){localStorage.setItem(pref(),notices.checked?'on':'off');status.textContent='';}};
  const label=element('label',t('Show share and import notifications'));label.prepend(notices);controls.append(label);
  if(!owner)return;
  await refreshInbox(scope);if(!current())return;
  const list=await api('');if(!current())return;
  const member=element('select','');member.setAttribute('aria-label',t('Recipient'));member.add(new Option(t('Choose a recipient'),''));
  for(const k of list.kitchens){
   const {members}=await api('/'+k.id+'/members');if(!current())return;
   for(const m of members.filter(m=>!m.self))member.add(new Option(k.name+' · '+m.user_id,JSON.stringify([k.id,m.user_id])));
  }
  if(member.options.length===1)return;
  controls.append(member,button(t('Send independent copy'),run(async()=>{
   if(!member.value)return;
   const [kitchen,recipient]=JSON.parse(member.value),items=chosen(),binding=JSON.stringify([kitchen,recipient,items]);
   if(!confirm(t('Send an independent recipe copy to {recipient}?',{recipient})))return;
   const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(binding));
   if(!current())return;
   const fingerprint=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
   const retryKey='offmenu-copy-retry-'+owner+'-'+fingerprint;
   const id=localStorage.getItem(retryKey)||crypto.randomUUID();
   localStorage.setItem(retryKey,id);
   await api('/messages','POST',{id,kitchen,recipient,recipes:items});
   localStorage.removeItem(retryKey);
   if(current())await refreshInbox(scope);
  })));
 }
 const open=()=>{const pending=render(),scope=generation;pending.catch(e=>{if(scope===generation)status.textContent=e.message;});};
 panel.addEventListener('toggle',open);dialog.addEventListener('close',reset);
 dialog.addEventListener('toggle',()=>{if(dialog.open&&panel.open)open();});
 if(!receiveOnly)setInterval(()=>{if(dialog.open&&panel.open&&available()&&onlineAccount()&&!document.hidden){
  const scope=generation;void refreshInbox(scope).catch(e=>{if(scope===generation){cancel();status.textContent=e.message;}});
 }},15000);
 return {reset};
}
