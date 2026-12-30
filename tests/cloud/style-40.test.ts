import test from 'node:test';
import assert from 'node:assert/strict';
import {createJobSchema} from '../../src/lib/validation';
const base={projectId:'00000000-0000-4000-8000-000000000001',inputAssetId:'00000000-0000-4000-8000-000000000002',idempotencyKey:'00000000-0000-4000-8000-000000000003',style:'40-style',strategy:'stems'};
test('40 Style accepts neutral four-stem processing and persists caution',()=>{const x=createJobSchema.parse({...base,artifactCaution:true});assert.equal(x.artifactCaution,true);assert.equal(x.style,'40-style');});
test('40 Style rejects stereo substitution, ambience and conflicting directions',()=>{for(const change of [{strategy:'stereo'},{channels:{vocals:{reverb:.1}}},{direction:'warmer'},{preferences:{width:1}}])assert.equal(createJobSchema.safeParse({...base,...change}).success,false);});
