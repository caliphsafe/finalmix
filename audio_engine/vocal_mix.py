"""Bounded stem-specific dynamics. Detectors are heuristics, not source truth."""
import numpy as np
from scipy import signal, ndimage
from . import dsp

def envelope(x, sr, seconds=.03):
    power=ndimage.uniform_filter1d(np.mean(x*x,axis=1),max(1,int(sr*seconds)),mode='nearest')
    return np.sqrt(np.maximum(power,0)+1e-24)

def band(x,sr,lo,hi):
    hi=min(hi,sr*.44)
    if lo>=hi: return np.zeros_like(x)
    return signal.sosfilt(signal.butter(2,[lo,hi],btype='bandpass',fs=sr,output='sos'),x,axis=0)

def process_vocal(x,sr):
    y=x.copy(); decisions=[]
    full=envelope(x,sr); active=full>max(1e-5,float(full.max())*.02)
    if not np.any(active): return y,decisions
    # Reduce only high-band bursts prominent relative to the full vocal.
    high=band(y,sr,4500,10000); hf=envelope(high,sr,.01)
    ratio=hf/(full+1e-12)
    reduction=np.clip((ratio-.45)*10,0,3)*active
    reduction=ndimage.uniform_filter1d(reduction,max(1,int(sr*.015)))
    if float(reduction.max())>.1:
        y+=high*(10**(-reduction[:,None]/20)-1)
        decisions.append(f'Vocal high-band burst control: max {reduction.max():.2f} dB, 4.5–10 kHz; sibilance heuristic, not phoneme detection.')
    levels=20*np.log10(full[active]+1e-12)
    spread=float(np.percentile(levels,90)-np.percentile(levels,20))
    if spread>10:
        threshold=float(np.percentile(levels,70))
        reduction=np.clip((20*np.log10(full+1e-12)-threshold)*.5,0,3)
        reduction=ndimage.uniform_filter1d(reduction,max(1,int(sr*.04)))
        y*=10**(-reduction[:,None]/20)
        decisions.append(f'Vocal level spread {spread:.1f} dB: linked 2:1 envelope compression, max 3 dB reduction, no automatic makeup.')
    return y,decisions

def unmask(instruments,vocals,sr):
    """Create at most 1.5 dB of presence space only during co-active energy."""
    presence=band(instruments,sr,1200,4500)
    voice=band(vocals,sr,1200,4500)
    if np.mean(voice*voice)<.01*np.mean(vocals*vocals) or np.mean(presence*presence)<.01*np.mean(instruments*instruments):
        return instruments.copy(),[]
    v=envelope(voice,sr,.05); m=envelope(presence,sr,.05)
    # No vocal boost or global ducking; skip negligible or non-overlapping bands.
    if float(v.max())<1e-5 or float(m.max())<1e-5: return instruments.copy(),[]
    gate=np.clip((v/max(float(v.max())*.12,1e-5)-.5),0,1)
    overlap=np.clip(m/(v+1e-8)-.5,0,1)
    reduction=ndimage.uniform_filter1d(1.5*gate*overlap,max(1,int(sr*.08)))
    if float(reduction.max())<.1: return instruments.copy(),[]
    y=instruments+presence*(10**(-reduction[:,None]/20)-1)
    return y,[f'Vocal-triggered 1.2–4.5 kHz instrument reduction: max {reduction.max():.2f} dB; concurrent band-energy heuristic, not proof of masking.']
