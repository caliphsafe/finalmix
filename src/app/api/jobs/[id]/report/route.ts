import { NextResponse, NextRequest } from 'next/server';
import { requireOwner } from '@/lib/auth';
import { apiError } from '@/lib/api';
import { getJson } from '@/lib/r2';
import { liveProject } from '@/lib/project-lifecycle';
import { JobManifest,jobManifestKey } from '@/lib/cloud-types';
export async function GET(_:NextRequest,context:{params:Promise<{id:string}>}){
  try{const {ownerId}=await requireOwner();const {id}=await context.params;const job=await getJson<JobManifest>(jobManifestKey(id));
    if(!job||job.deletedAt||job.deletionPending||job.diagnostic||job.ownerId!==ownerId||job.state!=='completed')return NextResponse.json({error:'Report not found'},{status:404});
    const project=await liveProject(job.projectId);if(!project||project.ownerId!==ownerId)return NextResponse.json({error:'Project expired'},{status:410});
    const key=job.outputAssets?.report;if(!key||!key.startsWith(`users/owner/jobs/${job.id}/`))return NextResponse.json({error:'Report unavailable'},{status:404});
    const report=await getJson<unknown>(key);if(!report)return NextResponse.json({error:'Report unavailable'},{status:404});
    return NextResponse.json(report,{headers:{'Cache-Control':'private, no-store'}});
  }catch(error){return apiError(error);}
}
