import {recordCheckoutAward} from '/apps/web/src/private-award-ledger-port.js';
const req=r=>new Promise((resolve,reject)=>{r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)});
const opening=indexedDB.open('synthetic-uif510-only',1);
opening.onupgradeneeded=()=>opening.result.createObjectStore('scope');
const db=await req(opening);
window.closeFixture=()=>db.close();
const scope={key:'Test kitchen',identity:{owner:'Test actor'}};
const key=JSON.stringify([scope.identity.owner,scope.key]);
const act=(method,arg)=>new Promise((resolve,reject)=>{
 const raw=db.transaction('scope',method==='read'?'readonly':'readwrite'), store=raw.objectStore('scope');
 const read=store.get(key); let result=null;
 raw.oncomplete=()=>resolve(result);
 raw.onabort=()=>reject(raw.error??new Error('fixture transaction aborted'));
 read.onsuccess=()=>{
  const doc=read.result??{consent:false,rows:[]};
  if(method==='read'){result=doc;return}
  if(method==='consent'){doc.consent=arg;store.put(doc,key);return}
  result=arg.callback({currentScope:scope,consent:doc.consent,canEdit:true,
   completedOperations:()=>doc.rows.map(row=>row.checkoutId),
   awardedIds:()=>doc.rows.map(row=>row.awardId),
   insert:row=>doc.rows.push(row)});
  if(result===null)return;
  const put=store.put(doc,key);
  if(arg.abort)put.onsuccess=()=>raw.abort();
 };
});
window.fixture={
 read:()=>act('read'),
 consent:enabled=>act('consent',enabled),
 checkout:(id,abort=false)=>recordCheckoutAward({transact(_scope,callback){
  return act('transact',{callback,abort});
 }},{scope,trigger:'confirm-finish',receipt:{id,mode:'shelf',stockSaved:true,receiptSaved:true}})
};
