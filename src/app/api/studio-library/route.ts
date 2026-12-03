import {NextRequest,NextResponse} from 'next/server';
import {requireOwner} from '@/lib/auth';
import {apiError} from '@/lib/api';
import {getJson,putJson,listKeys,deleteObject} from '@/lib/r2';
import {librarySchema,type LibraryItem} from '@/lib/studio-library';
import {z} from 'zod';
const prefix=(owner:string)=>`metadata/studio-library/${owner}/`;
export async function GET(){try{const {ownerId}=await requireOwner();const items=(await Promise.all((await listKeys(prefix(ownerId))).map(x=>getJson<LibraryItem>(x.key)))).filter(Boolean);return NextResponse.json({items});}catch(e){return apiError(e);}}
export async function PUT(request:NextRequest){try{const {ownerId}=await requireOwner();const item=librarySchema.parse(await request.json());await putJson(`${prefix(ownerId)}${item.id}.json`,item);return NextResponse.json({item});}catch(e){return e instanceof z.ZodError?NextResponse.json({error:e.issues[0]?.message??'Invalid studio library entry'},{status:422}):apiError(e);}}
export async function DELETE(request:NextRequest){try{const {ownerId}=await requireOwner();const id=z.string().uuid().parse(request.nextUrl.searchParams.get('id'));await deleteObject(`${prefix(ownerId)}${id}.json`);return NextResponse.json({deleted:true});}catch(e){return apiError(e);}}
