import {randomUUID} from 'node:crypto';
import {NextRequest,NextResponse} from 'next/server';
import {requireOwner} from '@/lib/auth';
import {apiError} from '@/lib/api';
import {infrastructure,env} from '@/lib/env';
import {storedJobs,liveProject} from '@/lib/project-lifecycle';
import {reconcileJob} from '@/lib/job-recovery';
import {activeStates} from '@/lib/job-policy';
import {folderReviewSchema} from '@/lib/folder-review';
import {putJson} from '@/lib/r2';
import {dispatchJob} from '@/lib/modal';
import {jobManifestKey,projectManifestKey,type JobManifest} from '@/lib/cloud-types';
export async function POST(request:NextRequest){
 try{
  await requireOwner();
  if(!infrastructure.processingEnabled)return NextResponse.json({error:'Cloud processing is suspended'},{status:503});
  const parsed=folderReviewSchema.safeParse(await request.json());
  if(!parsed.success)return NextResponse.json({error:parsed.error.issues[0].message},{status:422});
  const input=parsed.data;
  const jobs=await Promise.all((await storedJobs()).map(async j=>reconcileJob(j,!(await liveProject(j.projectId)))));
  const duplicate=jobs.find(j=>j.idempotencyKey===input.idempotencyKey);
  if(duplicate)return NextResponse.json({job:duplicate});
  if(jobs.filter(j=>activeStates.has(j.state)).length>=env.FINALMIX_MAX_ACTIVE_JOBS_PER_USER)return NextResponse.json({error:'Another audio job is active. Finish or cancel it before starting a folder review.'},{status:429});
  if(jobs.filter(j=>Date.parse(j.createdAt)>=Date.now()-86400000).length>=env.FINALMIX_MAX_DAILY_JOBS_PER_USER)return NextResponse.json({error:'Daily processing limit reached. Folder reviews also count toward this limit.'},{status:429});
  const now=new Date().toISOString(),pid=randomUUID();
  await putJson(projectManifestKey(pid),{id:pid,ownerId:'owner',name:'Drive folder review',createdAt:now,updatedAt:now});
  const job:JobManifest={id:randomUUID(),projectId:pid,ownerId:'owner',inputAssetId:randomUUID(),referenceAssetIds:[],idempotencyKey:input.idempotencyKey,state:'queued',stage:'Queued for folder review',progress:0,settings:{kind:'folder_review',strategy:'stereo',cpuEligible:true,folderUrl:input.folderUrl},createdAt:now,updatedAt:now,attempt:1,maxAttempts:1};
  await putJson(jobManifestKey(job.id),job);
  try{
   const result=await dispatchJob({kind:'folder_review',jobId:job.id,folderUrl:input.folderUrl,settings:job.settings,limits:{maxBytes:env.FINALMIX_MAX_UPLOAD_BYTES,maxSeconds:env.FINALMIX_MAX_SONG_SECONDS}});
   await putJson(`metadata/calls/${job.id}.json`,{workerCallId:result.callId});
  }catch{job.state='failed';job.stage='Folder dispatch failed';job.error={code:'DISPATCH_FAILED',message:'Cloud worker could not accept the review. Try again later.'};await putJson(jobManifestKey(job.id),job);}
  return NextResponse.json({job},{status:202});
 }catch(error){return apiError(error);}
}
