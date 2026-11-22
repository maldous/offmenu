import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
const app=readFileSync(new URL('../../apps/web/src/app.js',import.meta.url),'utf8');

test('only the product endpoint explicit miss marker signals a source miss',async()=>{
 let response;
 const c={lifecycleFixture:false,fetch:async()=>response,apiError:()=>new Error('not usable'),AbortSignal};
 const start=app.indexOf('const PRODUCT_SOURCE_NOT_FOUND=');
 const end=app.indexOf('function suggest(',start);
 runInNewContext(app.slice(start,end)+'globalThis.read=jsonFetch;globalThis.miss=PRODUCT_SOURCE_NOT_FOUND;',c);
 const report=(status,body)=>{response=new Response(JSON.stringify(body),{status});};
 const product=()=>c.read('/api/product?barcode=0003',{productLookup:true});
 report(404,{error:'Product not found.'});await assert.rejects(product(),e=>e===c.miss);
 await assert.rejects(c.read('/api/other'),e=>e!==c.miss);
 report(404,{error:'Unrelated route'});await assert.rejects(product(),e=>e!==c.miss);
 report(502,{error:'Product not found.'});await assert.rejects(product(),e=>e!==c.miss);
 report(200,{status:0});assert.equal((await product()).status,0);
 assert.match(app,/if\(latestAcceptedId===lot.id\)msg\(error===PRODUCT_SOURCE_NOT_FOUND/);
});
