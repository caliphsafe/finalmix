import {NextRequest,NextResponse} from 'next/server';
import {z} from 'zod';
import {requireOwner} from '@/lib/auth';
import {apiError} from '@/lib/api';
import {env,infrastructure} from '@/lib/env';
import {getJson,inspectObject,readObjectRange,getJsonVersion,putJsonIfAbsent,putJsonIfMatch} from '@/lib/r2';
import {liveProject} from '@/lib/project-lifecycle';
import {assetManifestKey,jobManifestKey,type AssetManifest,type JobManifest} from '@/lib/cloud-types';
import {readWaveHeader,clipRanges,makeWaveClip} from '@/lib/listening-audio';
import {listeningSchema,listeningInstructions,responseText,LISTENING_MODEL,type ListeningExcerpt} from '@/lib/ai-listening';
export const maxDuration=180;
const json=(data:unknown,status=200)=>NextResponse.json(data,{status,headers:{'Cache-Control':'private, no-store'}});
class ListeningError extends Error{constructor(message:string,public status=422){super(message);}}
async function claimReview(){
  const key=`metadata/ai-listening/${new Date().toISOString().slice(0,10)}.json`;
  for(let tries=0;tries<5;tries++){
    const current=await getJsonVersion<{count:number}>(key);
    if(!current){if(await putJsonIfAbsent(key,{count:1}))return true;continue;}
    if(!Number.isSafeInteger(current.value.count)||current.value.count<0)throw new Error('Review quota unavailable');
    if(current.value.count>=env.FINALMIX_MAX_DAILY_LISTENING_REVIEWS)return false;
    if(await putJsonIfMatch(key,{count:current.value.count+1},current.etag))return true;
  }
  throw new ListeningError('Another review is starting. Try again shortly.',409);
}
export async function POST(request:NextRequest,{params}:{params:Promise<{id:string}>}){
  try{
    const {ownerId}=await requireOwner();
    if(!infrastructure.aiListening)return json({error:'AI listening is not configured. The existing engineering report remains available.'},503);
    const {id}=await params;if(!z.string().uuid().safeParse(id).success)return json({error:'Version not found.'},404);
    if(request.headers.get('content-type')?.split(';')[0]!=='application/json')return json({error:'Expected JSON.'},415);
    const body=await request.json().catch(()=>null);const parsed=listeningSchema.safeParse(body);
    if(!parsed.success)return json({error:'Choose a review, enter any required question and consent to the audio transfer.'},422);
    const {focus,question}=parsed.data;
    const job=await getJson<JobManifest>(jobManifestKey(id));
    if(!job||job.ownerId!==ownerId||job.state!=='completed'||job.diagnostic||job.deletedAt||job.deletionPending)return json({error:'Version not found.'},404);
    const project=await liveProject(job.projectId);if(!project||project.ownerId!==ownerId)return json({error:'Project expired.'},410);
    const assets=job.outputAssets??{};
    const prefix=`users/owner/jobs/${id}/`;
    const jobKey=(key:string|undefined)=>key?.startsWith(prefix)?key:undefined;
    const master=jobKey(assets.master);if(!master)return json({error:'Master unavailable.'},404);
    const inputs:{label:string;key:string}[]=[{label:'Finished master',key:master}];
    let note='Audio is at its stored level.';
    if(focus==='compare'){
      const original=jobKey(assets.original_match),matchedMaster=jobKey(assets.master_match);
      if(!original||!matchedMaster)return json({error:'This version has no level-matched original and master exports. Render a new version to compare.'},422);
      inputs.splice(0,1,{label:'Level-matched original',key:original},{label:'Level-matched master',key:matchedMaster});
      note='Original and master are existing loudness-matched playback exports. Their gain was attenuated for listening; measurements refer to stored levels.';
    }
    if(focus==='reference'){
      const refId=job.referenceAssetIds?.[0];const reference=refId?await getJson<AssetManifest>(assetManifestKey(refId)):null;
      if(!reference||reference.ownerId!==ownerId||reference.projectId!==job.projectId||reference.kind!=='reference'||reference.state!=='ready'||!reference.objectKey.startsWith(`users/owner/assets/${refId}/`))return json({error:'This version has no verified authorized reference.'},422);
      if(!/\.wav$/i.test(reference.objectKey))return json({error:'AI reference listening currently requires a PCM WAV reference. Existing DSP reference matching is unchanged.'},422);
      inputs.push({label:'Authorized reference',key:reference.objectKey});
      note='Master and authorized reference are at their stored levels; loudness is not matched. Do not mistake level differences for quality.';
    }
    const metrics=Object.fromEntries(Object.entries(job.metrics??{}).filter(([k,v])=>['integratedLufs','truePeakDb','originalLufs','originalTruePeak','mixLufs','mixTruePeak','crestDb','loudnessRange','sideMidRatio','lowEnergy','targetLufs'].includes(k)&&typeof v==='number'&&Number.isFinite(v)));
    const content:({type:'input_text';text:string}|{type:'input_audio';audio_url:string})[]=[{type:'input_text',text:listeningInstructions(focus,metrics,question,note)}];
    const excerpts:ListeningExcerpt[]=[];
    let encodedSize=0;
    for(const input of inputs){
      const head=await inspectObject(input.key);const total=head.ContentLength??0;if(total<44)throw new ListeningError('Audio export is unavailable.');
      const header=await readObjectRange(input.key,0,Math.min(total-1,65535));
      let info;try{info=readWaveHeader(header,total);}catch{throw new ListeningError('This recording has no supported PCM WAV listening export.');}
      for(const range of clipRanges(info)){
        const start=info.dataOffset+range.startFrame*info.blockAlign;
        const pcm=await readObjectRange(input.key,start,start+range.frames*info.blockAlign-1);
        if(pcm.length!==range.frames*info.blockAlign)throw new ListeningError('The audio export changed. Please retry.',409);
        const data='data:audio/wav;base64,'+makeWaveClip(info,pcm).toString('base64');
        encodedSize+=data.length;if(encodedSize>35*1024*1024)throw new ListeningError('Audio excerpts exceed the listening limit.');
        const item={label:input.label,startSeconds:range.startSeconds,endSeconds:range.endSeconds};excerpts.push(item);
        content.push({type:'input_text',text:`${item.label}: excerpt starts at ${item.startSeconds.toFixed(2)} seconds and ends at ${item.endSeconds.toFixed(2)} seconds, relative to that recording.`},{type:'input_audio',audio_url:data});
      }
    }
    // Recheck expiry before sending private audio to the provider.
    if(Date.parse(project.expiresAt)<=Date.now())return json({error:'Project expired.'},410);
    if(!await claimReview())return json({error:'Daily AI listening limit reached. Try again tomorrow (UTC).'},429);
    let provider:Response;
    try{provider=await fetch('https://api.openai.com/v1/responses',{method:'POST',headers:{'Authorization':`Bearer ${env.OPENAI_API_KEY}`,'Content-Type':'application/json'},body:JSON.stringify({model:LISTENING_MODEL,store:false,max_output_tokens:2400,input:[{role:'user',content}]}),signal:AbortSignal.timeout(120_000),cache:'no-store'});}
    catch{return json({error:'The audio review service timed out or could not connect. No changes were applied.'},502);}
    if(!provider.ok)return json({error:provider.status===429?'AI listening is temporarily rate-limited.':provider.status===401||provider.status===403?'The audio review API key or model access is not configured correctly.':'The audio review provider rejected the request. No changes were applied.'},502);
    let answer:string;try{answer=responseText(await provider.json());}catch{return json({error:'The service did not return completed listening feedback.'},502);}
    return json({answer,excerpts,model:LISTENING_MODEL});
  }catch(error){return error instanceof ListeningError?json({error:error.message},error.status):apiError(error);}
}
