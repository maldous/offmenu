import test from 'node:test';
import assert from 'node:assert/strict';
import {setupRecipeCopies} from '../../apps/web/src/recipe-copy-ui.js';

class Node {
 constructor(label=''){this.textContent=label;this.children=[];this.options=[];this.listeners={};}
 append(...nodes){this.children.push(...nodes);}
 prepend(node){this.children.unshift(node);}
 replaceChildren(...nodes){this.children=nodes;}
 setAttribute(){}
 focus(){document.activeElement=this;this.focusCount=(this.focusCount||0)+1;}
 contains(node){return this===node||this.children.some(child=>child.contains(node));}
 add(option){this.options.push(option);}
 addEventListener(name,handler){this.listeners[name]=handler;}
}
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function fixture(t){
 const nodes=new Map(),stored=new Map(),globals={};
 const node=id=>{if(!nodes.has(id))nodes.set(id,new Node());return nodes.get(id);};
 const install=(key,value)=>{globals[key]=Object.getOwnPropertyDescriptor(globalThis,key);Object.defineProperty(globalThis,key,{configurable:true,value});};
 t.after(()=>{for(const [key,descriptor] of Object.entries(globals))if(descriptor)Object.defineProperty(globalThis,key,descriptor);else delete globalThis[key];});
 install('document',{activeElement:null,getElementById:node,createElement:()=>new Node()});install('setInterval',()=>{});
 install('Option',class{constructor(text,value){Object.assign(this,{text,value});}});
 install('localStorage',{getItem:k=>stored.get(k),setItem:(k,v)=>stored.set(k,v)});
 node('account-dialog').open=node('recipe-copies').open=true;
 const message={id:'copy',sender:'alice',recipient:'bob',revision:1},identity={owner:'bob'};
 const recipe={id:'rice',title:'Rice',ingredients:[{ingredient:'rice'}],instructions:[],source:'fixture',license:'CC0',servings:1};
 let listed=true,library=[],resolveBody,readLocal;
 const downloads=[],saved=[];
 const setLibrary=next=>{library=next;};
 const request=async path=>({ok:true,json:async()=>{
  if(path.endsWith('/messages/copy/1'))return new Promise(resolve=>{resolveBody=resolve;});
  if(path.endsWith('/messages'))return {messages:listed?[message]:[]};
  return {kitchens:[]};
 }});
 const view=setupRecipeCopies({identity:()=>identity,available:()=>true,onlineAccount:()=>identity.owner,recipes:()=>library,
  save:value=>{saved.push(value);setLibrary(value);},readFile:()=>readLocal(),download:(...args)=>downloads.push(args),request});
 return {view,node,open:async()=>{node('recipe-copies').listeners.toggle();await tick();},
  review:()=>node('recipe-copy-inbox').children[0].onclick(),
  release:()=>resolveBody({...message,recipes:[{...recipe,hiddenNotes:'in-app fixture only'}]}),
  revoke:()=>{listed=false;},library:()=>library,recipe,downloads,saved,setLibrary,
  selectFile:read=>{readLocal=read;const input=node('recipe-copy-import');document.activeElement=input;input.files=[{}];return input.onchange();}};
}
for(const action of ['cancel','revoke','import'])test('queued preview through account controls: '+action,async t=>{
 const f=fixture(t);await f.open();
 const pending=f.review();await tick();
 if(action==='cancel')f.node('recipe-copy-preview').children[0].onclick();
 if(action==='revoke')f.revoke();
 f.release();await pending;
 const preview=f.node('recipe-copy-preview');
 if(action==='import'){
  assert.equal(preview.children[0].children[0].textContent,'Rice');
  await preview.children[1].onclick();assert.equal(f.library().length,1);
  assert.equal(Object.hasOwn(f.library()[0],'hiddenNotes'),false);
  assert.equal(f.node('recipe-copy-import').focusCount,undefined);
 }
 assert.equal(preview.children.length,0);
 if(action!=='import')assert.equal(f.library().length,0);
});

const pack = recipes => ({schema:'offmenu.recipe-copy/1',recipes});

