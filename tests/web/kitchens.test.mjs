import test from 'node:test';import assert from 'node:assert/strict';import {DatabaseSync} from 'node:sqlite';import {readFileSync} from 'node:fs';import {kitchenRoutes} from '../../apps/web/server/kitchens.mjs';
const db=new DatabaseSync(':memory:');db.exec(readFileSync(new URL('../../apps/web/server/schema.sql',import.meta.url),'utf8'));
function prepare(sql){return {bind(...args){return stmt(sql,args)},...stmt(sql,[])};}function stmt(sql,args){return {async first(){return db.prepare(sql).get(...args)||null;},async all(){return {results:db.prepare(sql).all(...args)};},async run(){const m=db.prepare(sql).run(...args);return {meta:{changes:Number(m.changes)}};}};}
const env={DB:{prepare,async batch(stmts){db.exec('BEGIN');try{const r=[];for(const s of stmts)r.push(await s.run());db.exec('COMMIT');return r;}catch(e){db.exec('ROLLBACK');throw e;}}}};
const helpers={verifiedUser:async request=>({id:request.headers.get('Authorization')}),boundedJSON:request=>request.json()};
const state={inventory:[],products:{},recipes:[],selections:[],profile:{country:'AU',units:'metric',servings:2,members:[{id:'m',name:'M',portion:1,age:20,weight:80,height:180,avoid:[],advisors:[]}]}};
async function call(path,user='owner',method='GET',body,origin='https://offmenu.aldous.info'){return kitchenRoutes(new Request('https://offmenu.aldous.info/api/kitchens'+path,{method,headers:{Authorization:user,Origin:origin,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined}),env,helpers);}
test('independent accounts join by single-use invitation; role, ownership, revision and revocation checks',async()=>{const created=await(await call('','owner','POST',{name:'Family',state})).json();const id=created.id;assert.equal((await call('/'+id+'/state','outsider')).status,403);const initial=await(await call('/'+id+'/state')).json();assert.equal(initial.state.profile.members,undefined);const invite=await(await call('/'+id+'/invites','owner','POST',{role:'editor'})).json();assert.equal((await call('/join','editor','POST',{token:invite.token})).status,200);assert.equal((await call('/join','other','POST',{token:invite.token})).status,400);assert.equal((await call('/'+id+'/state','editor','PUT',{revision:1,state})).status,200);assert.equal((await call('/'+id+'/state','owner','PUT',{revision:1,state})).status,409);const viewer=await(await call('/'+id+'/invites','owner','POST',{role:'viewer'})).json();await call('/join','viewer','POST',{token:viewer.token});assert.equal((await call('/'+id+'/state','viewer','PUT',{revision:2,state})).status,403);assert.equal((await call('/'+id+'/members','editor','DELETE',{userId:'viewer'})).status,403);assert.equal((await call('/'+id+'/members','owner','DELETE',{userId:'editor'})).status,200);assert.equal((await call('/'+id+'/state','editor')).status,403);assert.equal((await call('/'+id+'/members','owner','DELETE',{userId:'owner'})).status,400);assert.equal((await call('/'+id+'/invites','owner','POST',{role:'editor'},'https://other.example')).status,403);});
test('expired kitchen invitations cannot be redeemed',async()=>{const k=await(await call('','owner','POST',{name:'Other',state})).json();const invite=await(await call('/'+k.id+'/invites','owner','POST',{role:'editor'})).json();db.prepare('UPDATE kitchen_invites SET expires_at=0 WHERE kitchen_id=?').run(k.id);assert.equal((await call('/join','late','POST',{token:invite.token})).status,400);});

test('portable menu applies only in an editable destination and preserves the source household', async()=>{
  const {createTemplate,previewTemplate}=await import('../../apps/web/src/dated-planner.js');
  const entry={id:'prep',kind:'note',title:'Prepare lunch',date:'2026-11-22',slot:'Lunch',servings:2,prep:'Chill overnight'};
  const template=createTemplate('Lunch menu',[entry],entry.date);
  const source=await(await call('','source-owner','POST',{name:'Source',state:{...state,profile:{...state.profile,plan:[entry],menuTemplates:[template]}}})).json();
  const target=await(await call('','target-owner','POST',{name:'Target',state})).json();
  const url='/'+target.id+'/state';
  const sourceUrl='/'+source.id+'/state';
  const initial=await(await call(sourceUrl,'source-owner')).json();
  assert.equal(initial.state.profile.menuTemplates,undefined);
  initial.state.profile.menuTemplates=[template];
  assert.equal((await call(sourceUrl,'source-owner','PUT',{revision:initial.revision,state:initial.state})).status,200);
  const from=await(await call('/'+source.id+'/state','source-owner')).json();
  assert.equal((await call('/'+source.id+'/state','target-owner')).status,403);
  const to=await(await call(url,'target-owner')).json();
  assert.equal(to.state.profile.menuTemplates,undefined);
  const [projected]=previewTemplate(from.state.profile.menuTemplates[0],'2026-12-01',[],[]);
  to.state.profile.plan=[{id:'target-meal',...projected.meal}];
  for (const role of ['viewer','editor']){
    const {token}=await(await call('/'+target.id+'/invites','target-owner','POST',{role})).json();
    await call('/join',role+'-guest','POST',{token});
    assert.equal((await call(url,role+'-guest','PUT',{revision:to.revision,state:to.state})).status,role==='viewer'?403:200);
  }
  const saved=await(await call(url,'target-owner')).json();
  assert.deepEqual(saved.state.profile.plan,[{...to.state.profile.plan[0],memberIds:[],adjustments:[]}]);
  assert.equal(saved.state.profile.plan[0].prep,'Chill overnight');
  assert.deepEqual(await(await call('/'+source.id+'/state','source-owner')).json(),from);
});
