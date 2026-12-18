'use client';
import {Upload,AudioLines,Headphones,Check} from './StudioIcons';
export function WorkflowSteps({stage,onUpload,onListen,uploadEnabled,listenEnabled}:{stage:'setup'|'processing'|'listen';onUpload:()=>void;onListen:()=>void;uploadEnabled:boolean;listenEnabled:boolean}){
 const current=stage==='setup'?0:stage==='processing'?1:2;
 const steps=[{label:'Upload',note:'Source & direction',Icon:Upload,action:onUpload,enabled:uploadEnabled},{label:'Processing',note:'Cloud engineering',Icon:AudioLines,action:undefined,enabled:false},{label:'Listen & compare',note:'Review & export',Icon:Headphones,action:onListen,enabled:listenEnabled}];
 return <nav className="fm-steps" aria-label="Studio workflow"><ol>{steps.map(({label,note,Icon,action,enabled},i)=><li key={label} className={i===current?'current':i<current?'complete':''}><button type="button" aria-current={i===current?'step':undefined} disabled={!enabled||i===current} onClick={action}><span className="fm-step-icon">{i<current?<Check size={17}/>:<Icon size={17}/>}</span><span><strong>{label}</strong><small>{note}</small></span></button></li>)}</ol></nav>;
}
