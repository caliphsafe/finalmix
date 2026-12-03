"""Optional adaptive premaster modules, before existing verified limiter."""
import numpy as np
from . import engine_v4 as e

def prepare(x,sr,settings):
    y=x.copy(); a=e.features(y,sr); logs=[]
    if a['rmsDb']<-80: return y,logs
    def do(n,p,fn,why):
        nonlocal y
        y=e.apply(y,logs,n,p,fn,why)
    if a['bands']['rumble']>.025:
        do('master_highpass',{'hz':20,'order':2},lambda z:e.filt(z,sr,20),'Excess ultra-low energy')
    if a['bands']['bass']+a['bands']['sub']>.65 and a['spreadDb']>6:
        th=a['activeRmsDb']-3; cap=1.0 if settings.get('style') in ('dynamic','clean','streaming') else 2.0
        do('master_low_dynamics',{'loHz':25,'hiHz':180,'thresholdDb':th,'maxReductionDb':cap},lambda z:e.dynamic_band(z,sr,25,180,th,1.8,cap),'Dominant variable low-frequency energy')
    if a['bands']['high']>.30:
        th=max(-65,a['activeRmsDb']-6)
        do('master_high_dynamics',{'loHz':5000,'hiHz':10000,'thresholdDb':th,'maxReductionDb':1.5},lambda z:e.dynamic_band(z,sr,5000,10000,th,1.8,1.5),'High-band energy safeguard')
    if a['spreadDb']>12 and a['crestDb']>14 and settings.get('compression',0)>.2:
        th=a['activeRmsDb']-3
        do('master_multiband',{'crossoversHz':[120,2500],'thresholdDb':th,'ratio':1.5,'maxReductionDb':2},lambda z:e.multiband(z,sr,(120,2500),th,1.5),'Variable high-crest mix in punchy/loud profile')
    if settings.get('low_db',0)>.5:
        do('master_saturation',{'drive':1.6,'wet':.10,'oversampling':2},lambda z:e.saturate(z,sr,1.6,.10),'Warm character; bounded harmonic processing')
    if settings.get('width',1)>1 and a['correlation']>.2:
        # The existing stereo mix has already widened all bands; this controls low side energy.
        do('master_low_side_control',{'hz':100},lambda z:e.image(z,sr,1,100),'Wide character; low-frequency side control')
    style=settings.get('style','balanced')
    if style=='punchy' and a['rmsDb']>-60:
        do('punchy_transient_preservation',{'amount':.06},lambda z:e.transient(z,sr,.06),'Bounded transient emphasis before verified limiter')
    if style=='analog':
        do('analog_harmonics',{'drive':1.8,'wet':.12},lambda z:e.saturate(z,sr,1.8,.12),'Analog-inspired harmonic character')
    if style=='club' and y.shape[1]==2 and a['correlation']>0:
        do('club_low_side_control',{'hz':110},lambda z:e.image(z,sr,1,110),'Club low-end translation')
    if style=='aggressive' and a['crestDb']>12:
        do('density_saturation',{'drive':1.8,'wet':.10},lambda z:e.saturate(z,sr,1.8,.10),'Controlled nonlinear density')
    return y,logs
