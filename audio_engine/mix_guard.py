"""Conservative full-recording spectral and simultaneous-level heuristics.
These flags are not proof of harshness, masking, clipping or artistic imbalance.
"""
import numpy as np
from scipy import signal, ndimage
from . import engine_v4 as e


def levels(x,sr):
    hop=max(1,int(sr*.1)); n=len(x)//hop
    if not n:return np.array([])
    return np.sqrt(np.mean(x[:n*hop].reshape(n,hop,x.shape[1])**2,axis=(1,2))+1e-24)


def dominance(stems,sr):
    env={k:levels(v,sr) for k,v in stems.items()}; result={}
    for role,a in env.items():
        others=[v for k,v in env.items() if k!=role]
        b=np.sqrt(sum(v*v for v in others))
        active=(a>max(float(a.max())*.06,1e-4))&(b>max(float(b.max())*.06,1e-4)) if len(a) else np.zeros(0,dtype=bool)
        concurrent=float(active.mean()) if len(a) else 0.
        relative=float(np.median(e.db(a[active])-e.db(b[active]))) if active.any() else None
        # A lead voice can intentionally sit forward; drums can have large peaks.
        limit={'vocals':6.,'drums':8.,'bass':5.,'other':8.}.get(role,8.)
        excess=max(0.,relative-limit) if relative is not None and concurrent>=.15 else 0.
        result[role]={'relativeDb':relative,'concurrentFraction':concurrent,'thresholdDb':limit,'suggestedTrimDb':-min(2.,excess*.3),'flagged':bool(excess>0),'basis':'Median 100 ms RMS relative to other active stems; heuristic, not a fixed ideal balance.'}
    return result


def inspect(x,sr):
    x=e.valid(x); n=min(4096,len(x)); f,p=signal.welch(x,fs=sr,nperseg=n,axis=0); p=p.mean(axis=1)
    total=float(p.sum()); eligible=(f>=1800)&(f<=min(9000,sr*.42))
    floor=ndimage.median_filter(p,size=31,mode='nearest'); prominence=10*np.log10((p+1e-20)/(floor+1e-20))
    peaks,_=signal.find_peaks(prominence,height=12,distance=max(1,int(350/(sr/n))))
    peaks=[int(i) for i in peaks if eligible[i] and p[max(0,i-1):i+2].sum()>total*.035]
    # At most one conservative notch; harmonic peaks alone do not justify broad removal.
    resonances=[]
    for i in sorted(peaks,key=lambda i:p[i],reverse=True)[:1]:
        resonances.append({'hz':float(f[i]),'prominenceDb':float(prominence[i]),'gainDb':-1.25,'q':7.})
    full=levels(x,sr); high=levels(e.band(x,sr,2500,8500),sr)
    active=full>max(float(full.max())*.08,1e-4) if len(full) else np.zeros(0,dtype=bool)
    shares=high[active]**2/(full[active]**2+1e-20)
    bright=float(np.mean(shares>.38)) if len(shares) else 0.
    return {'resonances':resonances,'brightActiveFraction':bright,'highBandEnergyShare':float(p[(f>=2500)&(f<=8500)].sum()/max(total,1e-20)),'note':'Spectral prominence and active high-band share are proxies. Musical harmonics can also trigger these flags.'}


def correct(role,x,sr):
    before=inspect(x,sr); y=x.copy(); logs=[]
    if e.rms(x)<1e-5:return y,logs,before
    for peak in before['resonances'] if role in ('vocals','other') else []:
        y=e.apply(y,logs,'resonance_trim',peak,lambda z:e.eq(z,sr,peak['hz'],peak['gainDb'],peak['q']),'Narrow spectral prominence above 12 dB and material band energy; conservative 1.25 dB trim')
    if role=='vocals' and before['brightActiveFraction']>.20 and before['highBandEnergyShare']>.25:
        hf=e.envelope(e.band(y,sr,2500,8500),sr); active=hf[hf>max(float(hf.max())*.08,1e-5)]
        threshold=max(-65.,float(np.percentile(e.db(active),50)))
        params={'loHz':2500,'hiHz':8500,'thresholdDb':threshold,'maxReductionDb':1.5}
        y=e.apply(y,logs,'active_vocal_harshness',params,lambda z:e.dynamic_band(z,sr,2500,8500,threshold,2,1.5),'High-band dominance in more than 20% of active vocal windows; bounded dynamic reduction')
    return y,logs,before
