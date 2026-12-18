import { randomUUID } from 'node:crypto';
import { activeStates } from '@/lib/job-policy';
import { reconcileJob } from '@/lib/job-recovery';
import { liveProject } from '@/lib/project-lifecycle';
import { NextRequest, NextResponse } from 'next/server';
import { z } from 'zod';
import { requireOwner } from '@/lib/auth';
import { apiError } from '@/lib/api';
import { env, infrastructure } from '@/lib/env';
import { dispatchJob } from '@/lib/modal';
import { getJson, listKeys, putJson } from '@/lib/r2';
import { AssetManifest, JobManifest, assetManifestKey, jobManifestKey } from '@/lib/cloud-types';
import { createJobSchema } from '@/lib/validation';

async function allJobs() {
  const keys = await listKeys('metadata/jobs/');
  const jobs=(await Promise.all(keys.map(({key})=>getJson<JobManifest>(key)))).filter((job):job is JobManifest=>Boolean(job)&&!job?.diagnostic).sort((a,b)=>b.createdAt.localeCompare(a.createdAt));
  const ids=[...new Set(jobs.map(job=>job.projectId))];
  const projects=await Promise.all(ids.map(id=>liveProject(id,jobs)));
  const liveIds=new Set(projects.filter(Boolean).map(project=>project!.id));
  return Promise.all(jobs.map(job=>reconcileJob(job,!liveIds.has(job.projectId))));
}
export async function GET(){
  try {
    const {ownerId}=await requireOwner(); const jobs=await allJobs();
    const ids=[...new Set(jobs.map(j=>j.projectId))]; const projects=await Promise.all(ids.map(id=>liveProject(id,jobs)));
    const map=new Map(projects.filter(p=>p?.ownerId===ownerId).map(p=>[p!.id,p!] as const));
    return NextResponse.json({jobs:jobs.filter(j=>j.ownerId===ownerId&&!j.deletedAt&&map.has(j.projectId)).map(j=>({...j,projectName:map.get(j.projectId)!.name,expiresAt:map.get(j.projectId)!.expiresAt}))});
  }catch(error){return apiError(error);}
}
export async function POST(request:NextRequest){
  try{
    const {ownerId}=await requireOwner();
    if(!infrastructure.processingEnabled)return NextResponse.json({error:'Cloud processing is administratively suspended'},{status:503});
    const input=createJobSchema.parse(await request.json());
    const [project,source,jobs]=await Promise.all([liveProject(input.projectId),getJson<AssetManifest>(assetManifestKey(input.inputAssetId)),allJobs()]);
    if(!project||project.ownerId!==ownerId)return NextResponse.json({error:'Project not found'},{status:404});
    if(!source||source.ownerId!==ownerId||source.projectId!==project.id||source.state!=='ready'||source.kind!=='source')return NextResponse.json({error:'Verified source audio not found'},{status:409});
    const duplicate=jobs.find(job=>job.ownerId===ownerId&&job.idempotencyKey===input.idempotencyKey);if(duplicate)return duplicate.deletedAt||duplicate.deletionPending?NextResponse.json({error:"That request was deleted. Start a new render."},{status:409}):NextResponse.json({job:duplicate});
    if(jobs.filter(job=>activeStates.has(job.state)).length>=env.FINALMIX_MAX_ACTIVE_JOBS_PER_USER)return NextResponse.json({error:'An audio job is still active. Open it below to follow progress or cancel it.',activeJob:jobs.find(job=>activeStates.has(job.state))},{status:429});
    const dayAgo=Date.now()-86_400_000;if(jobs.filter(job=>new Date(job.createdAt).getTime()>=dayAgo).length>=env.FINALMIX_MAX_DAILY_JOBS_PER_USER)return NextResponse.json({error:'Daily processing limit reached'},{status:429});
    if(input.parentJobId&&!jobs.some(j=>j.id===input.parentJobId&&j.ownerId===ownerId&&j.projectId===project.id&&j.inputAssetId===source.id&&j.state==='completed'&&!j.deletedAt&&!j.deletionPending))return NextResponse.json({error:'Previous version is unavailable'},{status:409});
    const references=await Promise.all(input.referenceAssetIds.map(id=>getJson<AssetManifest>(assetManifestKey(id))));
    if(references.some(a=>!a||a.ownerId!==ownerId||a.projectId!==project.id||a.kind!=='reference'||a.state!=='ready'))return NextResponse.json({error:'A verified reference from this project is required'},{status:409});
    const tracks=await Promise.all(input.tracks.map(async t=>({...t,asset:await getJson<AssetManifest>(assetManifestKey(t.assetId))})));
    if(tracks.some(t=>!t.asset||t.asset.ownerId!==ownerId||t.asset.projectId!==project.id||t.asset.state!=='ready'||!['source','stem'].includes(t.asset.kind)))return NextResponse.json({error:'Each studio track must be a verified input from this project'},{status:409});
    if(tracks.reduce((n,t)=>n+(t.asset?.bytes??0),0)>env.FINALMIX_MAX_UPLOAD_BYTES*3)return NextResponse.json({error:'Combined studio files exceed the project upload limit'},{status:413});
    const now=new Date().toISOString();const job:JobManifest={id:randomUUID(),projectId:project.id,ownerId,inputAssetId:source.id,referenceAssetIds:input.referenceAssetIds,idempotencyKey:input.idempotencyKey,state:'queued',stage:'Queued for cloud processing',progress:0,settings:{...input,cpuEligible:true},createdAt:now,updatedAt:now,attempt:1,maxAttempts:2};
    await putJson(jobManifestKey(job.id),job);
    try{
      const dispatched=await dispatchJob({jobId:job.id,sourceObjectKey:source.objectKey,referenceObjectKeys:references.map(a=>a!.objectKey),trackObjects:tracks.map(({asset,...t})=>({...t,objectKey:asset!.objectKey})),settings:input,limits:{maxSeconds:env.FINALMIX_MAX_SONG_SECONDS,maxGpuSeconds:env.FINALMIX_MAX_MONTHLY_GPU_SECONDS_PER_USER}});
      job.workerCallId=typeof dispatched.callId==='string'?dispatched.callId:undefined;await putJson(`metadata/calls/${job.id}.json`,{workerCallId:job.workerCallId});
    }catch(error){job.state='failed';job.stage='Cloud dispatch failed';job.error={code:'DISPATCH_FAILED',message:error instanceof Error?error.message:'Worker dispatch failed'};job.updatedAt=new Date().toISOString();await putJson(jobManifestKey(job.id),job);throw error;}
    return NextResponse.json({job:{...job,projectName:project.name,expiresAt:project.expiresAt}},{status:202});
  }catch(error){return error instanceof z.ZodError?NextResponse.json({error:error.issues[0]?.message??'Invalid engineering job settings'},{status:422}):apiError(error);}
}
