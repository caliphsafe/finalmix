export type RecordData=Record<string,unknown>;
export function obj(v:unknown):RecordData{return v&&typeof v==='object'&&!Array.isArray(v)?v as RecordData:{};}
export function arr(v:unknown):unknown[]{return Array.isArray(v)?v:[];}
export function num(v:unknown):number|null{return typeof v==='number'&&Number.isFinite(v)?v:null;}
export function fmt(v:unknown,digits=2,unit=''){const n=num(v);return n===null?'Unavailable':`${n.toFixed(digits)}${unit?' '+unit:''}`;}
export function words(v:unknown){return typeof v==='string'?v.replaceAll('_',' ').replace(/^./,s=>s.toUpperCase()):'Unavailable';}
export function reportVersion(r:RecordData){const s=obj(r.separation);if(typeof r.version==='string'&&!r.version.startsWith('v3-adaptive'))return r.version;if(typeof s.engineeringVersion==='string')return s.engineeringVersion;const marker=arr(r.decisions).find(x=>typeof x==='string'&&x.startsWith('Engine v4'));return typeof marker==='string'?marker.split(';')[0].replace('Engine ',''):String(r.version??'Unknown engine');}
export function waveformFromReport(report:RecordData|undefined,kind:string):number[]|undefined{const raw=arr(obj(report?.waveforms)[kind]);if(!raw.length||raw.length>2000||raw.some(x=>num(x)===null))return undefined;return raw.map(v=>Math.max(0,Math.min(1,v as number)));}
export function decisionData(v:unknown):{label:string;data:RecordData}|null{if(typeof v!=='string')return null;const idx=v.indexOf('{');if(idx<0)return null;try{const data=obj(JSON.parse(v.slice(idx)));return {label:v.slice(0,idx).replace(/[: ]+$/,''),data};}catch{return null;}}
export function matchGain(lufs:number|null,target:number|null){if(lufs===null||target===null)return 1;return Math.min(1,Math.max(0,10**((target-lufs)/20)));}
