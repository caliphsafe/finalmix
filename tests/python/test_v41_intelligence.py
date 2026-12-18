"""Real sample-based V4.1 tests. GPU separation and storage are mocked only where explicit."""
import io, json, tempfile, unittest, shutil
from pathlib import Path
from unittest.mock import patch
import numpy as np
from audio_engine import intelligence as ai, engine_v4 as e, separation, dsp, cloud_pipeline as cp

class MemoryStorage:
    """Storage contract fixture; no network or real customer audio."""
    def __init__(self): self.files={}
    def head_object(self, Bucket,Key): return {'ContentLength':len(self.files[Key])}
    def download_file(self,bucket,key,path): Path(path).write_bytes(self.files[key])
    def upload_file(self,path,bucket,key,ExtraArgs=None): self.files[key]=Path(path).read_bytes()
    def put_object(self,Bucket,Key,Body,**kwargs): self.files[Key]=Body.encode() if isinstance(Body,str) else Body

class IntelligenceTests(unittest.TestCase):
    sr=16000
    def setUp(self):
        self.t=np.arange(self.sr*6)/self.sr
    def tone(self,f,a=.1):
        return (a*np.sin(2*np.pi*f*self.t))[:,None]*np.array([[1.,.97]])
    def stems(self):
        t=self.t; voice=self.tone(280,.05)+self.tone(2000,.018); voice*=np.where(np.mod(t,1.7)<.9,1,.15)[:,None]
        drums=self.tone(80,.24)*np.exp(-np.mod(t,.5)*24)[:,None]+self.tone(6000,.02)*np.exp(-np.mod(t,.25)*70)[:,None]
        bass=self.tone(55,.18)*np.where(t<3,.8,1)[:,None]; other=self.tone(350,.06)+self.tone(2200,.03)
        return dict(vocals=voice,drums=drums,bass=bass,other=other)
    def test_actual_remix_and_candidate_comparison(self):
        stems=self.stems(); x=sum(stems.values()); y,decisions,r,outputs=ai.remix(x,stems,self.sr,'stems',{'mode':'auto','style':'balanced'})
        self.assertEqual(y.shape,x.shape); self.assertTrue(np.isfinite(y).all()); self.assertTrue(r['remixEligible']); self.assertEqual(r['engineeringVersion'],ai.VERSION)
        self.assertGreaterEqual(len(r['optimization']['candidates']),2); self.assertIn(r['optimization']['selected'],[v['name'] for v in r['optimization']['candidates'] if v['passesGuard']]); self.assertEqual(set(outputs),set(stems)); self.assertGreater(np.max(np.abs(y-x)),.001)
        self.assertIn('bassAnalysis',r); self.assertIn('stemProcessingSeconds',r); self.assertTrue(any('requested' in d for d in decisions)); json.dumps(r,allow_nan=False)
        for k in outputs:self.assertEqual(outputs[k].shape,stems[k].shape)
    def test_stem_reconstruction_guard(self):
        s=self.stems();x=sum(s.values()); y,_,r,outputs=ai.remix(x,{k:v*.01 for k,v in s.items()},self.sr,'stems',{})
        np.testing.assert_array_equal(y,x); self.assertEqual(r['effectiveStrategy'],'stereo');self.assertFalse(outputs)
    def test_director_and_genre_objectives(self):
        p,l,actions=ai.objectives({'mode':'director','direction':'Bring the vocals forward, make the bass warmer and give the drums more punch without making the song any louder.'})
        self.assertEqual(p['vocals'],1);self.assertEqual(p['warmth'],1);self.assertEqual(p['drums'],1);self.assertTrue(l['keepLoudness']);self.assertGreaterEqual(len(actions),4)
        self.assertGreater(ai.objectives({'mode':'genre','genre':'Trap'})[0]['bass'],0)
        with self.assertRaises(ValueError):ai.director('Replace my guitar with a trumpet')
    def test_director_real_gain_changes(self):
        s=self.stems();x=sum(s.values());settings={'mode':'director','direction':'bring the vocals forward','style':'balanced'}
        _,_,r,outputs=ai.remix(x,s,self.sr,'stems',settings)
        self.assertEqual(r['objectivePreferences']['vocals'],1);self.assertGreater(r['stemEngineering']['vocals']['creativeGainDb'],1); self.assertEqual(set(outputs),set(s))
    def test_reference_matching_uses_real_audio(self):
        x=self.tone(100,.16)+self.tone(1000,.03)+self.tone(3300,.04);ref=self.tone(100,.06)+self.tone(1000,.15)+self.tone(3300,.08)
        r=ai.reference_analysis(ref,self.sr); y,logs=ai.reference_match(x,self.sr,r,.8);self.assertTrue(logs);self.assertFalse(np.array_equal(x,y));self.assertLess(abs(e.features(y,self.sr)['bands']['bass']-r['bands']['bass']),abs(e.features(x,self.sr)['bands']['bass']-r['bands']['bass']))
        z,none=ai.reference_match(x,self.sr,r,0);np.testing.assert_array_equal(z,x);self.assertFalse(none)
    def test_style_profiles_are_real_and_bounded(self):
        x=self.tone(100,.15)+self.tone(1000,.1);before=dsp.analyze(x,self.sr);before['integrated_lufs']=-14
        self.assertEqual(len(ai.STYLES),13);self.assertLess(ai.target_lufs('dynamic',before,{}),ai.target_lufs('loud',before,{}));self.assertGreater(ai.master_settings('wide',before,{})['width'],1)
        settings=ai.master_settings('analog',before,{'style':'analog'});y,logs=dsp.mix(x,self.sr,settings,before);self.assertTrue(any('analog_harmonics' in v for v in logs));self.assertFalse(np.array_equal(y,x))
    def test_tempo_key_energy_and_waveform_are_serializable(self):
        x=self.tone(440,.08)*(1+np.exp(-np.mod(self.t,.5)*30))[:,None];a=ai.musical_analysis(x,self.sr);json.dumps(a,allow_nan=False);self.assertIn('sections',a);self.assertTrue(a['sections']);p=cp.waveform(x);self.assertEqual(len(p),800);self.assertAlmostEqual(max(p),min(1,float(np.max(np.abs(x)))),places=4)
    def test_cache_validates_content_and_reconstruction(self):
        storage=MemoryStorage();s=self.stems();x=sum(s.values());key='users/owner/assets/12345678-1234-1234-1234-123456789abc/source.wav'
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);src=root/'src.wav';dsp.write_float(src,x,self.sr);first,_,cache=cp.read_cached_stems(storage,'test',key,src,x,self.sr,root);self.assertIsNone(first);self.assertTrue(cp.cache_stems(storage,'test',cache,s,root));again,r,_=cp.read_cached_stems(storage,'test',key,src,x,self.sr,root);self.assertTrue(r['cacheHit']);self.assertLess(np.max(np.abs(again['bass']-s['bass'])),1e-7)
            src.write_bytes(src.read_bytes()+b'x');miss,_,new_key=cp.read_cached_stems(storage,'test',key,src,x,self.sr,root);self.assertIsNone(miss);self.assertNotEqual(cache,new_key)
    def test_pipeline_actual_wav_report_and_cache_reuse(self):
        storage=MemoryStorage();s=self.stems();x=sum(s.values());source='users/owner/assets/12345678-1234-1234-1234-123456789abc/source.wav';reference='users/owner/assets/12345678-1234-1234-1234-123456789abd/source.wav'
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'src.wav';dsp.write_float(p,x,self.sr);storage.files[source]=p.read_bytes();dsp.write_float(p,self.tone(440,.1)+self.tone(90,.06),self.sr);storage.files[reference]=p.read_bytes();events=[]
            def progress(*args,**kwargs):events.append((args,kwargs))
            def separate(decoded,sr):
                self.assertEqual(sr,self.sr);r=separation.assess(decoded,s);r.update(model='fixture',inferenceSeconds=0.0);return s,r
            settings={'mode':'auto','strategy':'stems','style':'balanced','outputBitDepth':'24','outputSampleRate':'source','truePeakCeiling':-1.0}
            with patch.object(separation,'separate',side_effect=separate) as mock:
                cp.run({'jobId':'first','sourceObjectKey':source,'settings':settings},storage,'test',progress)
                cp.run({'jobId':'second','sourceObjectKey':source,'referenceObjectKeys':[reference],'settings':{**settings,'mode':'reference','style':'reference','referenceIntensity':.5}},storage,'test',progress)
                self.assertEqual(mock.call_count,1)
            for job in ('first','second'):
                prefix=f'users/owner/jobs/{job}';r=json.loads(storage.files[f'{prefix}/report.json']);self.assertEqual(r['version'],ai.VERSION);self.assertTrue(r['quality']['truePeakPass']);self.assertEqual(r['after']['clipped_samples'],0);self.assertLessEqual(r['after']['true_peak_db'],-1);self.assertEqual(len(r['waveforms']['master']),800);self.assertIn(f'{prefix}/processed_vocals.wav',storage.files);out=Path(folder)/'master.wav';out.write_bytes(storage.files[f'{prefix}/master.wav']);self.assertEqual(dsp.probe(out)['bits'],24)
            r=json.loads(storage.files['users/owner/jobs/second/report.json']);self.assertTrue(r['separation']['cacheHit']);self.assertIsNotNone(r['referenceAnalysis']);self.assertTrue(any('Reference:' in d for d in r['decisions']));self.assertEqual(events[-1][0][1],'completed')

if __name__=='__main__':unittest.main()
