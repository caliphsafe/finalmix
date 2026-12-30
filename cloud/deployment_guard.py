"""Read-only pre-deployment check. Does not cancel, recover or modify jobs."""
import json
import os
import modal

app = modal.App('finalmix-deployment-guard')
image = modal.Image.debian_slim(python_version='3.12').pip_install('boto3==1.40.75')
ACTIVE = {'queued','analyzing','separating','mixing','reference_matching','mastering','evaluating','rendering','cancel_requested'}

@app.function(image=image, secrets=[modal.Secret.from_name('finalmix-r2')], cpu=.25, memory=256, timeout=120, max_containers=1, retries=0)
def check_idle():
    import boto3
    from botocore.config import Config
    s3=boto3.client('s3',endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",region_name='auto',aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'],aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'],config=Config(connect_timeout=10,read_timeout=15,retries={'total_max_attempts':2}))
    bucket=os.environ['R2_BUCKET']; active=[]
    for page in s3.get_paginator('list_objects_v2').paginate(Bucket=bucket,Prefix='metadata/jobs/'):
        for entry in page.get('Contents',[]):
            job=json.loads(s3.get_object(Bucket=bucket,Key=entry['Key'])['Body'].read())
            if job.get('state') in ACTIVE:
                active.append({'id':job.get('id'),'state':job['state']})
    if active:
        raise RuntimeError(f'Deployment blocked: {len(active)} audio jobs are still active. No jobs were changed.')
    return {'activeJobs':0,'safeToReplaceWorker':True}

@app.local_entrypoint()
def verify_idle():
    print('FINALMIX_DEPLOYMENT_GUARD='+json.dumps(check_idle.remote()))
