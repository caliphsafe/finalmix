import test from 'node:test';
import assert from 'node:assert/strict';
import {readWaveHeader,clipRanges,makeWaveClip} from '../../src/lib/listening-audio';
import {listeningSchema,listeningInstructions,responseText,LISTENING_MODEL} from '../../src/lib/ai-listening';

function waveHeader(frames:number,rate=48000,channels=2,bits=24){
  const size=frames*channels*bits/8;const h=Buffer.alloc(44);
  h.write('RIFF');h.writeUInt32LE(36+size,4);h.write('WAVEfmt ',8);h.writeUInt32LE(16,16);h.writeUInt16LE(1,20);
  h.writeUInt16LE(channels,22);h.writeUInt32LE(rate,24);h.writeUInt32LE(rate*channels*bits/8,28);h.writeUInt16LE(channels*bits/8,32);h.writeUInt16LE(bits,34);
  h.write('data',36);h.writeUInt32LE(size,40);return {h,size:size+44};
}
test('WAV excerpts preserve the native format, frame boundaries and position',()=>{
  const {h,size}=waveHeader(48000*180);const info=readWaveHeader(h,size);const ranges=clipRanges(info);
  assert.equal(ranges.length,3);assert.equal(ranges[0].startSeconds,0);assert.equal(ranges[2].endSeconds,180);
  for(const r of ranges){
    assert.ok(r.frames<=480000);assert.ok(r.startFrame+r.frames<=info.frames);
    const clip=makeWaveClip(info,Buffer.alloc(r.frames*info.blockAlign));const parsed=readWaveHeader(clip,clip.length);
    assert.equal(parsed.frames,r.frames);assert.equal(parsed.sampleRate,48000);assert.deepEqual(parsed.format,info.format);
  }
});
test('short files use their complete duration; high-resolution files are bounded',()=>{
  const short=waveHeader(48000*5);assert.deepEqual(clipRanges(readWaveHeader(short.h,short.size)),[{startFrame:0,frames:240000,startSeconds:0,endSeconds:5}]);
  const high=waveHeader(192000*120,192000,2,32);const info=readWaveHeader(high.h,high.size);assert.ok(clipRanges(info).every(r=>r.frames*info.blockAlign<=4*1024*1024));
});
test('malformed or unsupported media cannot create a review clip',()=>{
  assert.throws(()=>readWaveHeader(Buffer.from('not wave'),100),/supported PCM WAV/);
  const {h,size}=waveHeader(1000);assert.throws(()=>readWaveHeader(h,size-1),/supported PCM WAV/);
  h.writeUInt16LE(3,22);assert.throws(()=>readWaveHeader(h,size),/supported PCM WAV/);
});
test('AI review requires affirmative consent and a nonempty custom question',()=>{
  assert.equal(listeningSchema.safeParse({focus:'mix',consent:false}).success,false);
  assert.equal(listeningSchema.safeParse({focus:'question',consent:true,question:''}).success,false);
  assert.equal(listeningSchema.safeParse({focus:'reference',consent:true}).success,true);
});
test('listening requests separate measurements, excerpts, and uncertain observations',()=>{
  const text=listeningInstructions('compare',{integratedLufs:-9},'','Loudness matched playback exports.');
  assert.equal(LISTENING_MODEL,'gpt-6.3-astra');assert.match(text,/absolute timestamps only within/);assert.match(text,/integratedLufs/);assert.match(text,/Loudness matched/);
});
test('Responses API output is parsed only from completed message text',()=>{
  assert.equal(responseText({status:'completed',output:[{type:'reasoning',content:[{type:'output_text',text:'private'}]},{type:'message',content:[{type:'output_text',text:'Public feedback'}]}]}),'Public feedback');
  assert.throws(()=>responseText({status:'incomplete',output:[]}),/did not complete/);
});
