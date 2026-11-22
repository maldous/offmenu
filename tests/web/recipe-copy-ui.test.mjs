import test from 'node:test';
import assert from 'node:assert/strict';
import {setupRecipeCopies} from '../../apps/web/src/recipe-copy-ui.js';

class Node {
 constructor(label=''){this.textContent=label;this.children=[];this.options=[];this.listeners={};}
 append(...nodes){this.children.push(...nodes);}
 prepend(node){this.children.unshift(node);}
 replaceChildren(...nodes){this.children=nodes;}
 setAttribute(){}
 add(option){this.options.push(option);}
 addEventListener(name,handler){this.listeners[name]=handler;}
}
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function fixture(t){
 const nodes=new Map(),stored=new Map(),globals={};
 const node=id=>{if(!nodes.has(id))nodes.set(id,new Node());return nodes.get(id);};
 const install=(key,value)=>{globals[key]=Object.getOwnPropertyDescriptor(globalThis,key);Object.defineProperty(globalThis,key,{configurable:true,value});};
 t.after(()=>{for(const [key,descriptor] of Object.entries(globals))if(descriptor)Object.defineProperty(globalThis,key,descriptor);else delete globalThis[key];});
 install('document',{getElementById:node,createElement:()=>new Node()});install('setInterval',()=>{});
 install('Option',class{constructor(text,value){Object.assign(this,{text,value});}});
 install('localStorage',{getItem:k=>stored.get(k),setItem:(k,v)=>stored.set(k,v)});
 node('account-dialog').open=node('recipe-copies').open=true;
 const message={id:'copy',sender:'alice',recipient:'bob',revision:1},identity={owner:'bob'};
 const recipe={id:'rice',title:'Rice',ingredients:[{ingredient:'rice'}],instructions:[],source:'fixture',license:'CC0',servings:1};
 let listed=true,library=[],resolveBody;
 const request=async path=>({ok:true,json:async()=>{
  if(path.endsWith('/messages/copy/1'))return new Promise(resolve=>{resolveBody=resolve;});
  if(path.endsWith('/messages'))return {messages:listed?[message]:[]};
  return {kitchens:[]};
 }});
 const view=setupRecipeCopies({identity:()=>identity,available:()=>true,onlineAccount:()=>identity.owner,recipes:()=>library,save:value=>{library=value;},request});
 return {view,node,open:async()=>{node('recipe-copies').listeners.toggle();await tick();},
  review:()=>node('recipe-copy-inbox').children[0].onclick(),release:()=>resolveBody({...message,recipes:[recipe]}),
  revoke:()=>{listed=false;},library:()=>library};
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
 }
 assert.equal(preview.children.length,0);
 if(action!=='import')assert.equal(f.library().length,0);
});
