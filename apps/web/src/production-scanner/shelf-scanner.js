import {localRetainedCategorySelected,lookupLocalRetainedCategory} from './local-retained-category-client.js';
import {sourceAssertionReadout} from './scanner-source-assertions.js';
import {createPublicScannerHandoff,SCANNER_HANDOFF_KEY} from '../scanner-kitchen-handoff.js';
import {lookupIdentifiers,mergeIdentifierPages} from './scanner-production-lookup.js';
import {setupScanner} from './scanner-ui.js';
import {mountScannerProductVisual} from './scanner-product-visuals-production.js';
import {captureEvidence,verifyCaptureEvidence} from './scanner-capture-envelope.js';
import * as THREE from './scanner-three.js';
const $=id=>document.getElementById(id);
const productVisual=mountScannerProductVisual($('thumbnail'),$('product-visual-caption'),{onChange:()=>{renderConsumerSummary();renderData();}});
const modes={Explore:'Inspect source information. No inventory changes.',Buy:'Collect shopping intent for later receipt comparison. This is not payment.',Stock:'Unpacking intake needs eligible identity, quantity and a verified pantry action.',Audit:'Reconcile existing lots; never double-add scanned inventory.',Discard:'Outflow needs an identified lot, quantity and reason, with undo.'};
const BEEP_PREFERENCE='offmenu-scanner-read-beep',SPEECH_PREFERENCE='offmenu-scanner-spoken-name';
function feedbackPreference(key){try{return localStorage.getItem(key)!=='off';}catch{return true;}}
let mode='Explore',active=true,paused=false,streaming=false,finished=false,queue=[],generation=0,current=null,selected=null,tab='overview',sound=feedbackPreference(BEEP_PREFERENCE),spokenName=feedbackPreference(SPEECH_PREFERENCE),audio=null,readCueTimer=null,waitingReadCue=null,pendingSpeech=null;
let sheetSnap=0,sheetTouched=false,optionsSnap=2;
function setSheetSnap(next,{user=false}={}){
 sheetSnap=Math.max(0,Math.min(3,next));if(user)sheetTouched=true;
 const sheet=$('product-sheet');sheet.dataset.snap=String(sheetSnap);
 const heights=[64,Math.min(Math.max(innerHeight*.32,190),310),Math.min(Math.max(innerHeight*.58,310),580),Math.max(220,innerHeight-116)];
 document.documentElement.style.setProperty('--sheet-occlusion',heights[sheetSnap]+'px');
 $('product-handle').setAttribute('aria-expanded',String(sheetSnap>0));
 $('product-sheet-body').setAttribute('aria-hidden',String(sheetSnap===0));
 $('snap-label').textContent=sheetSnap===3?'⌄':'⌃';
 $('product-handle').setAttribute('aria-label',sheetSnap===3?'Collapse product details':sheetSnap===0?'Expand product details':'Show additional product details');
 requestAnimationFrame(()=>renderData());
}
function setOptionsSnap(next){optionsSnap=Math.max(0,Math.min(3,next));$('mode-dialog').dataset.snap=String(optionsSnap);$('options-handle').setAttribute('aria-label',optionsSnap===3?'Collapse scanner options':'Expand scanner options');}
function bindSheetHandle(id,get,set){
 const node=$(id);let from=null,dragged=false;
 node.addEventListener('pointerdown',e=>{from=e.clientY;dragged=false;node.setPointerCapture(e.pointerId);});
 node.addEventListener('pointerup',e=>{if(from===null)return;const dy=e.clientY-from;from=null;if(Math.abs(dy)>28){dragged=true;set(get()+(dy<0?1:-1));}});
 node.addEventListener('click',()=>{if(dragged){dragged=false;return;}set(get()===3?0:get()+1);});
 node.addEventListener('keydown',e=>{if(e.key==='ArrowUp'||e.key==='ArrowDown'){e.preventDefault();set(get()+(e.key==='ArrowUp'?1:-1));}});
}
const memory=new Map(),processed=new Set();
const SCANNER_PREFILL='offmenu-kitchen-scanner-prefill-v1';
function readKitchenPrefill(){try{const raw=sessionStorage.getItem(SCANNER_PREFILL);sessionStorage.removeItem(SCANNER_PREFILL);if(!raw||raw.length>1500)return null;const entry=JSON.parse(raw);if(entry.schema!=='offmenu-kitchen-scanner-prefill/1'||typeof entry.raw!=='string'||entry.raw.length<1||entry.raw.length>128||/[\x00-\x1f\x7f]/.test(entry.raw))return null;return {raw:entry.raw};}catch{return null;}}
function el(tag,value,cls){const e=document.createElement(tag);e.textContent=value;if(cls)e.className=cls;return e;}
function btn(label,fn){const e=el('button',label);e.type='button';e.onclick=fn;return e;}
function message(s){$('lookup-status').textContent=s;$('lookup-status').title=s;}
function open(id){if(!$(id).open)$(id).showModal();}
function close(id){$(id).close();}
function displayValue(id,value){$(id).textContent=value||'—';$(id).title=value||'Unavailable';}
function field(label,value){const e=el('div','','field');e.append(el('span',label,'label'),el('p',value??'—'));return e;}
function projectedField(name){return selected?.detail?.fields?.[name];}
function projectedValue(name){const f=projectedField(name);return f?.state==='present'?f.value:null;}
function sourceNotice(){const sourceId=selected?.provenance?.sourceId||selected?.detail?.sourceBinding?.sourceId;if(sourceId==='off')return 'Open Food Facts source · retain attribution and ODbL/DbCL notices. Source claims are not independently certified. Image and trademark permissions remain separate from product data rights.';if(sourceId==='usda-files')return 'USDA ARS FoodData Central source · retained public-domain/CC0 declaration. Source lineage applies; third-party image and trademark rights are unverified.';return sourceId?'Source '+sourceId+' · attribution and use terms require the retained source record.':'Source attribution unavailable.';}
function roleReasonsText(reasons){return Array.isArray(reasons)?reasons.map(r=>[r.role,r.qualificationState,r.reasonCode||'no reason supplied'].join(' · ')).join(' / '):'Role reasons unavailable';}
function showValue(value){return value===null||value===undefined?'—':typeof value==='object'?JSON.stringify(value):String(value);}
function renderProjected(host){const detail=selected?.detail;if(!detail)return false;
 const f=detail.fields;const value=projectedValue;
 if(tab==='overview'){const grid=el('div','','fields');for(const [label,key] of [['Brand','brand'],['Markets (not origin)','markets'],['Package (source projection)','packageQuantity'],['Source serving (not package)','servingQuantity'],['Source data type','dataType'],['Source allergen claims · not certification','sourceAllergenClaims'],['Source trace claims · not certification','sourceTraceClaims'],['Source dietary / label claims','sourceDietaryLabelClaims'],['Categories','categories'],['Names / languages','names'],['Origins','origins'],['Manufacturing places','manufacturingPlaces']])grid.append(field(label,readoutField(key)));host.append(grid,el('p','Retained upstream projection · original field presence unknown. Canonical ingredient unmapped. Identifier index coverage is separate from selected detail coverage.','label'),btn('Inspect source-record alternatives',showMatches));return true;}
 if(tab==='ingredients'&&detail.labelSections?.state==='cached-candidate'){host.append(el('p','Cached source-label annotation · candidate, not normalized or certified','label'));const labels={ingredient_list:'Candidate ingredient list · no Ingredients heading',allergen_statement:'Source allergen statement · not safety certification',origin_claim:'Literal source origin claim · separate from market',storage:'Source storage statement'};for(const section of detail.labelSections.sections){if(!labels[section.category])continue;host.append(el('h3',labels[section.category]),el('p',section.text,'source'));}if(detail.ingredientComponents?.state==='cached-candidate'){host.append(el('h3','Source-derived candidate components · no canonical mapping'));for(const row of sourceComponentRows(detail.ingredientComponents))host.append(el('h4',row.label),el('p',row.text,'source'));}host.append(el('p','Full label, marketing, address, recycling and unclassified spans remain under Source. Canonical ingredient mapping remains unmapped.','label'));return true;}
 if(tab==='ingredients'){host.append(el('p','Whole label text · ingredient-only extraction pending','label'),el('p',showValue(value('ingredientDeclaration')),'source'),el('p','This retained field includes ingredients and other label content (claims, storage and address text). Verbatim upstream projection · '+(f.ingredientDeclaration?.valueOrigin||'unknown origin')+'. Canonical ingredient: unmapped; no evidenced usable_as or contains links. Source claims are not certifications.','label'));return true;}
 if(tab==='nutrition'){const profile=value('nutrientProfile');host.append(el('p','Projected profile basis: '+showValue(profile?.basis)+' · source nutrition-basis label: '+showValue(value('nutritionSourceBasis'))+'. Basis/preparation applicability is unverified.','label'));const table=el('table','','nutrients');for(const [name,n] of Object.entries(profile?.nutrients||{})){const row=el('tr');row.append(el('th',name),el('td',n.value===null||n.value===undefined?'— · unknown':showValue(n.value)+' '+(n.unit||'')),el('td',showValue(n.basis)));table.append(row);}host.append(table,el('p','Raw retained nutriments: '+showValue(value('rawNutriments'))+' · null is not zero. Profile IDs are not nutrient values.','label'));return true;}
 if(tab==='source'){host.append(el('p',sourceNotice(),'label'),el('p',detail.assurance,'label'),el('h3','Whole label text · verbatim retained field'),el('p',showValue(value('ingredientDeclaration')),'source'));if(detail.labelSections){const annotation=el('details');annotation.append(el('summary','Cached source-label annotation · '+detail.labelSections.state),el('pre',JSON.stringify(detail.labelSections,null,2),'source'));host.append(annotation);}for(const [name,fieldValue] of Object.entries(f)){const group=el('details');group.append(el('summary',(name==='ingredientDeclaration'?'Whole label text (source field: ingredientDeclaration)':name)+' · '+fieldValue.state+' · '+fieldValue.valueOrigin),el('pre',JSON.stringify(fieldValue,null,2),'source'));host.append(group);}host.append(el('pre',JSON.stringify({observationKey:detail.observationKey,sourceBinding:detail.sourceBinding,sourceObservation:detail.sourceObservation,projectionLimitations:detail.projectionLimitations,canonicalIngredient:detail.canonicalIngredient,availability:selected?.availability},null,2),'source'));const retained=el('details');retained.append(el('summary','Complete retained source projection · exact supplied caveats and extensions'),el('pre',JSON.stringify(detail,null,2),'source'));host.append(retained);return true;}return false;
}
function renderFullData(host=$('data-pane')){host.replaceChildren();host.setAttribute('aria-label',tab+' readout');if(!current){host.append(el('p','Ready for a barcode. Product details appear here.','label'));return;}
 if(renderProjected(host))return;
 if(tab==='overview'){const grid=el('div','','fields');grid.append(field('Barcode / original',current?.raw),field('Source records',current?.matches?.length?String(current.matches.length)+' · not physical-product count':'—'),field('Dietary status','— · not assessed'),field('Recipe links','— · no qualified links'),field('Relationship kind','—'),field('Mapping status','Not yet identified'),field('Brand',selected?.brand),field('Package',null));host.append(grid);if(current?.matches?.length)host.append(btn('Inspect '+current.matches.length+' source-record matches',showMatches));}
 if(tab==='ingredients'){host.append(el('p',selected?.ingredientsText||'— · no source ingredient text selected'),el('p','OffMenu ingredient: not yet identified. No ingredient use can be inferred from a barcode alone.','label'));}
 if(tab==='nutrition'){const table=document.createElement('table');table.className='nutrients';const cap=el('caption','Basis: — · no nutrient values in the current response. A profile ID is not nutrition.');table.append(cap);for(const label of ['Energy','Protein','Fat','Saturated fat','Carbohydrate','Sugars','Fibre','Sodium']){const tr=document.createElement('tr');tr.append(el('th',label),el('td','—'));table.append(tr);}host.append(table);if(selected?.serving)host.append(el('p','Source serving (not package): '+[selected.serving.amount,selected.serving.unit,selected.serving.label].filter(x=>x!==undefined).join(' · '),'label'));}
 if(tab==='source'){host.append(el('p','Public product lookup is unavailable until a qualified release and manifest are selected. This scan has no source record or product details.','source'));}

}
let detailPage=0,detailPageKey='';
function humanValue(v){if(v===null||v===undefined)return 'Unknown';if(Array.isArray(v))return v.length?v.map(humanValue).join(', '):'No values supplied';if(typeof v==='object'){const entries=Object.entries(v).filter(([,x])=>x!==null&&x!==undefined);return entries.length?entries.map(([k,x])=>k.replace(/([a-z])([A-Z])/g,'$1 $2')+': '+humanValue(x)).join(' · '):'Unknown';}return String(v);}
function readoutField(name){const f=projectedField(name);if(!f)return 'Not supplied';if(f.state==='present')return humanValue(f.value);if(f.state==='null')return 'Unknown';if(f.state==='missing')return 'Not supplied';if(f.state==='not-loaded')return 'Not loaded';if(f.state==='restricted'||f.state==='rights-held')return 'Not available for display';return 'Unavailable right now';}
function readoutNutrient(n){if(!n||typeof n!=='object')return 'Unknown · not zero';const value=n.value===null||n.value===undefined?'Unknown · not zero':humanValue(n.value)+' '+(n.unit||'unit unknown');const details=[['basis',n.basis],['method',n.method],['source name',n.sourceName],['source nutrient ID',n.sourceNutrientId],['source row ID',n.sourceRowId],['source amount',n.sourceAmount],['source unit',n.sourceUnit]].filter(([,v])=>v!==null&&v!==undefined).map(([label,v])=>label+': '+humanValue(v));return [value,...details].join(' · ');}
function renderConsumerSummary(){const host=$('consumer-summary');host.replaceChildren();if(!selected?.detail){host.append(el('p',current?.status==='scoped-miss'?'No match in the available barcode records. Other products may not be covered.':detailQueryUnavailable(current)?detailFailureText(current):current?.status==='unavailable'?'Product lookup is unavailable for this release. Your scanned code is retained in this session; no product has been identified.':current?'Choose a source record to see its details.':'Scan to inspect a product.','label'));return;}host.append(el('p','Source: '+(selected.provenance?.sourceId||'unknown')+' · release '+(selected.provenance?.releaseId||'unknown'),'label'));for(const [label,key] of [['Market','markets'],['Source allergens','sourceAllergenClaims'],['Source traces','sourceTraceClaims'],['Source labels','sourceDietaryLabelClaims'],['Source categories','categories'],['Source origins','origins'],['Manufactured (source)','manufacturingPlaces']]){const value=projectedValue(key);if(value!==null&&value!==undefined&&(!Array.isArray(value)||value.length))host.append(el('p',label+': '+humanValue(value)));}for(const section of selected.detail.labelSections?.sections||[])if(section.category==='origin_claim')host.append(el('p','Source origin claim: '+section.text));}
function sourceComponentRows(tree){const rows=[];const visit=(node,depth)=>{const name=(node.nameSpans||[]).map(span=>span.text).join(' · ')||node.text;const quantities=(node.quantities||[]).map(q=>'Source-stated '+q.text+' · basis unknown; no interpreted amount');const cautions=(node.uncertainty||[]).map(u=>typeof u==='string'?u:u.reason||u.meaning||'Source syntax uncertain');rows.push({label:'  '.repeat(depth)+(depth?'↳ ':'')+name,text:[node.text,...quantities,...cautions].join(' · ')});for(const child of node.children||[])visit(child,depth+1);};for(const root of tree.components||[])visit(root,0);return rows;}
function detailQueryUnavailable(entry){return entry?.detailsState==='unavailable'&&!!entry.detailReasonCode;}
function detailFailureText(entry){return 'Product details are unavailable right now. The barcode record is still shown.';}
function readoutItems(){if(!current)return [{label:'Ready',text:'Scan a barcode to see product details.'}];const detail=selected?.detail;if(current.status==='unavailable')return [{label:'Product lookup',text:'Unavailable for this release. The code was read, but no product identity or details were verified.'}];if(!detail&&['partial','searching'].includes(current.status)){return [{label:'Selected search',text:current.status==='partial'?'Incomplete · retry the failed lane; loaded source observations remain visible.':current.status==='searching'?'More selected lanes remain; no absence established.':'Selected identifier lookup unavailable; no absence established.'},{label:'Loaded source observations',text:String(current.matches?.length||0),action:showMatches}];}if(!detail){const items=[{label:'Source details',text:current.status==='scoped-miss'?'No matching source observation in the selected index and completed query plan · not global absence.':detailQueryUnavailable(current)?current.matches.length+' source identifier assertion(s) retained · '+detailFailureText(current):current.status==='ambiguous'?'Multiple source records or eligible detail projections; inspect without resolving identity.':'Identifier known · product details '+(selected?.availability?.state||current.detailsState||'not-loaded')+' · '+(selected?.availability?.reasonCode||current.detailReasonCode||'reason unavailable')}];for(const match of current.matches||[])if(match.availability?.roleReasons?.length)items.push({label:'Source assertion '+match.identifier.assertion_id+' · required role reasons',text:roleReasonsText(match.availability.roleReasons)});if(current.detailBackend==='retained-product-federation-v1')items.push({label:'Per-backend coverage · global counts unknown',text:humanValue(current.productDetailCoverage)});if(current.matches?.length)items.push({label:'Source alternatives',action:showMatches,text:'Inspect source records'});return items;}const fields=detail.fields,items=[];const add=(label,v)=>items.push({label,text:humanValue(v)});if(tab==='overview'){for(const [label,key] of [['Product · source assertion','name'],['Brand · source assertion','brand'],['Markets (not origin)','markets'],['Package · source projection','packageQuantity'],['Serving · source projection, not package','servingQuantity'],['Source data type','dataType'],['Source categories','categories'],['Source allergen claims (not certification)','sourceAllergenClaims'],['Source trace claims (not certification)','sourceTraceClaims'],['Source dietary / label claims (not certification)','sourceDietaryLabelClaims'],['Source origins','origins'],['Manufacturing places','manufacturingPlaces'],['Names / languages','names']])add(label,readoutField(key));add('Ingredient use','Unclassified by this response · no qualified usable_as or contains relation. Barcode and source identity remain visible.');add('Supplier / offers, recalls, recipe links','No qualified relation supplied by this selected response · unknown, not none.');add('Product image',productVisual.current()?.caption||'Product photo unavailable');if(current.detailBackend==='retained-product-federation-v1')add('Detail coverage','Federated retained subset · incomplete. Identifier coverage is separate; unknown global counts are not zero.');items.push({label:'Competing observations',text:'Inspect source records',action:showMatches});}
else if(tab==='ingredients'){const annotation=detail.labelSections,tree=detail.ingredientComponents;if(tree?.state==='cached-candidate'){add('Source-derived candidate components','Parent/child label syntax only · no Ingredients heading, canonical identities, certification or unstated quantities.');items.push(...sourceComponentRows(tree));add('Component annotation evidence',tree.annotationSha256);add('Annotation limits',tree.reviewStatus);}else if(annotation?.state==='cached-candidate'){for(const section of annotation.sections)if(section.category==='ingredient_list')add('Candidate ingredient passage · component annotation unavailable',section.text);}else add('Whole label text · extraction pending',readoutField('ingredientDeclaration'));for(const section of annotation?.sections||[])if(section.category==='allergen_statement')add('Separate source allergen statement · not certification',section.text);}
else if(tab==='nutrition'){const profile=projectedValue('nutrientProfile');add('Projected measurement basis · applicability unverified',projectedField('nutrientProfile')?.state==='present'?profile?.basis:readoutField('nutrientProfile'));add('Source nutrition basis',readoutField('nutritionSourceBasis'));for(const [name,n] of Object.entries(profile?.nutrients||{}))add(name+' · source nutrient assertion',readoutNutrient(n));add('Raw retained nutrient values',readoutField('rawNutriments'));}
else {add('Source and use notice',sourceNotice());if(detail.retainedSourceCategoryPresentation){const retained=detail.retainedSourceCategoryPresentation;add('Retained source category evidence',{sourceProductReference:retained.sourceProductReference,projectionEvidence:retained.projectionEvidence,categories:retained.categories,sourceScope:retained.sourceScope,taxonomySnapshotSHA256:retained.taxonomySnapshotSHA256,sourceNotice:retained.sourceNotice});}add('Source release',selected?.identifier?.release_id||'Unknown');add('Source record',selected?.identifier?.source_record_id||'Unknown');add('Source citation',selected?.identifier?.citation_id||'Not supplied');add('Full package label',readoutField('ingredientDeclaration'));if(detail.labelSections?.state==='cached-candidate')for(const section of detail.labelSections.sections)if(section.text.trim())add('Source label · '+section.category.replaceAll('_',' '),section.text);for(const [name] of Object.entries(fields)){if(name==='ingredientDeclaration')continue;add(name.replace(/([a-z])([A-Z])/g,'$1 $2').replaceAll('_',' '),readoutField(name));}if(current.matches?.length>1)items.push({label:'Other source records',text:'See all matching records',action:showMatches});}items.push(...sourceAssertionReadout(detail,tab));return items;}
function renderData(){const host=$('data-pane');$('product-visual-caption').hidden=tab!=='source';const key=(current?.id||'empty')+':'+(selected?.id||'none')+':'+tab;if(key!==detailPageKey){detailPageKey=key;detailPage=0;}const pages=[[]];host.replaceChildren();host.setAttribute('aria-label',tab+' readout');const fits=()=>host.clientHeight<60||host.scrollHeight<=host.clientHeight+1;const block=(item,text)=>{const node=el('article','','paged-field');node.append(el('h3',item.label),item.action?btn(item.text,item.action):el('p',text));return node;};const next=()=>{pages.push([]);host.replaceChildren();};for(const item of readoutItems()){let chars=Array.from(item.text||'—'),offset=0;do{let node=block(item,chars.slice(offset).join(''));host.append(node);if(fits()){pages.at(-1).push(node);break;}node.remove();if(pages.at(-1).length){next();continue;}let lo=1,hi=chars.length-offset,best=1;while(lo<=hi){const mid=Math.floor((lo+hi)/2);node=block(item,chars.slice(offset,offset+mid).join(''));host.append(node);const okay=fits();node.remove();if(okay){best=mid;lo=mid+1;}else hi=mid-1;}node=block(item,chars.slice(offset,offset+best).join(''));pages.at(-1).push(node);host.append(node);offset+=best;if(offset<chars.length)next();}while(offset<chars.length);}detailPage=Math.min(detailPage,pages.length-1);host.replaceChildren(...pages[detailPage]);$('detail-page-status').textContent=(detailPage+1)+' / '+pages.length;$('detail-prev').disabled=detailPage===0;$('detail-next').disabled=detailPage===pages.length-1;}
// Keep only an explicit choice from this entry's own loaded matches, in memory.
function selectedQueueRecord(entry){const choice=entry?.selectedRecord;return choice&&entry.matches?.includes(choice)?choice:null;}
function render(){if(current)current.selectedRecord=selected&&current.matches.includes(selected)?selected:null;productVisual.show({sourceProductReference:selected?.sourceProductReference??null,retainedSourceCategoryPresentation:selected?.detail?.retainedSourceCategoryPresentation??null,reference:selected?.sourceObservationReference??null,sourcePhotoSelection:selected?.detail?.sourcePhotoSelection??null,detail:selected?.detail,entryId:current?.id,generation,name:selected?.name,theme:document.documentElement.dataset.theme,offline:navigator.onLine===false});const latest=current;$('identifier-label').textContent=latest?.namespace==='USDA-FDC'?'USDA-FDC · original identifier':'Barcode · original';$('current-barcode').textContent=latest?.raw||'—';displayValue('product-name',selected?.name||(latest?.status==='source-match'?'Name unavailable · source record found':latest?.status==='ambiguous'?'Name unavailable · multiple source records':null));displayValue('brand-name',selected?.brand);
 const category=selected?.detail?.canonicalCategory,ingredient=selected?.detail?.canonicalIngredient;
 const categoryText=category?.status==='qualified'&&category?.preferredLabel?category.preferredLabel:latest?.status==='unavailable'?'Lookup unavailable':'Not yet identified';
 const ingredientText=ingredient?.status==='qualified'&&ingredient?.preferredLabel?ingredient.preferredLabel:ingredient?.status==='not-applicable'?'Not applicable':latest?.status==='unavailable'?'Lookup unavailable':'Not yet identified';
 const packageText=projectedField('packageQuantity')?.state==='present'?humanValue(projectedValue('packageQuantity')):'—';
 for(const [id,label,value] of [['category-value','Category',categoryText],['ingredient-value','Ingredient match',ingredientText],['pack-value','Source pack size',packageText]]){$(id).textContent=value;$(id).setAttribute('aria-label',label+': '+value);}
 $('sheet-handle-label').textContent=latest?.raw?(selected?.name||'Barcode '+latest.raw):'Ready to scan';
 renderConsumerSummary();$('kitchen-handoff').hidden=true;$('queue-count').textContent=queue.length;$('active-mode').textContent=mode+(finished?' · Finished':paused?' · Paused':'');$('undo').disabled=!queue.length;$('pause').disabled=false;$('pause').textContent='List';$('finish').textContent='Finish';
 if (streaming && document.activeElement === $('camera-manual')) {
  $('manual-quick').focus();
 }
 $('camera-empty').hidden=streaming;
 if(latest){message(latest.privateRetainedSource===true?'Selected source record · ingredient use unclassified':latest.status==='unavailable'?'Code read · public product lookup unavailable for this release':latest.status==='pending'?'Code read · checking available product records':'Product status unavailable');}else message('Ready · scan or enter a code');renderData();}
