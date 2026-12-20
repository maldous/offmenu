import {recordPermission} from './record-policy.js';
import {t} from './i18n.js';
import {validateRecipes} from './model.js';

// Only culinary fields travel with a copy. Account and household metadata stay local.
export function recipeCopy(values) {
 const recipes=validateRecipes(values);
 const string=value=>typeof value==='string'?value:'';
 return recipes.map(recipe=>{
  const license=string(recipe.license).trim().toUpperCase().replaceAll(' ','-');
  if(!['CC0','CC0-1.0','CC-BY-4.0','CC-BY-SA-4.0'].includes(license)||
     recipe.provenance&&(recipe.provenance.visibility==='private'||!recordPermission({kind:'recipe',provenance:recipe.provenance},{action:'export'}).allowed)){
   throw Error(t('Source rights do not permit recipe reuse'));
  }
  const copy={
   id:string(recipe.id),title:string(recipe.title),source:string(recipe.source),
   license:string(recipe.license),attribution:string(recipe.attribution),servings:recipe.servings,
   instructions:[...recipe.instructions],needsReview:true,servingsUnknown:!!recipe.servingsUnknown,
   version:string(recipe.version),
   ingredients:recipe.ingredients.map(i=>({ingredient:string(i.ingredient),quantity:i.quantity??null,unit:i.unit??null,optional:!!i.optional}))
  };
  return validateRecipes([copy])[0];
 });
}

export function addIndependentCopies(existing,incoming) {
 const ids=new Set(existing.map(recipe=>recipe.id));
 const added=[];
 for(const recipe of incoming){
  if(ids.has(recipe.id))continue;
  ids.add(recipe.id);
  added.push(recipe);
 }
 return added.length?validateRecipes([...existing,...added]):existing;
}

// Each read belongs to one recipient session and one immutable selection.
export function previewRequests(identity) {
 let serial=0;
 return {
  cancel(){serial++;},
  start(revision){
   const recipient=identity(),ticket=++serial;
   return actual=>ticket===serial&&identity()===recipient&&actual===revision;
  }
 };
}
