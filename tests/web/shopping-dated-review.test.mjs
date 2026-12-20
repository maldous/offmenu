import test from 'node:test';
import assert from 'node:assert/strict';
import {shoppingItems} from '../../apps/web/src/integrations.js';
import {validateInsights} from '../../apps/web/src/insights-model.js';
import {setupInsights} from '../../apps/web/src/insights-ui.js';

class Element {
  children=[];
  textContent='';
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;}
  get text(){return [this.textContent,...this.children.map(child=>child.text)].join(' ');}
}

test('dated shopping review keeps each catalogue ingredient, unresolved choice and unavailable meal with its occurrence',()=>{
  const nextDate='2026-10-15', entry={id:'meal-0',recipeId:'catalog:rice',date:'2026-10-14',servings:1};
  const catalog={id:entry.recipeId,title:'Rice bowl',servings:1,ingredients:[
    {ingredient:'rice',quantity:100,unit:'g'},{ingredient:'review:seasoning',raw:'Seasoning',quantity:null}
  ]};
  const stock=[{id:'lot',ingredient:'rice',quantity:125,unit:'g'}],before=structuredClone(stock);
  const review=(plan,usePantry)=>shoppingItems({plan},[catalog],stock,{},entry.date,usePantry,{datedReview:true});
  assert.deepEqual(review([],true),[]);
  const plan=[entry,{...entry,id:'meal-1',date:nextDate},{...entry,id:'meal-2',recipeId:'missing',date:nextDate}];
  const rows=review(plan,false);
  assert.deepEqual(rows.map(r=>[r.mealId,r.date,r.recipeId,r.kind,r.amount]),[
    ['meal-0',entry.date,catalog.id,'planned','100 g'],['meal-0',entry.date,catalog.id,'review','Review source quantity'],
    ['meal-1',nextDate,catalog.id,'planned','100 g'],['meal-1',nextDate,catalog.id,'review','Review source quantity'],
    ['meal-2',nextDate,'missing','unavailable','Recipe no longer available']
  ]);
  assert.equal(new Set(rows.map(r=>r.id)).size,5);
  assert.deepEqual(review(plan,true).filter(r=>r.kind==='planned').map(r=>[r.mealId,r.quantity]),[['meal-1',75]]);
  assert.deepEqual(stock,before);
});

test('long opaque inputs round-trip through the existing shopping check format',()=>{
  const date='2026-11-16',ingredient='Exact|opaque:'.repeat(35);
  const profile={plan:[{id:'entry',recipeId:'recipe',date,servings:1}],shoppingChecked:['planned:rice|g']};
  const recipe={id:'recipe',servings:1,ingredients:[{ingredient,unit:'g',quantity:2}]};
  const row=()=>shoppingItems(profile,[recipe],[],{},date,false,{datedReview:true})[0];
  const current=row();
  assert.equal(current.checked,false);
  profile.shoppingChecked.push(current.id);
  assert.deepEqual(validateInsights(profile).shoppingChecked,profile.shoppingChecked);
  assert.equal(row().checked,true);
  recipe.ingredients[0].quantity=3;
  assert.equal(row().checked,false);
});

test('shopping checkbox confirms only the displayed dated occurrence against the current profile',()=>{
  const previous=globalThis.document,nodes=new Map();
  const doc={createElement:()=>new Element(),getElementById:id=>{
    if(!nodes.has(id))nodes.set(id,new Element());
    return nodes.get(id);
  }};
  globalThis.document=doc;
  try {
    const entry={id:'meal-0',recipeId:'rice-bowl',date:'2026-10-14',servings:1};
    const next={...entry,id:'meal-1',date:'2026-10-15'};
    const recipe={id:entry.recipeId,title:'Rice bowl',servings:1,ingredients:[
      {ingredient:'rice',unit:'g',quantity:100},{ingredient:'seasoning',raw:'Seasoning',quantity:null}
    ]};
    let profile={plan:[entry,next]},writes=0;
    const ui=setupInsights({getData:()=>({profile,recipes:[recipe],inventory:[],products:{},date:entry.date}),
      persist:()=>writes++,today:()=>entry.date});
    const list=doc.getElementById('shopping-checklist');
    ui.renderShopping();
    assert.match(list.children[0].text,/2026-10-14 · Rice bowl · rice/);
    assert.match(list.children[2].text,/2026-10-15 · Rice bowl · rice/);
    const change=check=>{check.checked=true;check.onchange();};
    change(list.children[0].children[0]);
    assert.equal(writes,1);
    ui.renderShopping();
    assert.deepEqual(list.children.map(row=>row.children[0].checked),[true,false,false,false]);
    const original=profile.shoppingChecked.slice();
    const reject=(row,edit)=>{
      ui.renderShopping();
      const pending=list.children[row].children[0];
      edit();change(pending);
      assert.equal(writes,1);
      assert.deepEqual(profile.shoppingChecked,original);
      assert.match(doc.getElementById('integration-notice').text,/Shopping list changed/);
    };
    reject(3,()=>{recipe.ingredients[1].ingredient='another-seasoning';}); // same display
    reject(2,()=>{next.servings=2;recipe.servings=2;}); // same scaled demand
    reject(2,()=>{recipe.ingredients[0].unit='ml';});
    reject(2,()=>{next.date='2026-10-16';});
    reject(2,()=>{profile=structuredClone(profile);});
    reject(2,()=>{profile.plan.pop();});
    assert.equal(list.children.length,2);
  } finally {globalThis.document=previous;}
});
