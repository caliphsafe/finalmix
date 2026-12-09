"""Cloud Demucs adapter and residual-preserving V4 remix."""
import math, time, os
import numpy as np
from scipy.signal import resample_poly
from . import dsp, vocal_mix, engine_v4
NAMES=('vocals','drums','bass','other')
MODEL='htdemucs'

def separate(samples,sample_rate):
    import torch
    torch.set_num_threads(2)
    from demucs.pretrained import get_model
    from demucs.apply import apply_model
    if len(samples)/sample_rate>300: raise ValueError('Stem processing currently supports recordings up to five minutes.')
    if not torch.cuda.is_available(): raise RuntimeError('CUDA GPU unavailable; separation was not performed.')
    started=time.monotonic(); model=get_model(MODEL).eval().to('cuda')
    divisor=math.gcd(sample_rate,model.samplerate)
    converted=resample_poly(samples,model.samplerate//divisor,sample_rate//divisor,axis=0)
    if converted.shape[1]==1: converted=np.repeat(converted,2,axis=1)
    wave=torch.from_numpy(converted.T.copy()).float(); reference=wave.mean(0); mean,std=reference.mean(),reference.std()
    if std<1e-8: raise ValueError('Recording has insufficient signal for reliable separation.')
    with torch.inference_mode():
        prediction=apply_model(model,((wave-mean)/std)[None],device='cuda',shifts=0,split=True,segment=7,overlap=.25,progress=False)[0]
    prediction=prediction.cpu()*std+mean; stems={}
    for name,tensor in zip(model.sources,prediction):
        result=resample_poly(tensor.numpy().T,sample_rate//divisor,model.samplerate//divisor,axis=0)
        if samples.shape[1]==1: result=result.mean(axis=1,keepdims=True)
        stems[name]=result[:len(samples)].astype(np.float64)
    review=assess(samples,stems); review.update(model=MODEL,inferenceSeconds=round(time.monotonic()-started,3),gpu=torch.cuda.get_device_name(),peakGpuMemoryBytes=torch.cuda.max_memory_allocated())
    return stems,review

def assess(original,stems):
    if set(stems)!=set(NAMES): raise ValueError('Separation did not produce the four required stems.')
    if any(x.shape!=original.shape or not np.isfinite(x).all() for x in stems.values()): raise ValueError('Stem timing, channels or sample integrity failed.')
    residual=original-sum(stems.values()); relative=float(np.sqrt(np.mean(residual**2))/max(float(np.sqrt(np.mean(original**2))),1e-12))
    return {'reconstructionErrorDb':dsp.db(relative),'remixEligible':relative<.25,'notes':['Reconstruction error is a technical guard, not a perceptual artifact detector.','Estimated stems can contain bleed and missing or distorted musical details.']}

def remix(original,stems,sample_rate,strategy,requested=None):
    review=assess(original,stems); requested=requested or {}
    if strategy not in ('hybrid','stems'): raise ValueError('Unknown stem strategy')
    if any(name not in NAMES or not math.isfinite(float(g)) or abs(float(g))>6 for name,g in requested.items()): raise ValueError('Stem gains must be finite and between -6 and +6 dB.')
    if not review['remixEligible']: return original.copy(),['Stem reconstruction error exceeded the conservative threshold; stereo fallback used.'],review
    legacy=os.environ.get('FINALMIX_ENGINE','v4')=='v3' or original.size>30_000_000
    if original.size>30_000_000: review['notes'].append('V4 stem DSP bypassed above 30 million samples to bound worker memory.')
    # Highly correlated identical fixtures are not credible independently classified sources.
    identical=all(np.array_equal(stems[n],stems['vocals']) for n in NAMES)
    gains,reason=({n:0. for n in NAMES},'Legacy or indistinguishable sources: preserve balance') if legacy or identical else engine_v4.auto_gains(stems,sample_rate)
    result=original.copy() if strategy=='hybrid' else sum(stems.values()).copy()
    blend=.5 if strategy=='hybrid' else 1.; decisions=[]; measurements={}; detailed={}
    for name,stem in stems.items():
        analysis=dsp.analyze(stem,sample_rate); measurements[name]=analysis
        if legacy:
            processed=stem.copy(); reasons=[]
            if analysis['bands']['low_mid']>.30:
                cut=-min(2,(analysis['bands']['low_mid']-.30)*10); processed=dsp.equalize(processed,sample_rate,350,cut); reasons.append(f'350 Hz cut {cut:.2f} dB')
            if analysis['bands']['presence']>.45: processed=dsp.equalize(processed,sample_rate,4500,-1.5,kind='high'); reasons.append('High shelf -1.5 dB')
            if name=='vocals': processed,extra=vocal_mix.process_vocal(processed,sample_rate); reasons+=extra
            elif name=='other': processed,extra=vocal_mix.unmask(processed,stems['vocals'],sample_rate); reasons+=extra
            decisions.extend(f'{name}: {r}' for r in reasons); logs=[]; before=after=None
        elif identical:
            processed=stem; logs=[]; before=after=engine_v4.features(stem,sample_rate)
        else:
            processed,logs,before,after=engine_v4.process_stem(name,stem,sample_rate,stems)
            import json
            decisions.extend(f'{name}: {json.dumps(log,sort_keys=True)}' for log in logs)
        manual=float(requested.get(name,0)); gain=float(np.clip(gains[name]+manual,-8,8)); processed=processed*10**(gain/20)
        result+=(processed-stem)*blend
        detailed[name]={'processors':logs,'before':before,'after':engine_v4.features(processed,sample_rate) if not legacy else None,'automaticGainDb':gains[name],'manualGainDb':manual,'combinedGainDb':gain,'blend':blend}
        if gain: decisions.append(f'{name}: automatic {gains[name]:+.2f} dB, requested {manual:+.2f} dB, combined {gain:+.2f} dB; delta blend {blend:.1f}')
    review.update(stemMeasurements=measurements,engineeringVersion='v3' if legacy else engine_v4.VERSION,stemEngineering=detailed,balancePolicy=reason)
    if strategy=='hybrid': decisions.append('Hybrid preserves original reconstruction residual and blends 50% of stem processing changes.')
    return result,decisions,review
