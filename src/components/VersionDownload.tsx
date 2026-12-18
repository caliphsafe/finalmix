import type {JobManifest} from '@/lib/cloud-types';
import {Download} from './StudioIcons';
/** Downloads the row's actual stored master, without changing the selected version or creating a new render. */
export default function VersionDownload({job,version,showLabel=false}:{job:JobManifest;version?:number;showLabel?:boolean}){
 if(job.state!=='completed'||job.deletedAt||job.deletionPending||!job.outputAssets?.master)return null;
 const style=String(job.settings.style??'master');
 const label=`Download ${version?`version ${version} · `:''}${style} master WAV`;
 return <><a className={`fm-version-download${showLabel?' fm-version-download-label':''}`} href={`/api/jobs/${encodeURIComponent(job.id)}/audio?kind=master&download=1&redirect=1`} aria-label={label} title={label}><Download size={17}/>{showLabel&&<span>Download master</span>}</a>{job.outputAssets?.mix&&<a className="fm-version-download fm-version-download-label" href={`/api/jobs/${encodeURIComponent(job.id)}/audio?kind=mix&download=1&redirect=1`} aria-label={`Download ${style} mix WAV`} title="Download mix"><Download size={17}/><span>Mix</span></a>}</>;
}
