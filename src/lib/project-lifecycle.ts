import 'server-only';
import { getJson, listKeys } from './r2';
import { JobManifest, ProjectManifest, projectManifestKey } from './cloud-types';
import { projectExpiry } from './retention';

export async function storedJobs() {
  const keys = await listKeys('metadata/jobs/');
  return (await Promise.all(keys.map(({ key }) => getJson<JobManifest>(key))))
    .filter((job): job is JobManifest => Boolean(job) && !job?.diagnostic);
}
export async function liveProject(id: string, knownJobs?: JobManifest[]) {
  const project = await getJson<ProjectManifest>(projectManifestKey(id));
  if (!project) return null;
  const expires = projectExpiry(project, knownJobs ?? await storedJobs());
  return expires > Date.now() ? { ...project, expiresAt: new Date(expires).toISOString() } : null;
}
