import test from 'node:test';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import vm from 'node:vm';

test('deferred hydration resolves only the live announcement owned by the current drawer, scope and row',async()=>{
 const source=readFileSync(new URL('../../apps/web/src/app.js',import.meta.url),'utf8');
 const isolate=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
 const messaging=isolate('let scannerMessageRevision=0;','function canEditCheckout');
 assert.match(source,/onScopeChange:\(\)=>\{scannerMessageRevision\+\+/);
 const apply=isolate('function autoAccept(','async function lookup(');
 for(const scenario of ['same','new-input','new-error','new-item','void','scope','scope-reselect','identity','hidden','receipt','ended']){
  const nodes=new Map();
  const el=id=>{if(!nodes.has(id))nodes.set(id,{hidden:false,addEventListener(_,fn){this.input=fn}});return nodes.get(id)};
  let respond;
  const answer=new Promise(r=>respond=r), current={items:[],mode:'shelf'};
  let nextId=0;
  const context={$:el,KEY:'fictional-kitchen',requestIdentity:{},
   setLocalizedText(node,text){node.textContent=text},session:current,
   canEditCheckout:()=>true,scannerScopeMatches:()=>true,scannerHandoffOperations:[],scannerHandoffReceipts:{},
   makeAutoLot:(_code,p)=>({id:String(++nextId),name:p?.name}),mappedIngredient:()=>null,trustedIngredient:()=>false,
   saveDraft:()=>{},renderBasket:()=>{},scanFeedback:()=>{},displayAccepted(lot){context.latestAcceptedId=lot.id},
   getProduct:()=>answer,t:x=>x,feedback:{},renderFinalReceipt:()=>{},
  };
  const fn=vm.runInNewContext(messaging+apply+';({autoAccept,msg})',context);
  fn.autoAccept('0001');
  if(scenario==='new-input')el('barcode').input();
  if(scenario==='new-error')fn.msg('New error');
  if(scenario==='new-item')fn.autoAccept('0002',{name:'Synthetic newer item'});
  if(scenario==='void'){current.items.pop();fn.msg('Voided');}
  if(scenario==='scope')context.KEY='other-kitchen';
  if(scenario==='identity')context.requestIdentity={};
  if(scenario==='hidden')el('checkout-page').hidden=true;
  if(scenario==='receipt')el('finish-dialog').open=true;
  if(scenario==='ended')context.session=null;
  if(scenario==='scope-reselect')vm.runInNewContext('scannerMessageRevision++;',context);
  const message=el('message').textContent;
  respond({name:'Synthetic settled item'});
  await Promise.resolve();await Promise.resolve();
  assert.equal(el('message').textContent,scenario==='same'?'Accepted. Next item, please.':message,scenario);
  if(scenario==='same')assert.equal(current.items[0].pending,false);
  if(scenario==='void')assert.equal(current.items.length,0);
 }
});
