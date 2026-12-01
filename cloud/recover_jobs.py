"""Bounded, CPU-only repair of abandoned private job reservations. No audio reads."""
import json
import os
from datetime import datetime, timezone
import modal

app = modal.App('finalmix-job-recovery')
image = modal.Image.debian_slim(python_version='3.12').pip_install('boto3==1.40.75')

@app.function(image=image, secrets=[modal.Secret.from_name('finalmix-r2')],
              cpu=.25, memory=256, timeout=180, max_containers=1, retries=0)
def recover():
    import boto3
    s3 = boto3.client('s3', endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
        region_name='auto', aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'],
        aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'])
    bucket = os.environ['R2_BUCKET']
    now = datetime.now(timezone.utc)
    result = {'activeBefore':0, 'recovered':0, 'stillActive':0, 'repairErrors':0, 'rollingDayAttempts':0, 'jobs':[]}
    for page in s3.get_paginator('list_objects_v2').paginate(Bucket=bucket, Prefix='metadata/jobs/'):
        for item in page.get('Contents', []):
            response = s3.get_object(Bucket=bucket, Key=item['Key'])
            job = json.loads(response['Body'].read())
            age = (now-datetime.fromisoformat(job['createdAt'].replace('Z','+00:00'))).total_seconds()
            if age < 86400: result['rollingDayAttempts'] += 1
            if job['state'] in ('completed', 'failed', 'canceled'): continue
            result['activeBefore'] += 1
            limit = 2400 if job.get('settings', {}).get('strategy', 'stereo') == 'stereo' else 1200
            record = {'state':job['state'], 'ageMinutes':round(age/60,1), 'limitMinutes':limit//60}
            result['jobs'].append(record)
            if age < limit:
                result['stillActive'] += 1
                continue
            try:
                try:
                    call = json.loads(s3.get_object(Bucket=bucket, Key=f"metadata/calls/{job['id']}.json")['Body'].read())
                except s3.exceptions.NoSuchKey:
                    call = {}
                call_id = call.get('workerCallId') or job.get('workerCallId')
                if call_id:
                    modal.FunctionCall.from_id(call_id).cancel()
                job.update(state='failed', stage='Expired cloud job released', updatedAt=now.isoformat(),
                    error={'code':'STALE_JOB', 'message':'The previous cloud attempt exceeded its allowed time and was stopped. You can retry.'})
                s3.put_object(Bucket=bucket, Key=item['Key'], Body=json.dumps(job), ContentType='application/json',
                              CacheControl='no-store', IfMatch=response['ETag'])
                result['recovered'] += 1
            except Exception as exc:
                # Never print filenames, job identifiers, credentials or provider exception text.
                result['repairErrors'] += 1
                record['errorType'] = type(exc).__name__
    return result

@app.local_entrypoint()
def main():
    result = recover.remote()
    print('FINALMIX_JOB_RECOVERY=' + json.dumps(result))
    if result['repairErrors']: raise RuntimeError('A reservation needs further review; see redacted recovery summary')
