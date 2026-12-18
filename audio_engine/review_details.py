"""Level-independent time-local diagnostics. Heuristics, not a trained finish detector."""
import numpy as np
from scipy import signal
from . import dsp


def detail(x,sr):
    hop=max(1,3*sr); windows=[];clipped_runs=0;longest_run=0
    for ch in x.T:
        hit=np.abs(ch)>=.999
        edge=np.diff(np.r_[False,hit,False].astype(np.int8));starts=np.flatnonzero(edge==1);ends=np.flatnonzero(edge==-1)
        runs=ends-starts
        clipped_runs+=int(np.sum(runs>=3));longest_run=max(longest_run,int(runs.max()) if len(runs) else 0)
    full_rms=float(np.sqrt(np.mean(x*x)));total_active=0.;bright=0.;mud=0.;phase_bad=0.;dense=0.
    for start in range(0,len(x),hop):
        z=x[start:start+hop];rms=float(np.sqrt(np.mean(z*z)));duration=len(z)/sr
        if rms<max(1e-5,full_rms*.1):continue
        total_active+=duration
        f,p=signal.welch(z,fs=sr,nperseg=min(2048,len(z)),axis=0);p=p.mean(axis=1);total=max(float(p.sum()),1e-30)
        upper=float(p[(f>=2500)&(f<8500)].sum()/total);lowmid=float(p[(f>=250)&(f<500)].sum()/total)
        corr=1.
        if z.shape[1]==2:
            corr=float(np.sum(z[:,0]*z[:,1])/max(np.sqrt(np.sum(z[:,0]**2)*np.sum(z[:,1]**2)),1e-20))
        crest=dsp.db(np.max(np.abs(z)))-dsp.db(rms);flags=[]
        if upper>.45:bright+=duration;flags.append('high-band dominance')
        if lowmid>.38:mud+=duration;flags.append('low-mid concentration')
        if corr<-.15:phase_bad+=duration;flags.append('negative stereo correlation')
        if crest<4.:dense+=duration;flags.append('very dense dynamics')
        windows.append({'startSeconds':round(start/sr,2),'endSeconds':round((start+len(z))/sr,2),'rmsDb':round(dsp.db(rms),2),'crestDb':round(crest,2),'phaseCorrelation':round(corr,3),'highBandShare':round(upper,4),'lowMidShare':round(lowmid,4),'flags':flags})
    return {'windowSeconds':3,'activeSeconds':round(total_active,2),'brightFraction':bright/max(total_active,1e-20),'mudFraction':mud/max(total_active,1e-20),'negativePhaseFraction':phase_bad/max(total_active,1e-20),'denseFraction':dense/max(total_active,1e-20),'fullScaleRuns':clipped_runs,'longestFullScaleRunSamples':longest_run,'dcOffsetDb':dsp.db(np.max(np.abs(x.mean(axis=0)))),'windows':windows,'note':'Window RMS is not short-term LUFS. Spectral concentrations and full-scale runs are indicators, not proof of audible damage or isolated vocal problems.'}
