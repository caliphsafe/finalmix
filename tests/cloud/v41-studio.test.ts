import test from 'node:test';
import assert from 'node:assert/strict';
import {expiryText,historyForProject} from '../../src/lib/studio-history';
import {reportVersion,waveformFromReport,decisionData,matchGain} from '../../src/lib/engineering-report';
import type {JobManifest} from '../../src/lib/cloud-types';
const now=Date.parse('2026-12-02T10:00:00Z');
function job(id:string,projectId:string,expiry:number):JobManifest{return {id,projectId,createdAt:new Date(now).toISOString(),expiresAt:new Date(expiry).toISOString()} as JobManifest;}
test('history filters selected project and expired jobs',()=>{const j=[job('one','a',now+3600000),job('two','b',now+7200000),job('old','a',now-1)];assert.deepEqual(historyForProject(j,'a',now).map(x=>x.id),['one']);assert.deepEqual(historyForProject(j,null,now).map(x=>x.id),['one','two']);});
test('expiry countdown uses actual server expiry',()=>{assert.equal(expiryText(new Date(now+90*60000).toISOString(),now),'Expires in 1h 30m');assert.equal(expiryText(new Date(now-1).toISOString(),now),'Expired');assert.equal(expiryText(undefined,now),'Expiry unavailable');});
test('legacy report version is resolved from actual engineering marker',()=>{assert.equal(reportVersion({version:'v3-adaptive-master-3',separation:{engineeringVersion:'v4.0-audio-engineer-preview.1'}}),'v4.0-audio-engineer-preview.1');assert.equal(reportVersion({version:'v3-adaptive-master-3',decisions:['Engine v4.0-audio-engineer-preview.1; adaptive premaster preparation']}),'v4.0-audio-engineer-preview.1');assert.equal(reportVersion({version:'v4.1-intelligence-preview.1'}),'v4.1-intelligence-preview.1');});
test('report waveform is validated and no mock waveform is generated',()=>{assert.deepEqual(waveformFromReport({waveforms:{master:[0,.4,1.2]}},'master'),[0,.4,1]);assert.equal(waveformFromReport({waveforms:{master:[0,'bad']}},'master'),undefined);assert.equal(waveformFromReport({},'original'),undefined);});
test('report processor values are parsed without inventing data',()=>{assert.deepEqual(decisionData('Premaster: {"processor":"master_low_dynamics","maxGainReductionDb":2}'),{label:'Premaster',data:{processor:'master_low_dynamics',maxGainReductionDb:2}});assert.equal(decisionData('No structured processor'),null);});
test('cross-version match uses attenuation only',()=>{assert.equal(matchGain(-10,-16),10**(-6/20));assert.equal(matchGain(-20,-16),1);assert.equal(matchGain(null,-16),1);});
