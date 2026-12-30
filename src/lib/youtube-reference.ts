/** Parse identification only. Never fetch media or arbitrary user-supplied hosts. */
export function youtubeVideoId(value:string):string|null {
  try {
    const u=new URL(value);if(u.protocol!=='https:'||u.username||u.password||u.port)return null;
    const host=u.hostname.toLowerCase();let id:string|null=null;
    if(host==='youtu.be')id=u.pathname.split('/')[1];
    else if(['youtube.com','www.youtube.com','m.youtube.com','music.youtube.com'].includes(host)) {
      if(u.pathname==='/watch')id=u.searchParams.get('v');
      else {const parts=u.pathname.split('/');if(['shorts','embed','live'].includes(parts[1]))id=parts[2];}
    }
    return id&&/^[A-Za-z0-9_-]{11}$/.test(id)?id:null;
  }catch{return null;}
}
