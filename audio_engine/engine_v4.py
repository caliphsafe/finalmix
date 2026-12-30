"""Bounded, deterministic V4 DSP. Estimates are not perceptual ground truth.
All audio arrays are frames x channels; processors preserve length and alignment.
"""
import numpy as np
from scipy import signal, ndimage

VERSION = 'v4.0-audio-engineer-preview.1'

def db(x): return 20*np.log10(np.maximum(x,1e-12))
def amp(x): return 10**(np.asarray(x)/20)
def rms(x): return float(np.sqrt(np.mean(x*x)))
def valid(x):
    x=np.asarray(x,dtype=np.float64)
    if x.ndim!=2 or not len(x) or x.shape[1] not in (1,2) or not np.isfinite(x).all(): raise ValueError('Invalid audio')
    return x

def filt(x,sr,f,kind='highpass',order=2):
    if not 0<f<sr*.49 or order not in (1,2,3,4): raise ValueError('Invalid filter')
    return signal.sosfilt(signal.butter(order,f,fs=sr,btype=kind,output='sos'),x,axis=0)

def band(x,sr,lo,hi):
    hi=min(hi,sr*.45)
    if lo>=hi: return np.zeros_like(x)
    return signal.sosfilt(signal.butter(2,[lo,hi],fs=sr,btype='bandpass',output='sos'),x,axis=0)

def eq(x,sr,f,g,q=.707,kind='peak'):
    if not 0<f<sr*.49 or not .1<=q<=20 or not -24<=g<=24: raise ValueError('Invalid EQ parameters')
    if abs(g)<1e-9: return x.copy()
    A=10**(g/40); w=2*np.pi*f/sr; c=np.cos(w); s=np.sin(w); a=s/(2*q); b=2*np.sqrt(A)*a
    if kind=='peak': num=[1+a*A,-2*c,1-a*A]; den=[1+a/A,-2*c,1-a/A]
    elif kind=='low': num=[A*((A+1)-(A-1)*c+b),2*A*((A-1)-(A+1)*c),A*((A+1)-(A-1)*c-b)]; den=[(A+1)+(A-1)*c+b,-2*((A-1)+(A+1)*c),(A+1)+(A-1)*c-b]
    elif kind=='high': num=[A*((A+1)+(A-1)*c+b),-2*A*((A-1)+(A+1)*c),A*((A+1)+(A-1)*c-b)]; den=[(A+1)-(A-1)*c+b,2*((A-1)-(A+1)*c),(A+1)-(A-1)*c-b]
    else: raise ValueError('Unknown EQ type')
    return signal.lfilter(num,den,x,axis=0)

def envelope(x,sr,ms=20):
    return np.sqrt(np.maximum(ndimage.uniform_filter1d(np.mean(x*x,axis=1),max(1,int(sr*ms/1000)),mode='nearest'),0)+1e-24)

