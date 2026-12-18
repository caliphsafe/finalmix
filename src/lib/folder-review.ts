import {z} from 'zod';
import type {SongPlan,ProjectPlan} from './review-planner';
export function publicDriveFolder(value:string):boolean {
  try {const u=new URL(value);return u.protocol==='https:'&&u.hostname==='drive.google.com'&&!u.username&&!u.password&&!u.port&&/^\/drive\/(?:u\/\d+\/)?folders\/[A-Za-z0-9_-]{10,200}\/?$/.test(u.pathname)&&(!u.searchParams.has('resourcekey')||/^[A-Za-z0-9_-]{1,200}$/.test(u.searchParams.get('resourcekey')!));}catch{return false;}
}
export const folderReviewSchema=z.object({folderUrl:z.string().trim().max(600).refine(publicDriveFolder,'Paste a public Google Drive folder link'),idempotencyKey:z.string().uuid()});
export type ReviewRow={name:string;driveFileId:string;error?:string;assetId?:string;project?:import('./cloud-types').ProjectManifest;plan?:SongPlan;result?:{assessment?:ReviewAssessment;findings?:Finding[];details?:ReviewDetails;targetAlignment?:{inLoudnessRange:boolean;note:string};status:'needs_work'|'needs_listening_review'|'meets_technical_targets';suggestProcessing:boolean;measurements:Record<string,unknown>;problems:{message:string}[];listeningFlags:{message:string}[];missingMeasurements:string[]}};
export type FolderReport={kind:'folder_review';version?:number;projectPlan?:ProjectPlan;folderName:string;ignoredItems:number;rows:ReviewRow[]};

export type Finding={domain:string;severity:string;evidence:string;meaning:string;action:string};
export type ReviewAssessment={category:'finished_candidate'|'mastering_only'|'mix_review'|'repair_review'|'insufficient_evidence';summary:string;certainty:string;mixReasons:string[]};
export type ReviewDetails={brightFraction:number;mudFraction:number;negativePhaseFraction:number;denseFraction:number;fullScaleRuns:number;longestFullScaleRunSamples:number;windows:{startSeconds:number;endSeconds:number;rmsDb:number;crestDb:number;phaseCorrelation:number;flags:string[]}[]};
