import type {JobManifest} from './cloud-types';
export function deletionTombstone(job:JobManifest,deletedAt:string):JobManifest {
 if(job.state!=='completed')throw new Error('Only completed versions can be deleted');
 return {id:job.id,ownerId:job.ownerId,projectId:job.projectId,inputAssetId:'',referenceAssetIds:[],idempotencyKey:job.idempotencyKey,state:'completed',stage:'Deleted',progress:100,settings:{},createdAt:job.createdAt,updatedAt:job.updatedAt,attempt:job.attempt,maxAttempts:job.maxAttempts,deletedAt};
}
