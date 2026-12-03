import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {setupJourney} from '../../apps/web/src/journey-ui.js';

class Element extends EventTarget {
  constructor(tag='div') { super(); this.tag=tag; this.children=[];this.dataset={};this.value='';this.content='';this.classList={toggle(){}}; }
  set textContent(value) { this.content=String(value);this.children=[]; }
  get textContent() { return this.content+this.children.map(n=>n.textContent).join(''); }
  get valueAsNumber() { return this.value===''?NaN:Number(this.value); }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) {this.content='';this.children=nodes;}
  setAttribute(key,value){this[key]=value;}
  reportValidity(){return true;}
  showModal(){this.open=true;}
  close(){this.open=false;this.dispatchEvent(new Event('close'));}
  cloneNode(deep){const copy=new Element(this.tag);copy.content=this.content;if(deep)copy.append(...this.children.map(n=>n.cloneNode(true)));return copy;}
}
const html=await readFile(new URL('../../apps/web/assets/index.html',import.meta.url),'utf8');
const a={id:'one',title:'Beans',source:'synthetic',license:'fixture',servings:2,ingredients:[
  {ingredient:'beans',raw:'half a cup of beans',quantity:100,unit:'g'},
  {ingredient:'spice',raw:'a pinch, to taste',quantity:null,unit:null}],instructions:['Prepare the beans.','Simmer 10 minutes.']};
const b={...a,id:'two',title:'Second recipe'};

test('dialog handlers retain two pinned recipes, wake loss, timer and print choices across reopen',async t=>{
  const fields=new Map(Array.from(html.matchAll(/<(\w+)[^<>]*?\bid="([^"]+)"/g),m=>[m[2],new Element(m[1])]));
  const element=id=>{assert.ok(fields.has(id),id);return fields.get(id);};
  const doc=Object.assign(new EventTarget(),{getElementById:element,querySelectorAll:()=>[],createElement:tag=>new Element(tag),
    createTextNode:value=>Object.assign(new Element('text'),{textContent:value}),documentElement:new Element('html')});
  const win={print(){}};
  const sentinel=Object.assign(new EventTarget(),{release:async()=>{}});
  const originals=new Map();
  for(const [name,value] of Object.entries({document:doc,window:win,navigator:{wakeLock:{request:async()=>sentinel}},
    Option:class extends Element {constructor(label,value){super('option');this.textContent=label;this.value=value;}},
    confirm:()=>false})) {
    originals.set(name,Object.getOwnPropertyDescriptor(globalThis,name));
    Object.defineProperty(globalThis,name,{configurable:true,writable:true,value});
  }
  t.after(()=>{for(const [name,descriptor] of originals)if(descriptor)Object.defineProperty(globalThis,name,descriptor);else delete globalThis[name];});
  t.mock.method(globalThis,'setInterval',()=>1);
  t.mock.method(globalThis,'clearInterval',()=>{});
  let stored='{}';
  const api=setupJourney({guideStore:{read:()=>JSON.parse(stored),write:s=>{stored=JSON.stringify(s);}},
    getData:()=>({profile:{country:'AU'},inventory:[],recipes:[a,b],products:{}}),today:()=>'2026-11-22',commit:()=>assert.fail('Guide wrote to the kitchen')});
  api.openCook(a);
  assert.equal(element('cook-speak').disabled,true);
  assert.equal(element('cook-listen').disabled,true);
  assert.match(element('cook-ingredients').textContent,/a pinch, to taste · Quantity not specified/);
  element('cook-pin').onchange({target:{checked:true}});
  const checked=element('cook-ingredients').children[0].children[0].children[0];
  checked.checked=true;checked.onchange();
  element('step-next').onclick();assert.equal(element('cook-steps').children[1]['aria-current'],'step');
  element('timer-minutes').value='10';element('timer-name').value='Beans';
  element('timer-start').onclick();
  const active=JSON.parse(stored).timers;
  element('timer-start').onclick();assert.deepEqual(JSON.parse(stored).timers,active);
  element('cook-awake').checked=true;await element('cook-awake').onchange();
  await Promise.resolve();
  sentinel.dispatchEvent(new Event('release'));
  assert.match(element('wake-status').textContent,/released/);
  assert.deepEqual(JSON.parse(stored).timers,active);
  element('cook-dialog').close();api.openCook(b);
  element('cook-pin').onchange({target:{checked:true}});
  assert.equal(element('cook-steps').children[0]['aria-current'],'step');
  const first=element('cook-pins').children.find(o=>o.textContent==='Beans');
  element('cook-pins').onchange({target:first});
  assert.equal(element('cook-steps').children[1]['aria-current'],'step');
  assert.equal(element('cook-ingredients').children[0].children[0].children[0].checked,true);
  assert.equal(element('timer-select').children[1].textContent,'Beans');
  element('timer-name').value='Stew';element('timer-start').onclick();
  element('timer-stop').onclick();element('timer-stop').onclick();
  assert.deepEqual(JSON.parse(stored).timers,active);
  element('fact-ingredient').value='0';element('fact-form').value='Iron';element('fact-unit').value='mg';
  element('fact-source').value='Synthetic package';element('fact-amount').value='0';
  element('fact-basis').value='50';element('fact-basis-unit').value='g';element('fact-save').onclick();
  assert.match(element('recipe-label').textContent,/Calculated subtotal · 0 mg · 1\/2/);
  element('print-nutrition').checked=true;element('recipe-print').onclick();
  assert.match(element('print-receipt-sheet').textContent,/Reported text · 0/);
  element('print-nutrition').checked=false;element('recipe-print').onclick();
  assert.doesNotMatch(element('print-receipt-sheet').textContent,/Iron|Calculated subtotal/);
  assert.match(element('print-receipt-sheet').textContent,/a pinch, to taste/);
});
