import test from 'node:test';
import assert from 'node:assert/strict';
import { waveformPeaks, clock } from '../../src/lib/waveform';
test('waveform retains transients from either channel and the final sample',()=>{
 assert.deepEqual(waveformPeaks([new Float32Array([0,0,0,0,0]),new Float32Array([0,0.5,0,0,1])],2),[0.5,1]);
});
test('waveforms use one absolute scale and silence stays flat',()=>{
 assert.deepEqual(waveformPeaks([new Float32Array([0,0,0])],2),[0,0]);
 assert.deepEqual(waveformPeaks([new Float32Array([0.25,-0.5])],2),[0.25,0.5]);
 assert.deepEqual(waveformPeaks([]),[]);
 assert.equal(clock(253.78),'4:13');
});
