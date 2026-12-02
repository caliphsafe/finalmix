'use client';
import { useEffect, useRef, useState } from 'react';
import { Download, Play, Pause, SlidersHorizontal, RefreshCw } from 'lucide-react';
import type { JobManifest, ProjectManifest } from '@/lib/cloud-types';
import { requestJson } from '@/lib/browser-request';
import { clock, waveformPeaks } from '@/lib/waveform';

type Side = 'original' | 'master';
export default function ListenWorkspace({ job, project, jobs, onVersion, onEdit, onNew }: {
  job: JobManifest; project: ProjectManifest | null; jobs: JobManifest[];
  onVersion: (job: JobManifest) => Promise<void>; onEdit: () => void; onNew: () => void;
}) {
  const matchedAvailable = Boolean(job.outputAssets?.original_match && job.outputAssets?.master_match);
  const [matched, setMatched] = useState(matchedAvailable);
  const [side, setSide] = useState<Side>('master');
  const [url, setUrl] = useState('');
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [loop, setLoop] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [peaks, setPeaks] = useState<Partial<Record<Side, number[]>>>({});
  const [waveError, setWaveError] = useState('');
  const [retry, setRetry] = useState(0);
  const audio = useRef<HTMLAudioElement>(null);
  const position = useRef(0);
  const resume = useRef(false);
  const serial = useRef(0);
  const versions = jobs.filter(j => j.projectId === job.projectId && j.state === 'completed');
  const downloads = ['master', 'mix', 'original', 'vocals', 'drums', 'bass', 'other', 'report'].filter(k => k === 'original' || job.outputAssets?.[k as keyof typeof job.outputAssets]);

  useEffect(() => {
    const controller = new AbortController();
    let context: AudioContext | undefined;
    async function draw() {
      setWaveError(''); setPeaks({});
      try {
        context = new AudioContext();
        // Decode one file at a time, retaining only a small amplitude envelope.
        for (const kind of ['original', 'master'] as Side[]) {
          const signed = await requestJson<{url:string}>(`/api/jobs/${job.id}/audio?kind=${kind}`, {signal:controller.signal});
          const response = await fetch(signed.url, {signal:controller.signal});
          if (!response.ok) throw new Error('Waveform download failed');
          const buffer = await context.decodeAudioData(await response.arrayBuffer());
          if (controller.signal.aborted) return;
          const values = waveformPeaks(Array.from({length:buffer.numberOfChannels}, (_, i) => buffer.getChannelData(i)));
          setPeaks(current => ({...current, [kind]:values}));
          setDuration(buffer.duration);
        }
      } catch {
        if (!controller.signal.aborted) setWaveError('Waveform preview could not load on this device. Playback and downloads are still available.');
      } finally { if (context && context.state !== 'closed') void context.close(); }
    }
    void draw();
    return () => {controller.abort(); if (context && context.state !== 'closed') void context.close();};
  }, [job.id, retry]);

  useEffect(() => {
    const request = ++serial.current;
    const controller = new AbortController();
    setLoading(true); setError('');
    requestJson<{url:string}>(`/api/jobs/${job.id}/audio?kind=${side}${matched ? '_match' : ''}`, {signal:controller.signal})
      .then(result => {if (request === serial.current) setUrl(result.url);})
      .catch(() => {if (!controller.signal.aborted) {setLoading(false); setError('Audio could not load. Refresh playback to request a new private link.');}});
    return () => controller.abort();
  }, [job.id, side, matched, retry]);

  function remember() {
    position.current = audio.current?.currentTime ?? time;
    resume.current = Boolean(audio.current && !audio.current.paused);
    audio.current?.pause();
  }
  function seek(value: number) {
    position.current = value; setTime(value);
    if (audio.current && audio.current.readyState >= 1) audio.current.currentTime = value;
  }
  async function toggle() {
    if (!audio.current) return;
    if (audio.current.paused) {
      try {await audio.current.play();} catch {setError('Playback could not start. Refresh playback and try again.');}
    } else audio.current.pause();
  }
  const metric = (value: unknown) => typeof value === 'number' ? value.toFixed(2) : 'Unavailable';
  return <section className="listen-workspace" aria-label="Listen, compare and download">
    <div className="listen-heading"><div><span className="eyebrow">YOUR FINISHED RECORD</span><h1>{project?.name || 'Your master'}</h1><p>Listen closely. Compare fairly. Keep your favorite.</p></div><button className="secondary" onClick={onEdit}><SlidersHorizontal size={18}/>Make another version</button></div>
    <div className="listen-version"><span className="render-badge">MASTER READY</span><label>Version<select value={job.id} onChange={e => {const next = versions.find(v => v.id === e.target.value); if(next) void onVersion(next);}}>{versions.map(v => <option key={v.id} value={v.id}>{String(v.settings.strategy)} / {String(v.settings.style)} · {new Date(v.createdAt).toLocaleString()}</option>)}</select></label></div>
    <section className="listening-deck" aria-label="Audio comparison player">
      <div className="comparison-controls"><div className="listen-tabs" role="group" aria-label="Audition version">{(['original','master'] as Side[]).map(kind => <button key={kind} aria-pressed={side === kind} onClick={() => {if(kind !== side) {remember(); setSide(kind);}}}><span>{kind === 'original' ? 'A' : 'B'}</span>{kind === 'original' ? 'Original' : 'Master'}</button>)}</div><label className="match-toggle"><input type="checkbox" checked={matched} disabled={!matchedAvailable} onChange={e => {remember(); setMatched(e.target.checked);}}/>Match listening volume</label></div>
      <p className="compare-explanation">{matched ? 'Both previews play at the same measured loudness. Compare tone, clarity and punch.' : 'Original and master play at their actual levels. Hear the full loudness difference.'} Downloads always keep their full level.</p>
      <div className="wave-stack">{(['original','master'] as Side[]).map(kind => <div className={`wave-lane ${side === kind ? 'is-auditioning' : ''}`} key={kind}><div className="wave-caption"><strong>{kind === 'original' ? 'Original recording' : 'Finished master'}</strong><span>{metric(kind === 'original' ? job.metrics?.originalLufs : job.metrics?.integratedLufs)} LUFS</span></div>{peaks[kind] ? <svg viewBox="0 0 800 110" preserveAspectRatio="none" role="img" aria-label={`${kind} amplitude waveform`}><line x1="0" y1="55" x2="800" y2="55" className="wave-axis"/>{peaks[kind]!.map((p,i,all) => <line key={i} x1={i*800/all.length} x2={i*800/all.length} y1={55-p*50} y2={55+p*50} className={duration && i/all.length <= time/duration ? 'wave-played' : 'wave-unplayed'}/>)}<line x1={duration ? time/duration*800 : 0} x2={duration ? time/duration*800 : 0} y1="0" y2="110" className="wave-playhead"/></svg> : <div className="wave-loading">{waveError ? 'Waveform unavailable' : 'Reading the actual audio waveform…'}</div>}</div>)}</div>
      <p className="wave-note">Waveforms show original file levels on the same amplitude scale, even when listening volume is matched.</p>
      <div className="listen-transport"><button className="listen-play" onClick={toggle} disabled={loading || !url} aria-label={playing ? 'Pause playback' : 'Play playback'}>{playing ? <Pause/> : <Play/>}</button><span className="listen-time">{clock(time)} / {clock(duration)}</span><input aria-label="Seek playback" type="range" min="0" max={duration || 1} step="0.1" value={Math.min(time,duration || 1)} onChange={e=>seek(Number(e.target.value))}/><label><input type="checkbox" checked={loop} onChange={e=>setLoop(e.target.checked)}/>Loop song</label></div>
      <audio ref={audio} src={url || undefined} preload="metadata" loop={loop} onLoadedMetadata={() => {setLoading(false); if(audio.current) {setDuration(audio.current.duration); audio.current.currentTime = Math.min(position.current, audio.current.duration); if(resume.current) void audio.current.play().catch(()=>setError('Press play to continue.'));}}} onTimeUpdate={()=>setTime(audio.current?.currentTime || 0)} onPlay={()=>setPlaying(true)} onPause={()=>setPlaying(false)} onEnded={()=>{setPlaying(false);resume.current=false;}} onError={()=>{setLoading(false);setError('The private audio link could not load. Refresh playback to try again.');}}/>
      {loading && <p role="status">Loading private audio…</p>}{error && <p role="alert">{error}</p>}{waveError && <p role="status">{waveError}</p>}
      <button className="listen-refresh" onClick={()=>{remember();setRetry(v=>v+1);}}><RefreshCw size={15}/>Refresh playback and waveforms</button>
    </section>
    <section className="listen-downloads" aria-label="Download audio"><span className="eyebrow">TAKE YOUR SOUND WITH YOU</span><h2>Download your files</h2><p>Full mastering level. 24-bit WAV at the source sample rate.</p><div className="download-grid">{downloads.map(kind => <a key={kind} className={kind === 'master' ? 'primary' : 'secondary'} href={`/api/jobs/${job.id}/audio?kind=${kind}&download=1&redirect=1`}><Download size={18}/>{kind === 'master' ? 'Download 24-bit master' : kind === 'mix' ? 'Unmastered mix' : kind === 'report' ? 'Analysis report' : kind === 'original' ? 'Original recording' : `Estimated ${kind} stem`}</a>)}</div><p className="retention-note">{project?.expiresAt ? `Available until ${new Date(project.expiresAt).toLocaleString()}.` : 'Available for 24 hours after the first completed mix.'} Download every version you want to keep.</p><button className="secondary" onClick={onNew}>Start a new recording</button></section>
  </section>;
}
