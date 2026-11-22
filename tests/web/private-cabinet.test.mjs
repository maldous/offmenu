import assert from 'node:assert/strict';
import test from 'node:test';
import {milestones} from '../../apps/web/src/insights-model.js';
import {renderPrivateCabinet} from '../../apps/web/src/insights-ui.js';

test('kitchen trophies group existing earned and available milestones without rendering raw kitchen data or sharing controls',()=>{
 const document={createElement(tag){return {tag,ownerDocument:document,children:[],attributes:{},textContent:'',
  setAttribute(k,v){this.attributes[k]=v}, append(...nodes){this.children.push(...nodes)},replaceChildren(...nodes){this.children=nodes}}}};
 const root=document.createElement('div');
 const flatten=node=>[node,...node.children.flatMap(flatten)];
 renderPrivateCabinet(root,milestones({},[]));
 assert.match(root.children[0].textContent,/stay private/);
 assert.equal(root.children[1].textContent,'Earned trophies');
 assert.match(root.children[2].textContent,/No trophies earned yet/);
 assert.equal(root.children[4].children.length,6);
 const fakePrivate='Synthetic household detail must not render';
 renderPrivateCabinet(root,milestones({lastReceipt:{id:fakePrivate},members:[{name:fakePrivate}]},[]));
 assert.equal(root.children[2].children.length,1);
 assert.equal(root.children[4].children.length,5);
 assert.equal(root.children[2].children[0].children[1].textContent,'Shelf starter');
 assert.equal(root.children[2].children[0].children[0].attributes['aria-hidden'],'true');
 assert.ok(flatten(root).every(node=>!node.textContent.includes(fakePrivate)&&!['a','button'].includes(node.tag)));
});
