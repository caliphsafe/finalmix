import assert from 'node:assert/strict';
import test from 'node:test';
import {createJobSchema,signUploadSchema,preferenceSchema,styles} from '../../src/lib/validation';
const base=()=>({projectId:crypto.randomUUID(),inputAssetId:crypto.randomUUID(),idempotencyKey:crypto.randomUUID()});
test('cloud upload contract rejects executable and invalid identifiers',()=>{
 assert.equal(signUploadSchema.safeParse({projectId:crypto.randomUUID(),filename:'song.exe',contentType:'application/octet-stream',bytes:12,kind:'source'}).success,false);
 assert.equal(signUploadSchema.safeParse({projectId:'not-a-uuid',filename:'song.wav',contentType:'audio/wav',bytes:12,kind:'source'}).success,false);
});
test('engineering job contract bounds settings and defaults to stems',()=>{
 const b=base();assert.equal(createJobSchema.parse(b).strategy,'stems');assert.equal(createJobSchema.safeParse({...b,truePeakCeiling:0}).success,false);assert.equal(createJobSchema.safeParse({...b,outputSampleRate:'192000'}).success,false);assert.equal(createJobSchema.safeParse({...b,referenceAssetIds:Array.from({length:4},()=>crypto.randomUUID())}).success,false);
});
test('job idempotency keys must be UUIDs',()=>assert.equal(createJobSchema.safeParse({...base(),idempotencyKey:'repeat-me'}).success,false));
test('reference, genre and director require validated mode-specific inputs',()=>{
 const b=base(),id=crypto.randomUUID();for(const settings of [{mode:'reference'},{mode:'pro'},{stemGains:{vocals:99}},{style:'reference_matched'},{referenceAssetIds:[id]},{mode:'director'},{mode:'genre'},{mode:'genre',genre:'unknown'}])assert.equal(createJobSchema.safeParse({...b,...settings}).success,false);
 assert.equal(createJobSchema.safeParse({...b,mode:'reference',referenceAssetIds:[id],style:'reference'}).success,true);assert.equal(createJobSchema.safeParse({...b,mode:'genre',genre:'Trap'}).success,true);assert.equal(createJobSchema.safeParse({...b,mode:'director',direction:'bring the vocals forward'}).success,true);assert.equal(createJobSchema.safeParse({...b,strategy:'hybrid',stemGains:{vocals:2}}).success,true);assert.equal(createJobSchema.safeParse({...b,strategy:'stereo'}).success,true);
});
test('thirteen characters, bounded preferences, and reference intensity',()=>{const b=base();assert.equal(styles.length,13);for(const style of styles.filter(s=>s!=='reference'))assert.equal(createJobSchema.safeParse({...b,style}).success,true);assert.equal(preferenceSchema.safeParse({vocals:1.1}).success,false);assert.equal(createJobSchema.safeParse({...b,referenceIntensity:1.1}).success,false);assert.equal(createJobSchema.safeParse({...b,parentJobId:'invalid'}).success,false);});
