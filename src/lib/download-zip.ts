/** Uncompressed ZIP packaging only. Audio bytes are never decoded or processed. */
export const ZIP_LIMIT=512*1024*1024;
const crcTable=Array.from({length:256},(_,n)=>{let c=n;for(let i=0;i<8;i++)c=c&1?0xedb88320^(c>>>1):c>>>1;return c>>>0;});
function header(size:number){const bytes=new Uint8Array(size);return {bytes,view:new DataView(bytes.buffer)};}
export async function downloadZip(files:{url:string;filename:string;bytes:number}[],signal:AbortSignal,progress:(bytes:number)=>void){
 const parts:BlobPart[]=[],directory:Uint8Array<ArrayBuffer>[]=[],used=new Set<string>();let offset=0,total=0;
 for(const file of files){
  signal.throwIfAborted();
  let name=file.filename,n=2;while(used.has(name.toLowerCase()))name=file.filename.replace(/ (Master|Mix)\.wav$/,` (${n++}) $1.wav`);used.add(name.toLowerCase());
  const encoded=new TextEncoder().encode(name),local=header(30);local.view.setUint32(0,0x04034b50,true);local.view.setUint16(4,20,true);local.view.setUint16(6,0x808,true);local.view.setUint16(12,33,true);local.view.setUint16(26,encoded.length,true);
  const start=offset;parts.push(local.bytes,encoded);offset+=30+encoded.length;
  const response=await fetch(file.url,{signal,credentials:'omit',referrerPolicy:'no-referrer'});if(!response.ok||!response.body)throw new Error(`Could not download ${file.filename}. Refresh and try again.`);
  const reader=response.body.getReader();let crc=0xffffffff,size=0;
  try{while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;total+=value.length;if(total>ZIP_LIMIT)throw new Error('This ZIP exceeds 512 MiB. Select fewer songs per download.');for(let i=0;i<value.length;i++)crc=crcTable[(crc^value[i])&255]^(crc>>>8);parts.push(new Blob([value.slice().buffer]));progress(total);}}finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
  if(size!==file.bytes)throw new Error(`Incomplete download: ${file.filename}. No ZIP was saved.`);
  crc=(crc^0xffffffff)>>>0;const descriptor=header(16);descriptor.view.setUint32(0,0x08074b50,true);descriptor.view.setUint32(4,crc,true);descriptor.view.setUint32(8,size,true);descriptor.view.setUint32(12,size,true);parts.push(descriptor.bytes);offset+=size+16;
  const central=header(46);central.view.setUint32(0,0x02014b50,true);central.view.setUint16(4,20,true);central.view.setUint16(6,20,true);central.view.setUint16(8,0x808,true);central.view.setUint16(14,33,true);central.view.setUint32(16,crc,true);central.view.setUint32(20,size,true);central.view.setUint32(24,size,true);central.view.setUint16(28,encoded.length,true);central.view.setUint32(42,start,true);directory.push(central.bytes,encoded);
 }
 const directoryBytes=directory.reduce((sum,x)=>sum+x.length,0),end=header(22);end.view.setUint32(0,0x06054b50,true);end.view.setUint16(8,files.length,true);end.view.setUint16(10,files.length,true);end.view.setUint32(12,directoryBytes,true);end.view.setUint32(16,offset,true);return new Blob([...parts,...directory,end.bytes],{type:'application/zip'});
}
