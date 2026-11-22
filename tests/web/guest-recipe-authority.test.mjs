import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createGuestRecipeAuthority} from '../../apps/web/src/guest-recipe-authority.mjs';
const actor={kind:'guest',scope:'guest-local',epoch:'scope-a'};
const op=(operation,expectedRevision,title)=>({operation,expectedRevision,payload:{id:'fixture',title}});
function fixture(){
 let record={version:1,scope:actor.scope,revision:0,state:{recipes:[]},receipts:[]},active=true,mode='normal',calls=0,hide=false;
 const store={
  async read(){if(hide)throw Error('read unavailable');return structuredClone(record);},
  async compareAndCommit(scope,rev,next){
   calls++;
   if(scope!==record.scope||rev!==record.revision)return 'conflict';
   if(mode==='abort')return 'aborted';
   record=structuredClone(next);
   if(mode==='lost'){hide=true;throw Error('unknown');}
   if(mode==='leave')active=false;
   return 'committed';
  },
 };
 const make=(owner=actor)=>createGuestRecipeAuthority({owner,store,scopeIsCurrent:()=>active,
  normalize:x=>{if(typeof x?.title!=='string')throw Error('invalid');return {id:x.id,title:x.title};},
  fingerprint:x=>createHash('sha256').update(JSON.stringify(x)).digest('hex'),
 });
 return {make,change(x){mode=x},show(){hide=false},record:()=>structuredClone(record),calls:()=>calls};
}
const reduce=(s,row)=>({...s,recipes:[row]});
test('durable checked commit, revision monotonic, same operation is idempotent and different payload conflicts',async()=>{
 const f=fixture(),a=f.make(),b=f.make();
 assert.deepEqual(await a.commit(op('one',0,'A'),reduce),{status:'committed',revision:1});
 assert.equal((await a.commit(op('one',0,'A'),()=>assert.fail())).status,'committed');
 assert.equal((await a.commit(op('one',0,'B'),()=>assert.fail())).status,'operation-conflict');
 assert.equal((await b.commit(op('two',0,'B'),()=>assert.fail())).status,'stale');
 assert.equal(f.calls(),1);assert.equal(f.record().revision,1);
});
test('unknown acknowledgment does not retry; exact later proof can reconcile, absence cannot',async()=>{
 const f=fixture();const a=f.make();f.change('lost');
 assert.equal((await a.commit(op('one',0,'A'),reduce)).status,'unverified');
 f.show();
 assert.equal((await a.reconcile(op('unknown',0,'A'))).status,'unverified');
 assert.equal((await a.reconcile(op('one',0,'B'))).status,'operation-conflict');
 assert.deepEqual(await a.reconcile(op('one',0,'A')),{status:'committed',revision:1});
 assert.equal(f.calls(),1);
});
test('explicit abort and actor departure never acknowledge a successful import',async()=>{
 const f=fixture(),a=f.make();f.change('abort');
 assert.equal((await a.commit(op('one',0,'A'),reduce)).status,'not-committed');
 assert.equal(f.record().revision,0);
 f.change('leave');
 assert.equal((await a.commit(op('two',0,'B'),reduce)).status,'scope-changed');
 assert.equal((await a.reconcile(op('two',0,'B'))).status,'scope-changed');
 assert.throws(()=>f.make({...actor,kind:'demo'}),TypeError);
 assert.equal(f.record().revision,1);
});
