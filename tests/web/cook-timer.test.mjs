import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {cookingTimers} from '../../apps/web/src/cooking-timers.js';

function timerFixture(){
  const html=readFileSync(new URL('../../apps/web/assets/index.html',import.meta.url),'utf8');
  const input=html.match(/<input[^>]*id="timer-minutes"[^>]*>/)?.[0];
  assert.match(input,/\btype="number"/);
  assert.match(input,/\brequired\b/);
  assert.match(input,/\bmin="1"/);
  assert.match(input,/\bmax="240"/);
  const handles=new Map();
  const notices=[];
  let active=[],now=0,serial=0,rendered;
  const timers=cookingTimers({
    read:()=>structuredClone(active),
    save:rows=>{active=rows;},
    changed:()=>{rendered=structuredClone(active);},
    finished:row=>notices.push(row.name),
    now:()=>now,
    newId:()=>String(++serial),
    schedule:callback=>{handles.set(serial,callback);return serial;},
    unschedule:handle=>handles.delete(handle),
  });
  return {timers,handles,notices,now:ms=>{now=ms;},visible:()=>rendered};
}

test('starting and replacing a named timer render the new deadline before the first scheduled tick',()=>{
  const {timers,handles,visible,now}=timerFixture();
  assert.equal(timers.start('Sauce',2),true);
  assert.equal(visible()[0].deadline,120000);
  const original=visible()[0].id, stale=handles.get(Number(original));
  now(1000);
  assert.equal(timers.start('Sauce',3,original),true);
  const replacement=visible()[0];
  assert.equal(replacement.deadline,181000);
  stale();
  assert.deepEqual(visible(),[replacement]);
  timers.change(replacement.id,'stop');
  assert.deepEqual(visible(),[]);
  assert.equal(handles.size,0);
});

test('invalid replacement preserves the active timer and completion runs once',()=>{
  const {timers,handles,visible,notices,now}=timerFixture();
  timers.start('Sauce',2);
  const first=visible()[0], tick=handles.get(Number(first.id));
  for(const duration of [NaN,0,-1,241,Infinity]){
    assert.equal(timers.start('Sauce',duration,first.id),false);
    assert.deepEqual(visible(),[first]);
  }
  now(120000);
  tick();
  tick();
  assert.equal(visible()[0].state,'finished');
  assert.deepEqual(notices,['Sauce']);
  assert.equal(handles.size,0);
});
