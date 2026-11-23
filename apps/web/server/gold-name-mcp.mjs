// Transport adapter only; the injected, admitted name reader owns validation,
// edition selection, normalization and field projection. A future mount must
// bind the exact registered shared reader, not arbitrary matching output.
// No runtime registers it here.
export const GOLD_NAME_TOOL = Object.freeze({
 name:'search_gold_food_names',
 description:'Search food names in one admitted OffMenu Gold edition, in English or French. Names only; no nutrition, products, recipes or provider selection.',
 inputSchema:{type:'object',required:['q','locale'],properties:{
  q:{type:'string',maxLength:384,description:'Raw query; the shared reader limits it to 384 UTF-16 code units and validates 2–96 Unicode code points after trimming, whitespace collapse and NFC normalization.'},
  locale:{type:'string',enum:['en','fr']}
 },additionalProperties:false},
 annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false}
});

export function admittedGoldNameTool(binding) {
 const {releasePin,lookupName}=binding||{};
 const releaseId=releasePin?.releaseId,manifestSha256=releasePin?.manifestSha256;
 if(typeof releaseId!=='string'||!releaseId||typeof manifestSha256!=='string'||!/^[a-f0-9]{64}$/.test(manifestSha256)||typeof lookupName!=='function')return null;
 return async args=>{
  if(args===null||typeof args!=='object'||Array.isArray(args)||
    Object.keys(args).length!==2||!Object.hasOwn(args,'q')||!Object.hasOwn(args,'locale')||
    typeof args.q!=='string'||typeof args.locale!=='string')return {status:'invalid_request'};
  try{
   const result=await lookupName({q:args.q,locale:args.locale});
   if(result?.status==='ready'&&result.release?.releaseId===releaseId&&
      result.release?.manifestSha256===manifestSha256&&result.locale===args.locale)return result;
   if(result?.status==='invalid_request'||result?.status==='unsupported_locale')return {status:result.status};
  }catch{/* Do not expose internal diagnostics, artifact paths or query values. */}
  return {status:'unavailable'};
 };
}

export function goldNameToolResult(result) {
 return {content:[{type:'text',text:JSON.stringify(result)}],structuredContent:result,isError:result.status!=='ready'};
}
