import test from 'node:test';
import assert from 'node:assert/strict';
import { recoverAbandonedJob, RecoveryDependencies } from '../../src/lib/job-recovery-core';
import type { JobManifest } from '../../src/lib/cloud-types';
const job:JobManifest={id:'j',projectId:'p',ownerId:'owner',inputAssetId:'a',referenceAssetIds:[],idempotencyKey:'k',stage:'Mixing',state:'mixing',progress:38,
  createdAt:'2026-12-01T00:00:00Z',updatedAt:'2026-12-01T00:00:00Z',settings:{strategy:'hybrid'},attempt:1,maxAttempts:1};
const now=Date.parse('2026-12-01T01:00:00Z');
function setup(overrides:Partial<RecoveryDependencies>={}) {
  const events:string[]=[];
  const deps:RecoveryDependencies={readVersion:async()=>({value:job,etag:'version-1'}),readCall:async()=>({workerCallId:'call'}),
    cancel:async()=>{events.push('cancel');return {accepted:true}},write:async(updated,etag)=>{assert.equal(etag,'version-1');assert.equal(updated.state,'failed');events.push('write');return true},
    readLatest:async()=>job,...overrides};
  return {deps,events};
}
test('recovery cancels before releasing a stale reservation',async()=>{
  const {deps,events}=setup();const result=await recoverAbandonedJob(job,deps,now);
  assert.equal(result.error?.code,'STALE_JOB');assert.deepEqual(events,['cancel','write']);
});
test('provider network failure does not release a possibly running job',async()=>{
  const {deps,events}=setup({cancel:async()=>{throw new Error('unreachable')}});
  assert.equal((await recoverAbandonedJob(job,deps,now)).state,'mixing');assert.deepEqual(events,[]);
});
test('conditional write preserves a completion arriving during cancellation',async()=>{
  const {deps}=setup({write:async()=>false,readLatest:async()=>({...job,state:'completed'})});
  assert.equal((await recoverAbandonedJob(job,deps,now)).state,'completed');
});
test('a fresh job never calls cancellation or storage writes',async()=>{
  const {deps,events}=setup({readVersion:async()=>{throw new Error('must not read')}});
  assert.equal(await recoverAbandonedJob(job,deps,Date.parse(job.createdAt)),job);assert.deepEqual(events,[]);
});
test('a fresh worker belonging to an expired project is canceled before admission is released',async()=>{
  const {deps,events}=setup();
  const result=await recoverAbandonedJob(job,deps,Date.parse(job.createdAt)+1000,true);
  assert.equal(result.error?.code,'PROJECT_EXPIRED');assert.deepEqual(events,['cancel','write']);
});
test('an expired project cannot overwrite a completion or release an uncanceled worker',async()=>{
  const completed={...job,state:'completed' as const};
  const {deps,events}=setup({readVersion:async()=>({value:completed,etag:'v2'})});
  assert.equal((await recoverAbandonedJob(job,deps,now,true)).state,'completed');assert.deepEqual(events,[]);
  const blocked=setup({cancel:async()=>({accepted:false})});
  assert.equal((await recoverAbandonedJob(job,blocked.deps,now,true)).state,'mixing');assert.deepEqual(blocked.events,[]);
});
