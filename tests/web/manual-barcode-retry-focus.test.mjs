import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

test('Guest Find puts focus back on an invalid typed barcode without changing the field or staging',async()=>{
 const source=readFileSync(new URL('../../apps/web/src/app.js',import.meta.url),'utf8');
 const lookup=source.match(/^async function lookup\(\)\{.*\}$/m)?.[0];
 assert.ok(lookup,'execute the isolated explicit Find handler only');
 const field={value:'12',focus(){calls.push('input-focused')}};
 const calls=[];
 const invoke=vm.runInNewContext(lookup+';lookup',{
  lifecycleFixture:false,location:{pathname:'/'},$:(id)=>{assert.equal(id,'barcode');return field;},
  products:Object.create(null),autoAccept:()=>assert.fail('must not stage an invalid barcode'),
  openRetainedScanner:()=>assert.fail('Guest lane should not navigate'),t:key=>key,
  msg:key=>calls.push(key),
 });
 await invoke();
 assert.deepEqual(calls,['input-focused','Enter a barcode with 4–32 digits.']);
 assert.equal(field.value,'12');
});

function guestFindFixture(raw, accept, pathname = '/'){
 const source=readFileSync(new URL('../../apps/web/src/app.js',import.meta.url),'utf8');
 const lookup=source.match(/^async function lookup\(\)\{.*\}$/m)?.[0];
 assert.ok(lookup,'execute the isolated Find handler only');
 const field={value:raw};
 const admitted=[],routed=[];
 const run=vm.runInNewContext(lookup+';lookup',{
  lifecycleFixture:false,location:{pathname},$:(id)=>{assert.equal(id,'barcode');return field;},
  products:Object.create(null),autoAccept:code=>{admitted.push(code);return accept(field,code);},
  openRetainedScanner:value=>routed.push(value),t:key=>key,msg:()=>assert.fail('valid lexical fixture must not see format error')
 });
 return {field,admitted,routed,run};
}

test('Guest Find retains the full typed string if checkout refuses admission',async()=>{
 const f=guestFindFixture(' 0004 ',()=>false);
 await f.run();
 assert.deepEqual(f.admitted,['0004']);
 assert.equal(f.field.value,' 0004 ');
});

test('Guest Find does not clear a different value entered while an accepted barcode was staging',async()=>{
 const f=guestFindFixture('0004',field=>{field.value='0005';return true;});
 await f.run();
 assert.deepEqual(f.admitted,['0004']);
 assert.equal(f.field.value,'0005');
});

test('Guest Find clears a successful unchanged value and the same normalized display echo',async()=>{
 for(const accept of [()=>true,(field,code)=>{field.value=code;return true;}]){
  const f=guestFindFixture(' 0004 ',accept);
  await f.run();
  assert.deepEqual(f.admitted,['0004']);
  assert.equal(f.field.value,'');
 }
});

test('retained scanner navigation still hands off the exact raw field without staging in Guest Find',async()=>{
 const f=guestFindFixture(' 0004 ',()=>assert.fail('retained route owns admission'),'/kitchen.html');
 await f.run();
 assert.deepEqual(f.routed,[' 0004 ']);
 assert.deepEqual(f.admitted,[]);
 assert.equal(f.field.value,' 0004 ');
});
