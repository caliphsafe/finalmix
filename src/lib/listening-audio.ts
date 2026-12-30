/** Bounded, frame-aligned extracts from the stored WAV exports, never from URLs supplied by users. */
export type WaveInfo={format:Buffer;dataOffset:number;dataSize:number;sampleRate:number;blockAlign:number;frames:number};
export type ClipRange={startFrame:number;frames:number;startSeconds:number;endSeconds:number};
const fail=()=>new Error('This recording does not have a supported PCM WAV listening export.');
export function readWaveHeader(header:Buffer,totalBytes:number):WaveInfo{
  if(header.length<44||header.toString('ascii',0,4)!=='RIFF'||header.toString('ascii',8,12)!=='WAVE')throw fail();
  let format:Buffer|undefined;
  for(let offset=12;offset+8<=header.length;){
    const kind=header.toString('ascii',offset,offset+4),size=header.readUInt32LE(offset+4),start=offset+8;
    if(kind==='fmt '){
      if(size<16||size>64||start+size>header.length)throw fail();
      format=Buffer.from(header.subarray(start,start+size));
    }
    if(kind==='data'){
      if(!format||start+size>totalBytes)throw fail();
      const type=format.readUInt16LE(0),channels=format.readUInt16LE(2),sampleRate=format.readUInt32LE(4),blockAlign=format.readUInt16LE(12),bits=format.readUInt16LE(14);
      const subtype=type===65534&&format.length>=40?format.readUInt32LE(24):type;
      if(![1,3].includes(subtype)||![1,2].includes(channels)||sampleRate<8000||sampleRate>192000||![16,24,32].includes(bits)||(subtype===3&&bits!==32)||blockAlign!==channels*bits/8||format.readUInt32LE(8)!==sampleRate*blockAlign||size%blockAlign||size===0)throw fail();
      return {format,dataOffset:start,dataSize:size,sampleRate,blockAlign,frames:size/blockAlign};
    }
    if(start+size>header.length)break;
    offset=start+size+(size%2);
  }
  throw fail();
}
export function clipRanges(info:WaveInfo):ClipRange[]{
  // At most 3 * 480k stereo frames per track and 4 MiB per excerpt.
  const maxFrames=Math.min(info.sampleRate*12,480000,Math.floor(4*1024*1024/info.blockAlign));
  const count=Math.min(3,Math.ceil(info.frames/maxFrames));
  const frames=Math.min(maxFrames,Math.ceil(info.frames/count));
  return Array.from({length:count},(_,i)=>{
    const startFrame=count===1?0:Math.floor((info.frames-frames)*(i/(count-1)));
    return {startFrame,frames,startSeconds:startFrame/info.sampleRate,endSeconds:(startFrame+frames)/info.sampleRate};
  });
}
export function makeWaveClip(info:WaveInfo,pcm:Buffer):Buffer{
  if(!pcm.length||pcm.length>4*1024*1024||pcm.length%info.blockAlign)throw fail();
  const pad=info.format.length%2,n=12+8+info.format.length+pad+8;
  const header=Buffer.alloc(n);header.write('RIFF',0);header.writeUInt32LE(n-8+pcm.length+(pcm.length%2),4);header.write('WAVEfmt ',8);
  header.writeUInt32LE(info.format.length,16);info.format.copy(header,20);header.write('data',n-8);header.writeUInt32LE(pcm.length,n-4);
  return Buffer.concat([header,pcm,Buffer.alloc(pcm.length%2)]);
}
