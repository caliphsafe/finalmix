import type { JobManifest, ProjectManifest } from './cloud-types';

export const RETENTION_MS = 24 * 60 * 60 * 1000;
export function projectExpiry(project: ProjectManifest, jobs: JobManifest[]): number {
  const completed = jobs.filter(job => job.projectId === project.id && job.state === 'completed')
    .map(job => Date.parse(job.updatedAt)).filter(Number.isFinite);
  return (completed.length ? Math.min(...completed) : Date.parse(project.createdAt)) + RETENTION_MS;
}
export function savedProjects(projects: ProjectManifest[], jobs: JobManifest[], now = Date.now()) {
  return projects.filter(project => jobs.some(job => job.projectId === project.id && job.state === 'completed' && job.settings?.kind !== 'folder_review')
    && projectExpiry(project, jobs) > now)
    .map(project => ({ ...project, expiresAt: new Date(projectExpiry(project, jobs)).toISOString() }));
}
