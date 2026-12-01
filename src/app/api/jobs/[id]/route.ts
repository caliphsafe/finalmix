import { NextRequest, NextResponse } from 'next/server';
import { liveProject } from '@/lib/project-lifecycle';
import { reconcileJob } from '@/lib/job-recovery';
import { requireOwner } from '@/lib/auth';
import { apiError } from '@/lib/api';
import { cancelJob } from '@/lib/modal';
import { getJson, putJson } from '@/lib/r2';
import { JobManifest, jobManifestKey } from '@/lib/cloud-types';

export async function GET(_: NextRequest, context: { params: Promise<{ id: string }> }) {
  try {
    const { ownerId } = await requireOwner();
    const { id } = await context.params;
    const job = await getJson<JobManifest>(jobManifestKey(id));
    if (!job || job.diagnostic || job.ownerId !== ownerId) return NextResponse.json({ error: 'Job not found' }, { status: 404 });
    const project = await liveProject(job.projectId);
    if (!project) {
      await reconcileJob(job,true);
      return NextResponse.json({ error: 'Project expired. Choose a new recording to continue.' }, { status: 410 });
    }
    return NextResponse.json({ job: await reconcileJob(job), project });
  } catch (error) {
    return apiError(error);
  }
}

export async function DELETE(_: NextRequest, context: { params: Promise<{ id: string }> }) {
  try {
    const { ownerId } = await requireOwner();
    const { id } = await context.params;
    const job = await getJson<JobManifest>(jobManifestKey(id));
    if (!job || job.diagnostic || job.ownerId !== ownerId) return NextResponse.json({ error: 'Job not found' }, { status: 404 });
    if (['completed', 'failed', 'canceled'].includes(job.state)) return NextResponse.json({ job });
    job.state = 'cancel_requested';
    job.stage = 'Cancellation requested';
    job.updatedAt = new Date().toISOString();
    await putJson(jobManifestKey(job.id), job);
    const call = await getJson<{workerCallId?: string}>(`metadata/calls/${job.id}.json`);
    const result = await cancelJob({ jobId: job.id, workerCallId: call?.workerCallId ?? job.workerCallId });
    if (result.accepted) {
      job.state = 'canceled';
      job.stage = 'Cloud worker canceled';
      await putJson(jobManifestKey(job.id), job);
    }
    return NextResponse.json({ job }, { status: 202 });
  } catch (error) {
    return apiError(error);
  }
}
