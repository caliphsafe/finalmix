"""V4.1 bounded engineering decisions. Estimates, not a learned quality oracle.
All candidates are evaluated at a common RMS scale. Existing Preview 1 remains
available; explicit preferences are small adjustments, never unrestricted code.
"""
import json, math, time
import numpy as np
from scipy import signal
from . import engine_v4 as e, dsp, separation, studio, mix_guard
VERSION='v4.2-studio-preview.2'
STYLES=('balanced','clean','warm','analog','punchy','dynamic','loud','aggressive','wide','radio','club','streaming','reference','40-style')
PREFS=('vocals','drums','bass','warmth','width','dynamics')
GENRES={
 'Hip-Hop':{'vocals':.5,'drums':.25,'bass':.25},'Rap':{'vocals':.7,'drums':.25},'Boom Bap':{'drums':.8,'warmth':.4},'Trap':{'bass':.8,'drums':.4},'Drill':{'bass':.7,'drums':.4},'Afrobeats':{'drums':.5,'bass':.4},'Afro-Fusion':{'drums':.4,'warmth':.3},'Amapiano':{'bass':.9,'drums':.5},'Dancehall':{'bass':.7,'drums':.5},'Reggae':{'bass':.7,'warmth':.4},'R&B':{'vocals':.6,'warmth':.5},'Neo-Soul':{'warmth':.6,'dynamics':.5},'Soul':{'warmth':.5,'dynamics':.5},'Pop':{'vocals':.5,'width':.3},'Rock':{'drums':.5,'dynamics':.3},'Alternative':{'dynamics':.4},'Jazz':{'dynamics':.9},'Gospel':{'vocals':.5,'dynamics':.4},'Acoustic':{'dynamics':.9,'warmth':.2},'Electronic':{'bass':.4,'width':.5},'House':{'bass':.6,'drums':.4},'Techno':{'bass':.6,'drums':.6},'Classical':{'dynamics':1},'Experimental':{},'Compa':{'drums':.5,'bass':.4}}
STYLE_PREF={'warm':{'warmth':.7},'analog':{'warmth':.9},'punchy':{'drums':.7},'dynamic':{'dynamics':1},'aggressive':{'drums':.5,'warmth':.3},'wide':{'width':.8},'radio':{'vocals':.6},'club':{'bass':.6,'drums':.6},'clean':{'dynamics':.5},'streaming':{'dynamics':.5}}

def director(text):
    s=' '.join(str(text or '').lower().split()); p={}; actions=[]; locks={}
    for role,edit,phrase in studio.numeric_directions(s):
        actions.append(f'{role}: {edit}'); s=s.replace(phrase,'')
    rules=[(('vocals forward','bring the vocals forward','bring my vocals forward','louder vocals','raise vocals','vocal clarity','vocals clearer','clearer vocals'), 'vocals',1.),(('quieter vocals','lower vocals','vocals back','vocals too loud','vocals too hot'),'vocals',-1.),(('drums punchier','punchier drums','drums more punch','give the drums more punch','more drum impact'),'drums',1.),(('lower drums','quieter drums'),'drums',-1.),(('more bass','bass louder','raise bass'),'bass',1.),(('less bass','reduce bass','lower bass'),'bass',-1.),(('bass warmer','warmer bass','warmer','warmth','analog warmth'),'warmth',1.),(('wider','more stereo width'),'width',1.),(('narrower','less width'),'width',-1.),(('more dynamic','preserve dynamics','preserve their natural dynamics','keep the dynamics','less compression'),'dynamics',1.)]
    for phrases,k,v in rules:
        if any(q in s for q in phrases): p[k]=v; actions.append(f'{k}: {v:+.1f}')
    if any(q in s for q in ('harshness','harsh','sibilance','clanging','piercing vocals')): locks['harshness']=True; actions.append('bounded high-band attenuation')
    if any(q in s for q in ('without making','no louder','not any louder','same loudness','without increasing','retain its current loudness','don\'t make the song any louder')): locks['keepLoudness']=True; actions.append('retain selected loudness target')
    if not actions: raise ValueError('Director instruction is unsupported. Use the available engineering phrases.')
    return p,locks,actions

