import type { JobManifest } from './cloud-types';
import { isAbandoned, activeStates } from './job-policy';

export type RecoveryDependencies = {
  readVersion:()=>Promise<{value:JobManifest;etag:string}|null>;
  readCall:()=>Promise<{workerCallId?:string}|null>;
  cancel:(id:string)=>Promise<{accepted?:unknown}>;
  write:(job:JobManifest,etag:string)=>Promise<boolean>;
  readLatest:()=>Promise<JobManifest|null>;
};
export async function recoverAbandonedJob(job:JobManifest, deps:RecoveryDependencies, now=Date.now(), projectExpired=false) {
  const eligible=(candidate:JobManifest)=>isAbandoned(candidate,now)||(projectExpired&&activeStates.has(candidate.state));
  if (!eligible(job)) return job;
  const version = await deps.readVersion();
  if (!version || !eligible(version.value)) return version?.value ?? job;
  const call = await deps.readCall();
  const callId = call?.workerCallId ?? version.value.workerCallId;
  if (callId) {
    try { if (!(await deps.cancel(callId)).accepted) return version.value; }
    catch { return version.value; }
  }
  const updated:JobManifest = {...version.value,state:'failed',stage:'Expired cloud job released',updatedAt:new Date(now).toISOString(),
    error:projectExpired?{code:'PROJECT_EXPIRED',message:'The source project expired and its worker was stopped. Upload the recording again to render a new version.'}
      :{code:'STALE_JOB',message:'The previous cloud attempt exceeded its allowed time and was stopped. You can retry.'}};
  return await deps.write(updated,version.etag) ? updated : (await deps.readLatest()) ?? job;
}
