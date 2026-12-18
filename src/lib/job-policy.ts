import type { JobManifest } from './cloud-types';
export const activeStates = new Set(['queued', 'analyzing', 'separating', 'mixing', 'reference_matching', 'mastering', 'evaluating', 'rendering', 'cancel_requested']);
export function jobDeadline(job: JobManifest) {
  return Date.parse(job.createdAt) + (job.settings.strategy === 'stereo' || !job.settings.strategy || job.settings.cpuEligible===true ? 40 : 20) * 60_000;
}
export function isAbandoned(job: JobManifest, now = Date.now()) {return activeStates.has(job.state) && now >= jobDeadline(job);}
