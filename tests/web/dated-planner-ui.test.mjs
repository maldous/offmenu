import test from 'node:test';
import assert from 'node:assert/strict';
import {setupDatedPlanner} from '../../apps/web/src/dated-planner-ui.js';

function fixture(t) {
  const nodes = new Map();
  class Control {
    constructor() { this.children=[]; this.value=''; this.dataset={}; }
    replaceChildren(...children) { this.children=[]; this.append(...children); }
    append(...children) {
      this.children.push(...children);
      for(const child of children) if(typeof child==='object')child.parentElement=this;
    }
    add(option) { this.append(option); }
    setAttribute(key,value) { this[key]=value; }
    showModal() { this.open=true; }
    close() { this.open=false; }
  }
  const get=id=>{if(!nodes.has(id))nodes.set(id,new Control());return nodes.get(id);};
  for(const [key,value] of Object.entries({
    document:{getElementById:get,createElement:()=>new Control(),createTextNode:s=>s,querySelectorAll:()=>[]},
    Option:class {constructor(label,value){Object.assign(this,{label,value});}}
  })){
    const prior=Object.getOwnPropertyDescriptor(globalThis,key);
    Object.defineProperty(globalThis,key,{value,configurable:true});
    t.after(()=>{if(prior)Object.defineProperty(globalThis,key,prior);else delete globalThis[key];});
  }
  const recipe={id:'r',title:'Rice',edition:'v1',category:'recipe',instructions:['Boil rice']};
  const data={recipes:[recipe,{...recipe,id:'s',title:'Soup'}],profile:{servings:2,plan:[]},scope:'first',writable:true};
  const changes=[],downloads=[];
  get('plan-date').value='2026-11-20';get('plan-slot').value='Dinner';
  const ui=setupDatedPlanner({read:()=>data,download:(...args)=>downloads.push(args),save:patch=>{Object.assign(data.profile,patch);changes.push(patch);ui.refresh();}});
  ui.refresh();
  const field=label=>get('planner-fields').children.find(n=>n.textContent===label)?.children[0];
  const button=label=>get('planner-fields').children.find(n=>n.textContent===label);
  const click=id=>get(id).onclick();
  function choose(){
    click('planner-new'); field('Browse saved recipes').value='0';button('Select recipe').onclick();
    field('Browse saved recipes').value='1';
  }
  return {ui,data,changes,downloads,field,click,get,choose};
}

test('browse preserves the pinned recipe, confirmation saves once, reopening only reads, stale edits cannot write',t=>{
  const f=fixture(t);f.choose();
  f.field('Prep note').value='Rinse first';assert.equal(f.changes.length,0);
  f.click('planner-confirm');assert.equal(f.changes.length,1);
  const entry=f.data.profile.plan[0];assert.equal(entry.recipeId,'r');assert.equal(entry.prep,'Rinse first');
  assert.deepEqual(entry.reference,{edition:'v1',category:'recipe',id:'r'});
  const controls=f.ui.controls(entry);
  controls.find(c=>c.textContent==='Open recipe').onclick();
  assert.equal(f.get('planner-heading').textContent,'Rice');f.click('planner-close');assert.equal(f.changes.length,1);
  controls.find(c=>c.textContent==='Edit').onclick();f.data.profile.plan=[];
  f.click('planner-confirm');assert.match(f.get('planner-error').textContent,/changed/);assert.equal(f.changes.length,1);
});

test('late catalogue, portion, date and permission changes reject the original confirmation',t=>{
  const f=fixture(t);
  for(const kind of ['withdrawn','edition','removed','NaN','zero','date','viewer','scope']){
    const prior=structuredClone(f.data.recipes);f.choose();
    if(kind==='withdrawn')f.data.recipes[0].provenance={status:'withdrawn'};
    if(kind==='edition')f.data.recipes[0].edition='next';
    if(kind==='removed')f.data.recipes.shift();
    if(kind==='NaN'||kind==='zero')f.field('Portions').value=kind==='NaN'?'Infinity':'0';
    if(kind==='date')f.field('Meal date').value='2026-02-30';
    if(kind==='viewer')f.data.writable=false;
    if(kind==='scope')f.data.scope='second';
    f.click('planner-confirm');assert.equal(f.changes.length,0,kind);assert.ok(f.get('planner-error').textContent,kind);
    f.click('planner-close');f.data.recipes=prior;f.data.writable=true;f.data.scope='first';
  }
});

test('selected-range preview keeps an empty first day and rechecks conflicts before applying',t=>{
  const f=fixture(t);
  f.data.profile.plan=[{id:'one',kind:'note',title:'Soak beans',date:'2026-11-21',slot:'Lunch',servings:2,prep:'Overnight'}];
  f.get('planner-from').value='2026-11-20';f.get('planner-through').value='2026-11-23';f.click('planner-range');
  f.get('planner-target').value='2026-12-01';f.click('planner-copy');
  assert.equal(f.changes.length,0);
  f.data.profile.plan.push({id:'two',kind:'note',title:'Soup',date:'2026-12-02',slot:'Lunch',servings:1});
  f.click('planner-confirm');assert.equal(f.changes.length,0);assert.match(f.get('planner-error').textContent,/changed/);
  f.click('planner-close');f.click('planner-copy');f.click('planner-confirm');
  assert.equal(f.changes.length,1);assert.equal(f.data.profile.plan[2].date,'2026-12-02');
  assert.equal(f.data.profile.plan[2].prep,'Overnight');
});

test('selected share and shopping outputs omit other days, members and prior receipts',t=>{
  const f=fixture(t);
  f.data.inventory=[];f.data.products={};
  Object.assign(f.data.recipes[0],{servings:1,ingredients:[{ingredient:'rice',quantity:20,unit:'g'}]});
  Object.assign(f.data.recipes[1],{servings:1,ingredients:[{ingredient:'peas',quantity:100,unit:'g'}]});
  f.data.profile.plan=[
    {id:'one',date:'2026-11-20',slot:'Lunch',recipeId:'r',prep:'Soak overnight',servings:2,memberIds:['private person']},
    {id:'two',date:'2026-11-21',slot:'Dinner',recipeId:'s',servings:2}
  ];
  f.data.profile.lastReceipt={id:'private receipt'};
  f.click('planner-range');f.click('planner-share');f.click('planner-list');
  assert.match(f.downloads[0][1],/Rice.*Soak overnight/);
  assert.doesNotMatch(f.downloads[0][1],/Soup|private/);
  assert.equal(f.downloads[1][1],'rice 40 g');
});

test('scratch template can be composed without creating a dated entry or recording actual intake',async t=>{
  const f=fixture(t);
  f.click('planner-scratch');f.field('Template name').value='Weekend';
  f.get('planner-fields').children.find(c=>c.textContent==='Add template meal').onclick();
  f.field('Entry type').value='menu';f.field('Entry type').onchange();f.field('Title').value='Family lunch';
  f.field('Meal date').value='2026-11-22';f.field('Prep note').value='Set table';f.click('planner-confirm');
  await Promise.resolve();assert.equal(f.changes.length,0);
  f.click('planner-confirm');assert.equal(f.changes.length,1);assert.equal(f.data.profile.plan.length,0);
  assert.deepEqual(f.data.profile.menuTemplates[0],{name:'Weekend',meals:[{kind:'menu',recipeId:'',title:'Family lunch',offset:0,slot:'Dinner',servings:2,prep:'Set table'}]});
});
