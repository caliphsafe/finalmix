import 'server-only';
import {attachmentDisposition} from './download-names';
import { DeleteObjectCommand, GetObjectCommand, HeadObjectCommand, ListObjectsV2Command, PutObjectCommand, S3Client } from '@aws-sdk/client-s3';
import { getSignedUrl } from '@aws-sdk/s3-request-presigner';
import { env, requireInfrastructure } from '@/lib/env';

let cached: S3Client | undefined;

function client() {
  requireInfrastructure('r2');
  cached ??= new S3Client({
    region: 'auto',
    endpoint: `https://${env.R2_ACCOUNT_ID}.r2.cloudflarestorage.com`,
    credentials: { accessKeyId: env.R2_ACCESS_KEY_ID, secretAccessKey: env.R2_SECRET_ACCESS_KEY },
  });
  return cached;
}

export function privateObjectKey(userId: string, assetId: string, extension: string) {
  const safeExtension = extension.toLowerCase().replace(/[^a-z0-9]/g, '').slice(0, 8) || 'audio';
  return `users/${userId}/assets/${assetId}/source.${safeExtension}`;
}

export async function signUpload(key: string, contentType: string, bytes: number) {
  return getSignedUrl(client(), new PutObjectCommand({
    Bucket: env.R2_BUCKET,
    Key: key,
    ContentType: contentType,
    ContentLength: bytes,
    Metadata: { private: 'true' },
  }), { expiresIn: env.R2_SIGNED_URL_TTL_SECONDS });
}

export async function signDownload(key: string, filename?: string, ttl = 600) {
  return getSignedUrl(client(), new GetObjectCommand({
    Bucket: env.R2_BUCKET,
    Key: key,
    ResponseContentDisposition: filename ? attachmentDisposition(filename) : undefined,
  }), { expiresIn: Math.max(1, Math.min(env.R2_SIGNED_URL_TTL_SECONDS, 600, ttl)) });
}

export async function inspectObject(key: string) {
  return client().send(new HeadObjectCommand({ Bucket: env.R2_BUCKET, Key: key }));
}

export async function deleteObject(key: string) {
  await client().send(new DeleteObjectCommand({ Bucket: env.R2_BUCKET, Key: key }));
}

export async function putJson(key: string, value: unknown) {
  await client().send(new PutObjectCommand({
    Bucket: env.R2_BUCKET,
    Key: key,
    Body: JSON.stringify(value),
    ContentType: 'application/json',
    CacheControl: 'no-store',
  }));
}

export async function getJson<T>(key: string): Promise<T | null> {
  try {
    const result = await client().send(new GetObjectCommand({ Bucket: env.R2_BUCKET, Key: key }));
    return JSON.parse(await result.Body!.transformToString()) as T;
  } catch (error) {
    if ((error as { name?: string }).name === 'NoSuchKey') return null;
    throw error;
  }
}

export async function getJsonVersion<T>(key: string): Promise<{value:T;etag:string} | null> {
  try {
    const response = await client().send(new GetObjectCommand({Bucket:env.R2_BUCKET,Key:key}));
    if (!response.ETag) throw new Error('Storage version unavailable');
    return {value:JSON.parse(await response.Body!.transformToString()) as T,etag:response.ETag};
  } catch(error) {
    if ((error as {name?:string}).name === 'NoSuchKey') return null;
    throw error;
  }
}

export async function putJsonIfMatch(key: string, value: unknown, etag: string) {
  try {
    await client().send(new PutObjectCommand({Bucket:env.R2_BUCKET,Key:key,Body:JSON.stringify(value),
      ContentType:'application/json',CacheControl:'no-store',IfMatch:etag}));
    return true;
  } catch(error) {
    if ((error as {$metadata?:{httpStatusCode?:number}}).$metadata?.httpStatusCode === 412) return false;
    throw error;
  }
}

export async function listKeys(prefix: string) {
  const entries: {key: string; bytes: number; updatedAt?: string}[] = [];
  let token: string | undefined;
  do {
    const result = await client().send(new ListObjectsV2Command({ Bucket: env.R2_BUCKET,
      Prefix: prefix, MaxKeys: 1000, ContinuationToken: token }));
    entries.push(...(result.Contents ?? []).map(entry => ({key: entry.Key!, bytes: entry.Size ?? 0, updatedAt: entry.LastModified?.toISOString()})));
    token = result.IsTruncated ? result.NextContinuationToken : undefined;
  } while (token);
  return entries;
}

/** Never download an unbounded object for external listening analysis. */
export async function readObjectRange(key:string,start:number,end:number){
  if(!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||start<0||end<start||end-start+1>4*1024*1024)throw new Error('Invalid audio range');
  const response=await client().send(new GetObjectCommand({Bucket:env.R2_BUCKET,Key:key,Range:`bytes=${start}-${end}`}));
  if(!response.Body||!response.ContentRange||!response.ContentLength||response.ContentLength>end-start+1)throw new Error('Private audio range unavailable');
  const match=/^bytes (\d+)-(\d+)\/(\d+)$/.exec(response.ContentRange);
  if(!match||Number(match[1])!==start||Number(match[2])!==start+response.ContentLength-1)throw new Error('Unexpected private audio range');
  const bytes=Buffer.from(await response.Body.transformToByteArray());
  if(bytes.length!==response.ContentLength)throw new Error('Incomplete private audio range');
  return bytes;
}

export async function putJsonIfAbsent(key:string,value:unknown){
  try{
    await client().send(new PutObjectCommand({Bucket:env.R2_BUCKET,Key:key,Body:JSON.stringify(value),ContentType:'application/json',CacheControl:'no-store',IfNoneMatch:'*'}));
    return true;
  }catch(error){
    if((error as {$metadata?:{httpStatusCode?:number}}).$metadata?.httpStatusCode===412)return false;
    throw error;
  }
}
