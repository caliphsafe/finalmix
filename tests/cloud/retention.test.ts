import test from 'node:test';
import assert from 'node:assert/strict';
import { projectExpiry, savedProjects, RETENTION_MS } from '../../src/lib/retention';
import type { ProjectManifest, JobManifest } from '../../src/lib/cloud-types';
const start = '2026-11-30T00:00:00Z';
const project = {id:'p', ownerId:'owner', name:'Song', createdAt:start, updatedAt:start} as ProjectManifest;
const job = (state: string, updatedAt = start) => ({projectId:'p', state, updatedAt}) as JobManifest;
test('drafts and failures never become saved projects', () => {
  assert.deepEqual(savedProjects([project], [], Date.parse(start)), []);
  assert.deepEqual(savedProjects([project], [job('failed')], Date.parse(start)), []);
});
test('completion starts 24 hours, revisions do not extend storage', () => {
  const jobs = [job('completed', '2026-11-30T01:00:00Z'), job('completed', '2026-11-30T02:00:00Z')];
  const expires = Date.parse('2026-12-01T01:00:00Z');
  assert.equal(projectExpiry(project, jobs), expires);
  assert.equal(savedProjects([project], jobs, expires - 1).length, 1);
  assert.equal(savedProjects([project], jobs, expires).length, 0);
});
test('unused upload sessions expire from creation', () => {
  assert.equal(projectExpiry(project, [job('failed')]), Date.parse(start) + RETENTION_MS);
});
