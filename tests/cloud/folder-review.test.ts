import test from 'node:test';
import assert from 'node:assert/strict';
import {publicDriveFolder,folderReviewSchema} from '../../src/lib/folder-review';
import {savedProjects} from '../../src/lib/retention';
import type {JobManifest,ProjectManifest} from '../../src/lib/cloud-types';
test('public folder links restricted to Google folder paths',()=>{
 assert.ok(publicDriveFolder('https://drive.google.com/drive/u/0/folders/abcdefghijk?usp=sharing'));
 for(const url of ['http://drive.google.com/drive/folders/abcdefghijk','https://drive.google.com.evil.test/drive/folders/abcdefghijk','https://user:pass@drive.google.com/drive/folders/abcdefghijk','https://drive.google.com/file/d/abcdefghijk'])assert.equal(publicDriveFolder(url),false);
 assert.equal(folderReviewSchema.safeParse({folderUrl:'https://drive.google.com/drive/folders/abcdefghijk',idempotencyKey:'bad'}).success,false);
});
test('analysis-only reviews never appear as completed master projects',()=>{
 const project={id:'p',createdAt:new Date().toISOString()} as ProjectManifest;
 const job={projectId:'p',state:'completed',updatedAt:new Date().toISOString(),settings:{kind:'folder_review'}} as unknown as JobManifest;
 assert.equal(savedProjects([project],[job]).length,0);
 assert.equal(savedProjects([project],[{...job,settings:{mode:'auto'}}]).length,1);
});
