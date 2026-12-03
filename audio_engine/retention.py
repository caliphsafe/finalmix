"""Private object lifecycle. No audio decoding or GPU work."""
import json
from datetime import datetime, timezone

DAY = 86400
TERMINAL = {'completed', 'failed', 'canceled'}

def timestamp(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()

def expiry(project, jobs):
    completed = [timestamp(j['updatedAt']) for j in jobs
                 if j['projectId'] == project['id'] and j['state'] == 'completed']
    return (min(completed) if completed else timestamp(project['createdAt'])) + DAY

def cleanup(s3, bucket, cancel, now=None):
    """Cancel expired workers before deletion; retain tombstones until uploads expire.

    Paginated scans cover metadata and orphaned/late writes. Only FINAL MIX namespaces
    are touched. Failed output files are removed while source audio remains retryable.
    """
    now = now if now is not None else datetime.now(timezone.utc).timestamp()
    def objects(prefix):
        return [o for page in s3.get_paginator('list_objects_v2').paginate(Bucket=bucket, Prefix=prefix)
                for o in page.get('Contents', [])]
    def manifests(prefix):
        return [json.loads(s3.get_object(Bucket=bucket, Key=o['Key'])['Body'].read()) for o in objects(prefix)]
    def delete(key):
        s3.delete_object(Bucket=bucket, Key=key)
        counts['objectsDeleted'] += 1
    def delete_prefix(prefix):
        for obj in objects(prefix):
            delete(obj['Key'])
    counts = {'objectsDeleted': 0, 'projectsExpired': 0}
    jobs = manifests('metadata/jobs/')
    assets = manifests('metadata/assets/')
    projects = manifests('metadata/projects/')
    for project in projects:
        if expiry(project, jobs) > now:
            continue
        related = [j for j in jobs if j['projectId'] == project['id']]
        # Stop writers before removing the manifest. Failure aborts cleanup for safety.
        for job in related:
            if job['state'] not in TERMINAL:
                try:
                    call = json.loads(s3.get_object(Bucket=bucket, Key=f"metadata/calls/{job['id']}.json")['Body'].read())
                except s3.exceptions.NoSuchKey:
                    call = {}
                if call.get('workerCallId'):
                    cancel(call['workerCallId'])
        for asset in assets:
            if asset['projectId'] == project['id']:
                delete_prefix(f"users/owner/assets/{asset['id']}/")
                delete(f"metadata/assets/{asset['id']}.json")
        for job in related:
            delete_prefix(f"users/owner/jobs/{job['id']}/")
            delete(f"metadata/jobs/{job['id']}.json")
            delete(f"metadata/calls/{job['id']}.json")
        delete(f"metadata/projects/{project['id']}.json")
        counts['projectsExpired'] += 1
    for job in jobs:
        if job['state'] in {'failed', 'canceled'}:
            delete_prefix(f"users/owner/jobs/{job['id']}/")
    for asset in assets:
        if asset['state'] == 'deleted':
            delete_prefix(f"users/owner/assets/{asset['id']}/")
    # Catch orphaned audio and any late PUT using an older signed URL after removal.
    project_ids = {p['id'] for p in projects if expiry(p, jobs) > now}
    live_assets = {a['id'] for a in assets if a['projectId'] in project_ids and a['state'] != 'deleted'}
    live_jobs = {j['id'] for j in jobs if j['projectId'] in project_ids and j['state'] not in {'failed', 'canceled'}}
    for kind, ids in [('assets', live_assets), ('jobs', live_jobs)]:
        for obj in objects(f'users/owner/{kind}/'):
            identifier = obj['Key'].split('/')[3]
            if identifier not in ids and now - obj['LastModified'].timestamp() > 3600:
                delete(obj['Key'])
    return counts