async function enableAudio(){
 const A=window.AudioContext||window.webkitAudioContext;
 if(!A){$('feedback-status').textContent='Sound is unavailable in this browser.';return false;}
 try{
  audio??=new A();
  if(audio.state!=='running')await audio.resume();
  if(audio.state==='running')return true;
  $('feedback-status').textContent='Tap the scanner to allow sound.';
 }catch(error){$('feedback-status').textContent='Tap the scanner to allow sound.';console.warn('Scanner audio could not start',error?.name||'unknown');}
 return false;
}
function unlockBeepOnGesture(){
 if(!sound||audio?.state==='running')return;
 void enableAudio().then(ok=>{
  if(!ok)return;
  const queued=waitingReadCue;waitingReadCue=null;$('audio-unlock').hidden=true;
  if(queued&&queued.id===current?.id&&performance.now()-queued.at<1200)readTone();
 });
}
function readTone(){
 if(!sound)return false;
 if(audio?.state!=='running')return false;
 try{
  const o=audio.createOscillator(),g=audio.createGain(),t=audio.currentTime;
  o.type='sine';o.frequency.setValueAtTime(1000,t);o.frequency.linearRampToValueAtTime(1240,t+.045);
  g.gain.setValueAtTime(.0001,t);g.gain.linearRampToValueAtTime(.032,t+.008);g.gain.exponentialRampToValueAtTime(.0001,t+.12);
  o.connect(g);g.connect(audio.destination);o.start(t);o.stop(t+.13);return true;
 }catch(error){$('feedback-status').textContent='Sound is unavailable; the scan remains visible.';console.warn('Scanner beep failed',error?.name||'unknown');return false;}
}
function showReadCue(entry,played){
 $('scanner-last').textContent=(entry.captureKind==='manual lexical identifier'?'Code entered':'Scanned')+' · '+entry.raw;
 $('instrument').dataset.readCue='read';clearTimeout(readCueTimer);
 readCueTimer=setTimeout(()=>{delete $('instrument').dataset.readCue;},1100);
}
function englishDisplayName(variant){
 const detail=variant?.detail,names=detail?.fields?.names?.state==='present'?detail.fields.names.value:null;
 let name=typeof names?.en==='string'?names.en:null;
 if(!name&&Array.isArray(names)){
  const item=names.find(x=>/^en(?:-|$)/i.test(x?.language||x?.lang||'')&&typeof(x.value??x.name??x.text)==='string');
  name=item?.value??item?.name??item?.text??null;
 }
 const field=detail?.fields?.name;
 if(!name&&/^en(?:-|$)/i.test(field?.language||field?.languageCode||detail?.nameLanguage||'')&&field?.state==='present')name=variant?.name;
 return typeof name==='string'&&name.trim()?name.trim().slice(0,160):null;
}
function cancelPendingSpeech(){
 if(pendingSpeech){window.speechSynthesis?.removeEventListener?.('voiceschanged',pendingSpeech);pendingSpeech=null;}
}
function speakResolvedName(entry,variant,token,retry=false){
 if(!spokenName||entry.spokenName||token!==generation||current?.id!==entry.id)return;
 const name=englishDisplayName(variant),synth=window.speechSynthesis,U=window.SpeechSynthesisUtterance;
 if(!name||!synth||!U){$('feedback-status').textContent=name?'Spoken names are unavailable in this browser.':'No English source name is available to speak.';return;}
 const voices=synth.getVoices?.()||[],voice=voices.find(v=>/^en(?:-|$)/i.test(v.lang||'')&&v.localService===true);
 if(!voice){
  if(!retry&&typeof synth.addEventListener==='function'){
   cancelPendingSpeech();
   pendingSpeech=()=>{cancelPendingSpeech();speakResolvedName(entry,variant,token,true);};
   synth.addEventListener('voiceschanged',pendingSpeech,{once:true});
   setTimeout(()=>{if(pendingSpeech){cancelPendingSpeech();$('feedback-status').textContent='No local English voice is available on this device.';}},2500);
  }else $('feedback-status').textContent='No local English voice is available on this device.';
  return;
 }
 try{
  cancelPendingSpeech();synth.cancel();
  const utterance=new U(name);utterance.voice=voice;utterance.lang=voice.lang;utterance.rate=1;utterance.volume=.75;
  utterance.onerror=()=>{$('feedback-status').textContent='Spoken name could not play on this device.';};
  entry.spokenName=name;synth.speak(utterance);
 }catch(error){$('feedback-status').textContent='Spoken name could not play on this device.';console.warn('Scanner speech failed',error?.name||'unknown');}
}
function updateFeedbackButtons(){$('sound').textContent=sound?'Beep on':'Beep off';$('sound').setAttribute('aria-pressed',String(sound));$('spoken-name').textContent=spokenName?'Speak product name on':'Speak product name off';$('spoken-name').setAttribute('aria-pressed',String(spokenName));}
const CAPTURE_FORMATS={'ean_13':'EAN-13','ean_8':'EAN-8','upc_a':'UPC-A','upc_e':'UPC-E','EAN-13':'EAN-13','EAN-8':'EAN-8','UPC-A':'UPC-A','UPC-E':'UPC-E','GTIN-14':'GTIN-14'};
async function capture(raw,captureKind,alias=null,eventId=crypto.randomUUID(),{sourceNamespace='barcode',representationHint=null,decoderCapture=null}={}){
 if(!active||paused||processed.has(eventId))return;
 if(typeof raw!=='string'||!raw.length||raw.length>128||/[\x00-\x1f\x7f]/.test(raw)){message('Invalid capture · enter 1–128 original printable characters.');return;}
 const symbology=sourceNamespace==='barcode'?(representationHint||CAPTURE_FORMATS[captureKind]||null):null;
 const evidence=decoderCapture?captureEvidence(decoderCapture):null;
 if(decoderCapture&&(!evidence||!verifyCaptureEvidence(evidence,raw,symbology))){message('Decoder capture needs manual confirmation. No lookup was started.');return;}
 processed.add(eventId);cancelPendingSpeech();waitingReadCue=null;try{window.speechSynthesis?.cancel();}catch{}const token=++generation,entry={id:eventId,queryGeneration:token,raw,namespace:sourceNamespace,captureKind,symbology,alias,decoderCapture:evidence,status:'pending',matches:[],mode};queue.push(entry);current=entry;selected=null;if(!sheetTouched)setSheetSnap(innerWidth>=740?3:1);render();const played=readTone();waitingReadCue=sound&&!played&&audio?.state!=='running'?{id:entry.id,at:performance.now()}:null;$('audio-unlock').hidden=!waitingReadCue;showReadCue(entry,played);
 const result=await (localRetainedCategorySelected()?lookupLocalRetainedCategory:lookupIdentifiers)(raw,entry.queryGeneration,null,symbology,sourceNamespace);
 if(!queue.some(x=>x.id===entry.id)||entry.status!=='pending')return;Object.assign(entry,result);if(token!==generation)return;
 current=entry;if(result.matches?.length&&['source-match','ambiguous'].includes(result.status))scanner.noteAccepted();
 selected=result.status==='source-match'?result.matches[0]:null;
 render();

}
function showMatches(){
 const entry=current,token=generation,host=$('match-list');host.replaceChildren();
 $('matches-note').textContent=(entry?.matches?.length||0)+' published source product record(s). Source claims are attributed; ingredient suitability is not inferred.';
 for(const match of entry?.matches||[]){const box=el('div','','choice');box.append(el('strong',match.name||'Name not supplied'),el('p','Source: '+match.provenance.sourceId+' · release '+(match.provenance.releaseId||'unknown')+' · record '+match.id),btn('Inspect product record',()=>{if(token!==generation||current?.id!==entry.id)return;selected=match;close('matches-dialog');render();}));host.append(box);}
 if(entry?.hasMore)host.append(btn('Continue source search',async()=>{const result=await lookupIdentifiers(entry.raw,entry.queryGeneration??entry.generation,entry.nextCursor,entry.symbology,entry.namespace);if(token!==generation||current?.id!==entry.id)return;if(result.status==='unavailable'){message('Next source page is unavailable; loaded records remain visible.');return;}try{Object.assign(entry,mergeIdentifierPages(entry,result));}catch{message('Source release changed; loaded records remain visible.');return;}render();showMatches();}));open('matches-dialog');
}
function renderQueue(){const host=$('queue-list');host.replaceChildren();$('session-summary').textContent=(queue.length?queue.length+' item'+(queue.length===1?'':'s')+' scanned. '+queue.filter(x=>x.status==='ambiguous').length+' need'+(queue.filter(x=>x.status==='ambiguous').length===1?'s':'')+' a choice. Nothing has been added to your pantry.':'No items scanned yet.');

 for(const entry of queue){const row=el('div','','queue-row');row.append(el('strong',entry.raw),el('span',entry.mode+' · '+entry.status+' · '+entry.matches.length+' source records'),btn('Inspect',()=>{generation++;current=entry;selected=selectedQueueRecord(entry);close('session-dialog');render();}));host.append(row);}}