def objectives(settings):
    mode=settings.get('mode','auto'); style=settings.get('style','balanced'); p={k:0. for k in PREFS}; notes=[]; locks={}
    for layer in (STYLE_PREF.get(style,{}),GENRES.get(settings.get('genre'),{}),settings.get('preferences') or {}):
        for k,v in layer.items():
            if k in p and math.isfinite(float(v)): p[k]=float(np.clip(p[k]+float(v),-1,1))
    if mode=='director' or settings.get('direction'):
        q,locks,notes=director(settings.get('direction'))
        for k,v in q.items(): p[k]=float(np.clip(p[k]+v,-1,1))
    return p,locks,notes

def sample_windows(x,sr,seconds=2,count=8):
    n=min(len(x),int(sr*seconds)); starts=np.linspace(0,max(0,len(x)-n),min(count,max(1,len(x)//max(n,1))),dtype=int)
    return np.concatenate([x[i:i+n] for i in starts],axis=0)

def perceptual_level(x,sr):
    # Mid-band weighted active RMS proxy, not BS.1770 loudness or intelligibility.
    z=sample_windows(x,sr); low=e.band(z,sr,30,180); mid=e.band(z,sr,180,4000); hi=e.band(z,sr,4000,10000)
    energy=np.mean(.28*low*low+mid*mid+.6*hi*hi,axis=1)
    hop=max(1,sr//10); blocks=np.array([energy[i:i+hop].mean() for i in range(0,len(energy),hop)]); active=blocks[blocks>max(1e-10,float(blocks.max())*.01)]
    return float(10*np.log10(max(float(active.mean()) if len(active) else 0,1e-24)))

def overlap(a,b,sr,lo,hi):
    aa=e.envelope(e.band(sample_windows(a,sr),sr,lo,hi),sr,40)[::max(1,sr//50)]
    bb=e.envelope(e.band(sample_windows(b,sr),sr,lo,hi),sr,40)[::max(1,sr//50)]
    active=aa>max(aa.max()*.12,1e-5)
    if not np.any(active): return 0.
    # Interferer share while the target is active; lower is less competing energy.
    return float(np.mean(bb[active]**2/(aa[active]**2+bb[active]**2+1e-12)))

def musical_analysis(x,sr):
    """Tempo/key/energy-section estimates using bounded excerpts. No verse/chorus claims."""
    mono=x.mean(axis=1); hop=max(1,int(sr*.02)); n=len(mono)//hop
    if n<100: return {'tempoBpm':None,'tempoConfidence':0.,'keyEstimate':None,'keyConfidence':0.,'sections':[]}
    energy=np.sqrt(np.mean(mono[:n*hop].reshape(n,hop)**2,axis=1)+1e-16)
    flux=np.zeros(n,dtype=np.float64)
    for lo,hi,w in [(35,140,.45),(140,1800,.30),(1800,8000,.25)]:
        z=e.band(mono[:,None],sr,lo,hi)[:,0]; en=np.sqrt(np.mean(z[:n*hop].reshape(n,hop)**2,axis=1)+1e-16); novelty=np.maximum(0,np.diff(np.log(en+1e-5),prepend=np.log(en[0]+1e-5))); flux+=w*novelty/max(float(np.percentile(novelty,95)),.1)
    flux-=flux.mean()
    ac=signal.fftconvolve(flux,flux[::-1],mode='full')[len(flux)-1:]; lmin=int(60/180*sr/hop); lmax=int(60/65*sr/hop)
    lag=lmin+int(np.argmax(ac[lmin:lmax+1])); conf=float(np.clip(ac[lag]/max(ac[0],1e-12),0,1)); bpm=round(60*sr/(hop*lag),1) if conf>.18 else None
    z=sample_windows(x,sr,3,6).mean(axis=1); f,p=signal.welch(z,fs=sr,nperseg=min(len(z),16384)); mask=(f>55)&(f<2200); chroma=np.zeros(12)
    midi=np.round(69+12*np.log2(f[mask]/440)).astype(int); np.add.at(chroma,midi%12,p[mask]); chroma/=max(chroma.sum(),1e-20)
    major=np.array([6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88]); minor=np.array([6.33,2.68,3.52,5.38,2.60,3.53,2.54,4.75,3.98,2.69,3.34,3.17]); names='C C# D D# E F F# G G# A A# B'.split(); scores=[]
    for typ,profile in [('major',major),('minor',minor)]:
        for k in range(12): scores.append((float(np.dot(chroma,np.roll(profile/profile.sum(),k))),names[k]+' '+typ))
    scores.sort(reverse=True); kc=float(np.clip((scores[0][0]-scores[1][0])*30,0,1)); key=scores[0][1] if kc>.12 else None
    length=max(1,int(4*sr/hop)); blocks=np.array([float(e.db(np.sqrt(np.mean(energy[i:i+length]**2)))) for i in range(0,n,length)]); med=float(np.median(blocks)); sections=[]
    for i,v in enumerate(blocks):
        label='higher energy' if v>med+2.5 else 'lower energy' if v<med-2.5 else 'steady energy'
        start=round(i*length*hop/sr,2); end=round(min(len(x)/sr,(i+1)*length*hop/sr),2)
        if sections and sections[-1]['label']==label: sections[-1]['endSeconds']=end
        else: sections.append({'startSeconds':start,'endSeconds':end,'label':label})
    return {'tempoBpm':bpm,'tempoConfidence':conf,'keyEstimate':key,'keyConfidence':kc,'sections':sections,'note':'Tempo/key are heuristic estimates; sections are energy regions, not semantic song structure.'}

def reference_analysis(x,sr):
    a=e.features(x,sr); m=dsp.analyze(x,sr); return {'bands':a['bands'],'activeRmsDb':a['activeRmsDb'],'correlation':a['correlation'],'sideMidRatio':m['side_mid_ratio'],'crestDb':a['crestDb'],'spreadDb':a['spreadDb']}


def bass_note_proxy(x,sr):
    z=sample_windows(x,sr,2,6); f,p=signal.welch(z,fs=sr,nperseg=min(len(z),16384),axis=0); p=p.mean(axis=1); idx=np.flatnonzero((f>=30)&(f<=180))
    if not len(idx) or p[idx].sum()<1e-18:return {'dominantLowFrequencyHz':None,'upperHarmonicEnergyProxy':None}
    k=idx[np.argmax(p[idx])]; hz=float(f[k]); band_sum=float(p[(f>=25)&(f<=1200)].sum()); harmonics=0.
    for h in range(2,7):
        center=hz*h; tol=max(3.,hz*.04); harmonics+=float(p[(f>=center-tol)&(f<=center+tol)].sum())
    return {'dominantLowFrequencyHz':hz,'upperHarmonicEnergyProxy':float(harmonics/max(band_sum,1e-24)),'note':'Spectral peak and harmonic-neighborhood energy; not a reliable bass note transcription.'}


def kick_proxy(x,sr):
    low=e.envelope(e.band(x,sr,35,125),sr,10)[::max(1,sr//100)]; step=max(1,sr//100); rate=sr/step
    if low.max()<1e-5:return {'eventCount':0,'confidence':0.}
    peaks,_=signal.find_peaks(low,height=max(np.percentile(low,80),low.max()*.12),prominence=max(low.max()*.05,1e-6),distance=max(1,int(rate*.08)))
    if not len(peaks):return {'eventCount':0,'confidence':0.}
    return {'eventCount':int(len(peaks)),'confidence':float(np.clip(np.median(low[peaks])/(np.mean(low)+1e-9)/8,0,1)),'note':'Low-frequency onset proxy; not isolated kick detection.'}


def section_vocal_ride(y,other,sr,sections):
    # Only a small positive correction where an active vocal loses relative level
    # against the arrangement. Do not flatten intended whole-song energy changes.
    if len(sections)<2:return y,[]
    rows=[]
    for section in sections:
        start=max(0,int(section['startSeconds']*sr)); end=min(len(y),int(section['endSeconds']*sr))
        if end-start<sr*2:continue
        v=perceptual_level(y[start:end],sr); o=perceptual_level(other[start:end],sr)
        if v<-60 or o<-60:continue
        rows.append((start,end,v-o,section['label']))
    if len(rows)<2:return y,[]
    anchor=float(np.median([r[2] for r in rows])); edits=[]; env=np.zeros(len(y),dtype=np.float32)
    for start,end,relative,label in rows:
        if label!='higher energy' or relative>=anchor-3:continue
        gain=float(np.clip((anchor-relative-3)*.25,0,.8))
        if gain<.15:continue
        n=min(sr//3,(end-start)//2); env[start:end]=gain
        if n:env[start:start+n]=np.linspace(0,gain,n);env[end-n:end]=np.linspace(gain,0,n)
        edits.append({'startSeconds':round(start/sr,2),'endSeconds':round(end/sr,2),'gainDb':gain})
    if not edits:return y,[]
    return y*e.amp(env[:,None]),edits


def reference_match(x,sr,reference,amount=.45):
    a=e.features(x,sr)['bands']; b=reference['bands']; y=x; logs=[]
    for k,f in [('bass',100),('mud',350),('mid',1000),('presence',3000),('high',7000)]:
        if f>=sr*.44 or min(a[k],b[k])<.002: continue
        g=float(np.clip(10*np.log10(b[k]/a[k])*amount,-1.8,1.8))
        if abs(g)<.2: continue
        y=e.apply(y,logs,'reference_eq',{'hz':f,'gainDb':g,'q':.8},lambda z:e.eq(z,sr,f,g,.8),'Bounded broad-band reference comparison; not exact sonic duplication')
    return y,logs

def mix_score(x,original,sr,desired):
    z=sample_windows(x,sr); o=sample_windows(original,sr); z=z*e.rms(o)/max(e.rms(z),1e-12)
    a=e.features(z,sr); b=e.features(o,sr); low=a['bands']['sub']+a['bands']['bass']; origlow=b['bands']['sub']+b['bands']['bass']
    # Objective is conservative preservation + a bounded reduction in excessive low dominance.
    goal=max(.48,origlow-.14+desired.get('bass',0)*.035) if origlow>.65 else origlow
    spectral=abs(low-goal)*5; dyn=max(0,b['spreadDb']-a['spreadDb']-3)*.16; phase=max(0,b['correlation']-a['correlation']-.12)*3
    crest=max(0,b['crestDb']-a['crestDb']-3)*.12; peak=max(0,a['peakDb']-b['peakDb']-1)*.12
    return float(spectral+dyn+phase+crest+peak),{'lowEnergy':low,'targetLowEnergy':goal,'spreadDb':a['spreadDb'],'crestDb':a['crestDb'],'phaseCorrelation':a['correlation'],'rmsMatchedPeakDb':a['peakDb'],'penalties':{'spectral':spectral,'dynamics':dyn,'phase':phase,'crest':crest,'peak':peak}}

def remix(original,stems,sr,strategy,settings):
    """Candidate 1 retains Preview 1 stem processing. Candidate 2 rebalances after DSP.
    Only modest alternative faders evaluated; no claims of perceptual optimization.
    """
    if settings.get('style')=='40-style':
        from .style_40 import process
        return process(original,stems,sr,settings)
    review=separation.assess(original,stems); requested=settings.get('stemGains') or {}; p,locks,notes=objectives(settings)
    if not review['remixEligible']:
        if settings.get('mode')=='pro' or studio.manual_settings(settings): raise ValueError('Manual stem editing requires reliable separation or supplied tracks')
        review.update(engineeringVersion=VERSION,effectiveStrategy='stereo',fallbackReason='Reconstruction error above 25% RMS',stemEngineering={}); return original.copy(),['Stereo fallback: separation reconstruction failed.'],review,{}
    if original.size>30_000_000:
        if settings.get('mode')=='pro' or studio.manual_settings(settings): raise ValueError('Manual stem editing exceeds memory bound; use a shorter recording')
        y,d,r=separation.remix(original,stems,sr,strategy,requested); r['effectiveStrategy']='legacy-memory-guard'; return y,d,r,{}
    if any(not math.isfinite(float(v)) or abs(float(v))>6 for v in requested.values()): raise ValueError('Invalid manual stem gain')
    identical=all(np.array_equal(stems[n],stems['vocals']) for n in separation.NAMES)
    if identical and not settings.get('_suppliedTracks') and settings.get('mode')!='pro' and not studio.manual_settings(settings):
        y,d,r=separation.remix(original,stems,sr,strategy,requested); r['effectiveStrategy']=strategy; return y,d,r,{}
    t=time.monotonic(); before_gains,policy=e.auto_gains(stems,sr); processed={}; details={}; measurements={}; timings={}; manual=studio.manual_settings(settings); explicit=settings.get('mode')=='pro' or bool(manual); solo=any(manual.get(k,{}).get('solo') for k in separation.NAMES)
    for name in separation.NAMES:
        start=time.monotonic(); x=stems[name]; controls=manual.get(name,{})
        if controls.get('bypassAuto'): y,logs,a=x.copy(),[],e.features(x,sr)
        else: y,logs,a,_=e.process_stem(name,x,sr,stems)
        guard_before=mix_guard.inspect(x,sr) if controls.get('bypassAuto') else None
        if not controls.get('bypassAuto'):
            y,guard_logs,guard_before=mix_guard.correct(name,y,sr); logs.extend(guard_logs)
        if p['dynamics']>.4:
            strength=1-.35*p['dynamics']; y=e.apply(y,logs,'dynamics_preservation_blend',{'intensity':strength},lambda z:x+(z-x)*strength,'Creative dynamics preference')
        if name=='drums' and p['drums']>.25:
            y=e.apply(y,logs,'drum_transient',{'amount':.10*p['drums']},lambda z:e.transient(z,sr,.10*p['drums']),'Requested drum impact')
        if name=='bass' and p['warmth']>.25:
            y=e.apply(y,logs,'bass_warmth',{'drive':1.7,'wet':.12*p['warmth']},lambda z:e.saturate(z,sr,1.7,.12*p['warmth']),'Requested harmonic character')
        if name=='vocals' and locks.get('harshness') and sr>12000:
            th=max(-65.,float(np.percentile(e.db(e.envelope(e.band(y,sr,4000,8500),sr)),80)))
            y=e.apply(y,logs,'director_harshness',{'loHz':4000,'hiHz':8500,'thresholdDb':th,'maxReductionDb':1.5},lambda z:e.dynamic_band(z,sr,4000,8500,th,2,1.5),'Requested reduced harshness')
        if name=='vocals' and settings.get('_musicalAnalysis'):
            z,edits=section_vocal_ride(y,stems['other'],sr,settings['_musicalAnalysis'].get('sections',[]))
            if edits: y=e.apply(y,logs,'section_vocal_ride',{'regions':edits},lambda _:z,'Bounded vocal audibility correction in high-energy regions')
        if controls:
            y,ml=studio.channel(y,sr,controls,stems['drums'] if name!='drums' else None);logs.extend(ml)
        if controls.get('mute') or (solo and not controls.get('solo')):
            y=e.apply(y,logs,'manual_mute',{'muted':True},lambda z:np.zeros_like(z),'Explicit mute/solo state')
        processed[name]=y.astype(np.float32); measurements[name]=dsp.analyze(x,sr); details[name]={'mixGuardBefore':guard_before,'mixGuardAfter':mix_guard.inspect(y,sr),'before':a,'processors':logs,'beforeFader':e.features(y,sr)}; timings[name]=round(time.monotonic()-start,3)
    dominance=mix_guard.dominance(processed,sr)
    if not explicit:
        for role,assessment in dominance.items():
            before_gains[role]=float(np.clip(before_gains[role]+assessment['suggestedTrimDb'],-3.5,2.5))
    levels={k:perceptual_level(v,sr) for k,v in processed.items()}; originals={k:perceptual_level(v,sr) for k,v in stems.items()}
    # Post-DSP alternative: compensate only modestly for processor-induced level changes.
    alt={k:float(np.clip(before_gains[k]+np.clip((originals[k]-levels[k])*.25,-.75,.75),-2.5,2.5)) for k in processed}
    mask=overlap(processed['vocals'],processed['other'],sr,1200,4500)
    if mask>.08 and levels['vocals']+alt['vocals']-levels['other']<-1.5:
        alt['vocals']=float(np.clip(alt['vocals']+.5,-2.5,2.5))
    offset={k:float(np.clip(float(requested.get(k,0))+1.5*p.get(k,0),-6,6)) for k in processed}
    blend=.5 if strategy=='hybrid' else 1.
    residual=10**(review['reconstructionErrorDb']/20)
    if strategy=='stems' and residual>.20 and not explicit: blend=.75
    base=sample_windows(original,sr); raw_excerpts={k:sample_windows(v,sr) for k,v in stems.items()}; proc_excerpts={k:sample_windows(v,sr) for k,v in processed.items()}
    def candidate(gains,strength,excerpts=False):
        raw=raw_excerpts if excerpts else stems; proc=proc_excerpts if excerpts else processed; source=base if excerpts else original
        y=source.copy() if strength<1 else sum(raw.values())
        for k in proc:
            g=float(np.clip(gains[k]+offset[k],-8,8)); y+=(proc[k]*10**(g/20)-raw[k])*strength
        return y
    baseline_score,baseline_metrics=mix_score(base,base,sr,p); scores=[]
    def evaluate(label,g,strength):
        score,metrics=mix_score(candidate(g,strength,True),base,sr,p)
        # Penalize loss of vocal prominence relative to instruments, in a mid-weighted proxy.
        vocal_before=originals['vocals']-originals['other']; vocal_after=levels['vocals']+g['vocals']+offset['vocals']-levels['other']-g['other']-offset['other']; loss=max(0,vocal_before-vocal_after-1.5)*strength
        score+=loss*.12; metrics['vocalRelativeDbFullStem']=vocal_after; metrics['vocalLossPenalty']=loss*.12
        safe=(metrics['phaseCorrelation']>=max(-.05,baseline_metrics['phaseCorrelation']-.20) and metrics['spreadDb']>=baseline_metrics['spreadDb']-6 and metrics['rmsMatchedPeakDb']<=baseline_metrics['rmsMatchedPeakDb']+4)
        scores.append({'name':label,'score':float(score),'metrics':metrics,'faders':g,'blend':strength,'passesGuard':bool(safe)})
    evaluate('initial',before_gains,blend); evaluate('post_dsp_balance',alt,blend)
    safe=[v for v in scores if v['passesGuard']]; selected=safe[0] if safe else None
    if len(safe)>1 and safe[1]['score']+.015<safe[0]['score']:selected=safe[1]
    if explicit:
        # A deliberate manual change may reduce level, stereo width or dynamics.
        # Do not quietly substitute unprocessed material for mute/solo or gain.
        selected=scores[0]; selected['manualOverride']=True
        if strategy=='stems': selected['blend']=1.
    if selected is None:
        evaluate('conservative_revision',alt,min(blend,.5)); safe=[v for v in scores if v['passesGuard']]
        if safe:
            best=min(safe,key=lambda v:v['score'])
            if selected is None or best['score']+.015<selected['score']:selected=best
    if selected is None:
        review.update(engineeringVersion=VERSION,effectiveStrategy='stereo',fallbackReason='All stem candidates exceeded technical guards',optimization={'selected':'original_fallback','candidates':scores,'baselineScore':baseline_score}); return original.copy(),['Stereo fallback: all candidate mixes failed bounded technical safeguards.'],review,{}
    gains=selected['faders']; blend=selected['blend']; result=candidate(gains,blend); decisions=[]; outputs={}
    for k in processed:
        g=float(np.clip(gains[k]+offset[k],-8,8)); final=processed[k]*10**(g/20); outputs[k]=final.astype(np.float32)
        details[k].update(after=e.features(final,sr),automaticGainDb=gains[k],manualGainDb=float(requested.get(k,0)),creativeGainDb=offset[k]-float(requested.get(k,0)),combinedGainDb=g,blend=blend)
        decisions.extend(f'{k}: {json.dumps(log,sort_keys=True)}' for log in details[k]['processors']); decisions.append(f'{k}: automatic {gains[k]:+.2f} dB, requested {float(requested.get(k,0)):+.2f} dB, combined {g:+.2f} dB; delta blend {blend:.2f}')
    review.update(engineeringVersion=VERSION,effectiveStrategy='stems' if blend==1 else 'hybrid',stemMeasurements=measurements,stemEngineering=details,balancePolicy=policy+'; bounded post-DSP alternative',objectivePreferences=p,directorActions=notes,optimization={'selected':selected['name'],'candidates':scores,'baselineScore':baseline_score,'note':'Full stem candidates take priority; proxies are not professional quality scores. Explicit manual controls are preserved and final export is peak-verified.'},crossStem={'vocalInstrumentOverlapBefore':overlap(stems['vocals'],stems['other'],sr,1200,4500),'vocalInstrumentOverlapAfter':overlap(outputs['vocals'],outputs['other'],sr,1200,4500),'kickBassOverlapBefore':overlap(stems['drums'],stems['bass'],sr,35,125),'kickBassOverlapAfter':overlap(outputs['drums'],outputs['bass'],sr,35,125)},balanceReview={'before':dominance,'after':mix_guard.dominance(outputs,sr),'automaticCorrectionEnabled':not explicit},bassAnalysis={'before':bass_note_proxy(stems['bass'],sr),'after':bass_note_proxy(outputs['bass'],sr),'kickProxy':kick_proxy(stems['drums'],sr)},stemProcessingSeconds=timings,remixSeconds=round(time.monotonic()-t,3))
    if blend<1:
        review['fallbackReason']='Explicit legacy hybrid request' if strategy=='hybrid' else ('High reconstruction residual' if residual>.20 else 'Full stem candidates failed technical guards')
        decisions.append(f'Residual-preserving blend {blend:.2f}; requested {strategy}.')
    decisions.append('V4.2 full-stem-first candidate selection: '+selected['name']+'; alternate retained only on proxy improvement.')
    return result,decisions,review,outputs

def master_settings(style,before,settings):
    p,locks,_=objectives(settings); crest=before['crest_db']; comp=(.25 if style in ('punchy','loud','aggressive','radio','club') else .12) if crest>12 else 0
    if style in ('dynamic','clean','streaming'): comp*=.35
    d={'auto_correct':True,'low_db':0.,'mid_db':0.,'high_db':0.,'width':1.,'compression':comp*(1-.7*max(0,p['dynamics'])),'style':style,'preferences':p}
    if style in ('warm','analog'): d.update(low_db=.8,high_db=-.5)
    if style=='clean': d.update(mid_db=-.4,high_db=.25)
    if style=='radio': d.update(mid_db=-.35,high_db=.35)
    if style=='club': d.update(low_db=.45)
    if style=='punchy': d['compression']*=.35;d['low_db']+=.2
    if style=='aggressive': d.update(mid_db=.25,high_db=.35)
    if style=='wide': d['width']=1.12
    d['width']=float(np.clip(d['width']+.08*p['width'] if style!='wide' else d['width'],.85,1.18)); d['high_db']-=.35*p['warmth']; d['low_db']+=.2*p['warmth']; d['compression']*=1+.35*max(0,-p['dynamics']); return d

def target_lufs(style,before,settings,reference=None):
    if settings.get('targetLufs') is not None: return float(settings['targetLufs'])
    _,locks,_=objectives(settings)
    if locks.get('keepLoudness') and before.get('integrated_lufs') is not None: return float(np.clip(before['integrated_lufs'],-24,-8))
    goals={'dynamic':-10.,'streaming':-9.,'radio':-9.,'club':-9.,'analog':-9.,'aggressive':-8.5,'loud':-8.5}
    if settings.get('mode')=='reference' and reference and reference.get('integratedLufs') is not None:
        blend=float(settings.get('referenceIntensity',.45))*float((settings.get('referenceControls') or {}).get('loudness',1)); base=-9.; return float(np.clip(base+(reference['integratedLufs']-base)*blend,-10,-8))
    return goals.get(style,-9.)


def loudness_result(target,after):
    """Assess the encoded file, never infer attainment from the requested target."""
    measured=after.get('integrated_lufs')
    finite=measured is not None and math.isfinite(measured)
    in_range=bool(finite and -10 <= measured <= -8)
    override=not -10 <= target <= -8
    if not finite:
        status='unmeasurable'; reason='No finite integrated loudness was measurable. Silence is not amplified to force a target.'
    elif override:
        status='explicit_override'; reason='An explicit loudness target or preserve-loudness instruction overrides the automatic range.'
    elif in_range:
        status='in_range'; reason='The exported master measures within the automatic loudness range.'
    else:
        status='safety_limited'; reason='The exported master is outside the automatic range. Bounded gain, peak limiting and export safety checks take priority; the target was not reached.'
    return {'policyVersion':'1','targetLufs':target,'minimumLufs':-10.,'maximumLufs':-8.,'measuredLufs':float(measured) if finite else None,'inRange':in_range,'status':status,'reason':reason}
