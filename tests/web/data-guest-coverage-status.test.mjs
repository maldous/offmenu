import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const src=readFileSync(new URL('../../apps/web/src/data-ui.js',import.meta.url),'utf8');
const body=src.slice(src.indexOf('async function render(){'),src.indexOf('\nfunction renderSources(){'));
function fixture(coverage) {
 const note={textContent:'',append(...children){this.textContent+=children.map(x=>typeof x==='string'?x:x.textContent).join('');}};
 const requests=[], sampled=[];
 let generation=1,sourceCounts={previous:42},connections=[];
 const reset=()=>{},signed=()=>false, renderSources=()=>sampled.push({...sourceCounts});
 const $=()=>note,t=x=>x,el=()=>({textContent:''}),document={createTextNode:x=>x};
 const setLocalizedText=(el,value)=>{el.textContent=value;};
 const api=async path=>{requests.push(path);if(coverage instanceof Error)throw coverage; return coverage;};
 return {render:eval(body+'\nrender'),note,requests,sampled};
}
test('Guest can browse directory without login; invalid/failed coverage is explicit and stale counts are cleared',async()=>{
 for(const input of [new Error('unavailable'),{publicRecordCounts:[{source_id:'x',records:'2'}]},{}]){
  const f=fixture(input);await f.render();
  assert.deepEqual(f.requests,['/api/data/coverage']);
  assert.deepEqual(f.sampled,[{}]);
  assert.match(f.note.textContent,/Browse public sources without signing in/);
  assert.match(f.note.textContent,/Coverage details are unavailable/);
 }
});
test('valid coverage counts display but do not promise any lookup will succeed',async()=>{
 const f=fixture({publicRecordCounts:[{source_id:'x',records:2}]});await f.render();
 assert.deepEqual(f.requests,['/api/data/coverage']);
 assert.deepEqual(f.sampled,[{},{x:2}]);
 assert.match(f.note.textContent,/Availability varies by source/);
 assert.doesNotMatch(f.note.textContent,/work without login|Coverage details are unavailable/);
});
