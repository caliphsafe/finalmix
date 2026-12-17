"""FINAL MIX cloud worker. The existing app name and signed endpoints remain stable."""
import hashlib
import hmac
import json
import os
import tempfile
import time
from pathlib import Path
import modal
from fastapi import Request

app = modal.App("final-mix-v3")
image = (modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg", "libsndfile1")
    .pip_install("boto3==1.40.75", "fastapi==0.121.3", "numpy==2.3.5", "scipy==1.16.3", "requests==2.32.5", "gdown==5.2.0")
    .add_local_python_source("audio_engine"))

def download_model():
    from demucs.pretrained import get_model
    get_model("htdemucs")

gpu_image = (modal.Image.debian_slim(python_version="3.11")
    .apt_install("ffmpeg", "libsndfile1")
    .pip_install("torch==2.5.1", "torchaudio==2.5.1", "demucs==4.0.1", "numpy==1.26.4", "scipy==1.16.3", "boto3==1.40.75", "requests==2.32.5", "fastapi==0.121.3")
    .run_function(download_model).add_local_python_source("audio_engine"))
r2_secret = modal.Secret.from_name("finalmix-r2")
worker_secret = modal.Secret.from_name("finalmix-worker")


def _r2():
    import boto3
    return boto3.client("s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com", region_name="auto", aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"])


@app.function(image=image, secrets=[r2_secret], schedule=modal.Period(minutes=15), cpu=0.25, memory=256, timeout=300, max_containers=1, retries=0)
def cleanup_expired():
    from audio_engine.retention import cleanup
    return cleanup(_r2(), os.environ['R2_BUCKET'], lambda call_id: modal.FunctionCall.from_id(call_id).cancel())

@app.local_entrypoint()
def run_cleanup():
    print('FINALMIX_CLEANUP=' + json.dumps(cleanup_expired.remote()))

@app.function(image=image, secrets=[r2_secret], cpu=0.25, memory=256, timeout=300, max_containers=1, retries=0)
def retention_smoke_check():
    import uuid
    from datetime import datetime, timezone, timedelta
    from audio_engine.retention import cleanup
    s3, bucket = _r2(), os.environ['R2_BUCKET']
    keys = []
    expired_audio = live_audio = None
    try:
        for expired in (True, False):
            pid, aid, jid = (str(uuid.uuid4()) for _ in range(3))
            date = (datetime.now(timezone.utc) - timedelta(days=2 if expired else 0)).isoformat()
            audio_key = f'users/owner/assets/{aid}/source.wav'
            if expired: expired_audio = audio_key
            else: live_audio = audio_key
            records = {
                f'metadata/projects/{pid}.json': {'id':pid, 'ownerId':'owner', 'name':'Retention verification', 'createdAt':date, 'updatedAt':date},
                f'metadata/assets/{aid}.json': {'id':aid, 'projectId':pid, 'state':'ready'},
                f'metadata/jobs/{jid}.json': {'diagnostic':True, 'id':jid, 'projectId':pid, 'ownerId':'owner', 'inputAssetId':aid,
                    'referenceAssetIds':[], 'idempotencyKey':jid, 'settings':{'mode':'verification', 'style':'retention'},
                    'state':'completed', 'stage':'Retention verification', 'progress':100,
                    'attempt':1, 'maxAttempts':1, 'createdAt':date, 'updatedAt':date},
                audio_key: {'syntheticRetentionMarker':True},
            }
            for key, value in records.items():
                keys.append(key); s3.put_object(Bucket=bucket, Key=key, Body=json.dumps(value))
        result = cleanup(s3, bucket, lambda call_id: modal.FunctionCall.from_id(call_id).cancel())
        s3.head_object(Bucket=bucket, Key=live_audio)
        try:
            s3.head_object(Bucket=bucket, Key=expired_audio)
        except Exception as exc:
            if str(getattr(exc, 'response', {}).get('Error', {}).get('Code')) not in ('404', 'NoSuchKey'): raise
        else: raise RuntimeError('Expired retention marker still exists')
        return {**result, 'expiredObjectDeleted':True, 'unexpiredObjectPreserved':True}
    finally:
        for key in keys: s3.delete_object(Bucket=bucket, Key=key)

@app.local_entrypoint()
def verify_retention():
    print('FINALMIX_RETENTION_TEST=' + json.dumps(retention_smoke_check.remote()))


def _signature(body: str, timestamp: str) -> str:
    return hmac.new(os.environ["MODAL_WEBHOOK_SECRET"].encode(), f"{timestamp}.{body}".encode(), hashlib.sha256).hexdigest()


def _progress(job_id: str, state: str, stage: str, progress: int, **extra):
    import requests
    payload = {"jobId": job_id, "state": state, "stage": stage, "progress": progress, **extra}
    body = json.dumps(payload, separators=(",", ":")); timestamp = str(int(time.time()))
    response = requests.post(os.environ["VERCEL_PROGRESS_URL"], data=body, headers={"content-type": "application/json", "x-finalmix-timestamp": timestamp, "x-finalmix-signature": _signature(body, timestamp)}, timeout=15)
    response.raise_for_status()

@app.function(image=image, secrets=[r2_secret, worker_secret], cpu=4, memory=8192, timeout=1800, scaledown_window=60, max_containers=1)
def process_job(payload: dict):
    return run_pipeline(payload)

@app.function(image=gpu_image, secrets=[r2_secret, worker_secret], gpu="L4", cpu=2, memory=8192, timeout=600, max_containers=1, scaledown_window=2, retries=0)
def process_stems(payload: dict):
    return run_pipeline(payload)


def run_pipeline(payload: dict):
    from audio_engine.cloud_pipeline import run
    if payload.get('kind')=='folder_review':
        from audio_engine.cloud_review import run
    try:
        return run(payload, _r2(), os.environ['R2_BUCKET'], _progress)
    except Exception as exc:
        _progress(payload['jobId'], 'failed', 'Cloud processing failed', 0, error={'code':'PROCESSING_FAILED','message':str(exc)[:500]})
        raise


def _verify_request(request_body: bytes, timestamp: str | None, supplied: str | None):
    if not timestamp or not supplied: return False
    try:
        if abs(time.time() - int(timestamp)) > 300: return False
        return hmac.compare_digest(_signature(request_body.decode(), timestamp), supplied)
    except (ValueError, UnicodeError, TypeError): return False


async def submit_http(request: Request):
    from fastapi import HTTPException
    body = await request.body()
    if not _verify_request(body, request.headers.get('x-finalmix-timestamp'), request.headers.get('x-finalmix-signature')): raise HTTPException(401, 'Invalid job signature')
    payload=json.loads(body)
    if payload.get('kind')=='folder_review':
        call=process_job.spawn(payload)
        return {'accepted':True,'callId':call.object_id}
    strategy=payload.get('settings',{}).get('strategy','stereo')
    if strategy not in ('stereo','hybrid','stems'): raise HTTPException(422,'Unknown processing strategy')
    worker=process_job if strategy=='stereo' or payload.get('trackObjects') else process_stems
    if worker is process_stems:
        try:
            source=payload['sourceObjectKey']; marker=source.rsplit('/',1)[0]+'/cache/ready.json'; store=_r2(); bucket=os.environ['R2_BUCKET']; ready=json.loads(store.get_object(Bucket=bucket,Key=marker)['Body'].read()); head=store.head_object(Bucket=bucket,Key=source)
            if ready.get('etag')==head.get('ETag') and ready.get('key','').startswith(marker.rsplit('/',1)[0]+'/htdemucs-'):
                store.head_object(Bucket=bucket,Key=ready['key']);payload['_cacheCpu']=True;payload['_cacheMarker']=marker;worker=process_job
        except Exception:pass
    call=worker.spawn(payload)
    return {'accepted':True,'callId':call.object_id}

async def cancel_http(request: Request):
    from fastapi import HTTPException
    body=await request.body()
    if not _verify_request(body,request.headers.get('x-finalmix-timestamp'),request.headers.get('x-finalmix-signature')): raise HTTPException(401,'Invalid cancellation signature')
    payload=json.loads(body); call_id=payload.get('workerCallId')
    if call_id: modal.FunctionCall.from_id(call_id).cancel()
    return {'accepted':bool(call_id)}

@app.function(image=image,secrets=[worker_secret,r2_secret],timeout=60,max_containers=2)
@modal.fastapi_endpoint(method='POST')
async def submit(request: Request): return await submit_http(request)

@app.function(image=image,secrets=[worker_secret],timeout=60,max_containers=2)
@modal.fastapi_endpoint(method='POST')
async def cancel(request: Request): return await cancel_http(request)

@app.function(image=image,secrets=[r2_secret,worker_secret],cpu=0.25,memory=256,timeout=90,max_containers=1,retries=0)
def connectivity_check():
    import uuid, re, boto3, requests
    from botocore.config import Config
    bucket=os.environ['R2_BUCKET']
    results={'configuration':{'accountIdIs32Hex':bool(re.fullmatch(r'[a-fA-F0-9]{32}',os.environ['R2_ACCOUNT_ID'])),
        'accessKeyIdIs32Hex':bool(re.fullmatch(r'[a-fA-F0-9]{32}',os.environ['R2_ACCESS_KEY_ID'])),
        'secretAccessKeyIs64Hex':bool(re.fullmatch(r'[a-fA-F0-9]{64}',os.environ['R2_SECRET_ACCESS_KEY'])),
        'bucketMatchesExpected':bucket=='finalmix-audio','valuesHaveSurroundingWhitespace':any(os.environ[k]!=os.environ[k].strip() for k in ('R2_ACCOUNT_ID','R2_ACCESS_KEY_ID','R2_SECRET_ACCESS_KEY','R2_BUCKET'))}}
    for name,options in (('sdkDefaults',{}),('explicitS3Compatibility',{'signature_version':'s3v4','s3':{'addressing_style':'path'},'request_checksum_calculation':'when_required','response_checksum_validation':'when_required'})):
        client=boto3.client('s3',endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",region_name='auto',aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'],aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'],config=Config(connect_timeout=10,read_timeout=15,retries={'total_max_attempts':2},**options))
        results[name]=_storage_probe(client,bucket,f'diagnostics/{uuid.uuid4()}/connectivity.txt')
    if bucket!='finalmix-audio': results['expectedProjectBucket']=_storage_probe(client,'finalmix-audio',f'diagnostics/{uuid.uuid4()}/connectivity.txt')
    body=json.dumps({'jobId':str(uuid.uuid4()),'state':'queued','stage':'Connectivity probe','progress':0},separators=(',',':')); timestamp=str(int(time.time()))
    try:
        response=requests.post(os.environ['VERCEL_PROGRESS_URL'],data=body,headers={'content-type':'application/json','x-finalmix-timestamp':timestamp,'x-finalmix-signature':_signature(body,timestamp)},timeout=10)
        try: error=response.json().get('error','')
        except ValueError: error=''
        results['vercelCallback']={'httpStatus':response.status_code,'signatureAndStorageReadPassed':response.status_code==404 and error=='Job not found','storageAccessDenied':'Access Denied' in error or 'AccessDenied' in error,'invalidSignature':response.status_code==401}
    except requests.RequestException: results['vercelCallback']={'networkFailure':True}
    return results


def _storage_probe(client,bucket,key):
    results={}
    def check(name,operation):
        try: operation(); results[name]={'ok':True}; return True
        except Exception as exc:
            response=getattr(exc,'response',None) or {}; code=str(response.get('Error',{}).get('Code',type(exc).__name__))
            results[name]={'ok':False,'code':code[:80],'httpStatus':response.get('ResponseMetadata',{}).get('HTTPStatusCode')}; return False
    check('headBucket',lambda:client.head_bucket(Bucket=bucket)); check('listEmptyProbePrefix',lambda:client.list_objects_v2(Bucket=bucket,Prefix=key,MaxKeys=1)); check('readMissingProbe',lambda:client.get_object(Bucket=bucket,Key=key))
    marker=b'FINAL MIX private storage connectivity check'
    if check('putObject',lambda:client.put_object(Bucket=bucket,Key=key,Body=marker)):
        def readback():
            if client.get_object(Bucket=bucket,Key=key)['Body'].read()!=marker: raise ValueError('Readback mismatch')
        try: check('readback',readback)
        finally: check('deleteProbe',lambda:client.delete_object(Bucket=bucket,Key=key))
    return results

@app.local_entrypoint()
def verify_connectivity():
    result=connectivity_check.remote(); print('FINALMIX_DIAGNOSTIC='+json.dumps(result))
    if not (result['sdkDefaults'].get('readback',{}).get('ok') and result['sdkDefaults'].get('deleteProbe',{}).get('ok') and result['vercelCallback'].get('signatureAndStorageReadPassed')): raise RuntimeError('Cloud connectivity incomplete; see redacted FINALMIX_DIAGNOSTIC results')


@app.function(image=image,secrets=[r2_secret,worker_secret],cpu=1,memory=1024,timeout=480,max_containers=1,retries=0)
def audio_smoke_check(submit_url: str, strategy: str='stereo',duration_seconds: int=6,source_rate: int=44100,fixture: str='tone'):
    """Existing signed end-to-end verification, plus active V4.1 report and processed stems."""
    import uuid
    import numpy as np
    import requests
    from datetime import datetime,timezone
    from audio_engine import dsp
    if not 6<=duration_seconds<=30 or source_rate not in (44100,48000) or fixture not in ('tone','arrangement'): raise ValueError('Diagnostic input exceeds its bounded test envelope')
    s3,bucket=_r2(),os.environ['R2_BUCKET']; job_id=str(uuid.uuid4()); source_key=f'diagnostics/{job_id}/source.mp3'; manifest_key=f'metadata/jobs/{job_id}.json'; prefix=f'users/owner/jobs/{job_id}'
    cleanup=[source_key,manifest_key]+[f'{prefix}/{name}.wav' for name in ('mix','master','original_match','master_match','vocals','drums','bass','other','processed_vocals','processed_drums','processed_bass','processed_other')]+[f'{prefix}/report.json']; worker_call_id=None
    try:
        with tempfile.TemporaryDirectory(prefix='finalmix-cloud-test-') as directory:
            root=Path(directory); sr=source_rate; t=np.arange(sr*duration_seconds)/sr; envelope=np.minimum(1,t*10)*np.minimum(1,(duration_seconds-t)*10)
            mono=envelope*(.08*np.sin(2*np.pi*110*t)+.045*np.sin(2*np.pi*440*t))
            if fixture=='arrangement':
                rng=np.random.default_rng(43); beat=np.mod(t,.5); kick=.16*np.sin(2*np.pi*(55*beat+18*(1-np.exp(-beat*30))))*np.exp(-beat*25); hats=.025*rng.normal(size=len(t))*np.exp(-np.mod(t,.25)*120); melody_frequency=np.array([220,277.18,329.63,246.94])[(t//2).astype(int)%4]; phase=2*np.pi*np.cumsum(melody_frequency)/sr; melody=.05*(np.sin(phase)+.35*np.sin(phase*2))*(.6+.4*np.sin(2*np.pi*2*t)**2); mono=envelope*(mono*(.7+.3*np.sin(t*.5)**2)+kick+hats+melody)
            source=np.stack([mono,mono+envelope*.01*np.sin(2*np.pi*660*t)],axis=1); wav,mp3=root/'source.wav',root/'source.mp3'; dsp.write_float(wav,source,sr); dsp.run(['ffmpeg','-v','error','-y','-i',str(wav),'-c:a','libmp3lame','-b:a','192k',str(mp3)])
            upload=s3.generate_presigned_url('put_object',Params={'Bucket':bucket,'Key':source_key,'ContentType':'audio/mpeg'},ExpiresIn=120); origin='https://finalmix.vercel.app'; preflight=requests.options(upload,headers={'Origin':origin,'Access-Control-Request-Method':'PUT','Access-Control-Request-Headers':'content-type'},timeout=15); cors_ok=preflight.status_code<300 and preflight.headers.get('Access-Control-Allow-Origin')==origin
            uploaded=requests.put(upload,data=mp3.read_bytes(),headers={'Content-Type':'audio/mpeg','Origin':origin},timeout=15)
            if uploaded.status_code>=300: raise RuntimeError(f'Signed source upload failed (HTTP {uploaded.status_code})')
            now=datetime.now(timezone.utc).isoformat(); settings={'mode':'auto','strategy':strategy,'style':'balanced','outputBitDepth':'24','outputSampleRate':'source','truePeakCeiling':-1.0}
            if fixture=='arrangement': settings['stemGains']={'vocals':1,'drums':1.5,'bass':-1.5,'other':0}
            manifest={'diagnostic':True,'id':job_id,'projectId':str(uuid.uuid4()),'ownerId':'owner','inputAssetId':str(uuid.uuid4()),'referenceAssetIds':[],'idempotencyKey':str(uuid.uuid4()),'state':'queued','stage':'Synthetic cloud verification','progress':0,'settings':settings,'createdAt':now,'updatedAt':now,'attempt':1,'maxAttempts':1}
            s3.put_object(Bucket=bucket,Key=manifest_key,Body=json.dumps(manifest),ContentType='application/json'); body=json.dumps({'jobId':job_id,'sourceObjectKey':source_key,'settings':settings},separators=(',',':'))
            rejected=requests.post(submit_url,data=body,headers={'content-type':'application/json'},timeout=20)
            if rejected.status_code!=401: raise RuntimeError(f'Unsigned job rejection failed (HTTP {rejected.status_code})')
            stamp=str(int(time.time())); accepted=requests.post(submit_url,data=body,headers={'content-type':'application/json','x-finalmix-timestamp':stamp,'x-finalmix-signature':_signature(body,stamp)},timeout=20)
            if accepted.status_code!=200: raise RuntimeError(f'Signed job dispatch failed (HTTP {accepted.status_code})')
            worker_call_id=accepted.json()['callId']; observed_stages=[]; observation_started=time.monotonic(); deadline=observation_started+360
            while time.monotonic()<deadline:
                job=json.loads(s3.get_object(Bucket=bucket,Key=manifest_key)['Body'].read())
                if not observed_stages or observed_stages[-1]['stage']!=job['stage']: observed_stages.append({'stage':job['stage'],'elapsedSeconds':round(time.monotonic()-observation_started,3)})
                if job['state'] in ('completed','failed'): break
                time.sleep(1)
            else: raise RuntimeError('Synthetic cloud job timed out at '+str(job.get('stage')))
            if job['state']!='completed': raise RuntimeError('Synthetic cloud audio processing failed: '+str(job.get('error',{}).get('message','unknown worker error')))
            download=s3.generate_presigned_url('get_object',Params={'Bucket':bucket,'Key':f'{prefix}/master.wav'},ExpiresIn=120); response=requests.get(download,timeout=15)
            if response.status_code!=200: raise RuntimeError(f'Signed WAV download failed (HTTP {response.status_code})')
            output=root/'master.wav'; output.write_bytes(response.content); info=dsp.probe(output); decoded,rate=dsp.decode(output); original,original_rate=dsp.decode(mp3); measured=dsp.analyze(decoded,rate,output); changed=decoded.shape==original.shape and float(np.max(np.abs(decoded-original)))>1e-5
            checks={'format':info['codec']=='pcm_s24le','bitDepth':info['bits']==24,'sampleRate':rate==original_rate==source_rate,'channels':info['channels']==2,'duration':abs(len(decoded)/rate-len(original)/original_rate)<.01,'changedSamples':changed,'noClipping':measured['clipped_samples']==0,'truePeak':measured['true_peak_db'] is not None and measured['true_peak_db']<=-.95,'browserUploadCors':cors_ok}
            preview_levels=[]
            for label in ('original_match','master_match'):
                path=root/f'{label}.wav'; s3.download_file(bucket,f'{prefix}/{label}.wav',str(path)); preview_levels.append(dsp.loudness(path)['integrated_lufs'])
            checks['matchedComparison']=all(v is not None for v in preview_levels) and abs(preview_levels[0]-preview_levels[1])<=.15
            details=json.loads(s3.get_object(Bucket=bucket,Key=f'{prefix}/report.json')['Body'].read()); checks['engineVersion']=details.get('version')=='v4.2-studio-preview.2'
            policy=details.get('loudness',{}); checks['loudnessPolicy']=policy.get('policyVersion')=='1' and policy.get('measuredLufs')==measured['integrated_lufs'] and policy.get('inRange')==(-10<=measured['integrated_lufs']<=-8) and policy.get('status') in ('in_range','safety_limited')
            separation_details=details.get('separation')
            if fixture=='arrangement': checks['mixGuardReport']=bool((separation_details or {}).get('balanceReview')) and all('mixGuardAfter' in v for v in separation_details.get('stemEngineering',{}).values())
            if strategy!='stereo':
                for name in ('vocals','drums','bass','other'):
                    path=root/f'{name}.wav'; s3.download_file(bucket,f'{prefix}/{name}.wav',str(path)); si=dsp.probe(path)
                    if si['channels']!=2 or si['sample_rate']!=source_rate or abs(si['duration']-duration_seconds)>.01: raise RuntimeError('Estimated stem integrity check failed')
                if fixture=='arrangement':
                    if not separation_details['remixEligible'] or not any('requested' in d or ': gain' in d for d in details['decisions']): raise RuntimeError('Requested stem adjustments were not applied')
                    for name in ('vocals','drums','bass','other'):
                        path=root/f'processed_{name}.wav'; s3.download_file(bucket,f'{prefix}/processed_{name}.wav',str(path)); si=dsp.probe(path)
                        if si['channels']!=2 or si['sample_rate']!=source_rate or abs(si['duration']-duration_seconds)>.01: raise RuntimeError('Processed stem integrity check failed')
            if not all(checks.values()): raise RuntimeError('Synthetic export checks failed: '+json.dumps(checks))
            return {'observedStages':observed_stages,'fixture':fixture,'separation':separation_details,'checks':checks,'format':info,'integratedLufs':measured['integrated_lufs'],'truePeakDb':measured['true_peak_db'],'processingSeconds':job.get('metrics',{}).get('totalSeconds'),'scope':'Synthetic signal, not a real-music listening evaluation'}
    finally:
        try:
            if worker_call_id: modal.FunctionCall.from_id(worker_call_id).cancel()
        finally:
            for key in cleanup: s3.delete_object(Bucket=bucket,Key=key)

@app.local_entrypoint()
def verify_audio(submit_url: str,strategy: str='stereo',duration_seconds: int=6,source_rate: int=44100,fixture: str='tone'):
    print('FINALMIX_AUDIO_TEST='+json.dumps(audio_smoke_check.remote(submit_url,strategy,duration_seconds,source_rate,fixture)))

@app.function(image=image,cpu=0.25,memory=512,timeout=90,max_containers=1,retries=0)
def public_drive_smoke_check():
    """Read the public folder used by gdown's own network test; no user music."""
    import importlib
    from audio_engine.public_drive import PublicDriveReader
    url='https://drive.google.com/drive/folders/1KpLl_1tcK0eeehzN980zbG-3M2nhbVks?hl=en'
    reader=PublicDriveReader()
    with reader.get(url) as response:
        html=reader.read(response,4*1024*1024).decode('utf-8')
    _,items=importlib.import_module('gdown.download_folder')._parse_google_drive_file(url,html)
    if not items:raise RuntimeError('Public folder parser returned no fixture files')
    return {'anonymousFolderRead':True,'parsedItems':len(items),'scope':'Public upstream test fixture listing, not user music or a listening evaluation'}

@app.local_entrypoint()
def verify_public_drive():
    print('FINALMIX_PUBLIC_DRIVE_TEST='+json.dumps(public_drive_smoke_check.remote()))
