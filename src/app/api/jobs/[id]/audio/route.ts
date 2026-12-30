import { NextRequest, NextResponse } from 'next/server';
import { liveProject } from '@/lib/project-lifecycle';
import { z } from 'zod';
import {audioDownloadName} from '@/lib/download-names';
import { requireOwner } from '@/lib/auth';
import { apiError } from '@/lib/api';
import { getJson, signDownload, inspectObject } from '@/lib/r2';
import { AssetManifest, JobManifest, assetManifestKey, jobManifestKey } from '@/lib/cloud-types';
const kindSchema=z.union([z.string().regex(/^(processed_)?track_[0-9a-fA-F-]{36}$/),z.enum(['original_match','master_match','original','mix','master','vocals','drums','bass','other','processed_vocals','processed_drums','processed_bass','processed_other','report'])]);
export async function GET(request:NextRequest,context:{params:Promise<{id:string}>}){
  try{
    const {ownerId}=await requireOwner();const {id}=await context.params;const kind=kindSchema.parse(request.nextUrl.searchParams.get('kind')??'master');const download=request.nextUrl.searchParams.get('download')==='1';
    const job=await getJson<JobManifest>(jobManifestKey(id));if(!job||job.deletedAt||job.deletionPending||job.diagnostic||job.ownerId!==ownerId)return NextResponse.json({error:'Job not found'},{status:404});
    const project=await liveProject(job.projectId);if(!project||project.ownerId!==ownerId)return NextResponse.json({error:'This project has expired after 24 hours'},{status:410});
    const source=await getJson<AssetManifest>(assetManifestKey(job.inputAssetId));
    const sourceName=source?.ownerId===ownerId&&source.projectId===job.projectId?source.filename:project.name;
    let key:string|undefined;let filename=`finalmix-${kind}.${kind==='report'?'json':'wav'}`;
    if(kind==='original'&&job.outputAssets?.original){key=job.outputAssets.original;}else if(kind==='original'){if(source?.ownerId===ownerId&&source.projectId===job.projectId){key=source.objectKey;filename=source.filename;}}
    else key=job.outputAssets?.[kind as import('@/lib/cloud-types').OutputKind];
    if(kind==='master'||kind==='mix')filename=audioDownloadName(sourceName,kind);
    if(!key||!key.startsWith('users/owner/'))return NextResponse.json({error:'Audio is not available'},{status:404});
    const ttl=Math.max(1,Math.min(600,Math.floor((Date.parse(project.expiresAt)-Date.now())/1000)));const url=await signDownload(key,download?filename:undefined,ttl);
    if(download&&request.nextUrl.searchParams.get('redirect')==='1'){const response=NextResponse.redirect(url,307);response.headers.set('Cache-Control','private, no-store');response.headers.set('Referrer-Policy','no-referrer');return response;}
    const bytes=request.nextUrl.searchParams.get('preload')==='1'?(await inspectObject(key)).ContentLength:undefined;
    return NextResponse.json({url,expiresIn:ttl,bytes,filename},{headers:{'Cache-Control':'private, no-store'}});
  }catch(error){return error instanceof z.ZodError?NextResponse.json({error:'Unknown audio output'},{status:422}):apiError(error);}
}
