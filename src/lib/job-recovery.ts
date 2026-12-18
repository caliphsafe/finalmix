import 'server-only';
import { JobManifest, jobManifestKey } from './cloud-types';
import { recoverAbandonedJob } from './job-recovery-core';
import { getJson, getJsonVersion, putJsonIfMatch } from './r2';
import { cancelJob } from './modal';

export async function reconcileJob(job: JobManifest, projectExpired=false): Promise<JobManifest> {
  return recoverAbandonedJob(job, {
    readVersion:()=>getJsonVersion<JobManifest>(jobManifestKey(job.id)),
    readCall:()=>getJson<{workerCallId?:string}>(`metadata/calls/${job.id}.json`),
    cancel:workerCallId=>cancelJob({jobId:job.id,workerCallId}),
    write:(updated,etag)=>putJsonIfMatch(jobManifestKey(job.id),updated,etag),
    readLatest:()=>getJson<JobManifest>(jobManifestKey(job.id)),
  }, Date.now(), projectExpired);
}
