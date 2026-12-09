"""V4.2 bounded, sample-based manual studio and aligned supplied-track rendering.
No external service, synthetic meters or learned quality claims.
"""
import math, re, json
import numpy as np
from . import engine_v4 as e, dsp
ROLES=('vocals','drums','bass','other')

def number(settings,key,default,lo,hi):
    value=float(settings.get(key,default))
    if not math.isfinite(value) or not lo<=value<=hi: raise ValueError(f'Invalid {key}: {value}')
    return value

def channel(x,sr,settings,sidechain=None):
    """Manual controls operate in documented order; all wet=0 settings bypass."""
    y=e.valid(x); logs=[]
    def apply(name,params,fn):
        nonlocal y
        y=e.apply(y,logs,name,params,fn,'Explicit studio setting')
    hp=number(settings,'highpassHz',0,0,400); lp=number(settings,'lowpassHz',0,0,20000)
    if hp: apply('manual_highpass',{'hz':hp},lambda z:e.filt(z,sr,min(hp,sr*.45)))
    if lp: apply('manual_lowpass',{'hz':lp},lambda z:e.filt(z,sr,min(lp,sr*.45),'lowpass'))
    if settings.get('gate'): apply('manual_gate',{'thresholdDb':number(settings,'gateThreshold',-55,-90,-20)},lambda z:e.gate(z,sr,number(settings,'gateThreshold',-55,-90,-20)))
    for band in settings.get('eq',[])[:4]:
        hz=number(band,'hz',1000,20,20000); g=number(band,'gainDb',0,-12,12); q=number(band,'q',1,.2,10)
        if g and hz<sr*.45: apply('manual_eq',{'hz':hz,'gainDb':g,'q':q},lambda z:e.eq(z,sr,hz,g,q))
    if settings.get('dynamicEq'):
        hz=number(settings,'dynamicHz',300,80,10000); threshold=number(settings,'dynamicThreshold',-25,-80,0); limit=number(settings,'dynamicReduction',2,0,8)
        apply('manual_dynamic_eq',{'hz':hz,'thresholdDb':threshold,'maxReductionDb':limit},lambda z:e.dynamic_band(z,sr,hz*.7,hz*1.4,threshold,2,limit))
    if settings.get('compressor'):
        t=number(settings,'threshold',-20,-80,0); ratio=number(settings,'ratio',2,1,10); attack=number(settings,'attack',15,1,200); release=number(settings,'release',100,10,1000)
        apply('manual_compressor',{'thresholdDb':t,'ratio':ratio,'attackMs':attack,'releaseMs':release,'sidechain':bool(settings.get('sidechain') and sidechain is not None)},lambda z:e.compress(z,sr,t,ratio,attack,release,8,sidechain=sidechain if settings.get('sidechain') else None))
    if settings.get('deess'): apply('manual_deesser',{'thresholdDb':number(settings,'deessThreshold',-30,-80,0)},lambda z:e.dynamic_band(z,sr,4500,10000,number(settings,'deessThreshold',-30,-80,0),2,4))
    if settings.get('multiband'): apply('manual_multiband',{'thresholdDb':-24,'ratio':1.5},lambda z:e.multiband(z,sr))
    tr=number(settings,'transient',0,-.5,.5); wet=number(settings,'saturation',0,0,.5)
    if tr: apply('manual_transient',{'amount':tr},lambda z:e.transient(z,sr,tr))
    if wet: apply('manual_saturation',{'wet':wet,'drive':number(settings,'drive',1.7,1,6)},lambda z:e.saturate(z,sr,number(settings,'drive',1.7,1,6),wet))
    if settings.get('ride'): apply('manual_volume_ride',{'targetDb':-20,'maxDb':3},lambda z:e.ride(z,sr))
    rv=number(settings,'reverb',0,0,.5); dl=number(settings,'delay',0,0,.35)
    if rv: apply('manual_reverb',{'wet':rv,'decay':number(settings,'decay',.5,.05,3)},lambda z:e.reverb(z,sr,number(settings,'decay',.5,.05,3),rv))
    if dl: apply('manual_delay',{'wet':dl,'ms':number(settings,'delayMs',150,10,1000)},lambda z:e.delay(z,sr,number(settings,'delayMs',150,10,1000),dl))
    width=number(settings,'width',1,0,2); pan=number(settings,'pan',0,-1,1)
    if width!=1 and y.shape[1]==2: apply('manual_width',{'width':width},lambda z:e.image(z,sr,width,0))
    if pan and y.shape[1]==2: apply('manual_pan',{'pan':pan},lambda z:z*np.array([min(1,1-pan),min(1,1+pan)]))
    for item in settings.get('automation',[])[:16]:
        start=number(item,'startSeconds',0,0,3600); end=number(item,'endSeconds',0,0,3600); gain=number(item,'gainDb',0,-12,12)
        if end<=start: raise ValueError('Automation end must follow start')
        a=min(len(y),int(sr*start)); b=min(len(y),int(sr*end))
        if b>a:
            def automated(z):
                z=z.copy(); ramp=np.full(b-a,gain); n=min(sr//50,(b-a)//2)
                if n:ramp[:n]=np.linspace(0,gain,n);ramp[-n:]=np.linspace(gain,0,n)
                z[a:b]*=e.amp(ramp[:,None]);return z
            apply('manual_automation',{'startSeconds':start,'endSeconds':end,'gainDb':gain},automated)
    gain=number(settings,'gainDb',0,-24,12)
    if gain: apply('manual_fader',{'gainDb':gain},lambda z:z*e.amp(gain))
    if settings.get('limiter'): apply('manual_peak_shaper',{'ceilingDb':-3,'softness':.25},lambda z:e.soft_clip(z,sr,-3,.25))
    return y,logs

def numeric_directions(text):
    """Exact supported grammar; never interpret arbitrary user text as executable code."""
    s=str(text or '').lower(); found=[]
    aliases={'vocal':'vocals','vocals':'vocals','lead vocals':'vocals','drums':'drums','bass':'bass','instrumental':'other','instruments':'other','master':'master'}
    for m in re.finditer(r'\b(raise|increase|boost|reduce|lower|cut) (?:the )?(lead vocals|vocals|vocal|drums|bass|instrumental|instruments|master) by (\d+(?:\.\d+)?)\s*db\b',s):
        g=float(m[3])*(-1 if m[1] in ('reduce','lower','cut') else 1)
        if abs(g)>12:raise ValueError('Numeric gain instruction exceeds 12 dB')
        found.append((aliases[m[2]],{'gainDb':g},m[0]))
    for m in re.finditer(r'\b(boost|cut) (?:the )?(vocals|vocal|drums|bass|instrumental|instruments|master) (?:at|around) (\d+(?:\.\d+)?)\s*(khz|hz) by (\d+(?:\.\d+)?)\s*db\b',s):
        hz=float(m[3])*(1000 if m[4]=='khz' else 1); g=float(m[5])*(-1 if m[1]=='cut' else 1)
        if not 20<=hz<=20000 or abs(g)>12:raise ValueError('Numeric EQ instruction out of range')
        found.append((aliases[m[2]],{'eq':[{'hz':hz,'gainDb':g,'q':1}]},m[0]))
    for m in re.finditer(r'\b(?:set|change) (?:the )?(vocals|vocal|drums|bass|instrumental|instruments|master) compressor ratio to (\d+(?:\.\d+)?):1\b',s):
        ratio=float(m[2]);
        if not 1<=ratio<=10:raise ValueError('Compressor ratio out of range')
        found.append((aliases[m[1]],{'compressor':True,'ratio':ratio},m[0]))
    return found

def manual_settings(settings):
    controls={k:dict(v) for k,v in (settings.get('channels') or {}).items()}
    if settings.get('mode')=='director' or settings.get('direction'):
        for role,edit,_ in numeric_directions(settings.get('direction')):
            old=controls.setdefault(role,{})
            for k,v in edit.items():
                if k=='gainDb':old[k]=float(np.clip(old.get(k,0)+v,-24,12))
                elif k=='eq':old[k]=(old.get(k,[])+v)[-4:]
                else:old[k]=v
    return controls

def supplied_tracks(payload,s3,bucket,root,max_seconds):
    """Decode verified uploaded tracks; pad, never time-stretch or guess alignment."""
    specs=payload.get('trackObjects') or []
    if not 2<=len(specs)<=8:raise ValueError('Studio accepts 2–8 supplied tracks per render')
    records=[]; sr=None; length=0
    for i,spec in enumerate(specs):
        path=root/f'track-{i}.audio';s3.download_file(bucket,spec['objectKey'],str(path));info=dsp.probe(path)
        if info['duration']>max_seconds:raise ValueError('Studio track exceeds song duration limit')
        sr=sr or min(48000,info['sample_rate']); x,_=dsp.decode(path,rate=sr);path.unlink()
        if x.shape[1]==1:x=np.repeat(x,2,axis=1)
        offset=round(number(spec,'offsetSeconds',0,0,max_seconds)*sr);length=max(length,len(x)+offset)
        if length>sr*max_seconds or length*2>30_000_000:raise ValueError('Aligned studio session exceeds duration or memory limit')
        records.append((spec,x.astype(np.float32),offset))
    stems={r:np.zeros((length,2),np.float32) for r in ROLES}; tracks={}
    for spec,x,offset in records:
        role=spec['role'];
        if role not in stems:raise ValueError('Unknown supplied track role')
        aligned=np.zeros((length,2),np.float32);aligned[offset:offset+len(x)]=x;stems[role]+=aligned;tracks[spec['assetId']]=(spec,aligned)
    original=sum(stems.values()).astype(np.float64)
    return original,sr,stems,tracks
