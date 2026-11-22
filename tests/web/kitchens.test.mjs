import test from 'node:test';import assert from 'node:assert/strict';import {DatabaseSync} from 'node:sqlite';import {readFileSync} from 'node:fs';import {kitchenRoutes} from '../../apps/web/server/kitchens.mjs';
const db=new DatabaseSync(':memory:');db.exec(readFileSync(new URL('../../apps/web/server/schema.sql',import.meta.url),'utf8'));
function prepare(sql){return {bind(...args){return stmt(sql,args)},...stmt(sql,[])};}function stmt(sql,args){return {async first(){return db.prepare(sql).get(...args)||null;},async all(){return {results:db.prepare(sql).all(...args)};},async run(){const m=db.prepare(sql).run(...args);return {meta:{changes:Number(m.changes)}};}};}
const env={DB:{prepare,async batch(stmts){db.exec('BEGIN');try{const r=[];for(const s of stmts)r.push(await s.run());db.exec('COMMIT');return r;}catch(e){db.exec('ROLLBACK');throw e;}}}};
const helpers={verifiedUser:async request=>({id:request.headers.get('Authorization')}),boundedJSON:request=>request.json()};
const state={inventory:[],products:{},recipes:[],selections:[],profile:{country:'AU',units:'metric',servings:2,members:[{id:'m',name:'M',portion:1,age:20,weight:80,height:180,avoid:[],advisors:[]}]}};
async function call(path,user='owner',method='GET',body,origin='https://offmenu.aldous.info'){return kitchenRoutes(new Request('https://offmenu.aldous.info/api/kitchens'+path,{method,headers:{Authorization:user,Origin:origin,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined}),env,helpers);}
test('independent accounts join by single-use invitation; role, ownership, revision and revocation checks',async()=>{const created=await(await call('','owner','POST',{name:'Family',state})).json();const id=created.id;assert.equal((await call('/'+id+'/state','outsider')).status,403);const initial=await(await call('/'+id+'/state')).json();assert.equal(initial.state.profile.members,undefined);const invite=await(await call('/'+id+'/invites','owner','POST',{role:'editor'})).json();assert.equal((await call('/join','editor','POST',{token:invite.token})).status,200);assert.equal((await call('/join','other','POST',{token:invite.token})).status,400);assert.equal((await call('/'+id+'/state','editor','PUT',{revision:1,state})).status,200);assert.equal((await call('/'+id+'/state','owner','PUT',{revision:1,state})).status,409);const viewer=await(await call('/'+id+'/invites','owner','POST',{role:'viewer'})).json();await call('/join','viewer','POST',{token:viewer.token});assert.equal((await call('/'+id+'/state','viewer','PUT',{revision:2,state})).status,403);assert.equal((await call('/'+id+'/members','editor','DELETE',{userId:'viewer'})).status,403);assert.equal((await call('/'+id+'/members','owner','DELETE',{userId:'editor'})).status,200);assert.equal((await call('/'+id+'/state','editor')).status,403);assert.equal((await call('/'+id+'/members','owner','DELETE',{userId:'owner'})).status,400);assert.equal((await call('/'+id+'/invites','owner','POST',{role:'editor'},'https://other.example')).status,403);});
test('expired kitchen invitations cannot be redeemed',async()=>{const k=await(await call('','owner','POST',{name:'Other',state})).json();const invite=await(await call('/'+k.id+'/invites','owner','POST',{role:'editor'})).json();db.prepare('UPDATE kitchen_invites SET expires_at=0 WHERE kitchen_id=?').run(k.id);assert.equal((await call('/join','late','POST',{token:invite.token})).status,400);});

test('kitchen creation, update and legacy reads share inventory without exposing recipe ingredients',async()=>{
 const label='Private test ingredient';
 const recipe={id:'my-recipe',title:'Personal',source:'Personal',license:'Private',servings:1,
  ingredients:[{ingredient:label,quantity:1,unit:'g'}],instructions:[]};
 const inventory=[{id:'lot',barcode:'local:rice',name:'Shared rice',ingredient:'rice',quantity:1,unit:'g'}];
 const payload={...state,inventory,recipes:[recipe,{...recipe,id:'reviewed',provenance:{visibility:'private'}}]};
 const created=await call('','owner','POST',{name:'Inventory share',state:payload});
 assert.equal(created.status,201);
 const {id}=await created.json(),path='/'+id+'/state';
 const stored=()=>JSON.parse(db.prepare('SELECT state_json FROM kitchens WHERE id=?').get(id).state_json);
 assert.deepEqual(stored().recipes,[]);
 const invite=await(await call('/'+id+'/invites','owner','POST',{role:'viewer'})).json();
 assert.equal((await call('/join','recipient','POST',{token:invite.token})).status,200);
 const update=await call(path,'owner','PUT',{revision:1,state:payload});
 assert.equal(update.status,200);
 assert.deepEqual(stored().recipes,[]);
 db.prepare('UPDATE kitchens SET state_json=? WHERE id=?').run(JSON.stringify(payload),id);
 const response=await call(path,'recipient');
 assert.equal(response.status,200);
 const result=await response.json();
 assert.deepEqual(result.state.recipes,[]);
 assert.ok(!JSON.stringify(result).includes(label));
 assert.equal(result.state.inventory[0].name,'Shared rice');
});
