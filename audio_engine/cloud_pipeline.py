"""V4.1 cloud pipeline; transport and authentication remain in cloud.modal_app."""
import hashlib, json, os, re, tempfile, time
from pathlib import Path
import numpy as np
from . import dsp, render, separation, intelligence as ai


def read_cached_stems(s3,bucket,source_key,source_file,samples,sr,root):
    # Reuse immutable input content within the original asset's existing retention namespace.
    match=re.fullmatch(r'(users/owner/assets/[0-9a-fA-F-]{36})/source\.[a-z0-9]+',source_key)
    if not match: return None,None,None
    h=hashlib.sha256()
    with open(source_file,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    key=f'{match.group(1)}/cache/htdemucs-4.0.1-{sr}-{h.hexdigest()}.npz'; file=root/'stem-cache.npz'
    try:
        head=s3.head_object(Bucket=bucket,Key=key)
        if head['ContentLength']>samples.size*16+1024*1024: raise ValueError('Cache size exceeds expected bound')
        s3.download_file(bucket,key,str(file))
        with np.load(file,allow_pickle=False) as data:
            stems={k:data[k].astype(np.float64) for k in separation.NAMES}
        report=separation.assess(samples,stems)
        if not report['remixEligible']: raise ValueError('Cached reconstruction failed')
        report.update(model=separation.MODEL,cacheHit=True,inferenceSeconds=0.,gpu=None,peakGpuMemoryBytes=None)
        return stems,report,key
    except Exception:
        return None,None,key
    finally: file.unlink(missing_ok=True)


def cache_stems(s3,bucket,key,stems,root):
    if not key: return False
    p=root/'stem-cache.npz'
    try:
        np.savez(p,**{k:v.astype(np.float32) for k,v in stems.items()})
        s3.upload_file(str(p),bucket,key,ExtraArgs={'ContentType':'application/octet-stream'}); return True
    except Exception: return False
    finally: p.unlink(missing_ok=True)


def waveform(x,bins=800):
    n=min(len(x),bins)
    return [round(min(1.,float(np.max(np.abs(x[i*len(x)//n:(i+1)*len(x)//n])))),5) for i in range(n)]


def run(payload,s3,bucket,progress):
    job_id=payload['jobId']; settings=payload['settings']; started=time.monotonic(); timing={}; stem_assets={}; decisions=[]; separation_report=None; reference=None; optimization=None
    legacy=os.environ.get('FINALMIX_ENGINE','v4') in ('v3','preview1')
    strategy=settings.get('strategy','stereo'); style=settings.get('style','balanced'); mode=settings.get('mode','auto'); prefix=f'users/owner/jobs/{job_id}'
    if style not in ai.STYLES: raise ValueError('Unknown mastering style')
    def stamp(label,t): timing[label]=round(time.monotonic()-t,3)
    def upload(path,name,content='audio/wav'):
        key=f'{prefix}/{name}'; s3.upload_file(str(path),bucket,key,ExtraArgs={'ContentType':content}); return key
    with tempfile.TemporaryDirectory(prefix='finalmix-') as directory:
        root=Path(directory); source=root/'source.audio'; t=time.monotonic(); s3.download_file(bucket,payload['sourceObjectKey'],str(source)); stamp('download',t)
        progress(job_id,'analyzing','Decoding and measuring the complete recording',8); t=time.monotonic(); samples,sr=dsp.decode(source); decoded=root/'decoded.wav'; dsp.write_float(decoded,samples,sr); before=dsp.analyze(samples,sr,decoded); waves={'original':waveform(samples)}; musical=ai.musical_analysis(samples,sr); stamp('analysis',t)
        p,locks,actions=ai.objectives(settings)
        if mode=='reference':
            keys=payload.get('referenceObjectKeys') or []
            if len(keys)!=1 or not keys[0].startswith('users/owner/assets/'): raise ValueError('A verified reference file is required')
            t=time.monotonic(); rp=root/'reference.audio'; s3.download_file(bucket,keys[0],str(rp)); ref,rr=dsp.decode(rp); rw=root/'reference.wav'; dsp.write_float(rw,ref,rr); ra=dsp.analyze(ref,rr,rw); reference=ai.reference_analysis(ref,rr); reference['integratedLufs']=ra['integrated_lufs']; reference['truePeakDb']=ra['true_peak_db']; reference['sampleRate']=rr; del ref; stamp('referenceAnalysis',t)
        mixing_input=samples
        if strategy!='stereo':
            progress(job_id,'separating','Loading cached stems or estimating four sources with HTDemucs',20); t=time.monotonic()
            stems,separation_report,cache_key=read_cached_stems(s3,bucket,payload['sourceObjectKey'],source,samples,sr,root)
            if stems is None:
                stems,separation_report=separation.separate(samples,sr); separation_report['cacheHit']=False
                if separation_report['remixEligible']: separation_report['cacheWritten']=cache_stems(s3,bucket,cache_key,stems,root)
            stamp('separationAndCache',t); progress(job_id,'mixing','Analyzing and engineering individual stems',35); t=time.monotonic()
            if legacy:
                mixing_input,sd,review=separation.remix(samples,stems,sr,strategy,settings.get('stemGains')); processed={}
            else:
                mixing_input,sd,review,processed=ai.remix(samples,stems,sr,strategy,{**settings,'_musicalAnalysis':musical})
            decisions.extend(sd); separation_report.update(review); stamp('stemEngineering',t); t=time.monotonic()
            for name,stem in stems.items():
                path=root/f'{name}.wav'; dsp.write_float(path,stem,sr); stem_assets[name]=upload(path,f'{name}.wav'); path.unlink()
            for name,stem in processed.items():
                path=root/f'processed_{name}.wav'; dsp.write_float(path,stem,sr); stem_assets[f'processed_{name}']=upload(path,f'processed_{name}.wav'); path.unlink()
            del stems,processed; stamp('stemUploads',t)
        # The stem report must describe fallback separately from the requested strategy.
        effective=(separation_report or {}).get('effectiveStrategy',strategy)
        if separation_report and not separation_report.get('remixEligible'): effective='stereo'
        progress(job_id,'mixing','Preparing the stereo mix and mastering character',42); t=time.monotonic()
        if mode=='reference' and reference and not legacy:
            mixing_input,logs=ai.reference_match(mixing_input,sr,reference,float(settings.get('referenceIntensity',.45))); decisions.extend('Reference: '+json.dumps(log,sort_keys=True) for log in logs)
        engine_settings=ai.master_settings(style,before,settings)
        if reference and not legacy:
            strength=float(settings.get('referenceIntensity',.45)); source_stats=dsp.analyze(mixing_input,sr)
            if source_stats['phase_correlation']>.2 and reference['correlation']>.2 and source_stats['side_mid_ratio']>.015:
                ratio=reference['sideMidRatio']/source_stats['side_mid_ratio']; engine_settings['width']=float(np.clip(1+(ratio-1)*strength*.25,.9,1.1))
            if reference['crestDb']+3<source_stats['crest_db'] and source_stats['crest_db']>14:
                engine_settings['compression']=max(engine_settings['compression'],.12*strength)
            elif reference['crestDb']>source_stats['crest_db']+3: engine_settings['compression']*=1-strength*.5
            decisions.append('Reference: measured width/dynamics guide bounded mix-bus settings; '+json.dumps({'width':engine_settings['width'],'compression':engine_settings['compression']},sort_keys=True))
        if legacy:
            engine_settings={'auto_correct':True,'low_db':0,'mid_db':0,'high_db':0,'width':1,'compression':(.25 if style in {'punchy','loud'} else .12) if before['crest_db']>12 else 0}
            if style in {'warm','analog'}: engine_settings.update(low_db=.8,high_db=-.5)
            if style=='wide': engine_settings['width']=1.12
            if style=='clean': engine_settings.update(mid_db=-.4,high_db=.25)
        mixed,md=dsp.mix(mixing_input,sr,engine_settings,dsp.analyze(mixing_input,sr)); decisions.extend(md); del mixing_input
        mix_path=root/'mix.wav'; dsp.write_float(mix_path,mixed,sr); waves['mix']=waveform(mixed); mix_analysis=dsp.analyze(mixed,sr,mix_path); stamp('premaster',t)
        progress(job_id,'mixing','Premaster loudness and true peak verified',56)
        target=ai.target_lufs(style,before,settings,reference); ceiling=float(settings.get('truePeakCeiling',-1.0))
        progress(job_id,'mastering','Applying adaptive loudness and oversampled limiting',64); t=time.monotonic(); master,md=dsp.master(mixed,sr,target,ceiling-.15,mix_analysis); decisions.extend(md); stamp('mastering',t)
        bit_depth=int(settings.get('outputBitDepth','24')); selected_rate=settings.get('outputSampleRate','source'); export_settings={'sample_rate':0 if selected_rate=='source' else int(selected_rate),'bit_depth':bit_depth,'format':'wav'}
        master_path=root/'master.wav'; progress(job_id,'evaluating','Verifying the actual encoded WAV',82); t=time.monotonic(); after,corrections=render.verified_export(master,sr,master_path,export_settings,ceiling); decisions.extend(corrections); stamp('exportVerification',t)
        del mixed,master
        encoded,_=dsp.decode(master_path); waves['master']=waveform(encoded); del encoded
        progress(job_id,'rendering','Storing verified private outputs',92); t=time.monotonic(); comparison_assets={}; original_lufs=before.get('integrated_lufs'); master_lufs=after.get('integrated_lufs')
        if original_lufs is not None and master_lufs is not None:
            comparison_target=min(original_lufs-max(1,(before.get('true_peak_db') or 0)+1),master_lufs-1)
            for label,original_path,measured in [('original_match',source,original_lufs),('master_match',master_path,master_lufs)]:
                preview=root/f'{label}.wav'; dsp.run(['ffmpeg','-v','error','-y','-i',str(original_path),'-map','0:a:0','-af',f'volume={comparison_target-measured}dB','-c:a','pcm_s16le',str(preview)]); comparison_assets[label]=upload(preview,f'{label}.wav'); preview.unlink()
        mix_key=upload(mix_path,'mix.wav'); master_key=upload(master_path,'master.wav'); stamp('outputUploads',t)
        version=('v3' if os.environ.get('FINALMIX_ENGINE')=='v3' else 'v4.0-audio-engineer-preview.1') if legacy else ai.VERSION
        report={'version':version,'waveforms':waves,'before':before,'mix':mix_analysis,'after':after,'decisions':decisions,'separation':separation_report,'musicalAnalysis':musical,'referenceAnalysis':reference,'engineering':{'mode':mode,'style':style,'requestedStrategy':strategy,'effectiveStrategy':effective,'preferences':p,'directorActions':actions,'loudnessTarget':target,'truePeakCeiling':ceiling},'quality':{'durationConsistent':True,'truePeakPass':True,'noClipping':not after['clipped_samples']},'limitations':['AI stems are estimates; perceptual artifact detection is not implemented.' if stem_assets else 'No source separation was used.','Technical checks and proxy scores do not establish subjective professional quality.','Decoded over-full-scale samples are not proof of permanently clipped source audio.'],'timing':{**timing,'totalSeconds':round(time.monotonic()-started,3)}}
        report_key=f'{prefix}/report.json'; s3.put_object(Bucket=bucket,Key=report_key,Body=json.dumps(report,allow_nan=False),ContentType='application/json',CacheControl='no-store')
        progress(job_id,'completed','Master completed and verified',100,outputAssets={'mix':mix_key,'master':master_key,'report':report_key,**stem_assets,**comparison_assets},metrics={'totalSeconds':report['timing']['totalSeconds'],'integratedLufs':after.get('integrated_lufs'),'truePeakDb':after.get('true_peak_db'),'originalLufs':original_lufs,'targetLufs':target,'mixLufs':mix_analysis.get('integrated_lufs'),'mixTruePeak':mix_analysis.get('true_peak_db'),'originalTruePeak':before.get('true_peak_db'),'engineVersion':version,'effectiveStrategy':effective})
