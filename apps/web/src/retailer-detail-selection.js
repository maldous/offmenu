// UIF-509 source handoff only. Not mounted. resolvePermission must obtain a
// grant from an independently trusted source registry, not from a result row.
const keys=['edition','vendor','productId','market','servingId'];
const nonempty=value=>typeof value==='string'&&value.length>0&&value.trim()===value;
const exactSelection=value=>value&&keys.every(key=>nonempty(value[key]));
const noRecord=()=>({status:'unavailable'});
export function selectRetailerDetailSource(selection,records,resolvePermission){
  if(!exactSelection(selection)||!Array.isArray(records)||typeof resolvePermission!=='function')return noRecord();
  const identity=Object.freeze(Object.fromEntries(keys.map(key=>[key,selection[key]])));
  const matching=records.filter(row=>exactSelection(row)&&keys.every(key=>row[key]===identity[key]));
  if(matching.length!==1)return noRecord();
  const row=matching[0];
  if(!nonempty(row.locator))return noRecord();
  const query=Object.freeze({...identity,locator:row.locator,operation:'retailer-detail-preview'});
  let grant;
  try {grant=resolvePermission(query);} catch {return noRecord();}
  if(!grant||grant.approved!==true||Object.keys(query).some(key=>grant[key]!==query[key]))return noRecord();
  // A pinned serving identifier need not imply a verified quantity. Keep
  // unknown unknown; only a later basis validator may use measured values.
  return {status:'selected',source:{...query},servingSize:'unverified'};
}
