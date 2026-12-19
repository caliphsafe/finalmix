import {z} from 'zod';
import {genres,styles,createJobSchema} from './validation';
import type {FolderReport,ReviewRow} from './folder-review';
import type {ChannelMap} from './studio-controls';
export const planOptionsSchema=z.object({
 genre:z.enum(genres).nullable().default(null),character:z.enum(styles.filter(s=>s!=='reference') as [string,...string[]]).nullable().default(null),direction:z.string().trim().max(600).default(''),
 anchorAssetId:z.string().uuid().nullable().default(null),loudness:z.enum(['delivery','reference']).default('delivery'),targetLufs:z.number().min(-24).max(-8).default(-9),intensity:z.number().min(0).max(1).default(.25),
 tracks:z.record(z.string().uuid(),z.object({genre:z.enum(genres).nullable().optional(),style:z.enum(styles.filter(s=>s!=='reference') as [string,...string[]]).optional(),direction:z.string().trim().max(600).optional(),action:z.enum(['keep','master','mix','pro']).optional(),confirmedFinished:z.boolean().optional()})).default({})
});
export type PlanOptions=z.infer<typeof planOptionsSchema>;
export type SongPlan={action:'keep'|'master'|'mix'|'pro';reasons:string[];warnings:string[];settings:Record<string,unknown>;loudnessDifference:number|null;tonalDifferences:Record<string,number>;requiresListening:boolean;confirmedFinished:boolean};
export type ProjectPlan={options:PlanOptions;anchorName:string;anchorAssetId:string|null;targetLufs:number;notes:string[]};
const clamp=(n:number,a:number,b:number)=>Math.max(a,Math.min(b,n));
const num=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
const median=(values:number[])=>{const a=[...values].sort((a,b)=>a-b);return a.length?(a[Math.floor((a.length-1)/2)]+a[Math.floor(a.length/2)])/2:0;};
const bands=(row:ReviewRow)=>row.result?.measurements.bands as Record<string,number>|undefined;
const value=(row:ReviewRow,k:string)=>row.result?.measurements[k];
export function category(row:ReviewRow):string{
 if(row.result?.assessment)return row.result.assessment.category;
 const m=row.result?.measurements;
 if(!m||!num(m.integrated_lufs))return 'insufficient_evidence';
 if(num(m.phase_correlation)&&m.phase_correlation<0)return 'mix_review';
 if(num(m.true_peak_db)&&m.true_peak_db>-.95)return 'mastering_only';
 return 'finished_candidate';
}
const supportedDirection=(s:string)=>!s||/vocals forward|bring (?:my|the) vocals forward|louder vocals|raise vocals|vocal clarity|vocals clearer|clearer vocals|quieter vocals|lower vocals|vocals back|vocals too (?:loud|hot)|drums punchier|punchier drums|drums more punch|more drum impact|lower drums|quieter drums|more bass|bass louder|raise bass|less bass|reduce bass|lower bass|warmer|warmth|wider|more stereo width|narrower|less width|more dynamic|preserve dynamics|keep the dynamics|less compression|harsh|sibilance|clanging|piercing vocals|no louder|same loudness|without increasing|(?:raise|increase|boost|reduce|lower|cut) (?:the )?(?:lead vocals|vocals|vocal|drums|bass|instrumental|instruments|master) (?:by \d+(?:\.\d+)?\s*db|(?:at|around) \d+(?:\.\d+)?\s*(?:khz|hz) by \d+(?:\.\d+)?\s*db)|(?:set|change) (?:the )?(?:vocals|vocal|drums|bass|instrumental|instruments|master) compressor ratio to \d+(?:\.\d+)?:1/i.test(s);
export function buildPlans(report:FolderReport,raw:unknown):FolderReport{
 const options=planOptionsSchema.parse(raw),valid=report.rows.filter(r=>r.assetId&&r.project&&r.result&&!r.error);
 const anchor=options.anchorAssetId?valid.find(r=>r.assetId===options.anchorAssetId):undefined;
 if(options.anchorAssetId&&!anchor)throw new Error('Choose a reference song from this completed review.');
 const finished=valid.filter(r=>options.tracks[r.assetId!]?.confirmedFinished||category(r)==='finished_candidate');
 const pool=anchor?[anchor]:(finished.length?finished:valid.filter(r=>!['repair_review','insufficient_evidence'].includes(category(r))));
 const anchorLufs=median(pool.map(r=>value(r,'integrated_lufs')).filter(num));
 const target=options.loudness==='reference'&&pool.length?clamp(anchorLufs,-24,-8):options.targetLufs;
 const referenceBands:Record<string,number>={};for(const band of ['sub','bass','low_mid','mid','presence','air']){const a=pool.map(r=>bands(r)?.[band]).filter((n):n is number=>num(n)&&n>0);if(a.length)referenceBands[band]=median(a);}
 const projectPlan:ProjectPlan={options,anchorName:anchor?.name??(finished.length?'Median of finished candidates':'Median of available recordings (unconfirmed reference)'),anchorAssetId:anchor?.assetId??null,targetLufs:target,notes:['Matching is bounded guidance, not a guarantee of identical perceived loudness or tone.','No audio genre classifier is used. Genre choices are supplied by you.','Review finished candidates by ear before using them as the project reference.','Each song retains dynamics; very different instrumentation may intentionally need different tone.']};
 const rows=report.rows.map(row=>{
  if(!row.assetId||!row.project||!row.result||row.error)return row;
  const override=options.tracks[row.assetId]??{},cat=category(row),confirmed=override.confirmedFinished===true;
  const genre=override.genre!==undefined?override.genre:options.genre;
  const direction=override.direction??options.direction;
  if(!supportedDirection(direction))throw new Error(`${row.name}: use a supported Director phrase, such as “less compression”, “reduce harshness”, or “raise vocals by 1 dB”.`);
  const warnings:string[]=[],reasons:string[]=[];
  let action:SongPlan['action']=override.action??(confirmed||cat==='finished_candidate'?'keep':cat==='repair_review'?'pro':cat==='mix_review'?'mix':cat==='insufficient_evidence'?'keep':'master');
  if(direction&&!override.action&&action==='keep')action=/vocal|drum|bass|instrument/i.test(direction)?'mix':'master';
  const crest=value(row,'crest_db'),lufs=value(row,'integrated_lufs');
  const dynamic=genre?['Jazz','Classical','Acoustic','Neo-Soul','Soul'].includes(genre):false;
  let style=override.style??options.character??(confirmed||cat==='finished_candidate'?'balanced':num(crest)&&crest<7||dynamic?'dynamic':row.result.details&&row.result.details.brightFraction>.35?'warm':genre&&['Hip-Hop','Rap','Trap','Drill','Afrobeats','Dancehall','Boom Bap'].includes(genre)?'punchy':'clean');
  const stemDirection=/vocal|drum|bass|instrument/i.test(direction);
  if(stemDirection&&action==='master'){action='mix';reasons.push('Instrument-specific Director notes require stem processing, so the plan uses a remix.');}
  let strategy:'stereo'|'stems'='stereo';if(action==='mix'||action==='pro')strategy='stems';
  if(num(value(row,'duration'))&&(value(row,'duration') as number)>300&&strategy==='stems'){strategy='stereo';warnings.push('This recording exceeds the 5-minute stem-processing limit. Use a shorter source or supplied tracks for stem work; this plan uses stereo processing.');}
  if(stemDirection&&strategy==='stereo'&&action!=='keep')throw new Error(`${row.name}: instrument-specific notes need a source within the 5-minute stem limit.`);
  const channels:ChannelMap={master:{compressor:false}},eq:{hz:number;gainDb:number;q:number}[]=[],deviations:Record<string,number>={};
  const definition=[['bass',140],['low_mid',350],['presence',4000]] as const;
  for(const [band,hz] of definition){const source=bands(row)?.[band],ref=referenceBands[band];if(!source||!ref)continue;const difference=10*Math.log10(source/ref);deviations[band]=Math.round(difference*100)/100;
   if(Math.abs(difference)>8){warnings.push(`${band}: large difference from the reference may reflect arrangement; no automatic matching EQ applied.`);continue;}
   const correction=clamp(-difference*options.intensity,-.75,.75);
   if(Math.abs(correction)>=.2&&action!=='keep'){eq.push({hz,gainDb:Math.round(correction*100)/100,q:.7});reasons.push(`${hz} Hz: ${correction>0?'+':''}${correction.toFixed(2)} dB broad EQ from measured project-reference difference.`);}
  }
  if(eq.length)channels.master!.eq=eq;
  if(/harsh|sibilance|clanging/i.test(direction)){channels.master={...channels.master,dynamicEq:true,dynamicHz:4000,dynamicReduction:1.5,dynamicThreshold:clamp((num(value(row,'rms_db'))?value(row,'rms_db') as number:-18)-6,-65,-12)};reasons.push('Requested harshness control: bounded 1.5 dB dynamic reduction around 4 kHz.');}
  if(/warmer|warmth/i.test(direction)&&!override.style&&!options.character)style='warm';
  if(/wider|more stereo width/i.test(direction)&&num(value(row,'phase_correlation'))&&(value(row,'phase_correlation') as number)>.2)channels.master!.width=1.05;
  if(/narrower|less width/i.test(direction))channels.master!.width=.95;
  const correlation=value(row,'phase_correlation');if(num(correlation)&&correlation<0&&action!=='keep'){channels.master!.width=.95;warnings.push('Negative correlation: conservative width reduction proposed. Listen in mono; this cannot recover canceled information.');}
  if(action==='pro'){warnings.push('PRO review recommended, not an assurance that automatic processing repairs the source. Inspect supplied stems if available.');for(const role of ['vocals','drums','bass','other'] as const)channels[role]={};}
  let trackTarget=clamp(target+(dynamic&&num(crest)&&crest>14?-.5:0),-24,-8);
  if(/no louder|same loudness|without increasing/i.test(direction)&&num(lufs))trackTarget=clamp(lufs,-24,-8);
  if(confirmed||cat==='finished_candidate')reasons.unshift('No confirmed need to remix. Keep the original, or choose mastering-only if you want project alignment.');
  else if(action==='master')reasons.unshift('Use stereo mastering and preserve the existing musical balance. No source separation is required.');
  else reasons.unshift('Stem-level review is suggested for possible mix issues; the stereo screen cannot identify which instrument is responsible.');
  reasons.push(genre?`${genre} guidance and ${style} character; genre is user-selected.`:`${style} character based on measured dynamics and spectral flags; genre remains unconfirmed.`);
  if(dynamic&&trackTarget<target)reasons.push('Allow 0.5 LU more dynamic space than the project target.');
  if(direction)warnings.push('Director notes use a bounded rule-based interpreter, not a language model. Only supported commands are applied.');
  if(style==='40-style'){if(direction)throw new Error('40 Style cannot be combined with Director notes. Clear the notes or choose another character.');if(num(value(row,'duration'))&&(value(row,'duration') as number)>300)throw new Error('40 Style requires songs within the five-minute stem limit.');strategy='stems';if(action!=='keep')action='mix';for(const key of Object.keys(channels))delete channels[key as keyof ChannelMap];reasons.push('Custom 40 Style uses its own four-stem processing, no extra album EQ or widening.');}
  const settings=createJobSchema.parse({projectId:row.project.id,inputAssetId:row.assetId,idempotencyKey:'00000000-0000-4000-8000-000000000000',mode:action==='pro'?'pro':direction?'director':genre?'genre':'auto',genre,style,strategy,direction,channels,preferences:{dynamics:style==='40-style'?0:num(crest)&&crest<7?1:0},targetLufs:trackTarget,preserveMix:strategy==='stereo',truePeakCeiling:-1,outputBitDepth:'24',outputSampleRate:'source'});
  const {idempotencyKey:_,...renderSettings}=settings;
  const plan:SongPlan={action,reasons,warnings,settings:renderSettings,loudnessDifference:num(lufs)?Math.round((lufs-target)*10)/10:null,tonalDifferences:deviations,requiresListening:['mix_review','repair_review','insufficient_evidence'].includes(cat),confirmedFinished:confirmed};
  return {...row,plan};
 });
 return {...report,rows,projectPlan};
}
