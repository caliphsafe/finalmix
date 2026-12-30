'use client';
import {useEffect,useRef} from 'react';
import {Trash2} from './StudioIcons';
import type {JobManifest} from '@/lib/cloud-types';
export default function DeleteVersionDialog({job,name,busy,error,onCancel,onConfirm}:{job:JobManifest;name:string;busy:boolean;error:string;onCancel:()=>void;onConfirm:()=>void}){
 const ref=useRef<HTMLDialogElement>(null);useEffect(()=>{const d=ref.current;d?.showModal();return()=>d?.close();},[]);
 return <dialog ref={ref} className="v42-delete-dialog" aria-labelledby="delete-title" onCancel={e=>{e.preventDefault();if(!busy)onCancel();}}><Trash2 size={25}/><h2 id="delete-title">Permanently delete version?</h2><p><strong>{name}</strong><br/>{String(job.settings.mode??'')} / {String(job.settings.style??'')}<br/>{new Date(job.createdAt).toLocaleString()} · {job.id.slice(0,8)}</p><p>This removes the mix, master, version-specific stems, comparison audio and engineering report. Shared sources and caches remain available until the existing expiry. This action cannot be undone.</p>{error&&<p role="alert">{error}</p>}<div className="v42-dialog-actions"><button className="secondary" autoFocus disabled={busy} onClick={onCancel}>Cancel</button><button className="v42-danger" disabled={busy} onClick={onConfirm}>{busy?'Deleting…':job.deletionPending?'Retry deletion':'Delete version'}</button></div></dialog>;
}
