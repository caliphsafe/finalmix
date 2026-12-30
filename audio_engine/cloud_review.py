"""CPU-only folder screening, with source imports in existing retention namespaces."""
import json
import tempfile
import time
import uuid
from pathlib import Path
from datetime import datetime,timezone
from . import dsp
from .folder_review import analyze_file
from .public_drive import PublicDriveReader


def run(payload,s3,bucket,progress,reader=None):
    job_id=payload['jobId'];limits=payload.get('limits',{});started=time.monotonic()
    reader=reader or PublicDriveReader(min(int(limits.get('maxBytes',dsp.MAX_BYTES)),dsp.MAX_BYTES))
    def put(key,data):s3.put_object(Bucket=bucket,Key=key,Body=json.dumps(data,allow_nan=False),ContentType='application/json')
    def alive():
        job=json.loads(s3.get_object(Bucket=bucket,Key=f'metadata/jobs/{job_id}.json')['Body'].read())
        if job.get('state') in ('cancel_requested','canceled','failed') or time.monotonic()-started>1500:raise RuntimeError('Folder review canceled or timed out')
    progress(job_id,'analyzing','Reading public Google Drive folder',0)
    folder=reader.list_folder(payload['folderUrl']);rows=[];total_bytes=0;total_seconds=0
    with tempfile.TemporaryDirectory(prefix='finalmix-review-') as directory:
        for index,item in enumerate(folder['files']):
            alive();progress(job_id,'analyzing',f"Analyzing song {index+1} of {len(folder['files'])}",int(index/len(folder['files'])*95))
            source=Path(directory)/('input'+Path(item['name']).suffix.lower())
            row={'name':item['name'],'driveFileId':item['id']}
            try:
                if total_bytes>=1536*1024*1024 or total_seconds>=7200:raise ValueError('Folder budget reached (1.5 GiB / 120 minutes). Review remaining songs in a new folder.')
                size=reader.download(item,source);total_bytes+=size
                info=dsp.probe(source);total_seconds+=info['duration']
                if info['duration']>min(600,int(limits.get('maxSeconds',600))) or total_seconds>7200 or total_bytes>1536*1024*1024:raise ValueError('Song or folder exceeds configured duration / size budget')
                result=analyze_file(source);alive()
                pid,aid=str(uuid.uuid4()),str(uuid.uuid4());now=datetime.now(timezone.utc).isoformat()
                project={'id':pid,'ownerId':'owner','name':Path(item['name']).stem[:100],'createdAt':now,'updatedAt':now}
                key=f'users/owner/assets/{aid}/source{source.suffix}'
                # Register retention ownership before uploading bytes, including interrupted imports.
                put(f'metadata/projects/{pid}.json',project)
                asset={'id':aid,'projectId':pid,'ownerId':'owner','kind':'source','state':'pending','filename':item['name'],'contentType':item['mimeType'],'bytes':size,'objectKey':key,'createdAt':now}
                put(f'metadata/assets/{aid}.json',asset)
                s3.upload_file(str(source),bucket,key,ExtraArgs={'ContentType':'application/octet-stream'})
                asset.update(state='ready',verifiedAt=now,durationSeconds=info['duration'],sampleRate=info['sample_rate'],channels=info['channels']);put(f'metadata/assets/{aid}.json',asset)
                row.update(result=result,project=project,assetId=aid)
            except (ValueError,RuntimeError) as exc:
                alive();row['error']=str(exc)[:400]
            finally:source.unlink(missing_ok=True)
            rows.append(row)
        alive()
        report={'kind':'folder_review','version':2,'folderName':folder['name'],'ignoredItems':folder.get('ignored',0),'rows':rows,'bytesImported':total_bytes,'secondsAnalyzed':total_seconds}
        key=f'users/owner/jobs/{job_id}/report.json';put(key,report)
        progress(job_id,'completed','Folder review complete',100,outputAssets={'report':key},metrics={'totalSeconds':round(time.monotonic()-started,2),'reviewedSongs':len(rows),'failedSongs':sum('error' in r for r in rows)})
        return report
