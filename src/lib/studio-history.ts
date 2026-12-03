import type { JobManifest } from './cloud-types';
export function expiryText(expiresAt:string|undefined,now=Date.now()){
 if(!expiresAt||!Number.isFinite(Date.parse(expiresAt)))return 'Expiry unavailable';
 const ms=Date.parse(expiresAt)-now;if(ms<=0)return 'Expired';const m=Math.ceil(ms/60000);return m>=60?`Expires in ${Math.floor(m/60)}h ${m%60}m`:`Expires in ${m}m`;
}
export function historyForProject(jobs:JobManifest[],projectId:string|null,now=Date.now()){
 return jobs.filter(j=>(!projectId||j.projectId===projectId)&&(!j.expiresAt||Date.parse(j.expiresAt)>now)).sort((a,b)=>b.createdAt.localeCompare(a.createdAt));
}
