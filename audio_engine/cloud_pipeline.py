"""V4.1 cloud pipeline; transport and authentication remain in cloud.modal_app."""
import hashlib, json, os, re, tempfile, time
from pathlib import Path
import numpy as np
from . import dsp, render, separation, intelligence as ai, studio, style_40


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
    if legacy and (settings.get('mode')=='pro' or payload.get('trackObjects')):raise ValueError('Studio modes require the V4.2 engine')
    if style=='40-style':
        if legacy or strategy!='stems' or mode not in ('auto','genre') or settings.get('direction'):raise ValueError('40 Style requires Full Stems in Auto or Genre mode, without Director overrides')
        if studio.manual_settings(settings) and any(any(v not in (None,False,0,[],{}) for v in c.values()) for c in studio.manual_settings(settings).values()):raise ValueError('Clear manual channel processing before using 40 Style')
        if any((t.get('controls') or {}) for t in payload.get('trackObjects',[])):raise ValueError('40 Style supplied tracks require clean track racks')
        if any(float(v)!=0 for v in (settings.get('preferences') or {}).values()):raise ValueError('40 Style requires neutral advanced preferences; stem faders remain available')
        if payload.get('trackObjects') and set(t['role'] for t in payload['trackObjects'])!=set(separation.NAMES):raise ValueError('40 Style requires all four supplied roles: vocals, drums, bass, other')
    if style not in ai.STYLES: raise ValueError('Unknown mastering style')
    def stamp(label,t): timing[label]=round(time.monotonic()-t,3)
    def upload(path,name,content='audio/wav'):
        key=f'{prefix}/{name}'; s3.upload_file(str(path),bucket,key,ExtraArgs={'ContentType':content}); return key
    with tempfile.TemporaryDirectory(prefix='finalmix-') as directory:
        root=Path(directory); source=root/'source.audio'; t=time.monotonic(); supplied=bool(payload.get('trackObjects')); track_rows={}; supplied_stems=None; max_seconds=min(600,int((payload.get('limits') or {}).get('maxSeconds',600)))
        if supplied:
            samples,sr,supplied_stems,track_rows=studio.supplied_tracks(payload,s3,bucket,root,min(300,max_seconds));source=root/'studio-original.wav';dsp.write_float(source,samples,sr);stem_assets['original']=upload(source,'original.wav')
        else:
            s3.download_file(bucket,payload['sourceObjectKey'],str(source))
            if dsp.probe(source)['duration']>max_seconds:raise ValueError('Source exceeds configured duration limit')
            samples,sr=dsp.decode(source)
        stamp('download',t)
        progress(job_id,'analyzing','Measuring the complete recording or loading verified source analysis',8); t=time.monotonic(); analysis_key=None; source_analysis_hit=False; cached=None
        if not supplied and not legacy and re.fullmatch(r'users/owner/assets/[0-9a-fA-F-]{36}/source\.[a-z0-9]+',payload['sourceObjectKey']):
            h=hashlib.sha256()
            with open(source,'rb') as f:
                for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
            analysis_key=payload['sourceObjectKey'].rsplit('/',1)[0]+'/cache/analysis-v42-'+h.hexdigest()+'.json'
            try:
                if s3.head_object(Bucket=bucket,Key=analysis_key)['ContentLength']>256000:raise ValueError('Analysis cache exceeds limit')
                candidate=json.loads(s3.get_object(Bucket=bucket,Key=analysis_key)['Body'].read())
                if candidate['rate']!=sr or candidate['samples']!=len(samples) or not all(k in candidate['before'] for k in ('integrated_lufs','true_peak_db','crest_db','bands','phase_correlation','clipped_samples')) or not 1<=len(candidate['waveform'])<=800:raise ValueError('Invalid source analysis cache')
                json.dumps(candidate,allow_nan=False);cached=candidate
            except Exception:pass
        if cached:
            before=cached['before'];waves={'original':cached['waveform']};musical=cached['musical'];source_analysis_hit=True
        else:
            decoded=root/'decoded.wav';dsp.write_float(decoded,samples,sr);before=dsp.analyze(samples,sr,decoded);waves={'original':waveform(samples)};musical=ai.musical_analysis(samples,sr)
            if analysis_key:
                try:s3.put_object(Bucket=bucket,Key=analysis_key,Body=json.dumps({'rate':sr,'samples':len(samples),'before':before,'waveform':waves['original'],'musical':musical},allow_nan=False),ContentType='application/json')
                except Exception:pass
        stamp('analysis',t)
        p,locks,actions=ai.objectives(settings)
        if mode=='reference':
            keys=payload.get('referenceObjectKeys') or []
            if len(keys)!=1 or not keys[0].startswith('users/owner/assets/'): raise ValueError('A verified reference file is required')
            t=time.monotonic(); rp=root/'reference.audio'; s3.download_file(bucket,keys[0],str(rp)); ref,rr=dsp.decode(rp); rw=root/'reference.wav'; dsp.write_float(rw,ref,rr); ra=dsp.analyze(ref,rr,rw); reference=ai.reference_analysis(ref,rr); reference['integratedLufs']=ra['integrated_lufs']; reference['truePeakDb']=ra['true_peak_db']; reference['sampleRate']=rr; del ref; stamp('referenceAnalysis',t)
        mixing_input=samples
        if strategy!='stereo' or supplied:
            progress(job_id,'separating','Loading cached stems or estimating four sources with HTDemucs',20); t=time.monotonic()
            if supplied:
                stems=supplied_stems;separation_report=separation.assess(samples,stems);separation_report.update(model='supplied tracks',cacheHit=False,inferenceSeconds=0.,gpu=None);cache_key=None
            else: stems,separation_report,cache_key=read_cached_stems(s3,bucket,payload['sourceObjectKey'],source,samples,sr,root)
            if stems is None:
                if payload.get('_cacheCpu'):
                    marker=payload.get('_cacheMarker');
                    if marker:s3.delete_object(Bucket=bucket,Key=marker)
                    raise ValueError('Cached stems could not be validated. Start another render to regenerate them on GPU.')
                stems,separation_report=separation.separate(samples,sr); separation_report['cacheHit']=False
                if separation_report['remixEligible']:
                    separation_report['cacheWritten']=cache_stems(s3,bucket,cache_key,stems,root)
                    if separation_report['cacheWritten']:
                        try:
                            etag=s3.head_object(Bucket=bucket,Key=payload['sourceObjectKey']).get('ETag')
                            if etag:s3.put_object(Bucket=bucket,Key=cache_key.rsplit('/',1)[0]+'/ready.json',Body=json.dumps({'etag':etag,'key':cache_key}),ContentType='application/json')
                        except Exception:pass
            stamp('separationAndCache',t); progress(job_id,'mixing','Analyzing and engineering individual stems',35); t=time.monotonic()
            if legacy:
                mixing_input,sd,review=separation.remix(samples,stems,sr,strategy,settings.get('stemGains')); processed={}
            else:
                if supplied:
                    # Individual track racks precede role buses. The original A/B remains the untouched aligned sum.
                    stems={k:np.zeros_like(samples,dtype=np.float32) for k in studio.ROLES};track_details={};solo=any((spec.get('controls') or {}).get('solo') for spec,_ in track_rows.values())
                    for track_id,(spec,raw) in track_rows.items():
                        ctl=spec.get('controls') or {};y,logs=studio.channel(raw,sr,ctl)
                        if ctl.get('mute') or (solo and not ctl.get('solo')):y=np.zeros_like(y);logs.append({'processor':'manual_mute','parameters':{'muted':True}})
                        stems[spec['role']]+=y.astype(np.float32);track_details[track_id]={'name':spec['name'],'role':spec['role'],'offsetSeconds':spec.get('offsetSeconds',0),'processors':logs,'input':ai.e.features(raw,sr),'after':ai.e.features(y,sr)}
                        path=root/'track-export.wav';dsp.write_float(path,y,sr);stem_assets['processed_track_'+track_id]=upload(path,'processed_track_'+track_id+'.wav');path.unlink()
                    del track_rows
                    mixing_input,sd,review,processed=ai.remix(sum(stems.values()).astype(np.float64),stems,sr,'stems',{**settings,'_suppliedTracks':True,'_musicalAnalysis':musical});separation_report['tracks']=track_details;separation_report['notes']=['Supplied tracks, not AI estimates. Raw role buses are sums after individual track racks; processed role buses include role DSP.']
                else:mixing_input,sd,review,processed=ai.remix(samples,stems,sr,strategy,{**settings,'_musicalAnalysis':musical})
            decisions.extend(sd); separation_report.update(review); stamp('stemEngineering',t); t=time.monotonic()
            for name,stem in stems.items():
                # Raw separated stems are immutable and belong to the input asset, not each render.
                shared=cache_key.removesuffix('.npz')+'/raw/'+name+'.wav' if cache_key and not supplied and (separation_report.get('cacheHit') or separation_report.get('cacheWritten')) else None
                if shared:
                    try:
                        if s3.head_object(Bucket=bucket,Key=shared)['ContentLength']>0:stem_assets[name]=shared;continue
                    except Exception:pass
                path=root/f'{name}.wav'; dsp.write_float(path,stem,sr)
                if shared:s3.upload_file(str(path),bucket,shared,ExtraArgs={'ContentType':'audio/wav'});stem_assets[name]=shared
                else:stem_assets[name]=upload(path,f'{name}.wav')
                path.unlink()
            for name,stem in processed.items():
                path=root/f'processed_{name}.wav'; dsp.write_float(path,stem,sr); stem_assets[f'processed_{name}']=upload(path,f'processed_{name}.wav'); path.unlink()
            del stems,processed; stamp('stemUploads',t)
        # The stem report must describe fallback separately from the requested strategy.
        effective=(separation_report or {}).get('effectiveStrategy',strategy)
        if separation_report and not separation_report.get('remixEligible'): effective='stereo'
        progress(job_id,'mixing','Preparing the stereo mix and mastering character',42); t=time.monotonic()
        if mode=='reference' and reference and not legacy:
            mixing_input,logs=ai.reference_match(mixing_input,sr,reference,float(settings.get('referenceIntensity',.45))*float((settings.get('referenceControls') or {}).get('tonal',1))); decisions.extend('Reference: '+json.dumps(log,sort_keys=True) for log in logs)
        engine_settings=ai.master_settings(style,before,settings)
        if settings.get('preserveMix') and strategy=='stereo' and not supplied:
            engine_settings=ai.master_settings(style,before,{**settings,'genre':None,'preferences':{},'direction':''})
            engine_settings.update(auto_correct=False,compression=0.,width=1.)
            decisions.append('Preserve existing mix: no automatic corrective EQ, bus compression or widening; requested mastering character and explicit master controls remain active.')
        if reference and not legacy:
            strength=float(settings.get('referenceIntensity',.45)); rc=settings.get('referenceControls') or {}; source_stats=dsp.analyze(mixing_input,sr)
            if source_stats['phase_correlation']>.2 and reference['correlation']>.2 and source_stats['side_mid_ratio']>.015:
                ratio=reference['sideMidRatio']/source_stats['side_mid_ratio']; engine_settings['width']=float(np.clip(1+(ratio-1)*strength*.25*float(rc.get('stereo',1)),.9,1.1))
            if reference['crestDb']+3<source_stats['crest_db'] and source_stats['crest_db']>14:
                engine_settings['compression']=max(engine_settings['compression'],.12*strength*float(rc.get('dynamics',1)))
            elif reference['crestDb']>source_stats['crest_db']+3: engine_settings['compression']*=1-strength*.5*float(rc.get('dynamics',1))
            decisions.append('Reference: measured width/dynamics guide bounded mix-bus settings; '+json.dumps({'width':engine_settings['width'],'compression':engine_settings['compression']},sort_keys=True))
        if legacy:
            engine_settings={'auto_correct':True,'low_db':0,'mid_db':0,'high_db':0,'width':1,'compression':(.25 if style in {'punchy','loud'} else .12) if before['crest_db']>12 else 0}
            if style in {'warm','analog'}: engine_settings.update(low_db=.8,high_db=-.5)
            if style=='wide': engine_settings['width']=1.12
            if style=='clean': engine_settings.update(mid_db=-.4,high_db=.25)
        if style=='40-style':mixed,md=style_40.glue(mixing_input,sr)
        else:mixed,md=dsp.mix(mixing_input,sr,engine_settings,dsp.analyze(mixing_input,sr))
        decisions.extend(md); del mixing_input
        master_controls=studio.manual_settings(settings).get('master',{})
        if master_controls:
            mixed,ml=studio.channel(mixed,sr,master_controls);decisions.extend('Master manual: '+json.dumps(log,sort_keys=True) for log in ml)
            if master_controls.get('mute'):mixed=np.zeros_like(mixed)
        mix_path=root/'mix.wav'; dsp.write_float(mix_path,mixed,sr); waves['mix']=waveform(mixed); mix_analysis=dsp.analyze(mixed,sr,mix_path); stamp('premaster',t)
        progress(job_id,'mixing','Premaster loudness and true peak verified',56)
        target=ai.target_lufs(style,before,settings,reference); ceiling=-1.0 if style=='40-style' else float(settings.get('truePeakCeiling',-1.0))
        progress(job_id,'mastering','Applying adaptive loudness and oversampled limiting',64); t=time.monotonic(); master,md=dsp.master(mixed,sr,target,ceiling-.15,mix_analysis,**({'max_limiting_db':1. if settings.get('artifactCaution') else 2.} if style=='40-style' else {})); decisions.extend(md); stamp('mastering',t)
        bit_depth=int(settings.get('outputBitDepth','24')); selected_rate=settings.get('outputSampleRate','source'); export_settings={'sample_rate':0 if selected_rate=='source' else int(selected_rate),'bit_depth':bit_depth,'format':'wav'}
        master_path=root/'master.wav'; progress(job_id,'evaluating','Verifying the actual encoded WAV',82); t=time.monotonic(); after,corrections=render.verified_export(master,sr,master_path,export_settings,ceiling); decisions.extend(corrections); stamp('exportVerification',t)
        loudness=ai.loudness_result(target,after); decisions.append(loudness['reason'])
        del mixed,master
        encoded,encoded_rate=dsp.decode(master_path); waves['master']=waveform(encoded); final_bands=ai.e.features(encoded,encoded_rate)['bands'] if reference else None; del encoded
        progress(job_id,'rendering','Storing verified private outputs',92); t=time.monotonic(); comparison_assets={}; original_lufs=before.get('integrated_lufs'); master_lufs=after.get('integrated_lufs')
        if original_lufs is not None and master_lufs is not None:
            comparison_target=min(original_lufs-max(1,(before.get('true_peak_db') or 0)+1),master_lufs-1)
            for label,original_path,measured in [('original_match',source,original_lufs),('master_match',master_path,master_lufs)]:
                preview=root/f'{label}.wav'; dsp.run(['ffmpeg','-v','error','-y','-i',str(original_path),'-map','0:a:0','-af',f'volume={comparison_target-measured}dB','-c:a','pcm_s16le',str(preview)]); comparison_assets[label]=upload(preview,f'{label}.wav'); preview.unlink()
        mix_key=upload(mix_path,'mix.wav'); master_key=upload(master_path,'master.wav'); stamp('outputUploads',t)
        version=('v3' if os.environ.get('FINALMIX_ENGINE')=='v3' else 'v4.0-audio-engineer-preview.1') if legacy else ai.VERSION
        report={'version':version,'loudness':loudness,'waveforms':waves,'before':before,'mix':mix_analysis,'after':after,'decisions':decisions,'separation':separation_report,'musicalAnalysis':musical,'referenceAnalysis':reference,'referenceComparison':({'referenceLufs':reference.get('integratedLufs'),'outputLufs':after.get('integrated_lufs'),'loudnessDifferenceLu':after['integrated_lufs']-reference['integratedLufs'] if after.get('integrated_lufs') is not None and reference.get('integratedLufs') is not None else None,'referenceBands':reference.get('bands'),'outputBands':final_bands} if reference else None),'engineering':{'mode':mode,'style':style,'youtubeReference':{'url':settings.get('youtubeReferenceUrl') or None,'analysisAvailable':False,'purpose':'Identification and embedded listening only; acoustic analysis uses uploaded reference files.'},'genre':settings.get('genre'),'profileName':settings.get('profileName'),'channels':studio.manual_settings(settings),'referenceControls':settings.get('referenceControls'),'inputType':'supplied tracks' if supplied else 'stereo recording','requestedStrategy':strategy,'effectiveStrategy':effective,'preferences':p,'directorActions':actions,'loudnessTarget':target,'truePeakCeiling':ceiling},'quality':{'durationConsistent':True,'truePeakPass':True,'noClipping':not after['clipped_samples']},'limitations':['Supplied tracks were aligned without time stretching; processed individual tracks precede role-bus processing.' if supplied else 'AI stems are estimates; perceptual artifact detection is not implemented.' if stem_assets else 'No source separation was used.','Technical checks and proxy scores do not establish subjective professional quality.','Decoded over-full-scale samples are not proof of permanently clipped source audio.'],'execution':{'worker':'cpu' if supplied or payload.get('_cacheCpu') or strategy=='stereo' else 'gpu','inferenceSkipped':bool(supplied or (separation_report or {}).get('cacheHit')),'sourceAnalysisCacheHit':source_analysis_hit},'timing':{**timing,'totalSeconds':round(time.monotonic()-started,3)}}
        report_key=f'{prefix}/report.json'; s3.put_object(Bucket=bucket,Key=report_key,Body=json.dumps(report,allow_nan=False),ContentType='application/json',CacheControl='no-store')
        progress(job_id,'completed','Master completed and verified' if loudness['status']=='in_range' else 'Master completed: review loudness exception',100,outputAssets={'mix':mix_key,'master':master_key,'report':report_key,**stem_assets,**comparison_assets},metrics={'totalSeconds':report['timing']['totalSeconds'],'crestDb':after.get('crest_db'),'loudnessRange':after.get('loudness_range_lu'),'sideMidRatio':after.get('side_mid_ratio'),'lowEnergy':after.get('bands',{}).get('sub',0)+after.get('bands',{}).get('bass',0),'integratedLufs':after.get('integrated_lufs'),'truePeakDb':after.get('true_peak_db'),'originalLufs':original_lufs,'targetLufs':target,'loudnessStatus':loudness['status'],'loudnessReason':loudness['reason'],'mixLufs':mix_analysis.get('integrated_lufs'),'mixTruePeak':mix_analysis.get('true_peak_db'),'originalTruePeak':before.get('true_peak_db'),'engineVersion':version,'effectiveStrategy':effective})
