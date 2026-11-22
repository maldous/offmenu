import test from 'node:test';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import vm from 'node:vm';

test('negative lookup results on the actual product route reconcile only while owned',async()=>{
 const source=readFileSync(new URL('../../apps/web/src/app.js',import.meta.url),'utf8');
 const isolate=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
 const messaging=isolate('let scannerMessageRevision=0','function canEditCheckout');
 const transport=isolate('const PRODUCT_SOURCE_NOT_FOUND=', 'function trustedIngredient(');
 const apply=isolate('function autoAccept(','async function lookup(');
 const display=isolate('function displayAccepted(','$(\'lookup\').onclick');
 const setView=isolate('function setView(','function openWorkspace(');
 const close=source.split('\n').find(line=>line.startsWith("document.addEventListener('close',"));
 const scopeChange=source.match(/onScopeChange:\(\)=>\{(scannerMessageRevision\+\+;settledLookupAnnouncement=null;)/)[1];
 for(const scenario of ['visible','away','receipt','account','still-modal','input','error','new-item','editing','review-dismissed','void','scope','ended','key','identity','permission','outage','generic404']){
  class HTMLDialogElement {}
  const nodes=new Map(),el=id=>{if(!nodes.has(id))nodes.set(id,Object.assign(id.endsWith('-dialog')?new HTMLDialogElement():{},
   {hidden:false,open:false,value:'',addEventListener(event,cb){this[event]=cb}}));return nodes.get(id)};
  let closeEvent;
  const closeDialog=id=>{el(id).open=false;closeEvent({target:el(id)});};
  let release, speech=0, writes=0;const deferred=new Promise(r=>release=r),current={items:[{id:'queued',pending:true,needsReview:false}],mode:'shelf'};
  let seq=0;
  const context={$:el,KEY:'fictional',requestIdentity:{},editingId:null,session:current,
   // Today heading focus is scheduled by the surrounding UI and covered in Chromium.
   requestAnimationFrame:()=>1,
   HTMLDialogElement,document:{
    querySelector(){return [...nodes.values()].find(n=>n instanceof HTMLDialogElement&&n.open)||null},
    querySelectorAll(){return []},
    addEventListener(type,cb,capture){assert.equal(type,'close');assert.equal(capture,true);closeEvent=cb},
   },
   canEditCheckout:()=>scenario!=='permission'||!released,scannerScopeMatches:()=>true,scannerHandoffOperations:[],scannerHandoffReceipts:{},
   makeAutoLot:(code,p)=>({id:String(++seq),barcode:code,name:p?.name||'Pending'}),mappedIngredient:()=>null,trustedIngredient:()=>false,
   saveDraft:()=>{writes++;},renderBasket:()=>{},scanFeedback:()=>{},PRODUCTS:'fictional-products',lifecycleFixture:false,AbortSignal,encodeURIComponent,
   fetch:(url)=>{assert.match(url,/^\/api\/product\?barcode=0001$/);return deferred;},apiError:()=>new Error('unavailable'),t:x=>x,feedback:{speech:true},
   setLocalizedText(node,text){node.textContent=text},showLocalized(node,text){node.textContent=text},
   localizedLotName:lot=>lot.name,products:{},foodIcon:()=>'',renderNutrition:()=>{},pulseRegister:()=>{},
   renderFinalReceipt:()=>{},speakProduct:()=>speech++,stop:()=>{},findMeals:()=>{},
  };
  let released=false;
  const api=vm.runInNewContext([messaging,transport,apply,display,setView,close,'({autoAccept,msg,setView})'].join('\n'),context);
  api.autoAccept('0001');const pending=el('message').textContent;
  assert.equal(el('barcode').value,'0001','real displayAccepted wrote original code');
  if(scenario==='away')api.setView('meals');
  if(scenario==='receipt')el('finish-dialog').open=true;
  if(scenario==='account'||scenario==='still-modal')el('account-dialog').open=true;
  if(scenario==='still-modal')el('care-dialog').open=true;
  if(scenario==='input'){el('barcode').value='0123'; el('barcode').input();}
  if(scenario==='error')api.msg('New error');
  if(scenario==='new-item')api.autoAccept('0002',{name:'New review'});
  if(scenario==='editing'){context.editingId='fictional edit';el('product-heading').textContent='User review';}
  if(scenario==='review-dismissed')el('item-review').hidden=true;
  if(scenario==='void'){current.items.pop();api.msg('Voided');}
  if(scenario==='scope')vm.runInNewContext(scopeChange,context);
  if(scenario==='ended')context.session=null;
  const expectedCode=el('barcode').value,expectedReview=el('product-heading').textContent,expectedMessage=el('message').textContent;
  if(scenario==='key')context.KEY='other-key';
  if(scenario==='identity')context.requestIdentity={};
  released=true;
  const status=scenario==='outage'?502:404;const error=scenario==='generic404'?'route missing':'Product not found.';
  release({status,ok:false,json:async()=>({error})});await new Promise(resolve=>setImmediate(resolve));
  const terminal=scenario==='outage'||scenario==='generic404'?'Could not look up this barcode. Item kept for review.':'No details returned for this barcode. Item kept for review.';
  const immediate=['visible','outage','generic404'].includes(scenario);
  assert.equal(current.items[0].pending,true,scenario+' unrelated queued item');
  if(['key','identity','permission','ended'].includes(scenario)){assert.equal(writes,1,scenario);assert.equal(current.items[1].pending,true,scenario);}
  else if(scenario!=='void'){assert.equal(current.items[1].pending,false,scenario);assert.equal(current.items[1].needsReview,true,scenario);}
  assert.equal(el('barcode').value,expectedCode,scenario);
  assert.equal(el('message').textContent,immediate?terminal:expectedMessage,scenario);
  assert.equal(speech,0,scenario);
  if(!['visible'].includes(scenario))assert.equal(el('product-heading').textContent,expectedReview,scenario);
  if(['away','receipt','account','still-modal'].includes(scenario)){
   assert.equal(el('message').textContent,pending);
   if(scenario==='away')api.setView('checkout');
   else{
    closeEvent({target:el('barcode')});
    assert.equal(el('message').textContent,pending,'non-dialog close cannot consume completion');
    closeDialog(scenario==='receipt'?'finish-dialog':'account-dialog');
    if(scenario==='still-modal'){assert.equal(el('message').textContent,pending);closeDialog('care-dialog');}
   }
   assert.equal(el('message').textContent,terminal);
   assert.equal(el('product-heading').textContent,expectedReview);
   assert.equal(speech,0);
   api.msg('A later status');api.setView('checkout');
   assert.equal(el('message').textContent,'A later status');
  }
  if(scenario==='void')assert.equal(current.items.length,1);
 }
});
