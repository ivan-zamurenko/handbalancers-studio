import test from 'node:test';
import assert from 'node:assert/strict';
import {initial, reduce, restore, adaptation} from './state.js';

const complete = () => {
  let s=reduce(initial(),{type:'start'});
  for(let i=0;i<8;i++)s=reduce(s,{type:'record',value:20});
  return reduce(s,{type:'finish'});
};
test('pause and reload preserve the current set and its draft',()=>{
  let s=reduce(initial(),{type:'start'});
  s=reduce(s,{type:'record',value:18});
  s=reduce(s,{type:'draft',value:'16'});
  s=restore(JSON.stringify(reduce(s,{type:'pause'})));
  assert.equal(s.status,'paused');assert.equal(s.logs.length,1);assert.equal(s.draft,'16');
  assert.throws(()=>reduce(s,{type:'record',value:16}),/not_active/);
  s=reduce(s,{type:'resume'});assert.equal(s.status,'active');
});
test('skip is explicit, zero remains a fact, partial finish never invents sets',()=>{
  let s=reduce(initial(),{type:'start'});
  assert.throws(()=>reduce(s,{type:'record',value:''}),/invalid_value/);
  assert.throws(()=>reduce(s,{type:'skip',reason:''}),/reason_required/);
  s=reduce(s,{type:'record',value:0});
  s=reduce(s,{type:'skip',reason:'rest'});
  s=reduce(s,{type:'finish'});
  assert.equal(s.completion,'partial');assert.equal(s.logs.length,2);
  assert.equal(s.logs[0].value,0);assert.equal(s.logs[1].value,null);
});
test('videos can be attached after finish without changing completed logs',()=>{
  let s=complete();const logs=structuredClone(s.logs);
  s=reduce(s,{type:'video',index:1,quality:'good'});
  assert.deepEqual(s.logs,logs);assert.equal(s.homework,'draft');
  assert.throws(()=>reduce(s,{type:'record',value:30}),/not_active/);
});
test('submission waits for uploads, is idempotent, and keeps homework on retry',()=>{
  let s=complete();s=reduce(s,{type:'video',index:1,quality:'uploading'});
  assert.throws(()=>reduce(s,{type:'submit'}),/uploads_pending/);
  s=reduce(s,{type:'video',index:1,quality:'good'});
  s=reduce(s,{type:'submit'});assert.equal(s.homework,'queued');
  assert.deepEqual(reduce(s,{type:'submit'}),s);
  s=reduce(s,{type:'review-error'});assert.equal(s.videos[1],'good');
  s=reduce(s,{type:'submit'});s=reduce(s,{type:'review-ready'});
  assert.equal(s.homework,'ready');assert.equal(s.completion,'full');
});
test('unclear videos need input, while missing videos never acquire a technique score',()=>{
  let s=complete();s=reduce(s,{type:'video',index:2,quality:'unclear'});
  s=reduce(s,{type:'submit'});s=reduce(s,{type:'review-ready'});
  assert.equal(s.homework,'needs_input');assert.equal(s.videos[0],'none');
  s=reduce(s,{type:'video',index:2,quality:'good'});
  s=reduce(s,{type:'submit'});s=reduce(s,{type:'review-ready'});
  assert.equal(s.homework,'ready');assert.equal(s.videos[0],'none');
});
test('corrupt browser storage resets only the isolated demo',()=>{
  assert.deepEqual(restore('{broken'),initial());
  assert.deepEqual(restore(JSON.stringify({version:1,logs:'oops'})),initial());
});
test('next session changes require reviewed evidence for a completed exercise',()=>{
  let s=complete();s=reduce(s,{type:'submit'});s=reduce(s,{type:'review-ready'});
  assert.equal(adaptation(s),'unchanged');
  s=complete();s=reduce(s,{type:'video',index:1,quality:'good'});
  assert.equal(adaptation(s),'unchanged');
  s=reduce(s,{type:'submit'});s=reduce(s,{type:'review-ready'});
  assert.equal(adaptation(s),'focus');assert.equal(adaptation(s,true),'progression');
});
test('replacing an unclear recording invalidates its old review until resubmission',()=>{
 let s=complete();s=reduce(s,{type:'video',index:1,quality:'unclear'});
 s=reduce(s,{type:'submit'});s=reduce(s,{type:'review-ready'});
 s=reduce(s,{type:'video',index:1,quality:'good'});
 assert.equal(s.homework,'draft');assert.equal(adaptation(s),'unchanged');
 s=reduce(s,{type:'submit'});s=reduce(s,{type:'review-ready'});
 assert.equal(adaptation(s),'focus');
});

