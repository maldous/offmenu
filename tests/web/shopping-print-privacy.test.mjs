import assert from 'node:assert/strict';
import test from 'node:test';
import { buildDocument } from '../../apps/web/src/documents.js';
function fixture(){
  return { inventory:[], products:[], date:'2026-11-23', usePantry:false,
    profile:{country:'PRIVATE-COUNTRY',shopping:[{name:'ordinary <label>',amount:'2 packs',checked:true,privateDetail:'PRIVATE-ROW-EXTRA'}],shoppingChecked:[],members:[{id:'test',name:'PRIVATE-MEMBER'}],plan:[{date:'2026-11-23',slot:'dinner',recipeId:'synthetic',servings:1}]},
    recipes:[{id:'synthetic',title:'PRIVATE-DISH',servings:1,ingredients:[{ingredient:'ordinary rice',quantity:100,unit:'g'},{ingredient:'PRIVATE-FALLBACK',raw:'PRIVATE-SOURCE-NOTE',quantity:null,unit:null}],nutrition:{}}] };
}
test('shopping print excludes profile and unresolved source text, retains escaped measured and manual rows',()=>{
  const data=fixture(), before=structuredClone(data);
  const output=buildDocument('shopping',data,{forPrint:true}).body;
  assert.match(output,/ordinary rice/);
  assert.match(output,/100 g/);
  assert.match(output,/ordinary &lt;label&gt;/);
  assert.match(output,/2 packs · collected/);
  assert.match(output,/unmeasured ingredient entries need recipe review/);
  assert.doesNotMatch(output,/PRIVATE-|Review source quantity/);
  assert.deepEqual(data,before);
});
test('shopping preview is unchanged and other document print uses its original projection',()=>{
  const data=fixture();
  const preview=buildDocument('shopping',data).body;
  assert.match(preview,/PRIVATE-COUNTRY/);
  assert.match(preview,/PRIVATE-SOURCE-NOTE/);
  const ordinary=buildDocument('receipt',data).body;
  assert.match(ordinary,/PRIVATE-COUNTRY/);
  const stripPreparationTime = body => body.replace(/(<p class="doc-meta">.*?<\/span> ).*?( · PRIVATE-COUNTRY)/, '$1$2');
  assert.equal(stripPreparationTime(buildDocument('receipt',data,{forPrint:true}).body),stripPreparationTime(ordinary));
});
