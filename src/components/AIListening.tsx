'use client';
import {useEffect,useRef,useState} from 'react';
import {requestJson} from '@/lib/browser-request';
import type {JobManifest} from '@/lib/cloud-types';
import type {ListeningFocus,ListeningExcerpt} from '@/lib/ai-listening';
import {clock} from '@/lib/waveform';

type Result={answer:string;excerpts:ListeningExcerpt[];model:string};
export default function AIListening({job,enabled}:{job:JobManifest;enabled:boolean}){
  const[focus,setFocus]=useState<ListeningFocus>('mix');
  const[question,setQuestion]=useState('');
  const[consent,setConsent]=useState(false);
  const[busy,setBusy]=useState(false);
  const[result,setResult]=useState<Result|null>(null);
  const[error,setError]=useState('');
  const controller=useRef<AbortController|null>(null);
  useEffect(()=>()=>controller.current?.abort(),[]);
  async function review(){
    if(!enabled||busy||!consent||focus==='question'&&!question.trim())return;
    setBusy(true);setResult(null);setError('');
    const ac=new AbortController();controller.current=ac;
    try{
      const data=await requestJson<Result>(`/api/jobs/${job.id}/listening`,{method:'POST',body:JSON.stringify({focus,question,consent:true}),signal:ac.signal},{timeoutMs:170_000});
      if(!ac.signal.aborted)setResult(data);
    }catch(e){if(!ac.signal.aborted)setError((e as Error).message);}
    finally{if(!ac.signal.aborted)setBusy(false);}
  }
  const matched=Boolean(job.outputAssets?.original_match&&job.outputAssets.master_match);
  const reference=Boolean(job.referenceAssetIds?.length);
  return <section id="ai-listening" className="panel fm-ai-listening" aria-label="AI listening">
    <h2>AI listening</h2>
    {!enabled?<p className="help">Connect the server-side OpenAI API key to enable listening feedback. The measured engineering report is available without it.</p>:<>
      <form className="fm-ai-form" onSubmit={e=>{e.preventDefault();void review();}}>
        <label>Review<select value={focus} disabled={busy} onChange={e=>{setFocus(e.target.value as ListeningFocus);setResult(null);setError('');}}>
          <option value="mix">Mix and mastering</option><option value="vocals">Vocal performance</option><option value="production">Production and arrangement</option>
          {matched&&<option value="compare">Original vs master (level-matched)</option>}{reference&&<option value="reference">Authorized WAV reference vs master</option>}<option value="question">Ask the engineer</option>
        </select></label>
        <label>{focus==='question'?'Question':'Additional question (optional)'}<textarea rows={3} maxLength={600} disabled={busy} required={focus==='question'} value={question} onChange={e=>setQuestion(e.target.value)} placeholder="What should I adjust before releasing this recording?"/></label>
        <p className="help">AI listens to up to three short excerpts per recording and uses available measurements. Timestamped observations are approximate and changes are suggestions only.</p>
        <label className="fm-ai-consent"><input type="checkbox" disabled={busy} checked={consent} onChange={e=>setConsent(e.target.checked)}/>Send selected audio excerpts to OpenAI for this review. API usage may incur charges.</label>
        <button className="primary" type="submit" disabled={busy||!consent||focus==='question'&&!question.trim()}>{busy?'Listening…':'Analyze audio'}</button>
      </form>
      {busy&&<p role="status" className="help">Reviewing the recording. This may take up to two minutes.</p>}
      {error&&<p role="alert" className="gate-error">{error}</p>}
      {result&&<div className="fm-ai-result" aria-live="polite"><h3>Listening feedback</h3><p className="fm-ai-answer">{result.answer}</p><h3>Audio reviewed</h3><ul>{result.excerpts.map((item,i)=><li key={i}><span>{item.label}: {clock(item.startSeconds)} to {clock(item.endSeconds)}</span></li>)}</ul></div>}
    </>}
  </section>;
}
