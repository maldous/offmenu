import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
const src=readFileSync(new URL('../../apps/web/src/insights-ui.js',import.meta.url),'utf8');
const markup=readFileSync(new URL('../../apps/web/assets/index.html',import.meta.url),'utf8');
const handler=src.split('\n').find(line=>line.startsWith("$('shopping-add-form').onsubmit="));
function fixture(save=()=>{}){
 let writes=0,renders=0,focus=0,warnings=0,n=0;
 const name={value:'',focus(){focus++},reportValidity(){warnings++;return false;}},amount={value:'1 pack'},form={}, profile={shopping:[{id:'original',name:'Existing'}]};
 runInNewContext(handler,{$:id=>({'shopping-name':name,'shopping-amount':amount,'shopping-add-form':form})[id],
 data:()=>({profile}),persist:()=>{save();writes++;},renderShopping:()=>renders++,crypto:{randomUUID:()=>String(++n)}});
 return {name,amount,profile,submit(value){name.value=value;form.onsubmit({preventDefault(){}});},calls:()=>[writes,renders,focus,warnings]};
}
test('whitespace-only manual name makes no list write and reports the native required input',()=>{
 assert.match(markup,/<input id="shopping-name"[^>]*\brequired\b/);
 const f=fixture(); f.submit(' \u00a0\t ');
 assert.deepEqual(f.calls(),[0,0,1,1],'Blank manual row must not be written');
 assert.equal(f.profile.shopping.length,1); assert.equal(f.name.value,''); assert.equal(f.amount.value,'1 pack');
});
test('trimmed duplicate labels remain separately identified and no note is synthesized',()=>{
 const f=fixture(); f.submit('  Rice '); f.amount.value=''; f.submit('Rice');
 assert.deepEqual(f.calls(),[2,2,0,0]); assert.equal(f.profile.shopping.length,3); assert.equal(f.profile.shopping[1].name,'Rice');
 assert.equal(f.profile.shopping[1].amount,'1 pack'); assert.equal(f.profile.shopping[2].amount,''); assert.notEqual(f.profile.shopping[1].id,f.profile.shopping[2].id);
});

test('failed persistence preserves the original list and draft for a single clean retry',()=>{
 for(const initiallyAbsent of [false,true]){
  let attempts=0;
  const f=fixture(()=>{if(++attempts===1)throw Error('synthetic persistence failure');});
  if(initiallyAbsent)delete f.profile.shopping;
  const before=f.profile.shopping;
  assert.throws(()=>f.submit('Rice'),/synthetic persistence failure/);
  assert.equal(Object.hasOwn(f.profile,'shopping'),!initiallyAbsent);
  assert.equal(f.profile.shopping,before);
  if(before)assert.deepEqual(before,[{id:'original',name:'Existing'}]);
  assert.deepEqual(f.calls(),[0,0,0,0]);
  assert.equal(f.name.value,'Rice');assert.equal(f.amount.value,'1 pack');
  f.submit(f.name.value);
  assert.deepEqual(f.calls(),[1,1,0,0]);
  assert.equal(f.profile.shopping.length,initiallyAbsent?1:2);
  assert.equal(f.profile.shopping.at(-1).name,'Rice');
  assert.equal(f.profile.shopping.at(-1).amount,'1 pack');
 }
});
