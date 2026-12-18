import {NextRequest,NextResponse} from 'next/server';
import {requireOwner} from '@/lib/auth';
import {apiError} from '@/lib/api';
import {liveProject} from '@/lib/project-lifecycle';
import {listKeys,getJson} from '@/lib/r2';
import type {AssetManifest} from '@/lib/cloud-types';
export async function GET(_:NextRequest,context:{params:Promise<{id:string}>}){
 try{const {ownerId}=await requireOwner();const {id}=await context.params;const project=await liveProject(id);if(!project||project.ownerId!==ownerId)return NextResponse.json({error:'Project not found'},{status:404});
 const assets=(await Promise.all((await listKeys('metadata/assets/')).map(x=>getJson<AssetManifest>(x.key)))).filter((a):a is AssetManifest=>!!a&&a.ownerId===ownerId&&a.projectId===id&&a.state==='ready'&&(a.kind==='source'||a.kind==='stem'));
 return NextResponse.json({project,assets:assets.map(a=>({id:a.id,filename:a.filename,kind:a.kind,bytes:a.bytes}))});}catch(error){return apiError(error);}
}
