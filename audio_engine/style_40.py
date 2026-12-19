"""User-defined 40 Style. Bounded heuristics, not a recreation of proprietary processing.
Requires credible four-role stems. No ambience, pitch processing or stereo widening.
"""
import json, math
import numpy as np
from scipy import signal
from . import engine_v4 as e, separation


def activity(voice,sr):
    env=e.envelope(e.band(voice,sr,150,8000),sr,20)
    peak=float(env.max()); threshold=max(1e-5,peak*.10)
    # Separation tails can trigger this energy gate; it is not speech recognition.
    return -e.smooth_gain(-np.clip((env-threshold)/max(threshold,1e-8),0,1),sr,20,175)


def overlap_fraction(voice,music,sr,lo,hi,gate):
    v=e.envelope(e.band(voice,sr,lo,hi),sr,20); m=e.envelope(e.band(music,sr,lo,hi),sr,20)
    active=gate>.25
    return float(np.mean((m[active]>v[active]*.65)&(v[active]>1e-5))) if active.any() else 0.


def process(original,stems,sr,settings):
    review=separation.assess(original,stems)
    if not review['remixEligible']:raise ValueError('40 Style needs reliable four-role stems. Separation failed reconstruction; no stereo substitute was rendered.')
    if original.size>30_000_000:raise ValueError('40 Style exceeds the stem memory limit. Use a shorter recording.')
    if any(e.rms(stems[k])<1e-7 for k in separation.NAMES):raise ValueError('40 Style requires audible vocals, drums, bass and music stems.')
    if all(np.array_equal(stems[k],stems['vocals']) for k in separation.NAMES):raise ValueError('40 Style requires distinct stems, not copies of the same recording.')
    caution=bool(settings.get('artifactCaution',False));gate=activity(stems['vocals'],sr);processed={};details={};decisions=[]
    for name in separation.NAMES:
        y=stems[name].copy();before=e.features(y,sr);logs=[]
        def apply(label,params,fn,reason):
            nonlocal y
            y=e.apply(y,logs,label,params,fn,reason)
        if name=='other':
            for lo,hi,hz in ((200,400,300),(2000,4000,3000)):
                overlap=overlap_fraction(stems['vocals'],y,sr,lo,hi,gate)
                if overlap>.15:
                    apply('vocal_sidechain_eq',{'hz':hz,'maxCutDb':2.,'attackMs':20,'releaseMs':175,'activeOverlapFraction':overlap},lambda z,hz=hz:z+(e.eq(z,sr,hz,-2,.8)-z)*gate[:,None],'Concurrent vocal/music energy; gentle broad EQ relaxes during vocal gaps')
            overlap=overlap_fraction(stems['vocals'],y,sr,2000,8000,gate)
            if overlap>.35 and sr>24000 and not caution:
                def texture(z):
                    # Proper anti-aliased down/up sampling, blended only during vocal activity.
                    g=math.gcd(sr,16000);low=signal.resample_poly(z,16000//g,sr//g,axis=0);back=signal.resample_poly(low,sr//g,16000//g,axis=0)[:len(z)]
                    delta=e.filt(back-z,sr,150,'highpass',4)
                    return z+.15*gate[:,None]*delta
                apply('vocal_gated_sample_rate_texture',{'intermediateRate':16000,'wet':.15,'activeOverlapFraction':overlap,'attackMs':20,'releaseMs':175},texture,'Persistent 2–8 kHz overlap proxy; subtle rate reduction, original low band retained within filter transition')
        elif name=='bass':
            low=e.rms(e.band(y,sr,40,150));audible=e.rms(e.band(y,sr,200,4000));small=float(e.db(audible/max(low,1e-12)))
            if before['bands']['mud']>.25 and before['bands']['mid']>.05:
                apply('midbass_mud_trim',{'hz':200,'gainDb':-1.5,'q':.9},lambda z:e.eq(z,sr,200,-1.5,.9),'Mid-bass and low-mid energy elevated; no sub boost')
            if small<-24 and not caution:
                def harmonics(z):
                    b=e.band(z,sr,60,120);scale=max(float(np.max(np.abs(b))),1e-8)/.35
                    u=signal.resample_poly(b/scale,2,1,axis=0);h=np.tanh(2*u)/2-u
                    h=signal.resample_poly(h,1,2,axis=0)[:len(z)]*scale
                    return z+.08*e.filt(h,sr,150,'highpass',2)
                apply('upper_bass_harmonics',{'sourceBandHz':[60,120],'wet':.08,'oversampling':2,'smallSpeakerRatioDb':small},harmonics,'200–4000 Hz bass audibility proxy is low; additive harmonics without high-passing the original bass')
        elif name=='drums':
            if before['crestDb']<10 and before['spreadDb']>2:
                apply('gentle_drum_attack',{'amount':.06,'bandHz':[40,2500]},lambda z:z+e.band(e.transient(z,sr,.06)-z,sr,40,2500),'Low crest with changing envelope; bounded low/mid attack enhancement, no high boost')
            if before['crestDb']>10:
                th=max(-80,min(0,before['activeRmsDb']+2))
                apply('drum_glue',{'thresholdDb':th,'ratio':1.5,'maxReductionDb':1.,'attackMs':30,'releaseMs':120},lambda z:e.compress(z,sr,th,1.5,30,120,1),'Peak control only; no makeup gain')
        elif name=='vocals':
            apply('vocal_highpass',{'hz':85,'order':2},lambda z:e.filt(z,sr,85),'Selected style removes vocal sub energy; 12 dB/octave')
            if before['bands']['mud']>.32:
                apply('vocal_boxiness',{'hz':400,'gainDb':-1.5,'q':.8},lambda z:e.eq(z,sr,400,-1.5,.8),'Elevated 200–500 Hz share is a boxiness proxy, not a diagnosis')
            if before['bands']['high']>.10 and sr>18000:
                th=float(np.clip(np.percentile(e.db(e.envelope(e.band(y,sr,6000,8000),sr)),70),-80,0))
                apply('gentle_deess',{'bandHz':[6000,8000],'maxReductionDb':2.5,'thresholdDb':th},lambda z:e.dynamic_band(z,sr,6000,8000,th,2.5,2.5,attack=5,release=100),'Elevated high-band energy; de-ess before any tonal brightening')
            if before['spreadDb']>5:
                th=float(np.clip(before['activeRmsDb']-3,-80,0))
                apply('vocal_leveling',{'ratio':2.2,'maxReductionDb':3.,'thresholdDb':th,'attackMs':25,'releaseMs':180},lambda z:e.compress(z,sr,th,2.2,25,180,3),'Active vocal dynamics warrant smooth leveling; no forced minimum reduction')
            if before['crestDb']>10:
                th=float(np.clip(before['activeRmsDb']+2,-80,0))
                apply('vocal_peak_control',{'ratio':3.,'maxReductionDb':2.,'thresholdDb':th,'attackMs':2,'releaseMs':70},lambda z:e.compress(z,sr,th,3,2,70,2),'High vocal crest warrants a second bounded peak stage')
        if name=='vocals':
            recovery=float(np.clip(before['rmsDb']-e.db(e.rms(y)),0,2))
            if recovery>.1:apply('vocal_level_recovery',{'gainDb':recovery},lambda z:z*e.amp(recovery),'Restore some measured level lost to cleanup and compression; capped at 2 dB')
        gain=float((settings.get('stemGains') or {}).get(name,0))
        if not math.isfinite(gain) or abs(gain)>6:raise ValueError('Invalid stem gain')
        if gain:apply('stem_fader',{'gainDb':gain},lambda z:z*e.amp(gain),'Explicit user fader')
        processed[name]=y;details[name]={'before':before,'after':e.features(y,sr),'processors':logs,'automaticGainDb':0.,'creativeGainDb':0.,'manualGainDb':gain,'combinedGainDb':gain,'blend':1.}
        decisions.extend('40 Style '+name+': '+json.dumps(log,sort_keys=True) for log in logs)
    mixed=sum(processed.values());peak=float(np.max(np.abs(mixed)));trim=min(1.,float(e.amp(-6))/max(peak,1e-12));mixed*=trim
    decisions.append(f'40 Style sum headroom: {float(e.db(trim)):.2f} dB trim; no ambience, widening, pitch correction or vocal air boost. Optional clipping bypassed.')
    review.update(effectiveStrategy='stems',stemEngineering=details,stylePreset='40 Style',presetRevision=1,artifactCaution=caution,limitations=['Energy-based activity and masking estimates can include baked-in tails.','No reliable perceptual watery-artifact detector; use Artifact caution and audition.','Gain-reduction limits are ceilings, not guaranteed reduction on every stem.'])
    return mixed,decisions,review,processed


def glue(x,sr):
    stats=e.features(x,sr)
    if stats['crestDb']<9:return x,['40 Style bus glue bypassed: already dense mix.']
    threshold=float(np.clip(stats['activeRmsDb']+1,-80,0));y,gr=e.compress(x,sr,threshold,1.5,30,150,1.25)
    return y,[f'40 Style bus glue: 1.5:1, 30 ms attack, 150 ms release; actual maximum reduction {gr:.2f} dB, cap 1.25 dB, no makeup.']
