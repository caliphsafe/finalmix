import { NextResponse,NextRequest } from 'next/server';
import { requireOwner } from '@/lib/auth';
import { apiError } from '@/lib/api';
import { getJson,putJson } from '@/lib/r2';
import { preferenceSchema } from '@/lib/validation';
const key='metadata/preferences/owner.json';
export async function GET(){try{await requireOwner();const data=await getJson<unknown>(key);return NextResponse.json({preferences:preferenceSchema.parse(data??undefined)},{headers:{'Cache-Control':'private, no-store'}});}catch(error){return apiError(error);}}
export async function PUT(request:NextRequest){try{await requireOwner();const parsed=preferenceSchema.safeParse(await request.json());if(!parsed.success)return NextResponse.json({error:'Invalid preferences'},{status:422});await putJson(key,parsed.data);return NextResponse.json({preferences:parsed.data});}catch(error){return apiError(error);}}
