/** Keep the uploaded title; remove only its audio extension and unsafe filename characters. */
export function audioDownloadName(original:string,kind:'master'|'mix'){
 const title=original.replace(/\.(mp3|wav|wave|flac|aiff?|m4a|ogg|aac|opus)$/i,'').replace(/[\x00-\x1f\x7f/\\:*?"<>|]/g,'_').replace(/[. ]+$/g,'').trim().slice(0,180)||'Recording';
 return `${title} ${kind==='master'?'Master':'Mix'}.wav`;
}
export function attachmentDisposition(filename:string){
 const ascii=filename.replace(/[^\x20-\x7e]|["\\]/g,'_');
 return `attachment; filename="${ascii}"; filename*=UTF-8''${encodeURIComponent(filename).replace(/['()*]/g,c=>`%${c.charCodeAt(0).toString(16).toUpperCase()}`)}`;
}
