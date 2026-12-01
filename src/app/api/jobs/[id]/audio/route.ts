import { NextRequest, NextResponse } from 'next/server';
import { liveProject } from '@/lib/project-lifecycle';
import { z } from 'zod';
import { requireOwner } from '@/lib/auth';
import { apiError } from '@/lib/api';
import { getJson, signDownload } from '@/lib/r2';
import { AssetManifest, JobManifest, assetManifestKey, jobManifestKey } from '@/lib/cloud-types';

const kindSchema = z.enum(['original_match', 'master_match', 'original', 'mix', 'master', 'vocals', 'drums', 'bass', 'other', 'report']);

export async function GET(request: NextRequest, context: { params: Promise<{ id: string }> }) {
  try {
    const { ownerId } = await requireOwner();
    const { id } = await context.params;
    const kind = kindSchema.parse(request.nextUrl.searchParams.get('kind') ?? 'master');
    const download = request.nextUrl.searchParams.get('download') === '1';
    const job = await getJson<JobManifest>(jobManifestKey(id));
    if (!job || job.diagnostic || job.ownerId !== ownerId) return NextResponse.json({ error: 'Job not found' }, { status: 404 });
    const project = await liveProject(job.projectId);
    if (!project) return NextResponse.json({ error: 'This project has expired after 24 hours' }, { status: 410 });
    let key: string | undefined;
    let filename = `finalmix-${kind}.${kind === 'report' ? 'json' : 'wav'}`;
    if (kind === 'original') {
      const source = await getJson<AssetManifest>(assetManifestKey(job.inputAssetId));
      key = source?.objectKey;
      filename = source?.filename ?? filename;
    } else {
      key = job.outputAssets?.[kind];
    }
    if (!key || !key.startsWith('users/owner/')) return NextResponse.json({ error: 'Audio is not available' }, { status: 404 });
    const ttl = Math.max(1, Math.min(600, Math.floor((Date.parse(project.expiresAt) - Date.now()) / 1000)));
    const url = await signDownload(key, download ? filename : undefined, ttl);
    // A real link preserves the user's download gesture on mobile. Only the small
    // authorized redirect passes through Vercel; audio still comes directly from R2.
    if (download && request.nextUrl.searchParams.get('redirect') === '1') {
      const response = NextResponse.redirect(url, 307);
      response.headers.set('Cache-Control', 'private, no-store');
      response.headers.set('Referrer-Policy', 'no-referrer');
      return response;
    }
    return NextResponse.json({ url, expiresIn: ttl }, { headers: {'Cache-Control':'private, no-store'} });
  } catch (error) {
    return error instanceof z.ZodError
      ? NextResponse.json({ error: 'Unknown audio output' }, { status: 422 })
      : apiError(error);
  }
}
