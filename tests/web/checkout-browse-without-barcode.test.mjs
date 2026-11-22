import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {setupCheckoutBrowse} from '../../apps/web/src/checkout-browse.js';

function fixture(){
  const elements=new Map(),focus=[],moves=[],ownedCode={value:'unsent'},message={textContent:'unchanged'};
  const $=id=>{if(!elements.has(id))elements.set(id,{hidden:false,focus:()=>focus.push(id)});return elements.get(id);};
  const session={items:[{id:'already-staged',pending:true}]};
  let scope={key:'guest',identity:{},epoch:1,session}, dialog=false, render, afterView=()=>{};
  const setView=view=>{moves.push(view);for(const name of ['meals','shelves','checkout'])$(name+'-page').hidden=view!==name;afterView();};
  setView('checkout');moves.length=0;
  setupCheckoutBrowse({$,getScope:()=>scope,setView,hasDialog:()=>dialog,observe:callback=>{render=callback;}});
  return {$,focus,moves,session,ownedCode,message,render,setView,
    setScope:next=>{scope=next?{...scope,...next}:null;},dialog:next=>{dialog=next;},
    afterView:fn=>{afterView=fn;}};
}

test('same-document Menu and Pantry round-trips preserve the staged row and restore the originating control',()=>{
  for(const [label,view] of [['menu','meals'],['pantry','shelves']]){
    const f=fixture();
    f.$('checkout-browse-'+label).onclick();
    assert.equal(f.$('checkout-return-'+label).hidden,false);
    assert.equal(f.$(view+'-page').hidden,false);
    if(label==='pantry')assert.equal(f.focus[0],'checkout-pantry-heading');
    f.$('checkout-return-'+label).onclick();
    assert.deepEqual(f.moves,[view,'checkout']);
    assert.equal(f.$('checkout-return-'+label).hidden,true);
    assert.equal(f.focus.at(-1),'checkout-browse-'+label);
    assert.deepEqual(f.session.items,[{id:'already-staged',pending:true}]);
    assert.equal(f.ownedCode.value,'unsent');assert.equal(f.message.textContent,'unchanged');
  }
});
test('shared/changed scopes and session replacements cannot replay an old Guest return',()=>{
  for(const next of [null,{key:'different'},{identity:{}},{epoch:2},{session:{items:[]}}]){
    const f=fixture();f.$('checkout-browse-menu').onclick();f.setScope(next);
    f.$('checkout-return-menu').onclick();
    assert.deepEqual(f.moves,['meals']);assert.equal(f.$('checkout-return-menu').hidden,true);assert.deepEqual(f.focus,[]);
  }
  const f=fixture();f.$('checkout-browse-menu').onclick();f.afterView(()=>f.setScope({epoch:2}));
  f.$('checkout-return-menu').onclick();assert.deepEqual(f.focus,[]);
});
test('modal blocks switching, and leaving the destination by another view drops the return',()=>{
  const f=fixture();f.dialog(true);f.$('checkout-browse-menu').onclick();assert.deepEqual(f.moves,[]);
  f.dialog(false);f.$('checkout-browse-menu').onclick();f.dialog(true);
  f.$('checkout-return-menu').onclick();assert.deepEqual(f.moves,['meals']);
  f.dialog(false);f.setView('shelves');f.render();f.setView('meals');f.render();
  assert.equal(f.$('checkout-return-menu').hidden,true);
});
test('exact application wire mounts only on normal entry and contains no route, permission, lookup or write action',()=>{
  const app=readFileSync(new URL('../../apps/web/src/app.js',import.meta.url),'utf8');
  const html=readFileSync(new URL('../../apps/web/assets/index.html',import.meta.url),'utf8');
  const route=app.split("if(!lifecycleFixture&&location.pathname==='/')setupCheckoutBrowse(")[1]?.split('\n});')[0];
  assert.match(route,/!user&&!demoMode&&!sharing\.active\(\)/);
  assert.match(route,/setView,hasDialog/);
  assert.doesNotMatch(route,/fetch\(|getProduct|startCamera|setItem|location\.assign/);
  for(const id of ['checkout-no-barcode','checkout-return-menu','checkout-return-pantry'])assert.match(html,new RegExp('id="'+id+'"[^>]*hidden'));
});
