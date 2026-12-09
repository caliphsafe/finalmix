import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
import numpy as np
from audio_engine import studio,intelligence as ai,dsp,cloud_pipeline as cp,separation
import test_v41_intelligence as fixture

class StudioTests(unittest.TestCase):
    sr=16000
    def tone(self,f,seconds=6,a=.1):
        t=np.arange(round(self.sr*seconds))/self.sr;return np.repeat((a*np.sin(2*np.pi*f*t))[:,None],2,axis=1)
    def test_manual_fader_pan_and_automation(self):
        x=self.tone(440);y,logs=studio.channel(x,self.sr,{'gainDb':-6,'pan':1,'automation':[{'startSeconds':1,'endSeconds':2,'gainDb':-6}]})
        self.assertLess(np.max(np.abs(y[:,0])),1e-12);self.assertAlmostEqual(np.max(np.abs(y[:self.sr,1])),.1*10**(-6/20),places=6);self.assertLess(np.max(np.abs(y[int(1.2*self.sr):int(1.8*self.sr),1])),.026)
        self.assertTrue(any(l['processor']=='manual_automation' for l in logs))
    def test_numeric_director_does_not_double_apply_gain(self):
        s={'mode':'director','direction':'reduce bass by 2 dB and cut vocals at 300 Hz by 2 dB'};p,_,notes=ai.objectives(s);self.assertEqual(p['bass'],0);self.assertEqual(studio.manual_settings(s)['bass']['gainDb'],-2);self.assertEqual(studio.manual_settings(s)['vocals']['eq'][0]['hz'],300);self.assertEqual(len(notes),2)
    def test_stems_preferred_when_safe(self):
        test=fixture.IntelligenceTests();test.setUp();stems=test.stems();x=sum(stems.values());_,_,r,_=ai.remix(x,stems,self.sr,'stems',{'mode':'auto'});self.assertEqual(r['effectiveStrategy'],'stems');self.assertFalse(any(c['name']=='conservative_revision' for c in r['optimization']['candidates']))
    def test_manual_mute_is_not_blended_back(self):
        test=fixture.IntelligenceTests();test.setUp();stems=test.stems();x=sum(stems.values());y,_,r,out=ai.remix(x,stems,self.sr,'stems',{'mode':'pro','channels':{'vocals':{'mute':True}}});self.assertEqual(r['effectiveStrategy'],'stems');self.assertEqual(np.max(np.abs(out['vocals'])),0);np.testing.assert_allclose(y,sum(out.values()),atol=2e-7)
    def test_supplied_track_render_with_offsets_and_real_wav(self):
        store=fixture.MemoryStorage();source='users/owner/assets/11111111-1111-4111-8111-111111111111/source.wav';beat='users/owner/assets/22222222-2222-4222-8222-222222222222/source.wav'
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/'x.wav';dsp.write_float(f,self.tone(440),self.sr);store.files[source]=f.read_bytes();dsp.write_float(f,self.tone(100,5),self.sr);store.files[beat]=f.read_bytes();events=[]
            tracks=[{'assetId':'11111111-1111-4111-8111-111111111111','objectKey':source,'name':'vocal','role':'vocals','offsetSeconds':0,'controls':{'gainDb':-3}},{'assetId':'22222222-2222-4222-8222-222222222222','objectKey':beat,'name':'beat','role':'other','offsetSeconds':1}]
            with patch.object(separation,'separate',side_effect=AssertionError('GPU must not run for supplied tracks')):
                cp.run({'jobId':'studio','sourceObjectKey':source,'trackObjects':tracks,'settings':{'mode':'pro','style':'balanced','strategy':'stems','channels':{'master':{'gainDb':-1}}}},store,'test',lambda *a,**k:events.append((a,k)))
            prefix='users/owner/jobs/studio/';r=json.loads(store.files[prefix+'report.json']);self.assertEqual(r['execution']['worker'],'cpu');self.assertEqual(r['separation']['model'],'supplied tracks');self.assertTrue(r['quality']['truePeakPass']);self.assertEqual(events[-1][0][1],'completed');self.assertIn(prefix+'original.wav',store.files);self.assertEqual(len(r['separation']['tracks']),2);self.assertIn(prefix+'processed_track_'+tracks[0]['assetId']+'.wav',store.files)
if __name__=='__main__':unittest.main()
