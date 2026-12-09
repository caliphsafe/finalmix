import test from 'node:test';
import assert from 'node:assert/strict';
import {youtubeVideoId} from '../../src/lib/youtube-reference';
import {createJobSchema} from '../../src/lib/validation';
test('YouTube IDs are identified without accepting arbitrary fetch hosts',()=>{
 for(const url of ['https://youtu.be/abcdefghijk?t=2','https://www.youtube.com/watch?v=abcdefghijk','https://music.youtube.com/watch?v=abcdefghijk','https://youtube.com/shorts/abcdefghijk'])assert.equal(youtubeVideoId(url),'abcdefghijk');
 for(const url of ['https://youtube.com.evil.test/watch?v=abcdefghijk','https://youtube.com@evil.test/watch?v=abcdefghijk','http://youtube.com/watch?v=abcdefghijk','javascript:alert(1)','https://youtube.com/watch?v=bad','https://youtube.com:8080/watch?v=abcdefghijk'])assert.equal(youtubeVideoId(url),null);
});
test('A YouTube link never substitutes for measured reference audio',()=>{
 const base={projectId:'11111111-1111-4111-8111-111111111111',inputAssetId:'22222222-2222-4222-8222-222222222222',idempotencyKey:'33333333-3333-4333-8333-333333333333',youtubeReferenceUrl:'https://youtu.be/abcdefghijk',genre:'Hip-Hop',direction:'reduce vocals by 2 dB'};
 assert.equal(createJobSchema.safeParse({...base,mode:'auto'}).success,true);
 assert.equal(createJobSchema.safeParse({...base,mode:'reference'}).success,false);
});