const manualDialog=$('manual-dialog');
let manualOpener;
const scanner=setupScanner({autoResume:true,canReadPhoto:()=>active&&!paused&&!document.hidden&&manualDialog.open,canScan:()=>!document.hidden&&active&&!paused&&(sheetSnap<3||innerWidth>=740)&&!['tools-dialog','manual-dialog','session-dialog','matches-dialog','data-dialog','mode-dialog'].some(id=>$(id)?.open),onCode:(code,metadata)=>{const evidence=metadata?.captureEnvelope,originals=metadata?.originalCaptures||[];if(!evidence||evidence.status!=='ready'||originals.length!==1||originals[0].value!==evidence.lookupLexicalValue||code!==evidence.lookupLexicalValue){message('Decoder capture needs manual confirmation · use Type code.');return;}if(metadata?.captureKind==='photo')dismissManual();void capture(code,metadata?.captureKind==='photo'?'photo':'camera lexical capture',null,crypto.randomUUID(),{representationHint:evidence.lookupSymbology,decoderCapture:evidence});},onStream:s=>{streaming=!!s;render();},onStartGesture:()=>sound?enableAudio():undefined,storage:{getItem:k=>memory.get(k)||null,setItem:(k,v)=>memory.set(k,v)}});
// Configure a rear-camera handheld preset in this tab only, before mode entry.
$('scanner-mode').value='handheld';$('scanner-mode').onchange();
$('mode').onchange=()=>{$('mode-description').textContent=modes[$('mode').value];$('enter-mode').textContent='Enter '+$('mode').value;};$('mode').onchange();
$('enter-mode').onclick=()=>{generation++;current=queue.at(-1)||null;selected=null;mode=$('mode').value;active=true;paused=false;finished=false;close('mode-dialog');render();void scanner.start();};$('close-mode').onclick=()=>{close('mode-dialog');active=true;paused=false;render();void scanner.start();};
$('mode-dialog').addEventListener('cancel',()=>{active=true;paused=false;render();void scanner.start();});
$('manual-namespace').onchange=()=>{const fdc=$('manual-namespace').value==='USDA-FDC';$('manual-representation').disabled=fdc;if(fdc)$('manual-representation').value='';};
function showManual(opener,raw=''){
 if(manualDialog.open)return;
 manualOpener=opener;
 scanner.stop({announce:false});
 $('barcode').value=raw;
 $('manual-namespace').value='barcode';
 $('manual-representation').value='';
 $('manual-namespace').onchange();
 $('scanner-photo-status').textContent='';
 open('manual-dialog');
 $('barcode').focus();
}
function dismissManual(){
 scanner.stop({announce:false});
 manualDialog.close();
}
manualDialog.addEventListener('close',()=>{
 if(manualDialog.open)return;
 scanner.stop({announce:false});
 const opener=manualOpener;
 manualOpener=null;
 opener?.focus();
 if(opener&&document.activeElement!==opener)$('manual-quick').focus();
 void scanner.start();
});
manualDialog.addEventListener('cancel',event=>{event.preventDefault();dismissManual();});
$('manual-cancel').onclick=dismissManual;
$('manual-open').onclick=event=>showManual(event.currentTarget);
$('manual-quick').onclick=$('camera-manual').onclick=$('manual-open').onclick;
$('camera-retry').onclick=()=>void scanner.start();
$('manual').onsubmit=e=>{
 e.preventDefault();
 const raw=$('barcode').value,sourceNamespace=$('manual-namespace').value,representationHint=$('manual-representation').value||null;
 if(!['barcode','USDA-FDC'].includes(sourceNamespace)||sourceNamespace==='USDA-FDC'&&representationHint){
  message('Choose a supported namespace and barcode hint.');
  return;
 }
 dismissManual();
 void capture(raw,'manual lexical identifier',null,crypto.randomUUID(),{sourceNamespace,representationHint});
};
bindSheetHandle('product-handle',()=>sheetSnap,next=>setSheetSnap(next,{user:true}));
bindSheetHandle('options-handle',()=>optionsSnap,setOptionsSnap);
window.addEventListener('resize',()=>{if(!sheetTouched)setSheetSnap(current?(innerWidth>=740?3:1):0);});
$('session-button').onclick=()=>{renderQueue();open('session-dialog');};$('close-session').onclick=()=>{close('session-dialog');if(active&&!paused)void scanner.start();};$('change-mode').onclick=()=>{generation++;active=false;paused=false;scanner.stop();close('tools-dialog');close('session-dialog');render();open('mode-dialog');};$('close-matches').onclick=()=>close('matches-dialog');
$('undo').onclick=()=>{generation++;const removed=queue.pop();current=queue.at(-1)||null;selected=selectedQueueRecord(current);render();};$('pause').onclick=()=>{renderQueue();open('session-dialog');scanner.stop({announce:false});};$('finish').onclick=()=>{try{const handoff=createPublicScannerHandoff(queue);sessionStorage.setItem(SCANNER_HANDOFF_KEY,JSON.stringify(handoff));generation++;active=false;finished=true;paused=false;scanner.stop();location.assign('/kitchen.html?scan=staged');}catch(error){message('Finish needs review: '+error.message);}};
for(const b of document.querySelectorAll('[data-tab]'))b.onclick=()=>{tab=b.dataset.tab;document.querySelectorAll('[data-tab]').forEach(x=>x.setAttribute('aria-selected',String(x===b)));renderData();};
$('production-scanner-feedback').hidden=false;updateFeedbackButtons();$('audio-unlock').onclick=unlockBeepOnGesture;document.addEventListener('pointerdown',unlockBeepOnGesture,{capture:true});document.addEventListener('keydown',e=>{if(!e.repeat&&!e.ctrlKey&&!e.metaKey&&!e.altKey)unlockBeepOnGesture();},{capture:true});$('sound').onclick=()=>{sound=!sound;try{localStorage.setItem(BEEP_PREFERENCE,sound?'on':'off');}catch{}updateFeedbackButtons();if(sound)unlockBeepOnGesture();$('feedback-status').textContent=sound?'Beep enabled where browser audio is available.':'Beep muted; visual confirmation stays on.';};$('spoken-name').onclick=()=>{spokenName=!spokenName;try{localStorage.setItem(SPEECH_PREFERENCE,spokenName?'on':'off');}catch{}if(!spokenName){cancelPendingSpeech();try{window.speechSynthesis?.cancel();}catch{}}updateFeedbackButtons();$('feedback-status').textContent=spokenName?'English product names will be spoken when a source-backed name and voice are available.':'Spoken names off.';};
$('tools-open').onclick=()=>{open('tools-dialog');scanner.stop({announce:false});};$('tools-close').onclick=()=>{close('tools-dialog');if(active&&!paused)void scanner.start();};$('tools-dialog').addEventListener('cancel',()=>{if(active&&!paused)void scanner.start();});$('tools-dialog').addEventListener('click',e=>{if(e.target===e.currentTarget){close('tools-dialog');if(active&&!paused)void scanner.start();return;}if(e.target.closest('#session-button,#change-mode'))close('tools-dialog');},{capture:true});$('session-dialog').addEventListener('cancel',()=>{if(active&&!paused)void scanner.start();});$('detail-prev').onclick=()=>{detailPage=Math.max(0,detailPage-1);renderData();};$('detail-next').onclick=()=>{detailPage++;renderData();};let pagingFrame;new ResizeObserver(()=>{cancelAnimationFrame(pagingFrame);pagingFrame=requestAnimationFrame(()=>renderData());}).observe($('data-pane'));
let redraw=()=>{};function applyScannerTheme(theme,source){document.documentElement.dataset.theme=theme;document.documentElement.dataset.themeSource=source;for(const image of document.querySelectorAll('img[data-offmenu-logo]'))image.src=theme==='dark'?'/scanner-balanced-final-dark.svg':'/scanner-balanced-final.svg';redraw();}$('theme').onclick=()=>{const theme=document.documentElement.dataset.theme==='dark'?'light':'dark';try{localStorage.setItem('offmenu-scanner-theme',theme);}catch{}applyScannerTheme(theme,'manual');};const systemTheme=matchMedia('(prefers-color-scheme: dark)');systemTheme.addEventListener('change',e=>{let preference;try{preference=localStorage.getItem('offmenu-scanner-theme');}catch{}if(!['dark','light'].includes(preference))applyScannerTheme(e.matches?'dark':'light','system');});applyScannerTheme(document.documentElement.dataset.theme,document.documentElement.dataset.themeSource||'system');
$('camera-check').onclick=async()=>{let permission='unavailable';try{permission=(await navigator.permissions.query({name:'camera'})).state;}catch{}const info={context:window.isSecureContext?'secure':'insecure',origin:location.origin,browser:navigator.userAgent,mediaDevices:!!navigator.mediaDevices,getUserMedia:typeof navigator.mediaDevices?.getUserMedia,nativeBarcodeDetector:typeof window.BarcodeDetector,permission,videoReadyState:$('video').readyState,streamActive:!!$('video').srcObject?.active,decoder:'Existing native retail formats + local ZXing WASM fallback; decoding not established by this diagnostic'};$('camera-diagnostics').textContent=JSON.stringify(info,null,2);};
// Restrained Three.js bezel: event-driven render only; all data and controls remain semantic DOM.
try{const host=$('bezel'),renderer=new THREE.WebGLRenderer({alpha:true,antialias:true,powerPreference:'low-power'});renderer.setPixelRatio(Math.min(devicePixelRatio||1,1.5));renderer.domElement.setAttribute('aria-hidden','true');host.append(renderer.domElement);const scene=new THREE.Scene(),camera=new THREE.OrthographicCamera(-1,1,1,-1,.1,100);camera.position.z=12;const material=new THREE.MeshStandardMaterial({color:0x4a6588,metalness:.4,roughness:.6});const geometry=new THREE.BoxGeometry(1,1,.18),bars=[];for(let i=0;i<4;i++){const m=new THREE.Mesh(geometry,material);scene.add(m);bars.push(m);}scene.add(new THREE.AmbientLight(0xffffff,2));const light=new THREE.DirectionalLight(0xdbeaff,3);light.position.set(-3,5,8);scene.add(light);let frames=0;redraw=()=>{const r=host.getBoundingClientRect();if(!r.width||!r.height)return;const w=r.width/100,h=r.height/100;camera.left=-w/2;camera.right=w/2;camera.top=h/2;camera.bottom=-h/2;camera.updateProjectionMatrix();renderer.setSize(r.width,r.height,false);bars[0].scale.set(w,.008,1);bars[0].position.set(0,h/2-.025,0);bars[1].scale.set(w,.008,1);bars[1].position.set(0,-h/2+.025,0);bars[2].scale.set(.008,h,1);bars[2].position.set(-w/2+.025,0,0);bars[3].scale.set(.008,h,1);bars[3].position.set(w/2-.025,0,0);material.color.set(document.documentElement.dataset.theme==='dark'?0x4a6588:0xadc7e5);renderer.render(scene,camera);host.dataset.renderer='Three.js r'+THREE.REVISION;host.dataset.renderedFrames=String(++frames);};const observer=new ResizeObserver(redraw);observer.observe(host);redraw();window.addEventListener('pagehide',()=>{observer.disconnect();geometry.dispose();material.dispose();renderer.dispose();},{once:true});}catch(e){$('bezel').dataset.renderer='CSS fallback · '+e.name;}
function viewport(){document.documentElement.style.setProperty('--screen',(window.visualViewport?.height||innerHeight)+'px');}window.visualViewport?.addEventListener('resize',viewport);window.addEventListener('resize',viewport);viewport();setSheetSnap(0);render();const kitchenPrefill=readKitchenPrefill();if(kitchenPrefill){showManual(null,kitchenPrefill.raw);message('Kitchen capture ready · confirm original '+kitchenPrefill.raw+' for public lookup. No inventory change yet.');}void scanner.start();
