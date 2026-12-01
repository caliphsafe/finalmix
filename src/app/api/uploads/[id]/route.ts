import { NextRequest, NextResponse } from 'next/server';
import { requireOwner } from '@/lib/auth';
import { apiError } from '@/lib/api';
import { deleteObject, getJson, putJson } from '@/lib/r2';
import { storedJobs } from '@/lib/project-lifecycle';
import { AssetManifest, assetManifestKey } from '@/lib/cloud-types';

export async function DELETE(_: NextRequest, context: { params: Promise<{ id: string }> }) {
  try {
    const { ownerId } = await requireOwner();
    const { id } = await context.params;
    const asset = await getJson<AssetManifest>(assetManifestKey(id));
    if (!asset || asset.ownerId !== ownerId) return NextResponse.json({ error: 'Upload not found' }, { status: 404 });
    const jobs = (await storedJobs()).filter(job => job.inputAssetId === id || job.referenceAssetIds.includes(id));
    if (jobs.some(job => !['completed', 'failed', 'canceled'].includes(job.state))) {
      return NextResponse.json({ error: 'Cancel the active render before removing this upload' }, { status: 409 });
    }
    // Completed versions retain their original for A/B until their project expires.
    if (jobs.some(job => job.state === 'completed')) return NextResponse.json({ removed: true, retainedForCompletedMix: true });
    await putJson(assetManifestKey(id), { ...asset, state: 'deleted' });
    await deleteObject(asset.objectKey);
    return NextResponse.json({ removed: true, retainedForCompletedMix: false });
  } catch (error) { return apiError(error); }
}
