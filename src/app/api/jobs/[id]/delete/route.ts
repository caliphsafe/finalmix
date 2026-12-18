import { NextRequest,NextResponse } from 'next/server';
import { requireOwner } from '@/lib/auth';
import { apiError } from '@/lib/api';
import { getJsonVersion,putJsonIfMatch,deleteObject,listKeys } from '@/lib/r2';
import { jobManifestKey,type JobManifest } from '@/lib/cloud-types';
import { z } from 'zod';
import {deletionTombstone} from '@/lib/version-deletion';

// Only a completed render can be purged. The immutable completion time and
// creation time survive as a minimal accounting/retention tombstone.
export async function DELETE(request:NextRequest,context:{params:Promise<{id:string}>}) {
 try {
  const {ownerId}=await requireOwner();const {id}=await context.params;
  if(!z.string().uuid().safeParse(id).success||request.nextUrl.searchParams.get('confirm')!==id)return NextResponse.json({error:'Explicit version confirmation required'},{status:400});
  const key=jobManifestKey(id);let record=await getJsonVersion<JobManifest>(key);
  if(!record||record.value.ownerId!==ownerId||record.value.diagnostic)return NextResponse.json({error:'Version not found'},{status:404});
  if(record.value.deletedAt)return NextResponse.json({deleted:true});
  if(record.value.state!=='completed')return NextResponse.json({error:'Only completed versions can be deleted safely. Cancel active renders first.'},{status:409});
  if(!record.value.deletionPending){
   if(!await putJsonIfMatch(key,{...record.value,deletionPending:true},record.etag))return NextResponse.json({error:'Version changed; retry deletion'},{status:409});
   record=await getJsonVersion<JobManifest>(key);
  }
  if(!record)return NextResponse.json({error:'Version expired'},{status:410});
  const job=record.value;if(job.deletedAt)return NextResponse.json({deleted:true});
  const prefix=`users/${ownerId}/jobs/${id}/`;
  for(const item of await listKeys(prefix))await deleteObject(item.key);
  if((await listKeys(prefix)).length)throw new Error('Version cleanup incomplete. Retry deletion.');
  await deleteObject(`metadata/calls/${id}.json`);
  const tombstone=deletionTombstone(job,new Date().toISOString());
  if(!await putJsonIfMatch(key,tombstone,record.etag)){
   const latest=await getJsonVersion<JobManifest>(key);if(!latest?.value.deletedAt)return NextResponse.json({error:'Cleanup completed but accounting update needs retry'},{status:409});
  }
  return NextResponse.json({deleted:true});
 }catch(error){return apiError(error);}
}
