import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {mountImportReview} from '../fixtures/recipe-import-compose/review.mjs';

const fixture = name => readFileSync(new URL('../fixtures/recipe-import-compose/'+name, import.meta.url),'utf8');
const privateFile = fixture('private-recipes.json');
const portableFile = fixture('shared-recipe-copy.json');

class Node {
 constructor() { this.children=[]; this.listeners=new Map(); this.ownerDocument=document; }
 append(...nodes){this.children.push(...nodes);}
 replaceChildren(...nodes){this.children=nodes;}
 contains(node){return this===node||this.children.some(child=>child.contains(node));}
 focus(){document.activeElement=this;}
 addEventListener(name,handler){this.listeners.set(name,handler);}
 dispatchEvent(event){this.listeners.get(event.type)?.(event);}
}

function review(t){
 const previous=Object.getOwnPropertyDescriptor(globalThis,'document');
 const previousStorage=Object.getOwnPropertyDescriptor(globalThis,'localStorage');
 const nodes=new Map();
 const at=id=>{if(!nodes.has(id))nodes.set(id,new Node());return nodes.get(id);};
 Object.defineProperty(globalThis,'document',{configurable:true,value:{activeElement:null,getElementById:at,createElement:()=>new Node()}});
 Object.defineProperty(globalThis,'localStorage',{configurable:true,get(){throw Error('Fixture accessed browser storage');}});
 t.after(()=>{
  for(const [key,descriptor] of [['document',previous],['localStorage',previousStorage]]){
   if(descriptor)Object.defineProperty(globalThis,key,descriptor);else delete globalThis[key];
  }
 });
 at('account-dialog').open=at('recipe-copies').open=true;
 const privateConfirms=[], portableConfirms=[];
 mountImportReview({onPrivateConfirm:r=>privateConfirms.push(r),onPortableConfirm:r=>portableConfirms.push(r)});
 const choose=(id,data)=>{
  const input=at(id);input.focus();
  input.files=[typeof data==='string'?new Blob([data]):data];
  return input.onchange();
 };
 return {at,choose,privateConfirms,portableConfirms};
}

test('fixture exposes two visible, correctly labelled and described file controls with separate status',()=>{
 const html=fixture('index.html');
 for(const [id,label,helper] of [
  ['recipe-import','Choose private recipe JSON','private-help'],
  ['recipe-copy-import','Choose a shared recipe copy file','portable-help']
 ]){
  assert.ok(html.includes('<label for="'+id+'">'+label+'</label>'));
  assert.ok(html.match(new RegExp('<input id="'+id+'"[^>]+aria-describedby="'+helper+'"')));
  assert.ok(html.includes('id="'+id.replace(/-import/,'-import')+'"'));
 }
 for(const id of ['recipe-import-status','recipe-copy-status']){
  assert.ok(html.includes('id="'+id+'" role="status" aria-atomic="true"'));
 }
 for(const id of ['recipe-import-preview','recipe-copy-preview'])assert.ok(html.includes('id="'+id+'"'));
 assert.match(html,/Confirmation saves nothing/);
});

test('both correct formats show distinct previews and confirm only to no-write sinks',async t=>{
 const f=review(t);
 await f.choose('recipe-import',privateFile);
 await f.choose('recipe-copy-import',portableFile);
 assert.equal(f.at('recipe-import-titles').children[0].textContent,'Fixture private recipe');
 const preview=f.at('recipe-copy-preview');
 assert.equal(preview.children[0].children[0].textContent,'Fixture shared recipe');
 assert.deepEqual([f.privateConfirms.length,f.portableConfirms.length],[0,0]);
 f.at('recipe-import-save').onclick();
 await preview.children[1].onclick();
 assert.equal(f.privateConfirms[0][0].notes,'Fictional private note');
 assert.equal(Object.hasOwn(f.portableConfirms[0][0],'notes'),false);
 for(const id of ['recipe-import-status','recipe-copy-status'])assert.match(f.at(id).textContent,/Review only. Nothing was saved/);
});

test('swapped, ambiguous and malformed inputs do not reach either sink',async t=>{
 const f=review(t);
 await f.choose('recipe-import',portableFile);
 await f.choose('recipe-copy-import',privateFile);
 for(const data of ['{"schema":"offmenu.recipe-copy/2","recipes":[]}',
   portableFile.replace('"recipes":','"unrelated":"fixture","recipes":'),'{']){
  await f.choose('recipe-copy-import',data);
  assert.equal(f.at('recipe-copy-preview').children.length,0);
 }
 assert.equal(f.at('recipe-import-save').hidden,true);
 f.at('recipe-import-save').onclick();
 assert.deepEqual([f.privateConfirms.length,f.portableConfirms.length],[0,0]);
});

test('late portable error preserves focus in private flow and both cancels save nothing',async t=>{
 const f=review(t);
 await f.choose('recipe-import',privateFile);
 const pending=Promise.withResolvers();
 const reading=f.choose('recipe-copy-import',{size:16,text:()=>pending.promise});
 const privateInput=f.at('recipe-import');
 privateInput.focus();
 pending.reject(Error('Unreadable synthetic file'));
 await reading;
 assert.equal(document.activeElement,privateInput);
 assert.equal(f.at('recipe-copy-preview').children.length,0);
 assert.equal(f.at('recipe-import-save').hidden,false);
 f.at('recipe-import-cancel').onclick();
 assert.equal(f.at('recipe-import-save').hidden,true);
 await f.choose('recipe-copy-import',portableFile);
 const portableCancel=f.at('recipe-copy-preview').children[2];
 portableCancel.focus();portableCancel.onclick();
 assert.equal(document.activeElement,f.at('recipe-copy-import'));
 assert.deepEqual([f.privateConfirms.length,f.portableConfirms.length],[0,0]);
});

test('Escape dismisses only the portable preview that owns focus, not its picker or other form',async t=>{
 const f=review(t);
 await f.choose('recipe-import',privateFile);
 const pending=Promise.withResolvers();
 const reading=f.choose('recipe-copy-import',{size:16,text:()=>pending.promise});
 const preview=f.at('recipe-copy-preview');
 let prevented=0,stopped=0;
 function escape(target,extra={}){
  preview.dispatchEvent({type:'keydown',key:'Escape',target,
   preventDefault(){prevented++;},stopPropagation(){stopped++;},...extra});
 }
 const picker=f.at('recipe-copy-import'),privateInput=f.at('recipe-import');
 escape(picker);
 privateInput.focus();escape(privateInput);
 const cancel=preview.children[0];cancel.focus();escape(cancel,{isComposing:true});
 assert.deepEqual([prevented,stopped],[0,0]);
 assert.equal(preview.children.length,1);
 escape(cancel);
 assert.deepEqual([prevented,stopped],[1,1]);
 assert.equal(document.activeElement,picker);
 assert.equal(preview.children.length,0);
 pending.resolve(portableFile);await reading;
 assert.equal(preview.children.length,0);
 assert.equal(f.at('recipe-import-save').hidden,false);
 assert.deepEqual([f.privateConfirms.length,f.portableConfirms.length],[0,0]);
});
