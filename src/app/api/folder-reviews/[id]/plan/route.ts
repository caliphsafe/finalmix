import {NextRequest,NextResponse} from 'next/server';
import {requireOwner} from '@/lib/auth';
import {getJson,putJson} from '@/lib/r2';
import {liveProject} from '@/lib/project-lifecycle';
import {jobManifestKey,type JobManifest} from '@/lib/cloud-types';
import type {FolderReport} from '@/lib/folder-review';
import {buildPlans,planOptionsSchema} from '@/lib/review-planner';
import {apiError} from '@/lib/api';
export async function POST(request:NextRequest,context:{params:Promise<{id:string}>}){
 try{
  const {ownerId}=await requireOwner(),{id}=await context.params;
  const job=await getJson<JobManifest>(jobManifestKey(id));
  if(!job||job.ownerId!==ownerId||job.settings.kind!=='folder_review'||job.state!=='completed'||job.deletedAt||job.deletionPending)return NextResponse.json({error:'Completed folder review not found'},{status:404});
  if(!(await liveProject(job.projectId)))return NextResponse.json({error:'Review expired'},{status:410});
  const key=job.outputAssets?.report;
  if(key!==`users/owner/jobs/${id}/report.json`)return NextResponse.json({error:'Review report unavailable'},{status:404});
  const report=await getJson<FolderReport>(key);if(!report)return NextResponse.json({error:'Report unavailable'},{status:404});
  const parsed=planOptionsSchema.safeParse(await request.json());if(!parsed.success)return NextResponse.json({error:parsed.error.issues[0].message},{status:422});
  try{const updated=buildPlans(report,parsed.data);await putJson(key,updated);return NextResponse.json(updated,{headers:{'Cache-Control':'private, no-store'}});}catch(e){return NextResponse.json({error:(e as Error).message},{status:422});}
 }catch(e){return apiError(e);}
}
