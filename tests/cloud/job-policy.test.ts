import test from 'node:test';
import assert from 'node:assert/strict';
import { isAbandoned, jobDeadline } from '../../src/lib/job-policy';
import type { JobManifest, JobState } from '../../src/lib/cloud-types';
const job = (strategy:string,state:JobState='mixing'):JobManifest => ({id:'j',projectId:'p',ownerId:'owner',inputAssetId:'a',referenceAssetIds:[],idempotencyKey:'k',
  stage:'Mixing',progress:38,updatedAt:'2026-12-01T00:00:00Z',attempt:1,maxAttempts:1,createdAt:'2026-12-01T00:00:00Z',settings:{strategy},state});
test('running GPU job retains its reservation until runtime plus queue grace expires',()=>{
  const j=job('hybrid');
  assert.equal(isAbandoned(j,jobDeadline(j)-1),false);
  assert.equal(isAbandoned(j,jobDeadline(j)),true);
  assert.equal(jobDeadline(j),Date.parse('2026-12-01T00:20:00Z'));
});
test('CPU jobs receive their longer execution allowance',()=>{
  assert.equal(jobDeadline(job('stereo')),Date.parse('2026-12-01T00:40:00Z'));
});
test('terminal jobs are never recovered or canceled by the expiry policy',()=>{
  for(const state of ['completed','failed','canceled'] as const) assert.equal(isAbandoned(job('stems',state),Infinity),false);
});