const resting=()=>reduce(reduce(initial(),{type:'start'}),{type:'record',value:18,restSeconds:60,now:100000});
test('prescribed rest starts after a set and repeated extensions preserve its elapsed portion',()=>{
 let s=resting();
 assert.deepEqual(s.rest,{deadline:160000,totalMs:60000,frozenMs:null});
 s=reduce(s,{type:'extend-rest',now:115000});
 assert.equal(s.rest.deadline-115000,75000);assert.equal(s.rest.totalMs,90000);
 s=reduce(s,{type:'extend-rest',now:115000});
 assert.equal(s.rest.deadline-115000,105000);assert.equal(s.rest.totalMs,120000);
 assert.equal(s.logs.length,1);
});
test('rest blocks another record or skipped set until explicitly ended',()=>{
 let s=resting();
 assert.throws(()=>reduce(s,{type:'record',value:17,now:115000}),/rest_active/);
 assert.throws(()=>reduce(s,{type:'skip',reason:'time',now:115000}),/rest_active/);
 const facts=structuredClone(s.logs);s=reduce(s,{type:'end-rest',now:115000});
 assert.deepEqual(s.logs,facts);assert.equal(s.rest,null);
 s=reduce(s,{type:'record',value:17,now:115001});assert.equal(s.logs.length,2);
});
test('pause serializes a frozen rest and resumes its exact remainder after a long gap',()=>{
 let s=resting();s=reduce(s,{type:'draft',value:'16'});
 s=reduce(s,{type:'pause',now:125000});
 assert.deepEqual(s.rest,{deadline:null,totalMs:60000,frozenMs:35000});
 s=restore(JSON.stringify(s));assert.equal(s.draft,'16');assert.equal(s.logs.length,1);
 s=reduce(s,{type:'resume',now:900000});
 assert.equal(s.rest.deadline,935000);assert.equal(s.rest.frozenMs,null);
});
test('elapsed rest does not log, skip, finish, or restart after reload',()=>{
 let s=restore(JSON.stringify(resting()));
 s=reduce(s,{type:'rest-expired',now:180000});
 assert.equal(s.rest,null);assert.equal(s.status,'active');assert.equal(s.logs.length,1);
 assert.deepEqual(reduce(s,{type:'rest-expired',now:200000}),s);
});
test('finishing clears rest and the last set does not create another rest',()=>{
 let s=reduce(resting(),{type:'finish',now:110000});
 assert.equal(s.rest,null);assert.equal(s.completion,'partial');assert.equal(s.logs.length,1);
 s=reduce(initial(),{type:'start'});
 for(let i=0;i<8;i++)s=reduce(s,{type:'record',value:20,restSeconds:60,now:100000+i*70000});
 assert.equal(s.rest,null);assert.equal(s.status,'active');
});
test('corrupt rest metadata cannot discard valid recorded facts or create an endless countdown',()=>{
 let s=resting();s.rest={deadline:'invalid',totalMs:60000,frozenMs:null};
 const recovered=restore(JSON.stringify(s));
 assert.equal(recovered.rest,null);assert.deepEqual(recovered.logs,s.logs);
 s=resting();s.rest.frozenMs=90000;
 assert.equal(restore(JSON.stringify(s)).rest,null);
});
