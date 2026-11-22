import test from 'node:test';
import assert from 'node:assert/strict';
import {manualBarcodeOutcome,confirmManualLabel} from '../../apps/web/src/manual-barcode-outcome.js';

test('manual barcode outcome requires paired current evidence and a separate confirm action',()=>{
 const intent={code:'00000000',generation:'one',scope:{fictional:true}};
 const active={verified:true,releaseId:'fixture-release',manifestSha256:'a'.repeat(64),lookupIds:['one','two']};
 const result=(lookupId,extra={})=>({lookupId,verified:true,code:intent.code,generation:intent.generation,
  releaseId:active.releaseId,manifestSha256:active.manifestSha256,outcome:'miss',...extra});
 const input={intent,current:{...intent},active,results:active.lookupIds.map(id=>result(id))};
 const unavailable={status:'unavailable',code:'00000000'};
 const storedBefore=JSON.stringify(input);
 assert.deepEqual(manualBarcodeOutcome(input),{status:'exact-miss',code:'00000000'});
 assert.equal(confirmManualLabel(input),null);
 for(const results of [[],[result('one')],[result('one'),result('one')],
  [result('one'),result('two',{outcome:'partial'})],
  [result('one'),result('two',{releaseId:'other-release'})],
  [result('one'),result('two',{manifestSha256:'b'.repeat(64)})],
  [result('one'),result('two',{outcome:'match',matchId:'row'})],
  [result('one'),result('two',{verified:false})]])assert.deepEqual(manualBarcodeOutcome({...input,results}),unavailable);
 assert.deepEqual(manualBarcodeOutcome({...input,active:undefined}),unavailable);
 assert.equal(manualBarcodeOutcome({...input,current:{...intent,generation:'two'}}),null);
 assert.equal(manualBarcodeOutcome({...input,current:{...intent,scope:{fictional:true}}}),null);
 assert.equal(confirmManualLabel({...input,confirmation:{...intent,action:'show-manual-label',label:'Test'}}),null);
 assert.equal(manualBarcodeOutcome({...input,intent:{...intent,code:1234},current:{...intent,code:1234}}),null);
 const confirmation={...intent,action:'confirm-manual-label',releaseId:active.releaseId,manifestSha256:active.manifestSha256,label:' Test '};
 assert.deepEqual(confirmManualLabel({...input,confirmation}),{kind:'confirmed-manual-label',code:'00000000',label:'Test'});
 assert.equal(confirmManualLabel({...input,confirmation:{...confirmation,releaseId:'stale-release'}}),null);
 assert.equal(confirmManualLabel({...input,confirmation:{...confirmation,scope:{}}}),null);
 const matched={...input,results:active.lookupIds.map(id=>result(id,{outcome:'match',matchId:'same-row'}))};
 assert.deepEqual(manualBarcodeOutcome(matched),{status:'matched',code:'00000000',matchId:'same-row'});
 assert.equal(confirmManualLabel({...matched,confirmation}),null);
 assert.equal(JSON.stringify(input),storedBefore,'no effects on the supplied fixture');
});
