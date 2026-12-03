import {t} from './i18n.js';
import {validateRecipes} from './model.js';
import {recordPermission} from './record-policy.js';

export function recipeForReview(record){
 if(record.kind!=='recipe')throw Error(t('Select a recipe record'));
 if(!recordPermission(record,{action:'derive'}).allowed)throw Error(t('Source rights do not permit recipe reuse'));
 const d=record.data,yieldValue=d.yield?.value;
 return validateRecipes([{id:record.id,title:d.name,source:record.provenance.url,
  version:record.version,stepImages:d.stepImages,linkedRecipes:d.linkedRecipes,languages:d.languages,instructionsByLanguage:d.directionsByLanguage,license:record.provenance.license,attribution:record.provenance.attribution,
  provenance:record.provenance,servings:yieldValue>0?yieldValue:1,
  servingsUnknown:!(yieldValue>0),needsReview:true,
  ingredients:(d.ingredients||[]).map(i=>{
   const convertible=['g','kg','oz','lb','ml','l','floz','count'].includes(i.unit);
   const raw=i.originalText || [i.amount,i.unit,i.name].filter(v=>v!=null).join(' ');
   const ingredient=i.ingredientId || i.name || 'review:unresolved';
   return {ingredient,quantity:convertible && ingredient!=='review:unresolved' ? i.amount??null : null,
     unit:convertible && i.amount!=null ? i.unit : null,nutritionFacts:i.nutritionFacts,raw,
     optional:!!i.optional,foodMatchStatus:i.foodMatchStatus||'unreviewed'};
  }),
  instructions:d.directions||[],time:d.time||null,originalTextLines:d.originalTextLines||[]}])[0];
}
