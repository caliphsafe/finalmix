import { z } from 'zod';
import {youtubeVideoId} from './youtube-reference';
import {channelMapSchema,trackSchema,referenceControlsSchema,defaultReferenceControls} from './studio-controls';
export const audioContentTypes = ['audio/mpeg','audio/mp3','audio/wav','audio/x-wav','audio/flac','audio/x-flac','audio/aiff','audio/x-aiff','audio/mp4','audio/ogg'] as const;
export const styles = ['balanced','clean','warm','analog','punchy','dynamic','loud','aggressive','wide','radio','club','streaming','reference','40-style'] as const;
export const genres = ['Hip-Hop','Rap','Boom Bap','Trap','Drill','Afrobeats','Afro-Fusion','Amapiano','Dancehall','Reggae','R&B','Neo-Soul','Soul','Pop','Rock','Alternative','Jazz','Gospel','Acoustic','Electronic','House','Techno','Classical','Experimental','Compa'] as const;
export const preferenceSchema=z.object({vocals:z.number().min(-1).max(1).default(0),drums:z.number().min(-1).max(1).default(0),bass:z.number().min(-1).max(1).default(0),warmth:z.number().min(-1).max(1).default(0),width:z.number().min(-1).max(1).default(0),dynamics:z.number().min(-1).max(1).default(0)}).default({vocals:0,drums:0,bass:0,warmth:0,width:0,dynamics:0});
export type Preferences=z.infer<typeof preferenceSchema>;
export const signUploadSchema=z.object({projectId:z.string().uuid(),filename:z.string().trim().min(1).max(180),contentType:z.enum(audioContentTypes),bytes:z.number().int().positive(),kind:z.enum(['source','reference','stem']).default('source')});
export const completeUploadSchema=z.object({assetId:z.string().uuid()});
export const createJobSchema=z.object({
  projectId:z.string().uuid(),inputAssetId:z.string().uuid(),referenceAssetIds:z.array(z.string().uuid()).max(1).default([]),idempotencyKey:z.string().uuid(),
  youtubeReferenceUrl:z.string().trim().max(500).default('').refine(v=>!v||Boolean(youtubeVideoId(v)), 'Enter a valid HTTPS YouTube video link'),
  mode:z.enum(['auto','genre','reference','director','pro']).default('auto'),genre:z.enum(genres).nullable().default(null),
  strategy:z.enum(['stereo','hybrid','stems']).default('stems'),preserveMix:z.boolean().default(false),
  stemGains:z.object({vocals:z.number().min(-6).max(6).default(0),drums:z.number().min(-6).max(6).default(0),bass:z.number().min(-6).max(6).default(0),other:z.number().min(-6).max(6).default(0)}).default({vocals:0,drums:0,bass:0,other:0}),
  style:z.enum(styles).default('balanced'),artifactCaution:z.boolean().default(false),targetLufs:z.number().min(-24).max(-8).nullable().default(null),truePeakCeiling:z.number().min(-6).max(-.3).default(-1),outputBitDepth:z.enum(['16','24','32']).default('24'),outputSampleRate:z.enum(['source','44100','48000','96000']).default('source'),
  channels:channelMapSchema.default({}),tracks:z.array(trackSchema).max(8).default([]),referenceControls:referenceControlsSchema.default(defaultReferenceControls),profileName:z.string().max(100).optional(),direction:z.string().trim().max(600).default(''),referenceIntensity:z.number().min(0).max(1).default(.45),preferences:preferenceSchema,parentJobId:z.string().uuid().nullable().default(null),
}).superRefine((v,ctx)=>{
  const fail=(path:string,message:string)=>ctx.addIssue({code:'custom',path:[path],message});
  if(v.style==='40-style'){
    if(v.strategy!=='stems'||!['auto','genre'].includes(v.mode)||v.direction)fail('style','40 Style needs Full Stems in Auto or Genre mode without Director overrides');
    if(Object.values(v.preferences).some(x=>x!==0))fail('preferences','Reset advanced preferences for 40 Style. Manual stem offsets remain available.');
    if(Object.values(v.channels).some(c=>Object.values(c??{}).some(x=>x!==undefined&&x!==false&&x!==0&&!(Array.isArray(x)&&!x.length))))fail('channels','Clear manual channel processing before selecting 40 Style');
    if(v.tracks.some(t=>Object.keys(t.controls??{}).length))fail('tracks','Clear individual track racks for 40 Style');
    if(v.tracks.length&&new Set(v.tracks.map(t=>t.role)).size!==4)fail('tracks','40 Style needs vocals, drums, bass and other/music roles. Vocal + Beat alone is not sufficient.');
  }
  if(v.mode==='pro'&&!Object.keys(v.channels).length&&!v.tracks.length)fail('channels','Configure at least one studio channel');
  if(v.tracks.length&&(v.tracks.length<2||new Set(v.tracks.map(t=>t.assetId)).size!==v.tracks.length||!v.tracks.some(t=>t.assetId===v.inputAssetId)))fail('tracks','Choose 2–8 distinct tracks including the source asset');
  if(v.mode==='reference'&&v.referenceAssetIds.length!==1)fail('referenceAssetIds','Choose one verified reference file');
  if(v.mode!=='reference'&&(v.referenceAssetIds.length||v.style==='reference'))fail('referenceAssetIds','Reference processing requires Reference mode');
  if(v.mode==='genre'&&!v.genre)fail('genre','Choose a genre');
  if(v.mode==='director'&&!v.direction)fail('direction','Enter a supported engineering instruction');
});