test('portable preview requires explicit confirmation and saves culinary fields only',async t=>{
 const f=fixture(t);await f.open();
 const existing={...f.recipe,title:'Edited in this library',bookmarks:['local only']};
 f.setLibrary([existing]);
 await f.selectFile(async()=>pack([{...f.recipe,householdMembership:['sender']},
  {...f.recipe,id:'new',bookmarks:['sender'],hiddenNotes:'sender',
   ingredients:[{ingredient:'rice',privateNote:'sender'}]}]));
 const preview=f.node('recipe-copy-preview');
 assert.equal(f.saved.length,0);
 document.activeElement=preview.children[1];
 await preview.children[1].onclick();
 assert.equal(f.saved.length,1);
 assert.equal(f.node('recipe-copy-import').focusCount,1);
 assert.equal(f.library()[0],existing);
 assert.deepEqual(f.library().map(r=>r.id),['rice','new']);
 const received=f.library()[1];
 assert.equal(typeof f.node('recipe-import').onchange,'undefined');
 for(const key of ['householdMembership','bookmarks','hiddenNotes'])assert.equal(Object.hasOwn(received,key),false);
 assert.equal(Object.hasOwn(received.ingredients[0],'privateNote'),false);
});

test('private, unversioned, ambiguous and unreadable files never become importable',async t=>{
 const f=fixture(t);await f.open();
 for(const value of [[f.recipe],{...pack([f.recipe]),selectedHousehold:'other'},
   {...pack([f.recipe]),schema:'offmenu.recipe-copy/2'},pack([])]){
  await f.selectFile(async()=>value);
  assert.match(f.node('recipe-copy-status').textContent,/shared OffMenu recipe copy/);
  assert.equal(f.node('recipe-copy-preview').children.length,0);
 }
 await f.selectFile(async()=>{throw Error('Unreadable fixture');});
 assert.equal(f.node('recipe-copy-preview').children.length,0);
 assert.deepEqual(f.saved,[]);
});

test('portable cancellation invalidates pending reads and prepared previews',async t=>{
 const f=fixture(t);await f.open();
 const input=f.node('recipe-copy-import');
 const pending=Promise.withResolvers();
 const opening=f.selectFile(()=>pending.promise);
 f.node('recipe-copy-import').oncancel();
 pending.resolve(pack([f.recipe]));await opening;
 assert.equal(f.node('recipe-copy-preview').children.length,0);
 assert.equal(input.focusCount,1);
 await f.selectFile(async()=>pack([f.recipe]));
 const stale=f.node('recipe-copy-preview').children[1];
 const cancel=f.node('recipe-copy-preview').children[2];
 document.activeElement=cancel;
 cancel.onclick();
 await stale.onclick();
 assert.equal(input.focusCount,2);
 assert.deepEqual(f.saved,[]);
});

test('download emits the same explicit shared envelope consumed by import',async t=>{
 const f=fixture(t);
 f.setLibrary([{...f.recipe,hiddenNotes:'sender'}]);
 await f.open();
 const [picker,,download]=f.node('recipe-copy-controls').children;
 picker.selectedOptions=[{value:'rice'}];
 await download.onclick();
 assert.equal(f.downloads.length,1);
 const [[filename,payload]]=f.downloads;
 assert.equal(filename,'offmenu-recipe-copy.json');
 assert.equal(payload.schema,'offmenu.recipe-copy/1');
 assert.equal(Object.hasOwn(payload.recipes[0],'hiddenNotes'),false);
 await f.selectFile(async()=>payload);
 assert.equal(f.node('recipe-copy-preview').children.length,3);
 assert.deepEqual(f.saved,[]);
});

test('terminal portable affordance does not move focus after the panel closes',async t=>{
 const f=fixture(t);await f.open();
 const awaitFile=Promise.withResolvers();
 const reading=f.selectFile(()=>awaitFile.promise);
 f.node('account-dialog').open=false;
 f.view.reset();
 awaitFile.resolve(pack([f.recipe]));await reading;
 assert.equal(f.node('recipe-copy-import').focusCount,undefined);
 assert.deepEqual(f.saved,[]);
});

test('late portable read failure does not take focus from a sibling control',async t=>{
 const f=fixture(t);await f.open();
 const pending=Promise.withResolvers();
 const reading=f.selectFile(()=>pending.promise);
 const sibling=f.node('other-account-control');
 sibling.focus();
 pending.reject(Error('Unreadable fixture'));
 await reading;
 assert.equal(document.activeElement,sibling);
 assert.equal(f.node('recipe-copy-import').focusCount,undefined);
 assert.match(f.node('recipe-copy-status').textContent,/Unreadable fixture/);
 assert.equal(f.node('recipe-copy-preview').children.length,0);
 assert.deepEqual(f.saved,[]);
});