def smooth_gain(g,sr,attack=10,release=80):
    # Control-rate asymmetric one-pole, interpolated to samples. Bounded memory/time.
    hop=max(1,sr//1000); points=np.arange(0,len(g),hop); v=g[points]; out=np.empty_like(v); prev=0.
    a=np.exp(-hop/(sr*max(.001,attack/1000))); r=np.exp(-hop/(sr*max(.001,release/1000)))
    for i,val in enumerate(v):
        k=a if val<prev else r; prev=k*prev+(1-k)*val; out[i]=prev
    return np.interp(np.arange(len(g)),points,out)

def compress(x,sr,threshold=-20,ratio=2,attack=15,release=100,max_reduction=4,knee=3,makeup=0,sidechain=None):
    if not (1<=ratio<=20 and 0<=max_reduction<=24 and 0<=knee<=24 and attack>0 and release>0 and -100<=threshold<=12): raise ValueError('Invalid compressor settings')
    detector=x if sidechain is None else sidechain
    if detector.shape!=x.shape: raise ValueError('Sidechain shape mismatch')
    over=db(envelope(detector,sr))-threshold
    if knee: over=np.where(over<-knee/2,0,np.where(over>knee/2,over,(over+knee/2)**2/(2*knee)))
    else: over=np.maximum(over,0)
    g=smooth_gain(-np.clip(over*(1-1/ratio),0,max_reduction),sr,attack,release)
    return x*amp(g[:,None]+makeup),float(-g.min())

def dynamic_band(x,sr,lo,hi,threshold,ratio=2,max_reduction=3,sidechain=None,attack=10,release=90):
    b=band(x,sr,lo,hi); sc=b if sidechain is None else band(sidechain,sr,lo,hi)
    processed,gr=compress(b,sr,threshold,ratio,attack,release,max_reduction,sidechain=sc)
    return x+(processed-b),gr

def transient(x,sr,amount=.12):
    if not -.5<=amount<=.5: raise ValueError('Invalid transient amount')
    fast=envelope(x,sr,3); slow=envelope(x,sr,50)
    strength=np.clip(fast/(slow+1e-8)-1,0,1)
    return x*(1+amount*strength[:,None])

def saturate(x,sr,drive=1.5,mix=.12):
    if not 1<=drive<=6 or not 0<=mix<=1: raise ValueError('Invalid saturation')
    if mix==0: return x.copy()
    # Chunked oversampling with context to bound memory. Preserve dry path.
    out=np.empty_like(x); block=sr*5; pad=128
    for start in range(0,len(x),block):
        end=min(len(x),start+block); lo=max(0,start-pad); hi=min(len(x),end+pad)
        u=signal.resample_poly(x[lo:hi],2,1,axis=0); z=np.tanh(drive*u)/drive
        d=signal.resample_poly(z,1,2,axis=0)[:hi-lo]
        out[start:end]=x[start:end]*(1-mix)+d[start-lo:end-lo]*mix
    return out

def image(x,sr,width=1,mono_below=100):
    if x.shape[1]==1: return x.copy()
    if not 0<=width<=2 or not 0<=mono_below<sr*.45: raise ValueError('Invalid imaging')
    m=x.mean(axis=1); s=(x[:,0]-x[:,1])/2
    if mono_below: s=filt(s[:,None],sr,mono_below,'highpass')[:,0]
    s*=width
    return np.stack((m+s,m-s),axis=1)

def features(x,sr):
    x=valid(x); n=min(len(x),16384); f,p=signal.welch(x,fs=sr,nperseg=n,axis=0); p=p.mean(axis=1); total=max(float(p.sum()),1e-24)
    bands={k:float(p[(f>=lo)&(f<hi)].sum()/total) for k,lo,hi in [('rumble',0,25),('sub',25,60),('bass',60,200),('mud',200,500),('mid',500,1800),('presence',1800,5000),('high',5000,10000),('air',10000,24000)]}
    env=envelope(x,sr,40)[::max(1,sr//100)]; active=env[env>max(1e-5,float(env.max())*.05)]; spread=float(np.ptp(np.percentile(db(active),[20,90]))) if len(active) else 0.
    # Narrow peak relative to local spectral baseline; tonal notes are NOT automatically defects.
    baseline=ndimage.median_filter(p,size=17); prominence=10*np.log10((p+1e-24)/(baseline+1e-24)); candidates=np.flatnonzero((f>=120)&(f<=min(8000,sr*.44))&(p>total*.005)&(prominence>12)); candidates=sorted(candidates,key=lambda i:p[i],reverse=True)[:5]
    corr=1. if x.shape[1]==1 else float(np.sum(x[:,0]*x[:,1])/max(np.sqrt(np.sum(x[:,0]**2)*np.sum(x[:,1]**2)),1e-24))
    return {'rmsDb':float(db(rms(x))), 'peakDb':float(db(np.max(np.abs(x)))), 'crestDb':float(db(np.max(np.abs(x)))-db(rms(x))), 'activeRmsDb':float(db(np.sqrt(np.mean(active**2)))) if len(active) else -240.,'spreadDb':spread,'bands':bands,'correlation':corr,'spectralPeaksHz':[float(f[i]) for i in candidates]}

def apply(y,logs,name,params,fn,reason):
    before=rms(y); result=fn(y); extra={}
    if isinstance(result,tuple): result,gr=result; extra['maxGainReductionDb']=gr
    if result.shape!=y.shape or not np.isfinite(result).all(): raise ValueError(f'{name}: invalid output')
    logs.append({'processor':name,'parameters':params,'reason':reason,'rmsChangeDb':float(db(rms(result))-db(before)),**extra})
    return result

def process_stem(name,x,sr,stems):
    y=valid(x).copy(); a=features(y,sr); logs=[]; b=a['bands']
    if a['rmsDb']<-80: return y,logs,a,a
    def do(n,p,fn,why):
        nonlocal y
        y=apply(y,logs,n,p,fn,why)
    # Avoid broad automatic cuts on quiet/clean sources; use role-specific limits.
    if b['rumble']>.015:
        f=45 if name=='vocals' else 22
        do('highpass',{'hz':f,'order':2},lambda z:filt(z,sr,f),'Measured sub-25 Hz energy')
    if name in ('vocals','other','drums') and b['mud']>.375:
        g=-min(2.,(b['mud']-.35)*8); f={'vocals':280,'other':350,'drums':420}[name]
        do('parametric_eq',{'hz':f,'gainDb':g,'q':1.1},lambda z:eq(z,sr,f,g,1.1),'High low-mid energy; broad heuristic')
    if name=='vocals':
        if b['high']>.12:
            hf=band(y,sr,4500,10000); th=float(np.percentile(db(envelope(hf,sr)),75)); th=max(-65,th)
            do('deesser',{'loHz':4500,'hiHz':10000,'thresholdDb':th,'maxReductionDb':3},lambda z:dynamic_band(z,sr,4500,10000,th,3,3),'Elevated vocal high-band energy; not phoneme detection')
        if a['spreadDb']>9:
            th=a['activeRmsDb']-2
            do('compressor',{'thresholdDb':th,'ratio':2.2,'attackMs':12,'releaseMs':100,'maxReductionDb':4},lambda z:compress(z,sr,th,2.2,12,100,4),'Wide active vocal level spread')
    elif name=='drums':
        if a['crestDb']>17:
            th=a['activeRmsDb']+2
            do('drum_compressor',{'thresholdDb':th,'ratio':2,'attackMs':25,'releaseMs':75,'maxReductionDb':3},lambda z:compress(z,sr,th,2,25,75,3),'Large drum crest factor')
        elif a['crestDb']<9 and a['spreadDb']>2:
            do('transient',{'amount':.12},lambda z:transient(z,sr,.12),'Low crest with varying drum envelope')
        if b['high']>.35:
            th=max(-65,float(np.percentile(db(envelope(band(y,sr,5000,10000),sr)),75)))
            do('cymbal_dynamic_eq',{'loHz':5000,'hiHz':10000,'thresholdDb':th,'maxReductionDb':2},lambda z:dynamic_band(z,sr,5000,10000,th,2,2),'High percussion energy')
    elif name=='bass':
        if a['spreadDb']>7:
            th=a['activeRmsDb']-2
            do('bass_compressor',{'thresholdDb':th,'ratio':2.5,'attackMs':25,'releaseMs':150,'maxReductionDb':4},lambda z:compress(z,sr,th,2.5,25,150,4),'Inconsistent active bass envelope')
        kick=band(stems['drums'],sr,35,125); low=band(y,sr,35,125); k=envelope(kick,sr,10); l=envelope(low,sr,30)
        if rms(kick)>1e-4 and rms(low)>1e-4 and np.mean((k>max(k.max()*.45,1e-5))&(l>max(l.max()*.15,1e-5)))>.005:
            th=max(-65,float(db(k.max()*.5)))
            do('kick_sidechain',{'loHz':35,'hiHz':125,'thresholdDb':th,'maxReductionDb':2.5},lambda z:dynamic_band(z,sr,35,125,th,3,2.5,stems['drums'],5,90),'Concurrent low-band drum and bass activity; kick proxy')
        if y.shape[1]==2 and 0<=a['correlation']<.85:
            do('low_end_mono',{'hz':100},lambda z:image(z,sr,1,100),'Bass stereo correlation below 0.85')
        if b['sub']>.65 and b['mid']<.03:
            do('harmonic_saturation',{'drive':2,'wet':.18,'oversampling':2},lambda z:saturate(z,sr,2,.18),'Sub-dominant bass; subtle harmonic enrichment')
    elif name=='other':
        voice=stems['vocals']; v=band(voice,sr,1200,4500); m=band(y,sr,1200,4500)
        ve=envelope(v,sr,50); me=envelope(m,sr,50)
        if rms(v)>1e-4 and rms(m)>1e-4 and np.mean((ve>ve.max()*.15)&(me>ve*.6))>.03:
            th=max(-65,float(db(ve.max()*.2)))
            do('vocal_unmask',{'loHz':1200,'hiHz':4500,'thresholdDb':th,'maxReductionDb':2},lambda z:dynamic_band(z,sr,1200,4500,th,2,2,voice,20,120),'Concurrent vocal and music presence; masking proxy')
    if name=='vocals' and len(y)>=sr*10 and a['spreadDb']>12:
        # Slow, activity-aware trim; preserve intentional quiet passages and silence.
        do('vocal_ride',{'targetDb':a['activeRmsDb'],'maxDb':1.5},lambda z:ride(z,sr,a['activeRmsDb'],1.5),'Wide vocal level variation; bounded slow riding, not section labeling')
    return y,logs,a,features(y,sr)

def auto_gains(stems,sr):
    # Conservative role-relative targets, only for credible distinct stems.
    a={k:features(v,sr) for k,v in stems.items()}; gains={k:0. for k in stems}
    if any(a[k]['activeRmsDb']<-70 for k in a): return gains,'Missing/quiet role: preserve balance'
    if max(abs(a[k]['bands']['bass']-a['other']['bands']['bass']) for k in ('bass','drums'))<.03: return gains,'Low role distinction: preserve balance'
    anchor=a['other']['activeRmsDb']; targets={'vocals':1.,'drums':0.,'bass':-1.}
    for k,t in targets.items():
        error=anchor+t-a[k]['activeRmsDb']; gains[k]=float(np.clip(np.sign(error)*max(0,abs(error)-3)*.35,-2.5,2.5))
    return gains,'Bounded active-RMS role targets; heuristic, not ideal mix ground truth'

# Additional reusable tools; not all are auto-selected in this release.
def gate(x,sr,threshold=-55,range_db=12):
    g=smooth_gain(-np.clip((threshold-db(envelope(x,sr)))*.5,0,range_db),sr,10,100); return x*amp(g[:,None])
def ride(x,sr,target=-20,max_db=3):
    e=envelope(x,sr,250); active=e>max(1e-4,float(amp(target-18))); g=np.where(active,np.clip(target-db(e),-max_db,max_db),0); return x*amp(smooth_gain(g,sr,150,300)[:,None])
def delay(x,sr,ms=150,wet=.1):
    n=max(1,int(sr*ms/1000)); y=x.copy();
    if n<len(x): y[n:]+=wet*x[:-n]
    return y
def multiband(x,sr,crossovers=(120,2500),threshold=-24,ratio=1.5):
    # Complementary residual splitting: exact reconstruction when all bands bypass.
    remaining=x.copy(); out=np.zeros_like(x); gr=[]
    for f in crossovers:
        low=filt(remaining,sr,f,'lowpass'); remaining=remaining-low; z,r=compress(low,sr,threshold,ratio,20,120,2); out+=z; gr.append(r)
    z,r=compress(remaining,sr,threshold,ratio,20,120,2); return out+z,max(gr+[r])

def soft_clip(x,sr,ceiling_db=-3,softness=.25):
    """Oversampled smooth peak shaping; not used automatically unless explicitly selected."""
    if not -24<=ceiling_db<=0 or not 0<softness<=1: raise ValueError('Invalid clip settings')
    ceiling=float(amp(ceiling_db)); knee=ceiling*(1-softness); span=ceiling-knee
    out=np.empty_like(x); block=sr*5; pad=128
    for start in range(0,len(x),block):
        end=min(len(x),start+block); lo=max(0,start-pad); hi=min(len(x),end+pad)
        up=signal.resample_poly(x[lo:hi],2,1,axis=0); a=np.abs(up)
        shaped=np.sign(up)*np.where(a<=knee,a,knee+span*np.tanh((a-knee)/span))
        down=signal.resample_poly(shaped,1,2,axis=0)[:hi-lo]; out[start:end]=down[start-lo:end-lo]
    return out

def restore_hum(x,sr,frequency=60,q=30):
    """Manual narrow hum filter; caller must establish that frequency is unwanted."""
    if not 0<frequency<sr*.49 or not 5<=q<=100: raise ValueError('Invalid hum filter')
    b,a=signal.iirnotch(frequency,q,sr); return signal.lfilter(b,a,x,axis=0)

def reverb(x,sr,decay=.5,wet=.08,predelay_ms=15):
    """Small deterministic diffusion impulse response; output tail truncated to input length."""
    if not .05<=decay<=3 or not 0<=wet<=.5 or not 0<=predelay_ms<=100: raise ValueError('Invalid reverb')
    if wet==0: return x.copy()
    rng=np.random.default_rng(43); n=int(sr*decay); t=np.arange(n)/sr
    h=rng.normal(size=n)*np.exp(-6.9*t/decay); h/=max(np.linalg.norm(h),1e-12)
    h=np.pad(h,(int(sr*predelay_ms/1000),0)); y=np.empty_like(x)
    for ch in range(x.shape[1]): y[:,ch]=(1-wet)*x[:,ch]+wet*signal.oaconvolve(x[:,ch],h,mode='full')[:len(x)]
    return y

def phase_metrics(x,sr):
    a=features(x,sr); low=band(x,sr,25,150); b=features(low,sr)
    return {'correlation':a['correlation'],'lowCorrelation':b['correlation'],'monoRmsDb':float(db(rms(x.mean(axis=1))))}

def tonal_match(x,reference,sr,intensity=.5):
    """Bounded coarse spectral matching primitive; not wired to the reference upload UI."""
    if not 0<=intensity<=1: raise ValueError('Invalid match intensity')
    y=x.copy(); logs=[]; a=features(x,sr)['bands']; b=features(reference,sr)['bands']
    for name,f in [('bass',100),('mud',350),('mid',1000),('presence',3000),('high',7000)]:
        if f>=sr*.45 or min(a[name],b[name])<.002: continue
        gain=float(np.clip(10*np.log10(b[name]/a[name])*intensity,-2,2))
        if abs(gain)>.15: y=eq(y,sr,f,gain,1); logs.append({'hz':f,'gainDb':gain})
    return y,logs
