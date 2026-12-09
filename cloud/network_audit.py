"""Bounded production network audit using a disposable marker, never customer audio."""
import json
import modal

app = modal.App('finalmix-network-audit')
image = modal.Image.debian_slim(python_version='3.12').pip_install('boto3==1.40.75')

@app.function(image=image, secrets=[modal.Secret.from_name('finalmix-r2')],
              cpu=.25, memory=256, timeout=120, max_containers=1, retries=0)
def audit():
    import os
    import uuid
    import urllib.request
    import urllib.error
    import boto3
    from botocore.config import Config
    from datetime import datetime, timezone
    origin = 'https://finalmix.vercel.app'
    s3 = boto3.client('s3', endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
        region_name='auto', aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'],
        aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'],config=Config(signature_version='s3v4'))
    bucket = os.environ['R2_BUCKET']
    key = f'diagnostics/network/{uuid.uuid4()}.bin'
    checks = {}
    def request(url, method='GET', headers=None, data=None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,method=method,headers=headers or {},data=data),timeout=15) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers, b''
    try:
        put = s3.generate_presigned_url('put_object',Params={'Bucket':bucket,'Key':key,'ContentType':'audio/wav'},ExpiresIn=120)
        status,headers,_ = request(put,'OPTIONS',{'Origin':origin,'Access-Control-Request-Method':'PUT','Access-Control-Request-Headers':'content-type'})
        preflight = {'status':status, 'allowOrigin':headers.get('Access-Control-Allow-Origin'),
            'allowMethods':headers.get('Access-Control-Allow-Methods'), 'allowHeaders':headers.get('Access-Control-Allow-Headers')}
        checks['uploadPreflight'] = status in (200,204) and headers.get('Access-Control-Allow-Origin')==origin and 'PUT' in headers.get('Access-Control-Allow-Methods','') and ('content-type' in headers.get('Access-Control-Allow-Headers','').lower() or headers.get('Access-Control-Allow-Headers')=='*')
        status,_,_ = request(put,'PUT',{'Origin':origin,'Content-Type':'audio/wav'},b'FM-AUDIT')
        checks['signedPut'] = status in (200,204)
        get = s3.generate_presigned_url('get_object',Params={'Bucket':bucket,'Key':key},ExpiresIn=120)
        status,headers,body = request(get,headers={'Origin':origin,'Range':'bytes=0-1'})
        checks['rangePlayback'] = status==206 and body==b'FM' and headers.get('Content-Range')=='bytes 0-1/8'
        checks['playbackCors'] = headers.get('Access-Control-Allow-Origin')==origin
        status,_,_ = request(f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com/{bucket}/{key}")
        checks['unsignedObjectPrivate'] = status in (400,401,403)
        for route in ('projects','jobs','uploads/sign'):
            status,_,_=request(f'{origin}/api/{route}',method='POST' if route=='uploads/sign' else 'GET',
                headers={'Content-Type':'application/json'},data=b'{}' if route=='uploads/sign' else None)
            checks[f'private:{route}'] = status==401
        # Only state, duration and error code. Never log names, object keys, IDs or URLs.
        recent=[]
        now=datetime.now(timezone.utc)
        for page in s3.get_paginator('list_objects_v2').paginate(Bucket=bucket,Prefix='metadata/jobs/'):
            for item in page.get('Contents',[]):
                job=json.loads(s3.get_object(Bucket=bucket,Key=item['Key'])['Body'].read())
                age=(now-datetime.fromisoformat(job['createdAt'].replace('Z','+00:00'))).total_seconds()
                if age<86400:
                    recent.append({'state':job['state'],'progress':job['progress'],
                        'errorCode':(job.get('error') or {}).get('code'),'ageMinutes':round(age/60,1)})
        return {'checks':checks,'uploadPreflight':preflight,'recentJobs':recent}
    finally:
        s3.delete_object(Bucket=bucket,Key=key)

@app.local_entrypoint()
def main():
    result=audit.remote()
    print('FINALMIX_NETWORK_AUDIT='+json.dumps(result))
    if not all(result['checks'].values()): raise RuntimeError('Production network verification failed; see named checks above')
