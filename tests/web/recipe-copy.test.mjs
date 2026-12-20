import test from 'node:test';
import assert from 'node:assert/strict';
import {addIndependentCopies,previewRequests} from '../../apps/web/src/recipe-copy.js';
test('late previews are bound to the selected revision and recipient session',()=>{
 let recipient={id:'a'};const requests=previewRequests(()=>recipient);
 const first=requests.start(1);assert.equal(first(2),false);requests.cancel();assert.equal(first(1),false);
 const second=requests.start(1),third=requests.start(1);assert.equal(second(1),false);assert.equal(third(1),true);
 recipient={id:'b'};assert.equal(third(1),false);
});
test('repeated import preserves an existing independently edited copy',()=>{
 const existing=[{id:'a',title:'My edit'}];
 assert.equal(addIndependentCopies(existing,[{id:'a',title:'Earlier copy'}]),existing);
});
