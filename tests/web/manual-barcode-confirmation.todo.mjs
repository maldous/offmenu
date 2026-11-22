import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

test('manual Find without an authoritative match must retain the code and never invoke staging',()=>{
 const source=readFileSync(new URL('../../apps/web/src/app.js',import.meta.url),'utf8');
 const lookup=source.match(/^async function lookup\(\)\{.*\}$/m)?.[0];
 assert.ok(lookup,'extract exact branded Guest Find handler, not camera pipeline');
 const field={value:'00000000'}, writes=[];
 const invoke=vm.runInNewContext(lookup+';lookup',{
  lifecycleFixture:false,location:{pathname:'/'},$:()=>field,
  products:Object.create(null),autoAccept:(...args)=>writes.push(args),
  t:key=>key,msg:()=>{},
 });
 return (async()=>{
  await invoke();
  assert.deepEqual(writes,[],'a typed valid barcode absent from cache must not invoke staging');
  assert.equal(field.value,'00000000','retain original characters for explicit retry or manual confirmation');
 })();
});
