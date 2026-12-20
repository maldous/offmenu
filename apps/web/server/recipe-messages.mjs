import {recipeCopy} from '../src/recipe-copy.js';
const reply=(data,status=200)=>Response.json(data,{status,headers:{'Cache-Control':'no-store'}});
const unavailable=()=>reply({error:'Kitchen access unavailable'},403);
const uuid=value=>typeof value==='string'&&/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(value);
const memberships=`EXISTS (SELECT 1 FROM kitchen_members WHERE kitchen_id=s.kitchen AND user_id=s.sender)
 AND EXISTS (SELECT 1 FROM kitchen_members WHERE kitchen_id=s.kitchen AND user_id=s.recipient)`;

export async function recipeMessages(request,db,user,boundedJSON) {
 const path=new URL(request.url).pathname;
 if(path==='/api/kitchens/messages'&&request.method==='POST'){
  const {id,kitchen,recipient,recipes}=await boundedJSON(request);
  if(!uuid(id)||!kitchen||!recipient||recipient===user.id||!Array.isArray(recipes)||!recipes.length)return reply({error:'Invalid request'},400);
  const payload=JSON.stringify(recipeCopy(recipes));
  const row=await db.prepare(`INSERT INTO recipe_messages(id,kitchen,sender,recipient,payload)
   SELECT ?,?,?,?,? WHERE EXISTS(SELECT 1 FROM kitchen_members WHERE kitchen_id=? AND user_id=?)
   AND EXISTS(SELECT 1 FROM kitchen_members WHERE kitchen_id=? AND user_id=?)
   ON CONFLICT(id) DO NOTHING RETURNING id`).bind(id,kitchen,user.id,recipient,payload,kitchen,user.id,kitchen,recipient).first();
  if(row)return reply({id},201);
  const previous=await db.prepare(`SELECT id FROM recipe_messages s WHERE id=? AND kitchen=? AND sender=? AND recipient=? AND payload=? AND revoked=0 AND `+memberships).bind(id,kitchen,user.id,recipient,payload).first();
  return previous?reply({id}):unavailable();
 }
 if(path==='/api/kitchens/messages'&&request.method==='GET'){
  const rows=await db.prepare(`SELECT id,recipient,sender,kitchen,revision FROM recipe_messages s WHERE (recipient=? OR sender=?) AND revoked=0 AND `+memberships+' ORDER BY rowid DESC').bind(user.id,user.id).all();
  return reply({messages:rows.results});
 }
 const match=path.match(/^\/api\/kitchens\/messages\/([a-f0-9-]+)\/(\d+)$/);
 if(!match)return reply({error:'Not found'},404);
 const [,id,revision]=match;
 if(request.method==='DELETE'){
  const row=await db.prepare('UPDATE recipe_messages SET revoked=1,revision=revision+1,payload=NULL WHERE id=? AND sender=? AND revision=? AND revoked=0 RETURNING id').bind(id,user.id,revision).first();
  return row?reply({id}):unavailable();
 }
 if(request.method!=='GET')return reply({error:'Method not allowed'},405);
 const row=await db.prepare(`SELECT recipient,revision,payload FROM recipe_messages s WHERE id=? AND recipient=? AND revision=? AND revoked=0 AND `+memberships).bind(id,user.id,revision).first();
 return row?reply({id,recipient:row.recipient,revision:row.revision,recipes:JSON.parse(row.payload)}):unavailable();
}
