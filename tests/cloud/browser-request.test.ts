import test from 'node:test';
import assert from 'node:assert/strict';
import { requestJson, StudioRequestError, audioUploadType, pollSerial } from '../../src/lib/browser-request';

const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), {status});
test('Safari Load failed on a read reconnects and returns real server data', async () => {
  let calls = 0;
  const result = await requestJson('/api/jobs', {}, {retryDelayMs:0, fetcher:async () => {
    if (++calls < 3) throw new TypeError('Load failed');
    return response({jobs:[]});
  }});
  assert.deepEqual(result, {jobs:[]}); assert.equal(calls,3);
});
test('a lost render response is not automatically submitted again', async () => {
  let calls = 0;
  await assert.rejects(requestJson('/api/jobs', {method:'POST'}, {fetcher:async () => {
    calls++; throw new TypeError('Load failed');
  }}), /accepted cloud job continues/);
  assert.equal(calls,1);
});
test('API HTML gateway failures recover on safe reads without JSON parse errors', async () => {
  let calls = 0;
  const result = await requestJson('/api/jobs', {}, {retryDelayMs:0,fetcher:async()=>++calls===1
    ? new Response('<html>gateway timeout</html>',{status:504}):response({jobs:[]})});
  assert.deepEqual(result,{jobs:[]}); assert.equal(calls,2);
});
test('active job details survive a 429 without automatic retry',async()=>{
  let calls=0;
  await assert.rejects(requestJson('/api/jobs',{method:'POST'},{fetcher:async()=>{
    calls++;return response({error:'Still active',activeJob:{id:'existing'}},429);
  }}), error=>error instanceof StudioRequestError && (error.activeJob as {id:string}).id==='existing');
  assert.equal(calls,1);
});
test('expired sessions do not enter a retry loop',async()=>{
  let calls=0;
  await assert.rejects(requestJson('/api/projects',{}, {fetcher:async()=>{calls++;return response({},401)}}),/session has expired/);
  assert.equal(calls,1);
});
test('timed out mutations abort and explain the uncertain job state',async()=>{
  await assert.rejects(requestJson('/api/jobs',{method:'POST'}, {timeoutMs:5,fetcher:async(_url,init)=>{
    await new Promise((_,reject)=>init?.signal?.addEventListener('abort',()=>reject(new Error('aborted'))));
    throw new Error('unreachable');
  }}), /timed out.*may still be running/);
});
test('caller cancellation never restarts a read',async()=>{
  const controller = new AbortController(); let calls=0;
  const pending=requestJson('/api/jobs',{signal:controller.signal},{fetcher:async(_url,init)=>{
    calls++; await new Promise((_,reject)=>init?.signal?.addEventListener('abort',()=>reject(new Error('aborted'))));
    return response({});
  }});
  controller.abort(); await assert.rejects(pending,/aborted/); assert.equal(calls,1);
});
test('iOS files with missing MIME labels have consistent signed upload types',()=>{
  for(const [name,type] of [['Song.MP3','audio/mpeg'],['song.m4a','audio/mp4'],['mix.wav','audio/wav']]) {
    assert.equal(audioUploadType({name,type:''}),type);
    assert.equal(audioUploadType({name,type:'application/octet-stream'}),type);
  }
  assert.throws(()=>audioUploadType({name:'file.exe',type:'audio/mpeg'}),/Choose an MP3/);
});
test('slow progress reads never overlap and stop at completion',async()=>{
  let calls=0,active=0,maxActive=0;
  const finished=Promise.withResolvers<void>();
  const stop=pollSerial(async()=>{
    calls++; active++; maxActive=Math.max(active,maxActive);
    await new Promise(resolve=>setTimeout(resolve,15)); active--; return calls;
  }, count=>{if(count===3){finished.resolve();return false;}return true;},()=>assert.fail('unexpected read error'),1);
  await finished.promise; stop(); assert.equal(maxActive,1); assert.equal(calls,3);
});
test('replacing a job ignores a late result from the old job',async()=>{
  const late=Promise.withResolvers<number>(); let updates=0;
  const stop=pollSerial(()=>late.promise,()=>{updates++;return true;},()=>assert.fail('unexpected error'),1);
  stop(); late.resolve(1); await new Promise(resolve=>setTimeout(resolve,5)); assert.equal(updates,0);
});

test('rejected access key is not incorrectly described as an expired session',async()=>{
  await assert.rejects(requestJson('/api/auth/login',{method:'POST'},{fetcher:async()=>response({error:'Access key not accepted'},401)}),/Access key not accepted/);
});
