import io
import json
import unittest
from datetime import datetime, timezone
from audio_engine.retention import cleanup, expiry

class Storage:
    def __init__(self, records):
        self.data = {key: json.dumps(value).encode() for key, value in records.items()}
    def get_paginator(self, _): return self
    def paginate(self, Bucket, Prefix):
        # Deliberately one object per page to exercise pagination.
        return [{'Contents': [{'Key': k, 'LastModified': datetime(2026, 1, 1, tzinfo=timezone.utc)}]}
                for k in list(self.data) if k.startswith(Prefix)]
    def get_object(self, Bucket, Key): return {'Body': io.BytesIO(self.data[Key])}
    def delete_object(self, Bucket, Key): self.data.pop(Key, None)

class RetentionTests(unittest.TestCase):
    def records(self):
        return {
            'metadata/projects/p.json': {'id':'p','createdAt':'2026-01-01T00:00:00Z'},
            'metadata/jobs/j.json': {'id':'j','projectId':'p','state':'completed','updatedAt':'2026-01-01T01:00:00Z'},
            'metadata/assets/a.json': {'id':'a','projectId':'p','state':'ready'},
            'users/owner/assets/a/source.mp3': {}, 'users/owner/jobs/j/master.wav': {},
            'metadata/calls/j.json': {'workerCallId':'c'}, 'unrelated/keep': {},
        }
    def test_exact_boundary_and_namespace_preservation(self):
        records = self.records()
        end = expiry(records['metadata/projects/p.json'], [records['metadata/jobs/j.json']])
        s3 = Storage(records)
        cleanup(s3, 'bucket', lambda _: None, end-1)
        self.assertIn('users/owner/jobs/j/master.wav', s3.data)
        cleanup(s3, 'bucket', lambda _: None, end)
        self.assertEqual(set(s3.data), {'unrelated/keep'})
    def test_failed_outputs_deleted_but_source_retryable(self):
        records = self.records()
        records['metadata/jobs/j.json']['state'] = 'failed'
        s3 = Storage(records)
        cleanup(s3, 'bucket', lambda _: None, datetime(2026,1,1,2,tzinfo=timezone.utc).timestamp())
        self.assertNotIn('users/owner/jobs/j/master.wav', s3.data)
        self.assertIn('users/owner/assets/a/source.mp3', s3.data)
    def test_cancel_before_expired_file_deletion(self):
        records = self.records()
        records['metadata/jobs/j.json']['state'] = 'mixing'
        s3 = Storage(records)
        calls = []
        def cancel(call):
            self.assertIn('users/owner/assets/a/source.mp3', s3.data)
            calls.append(call)
        cleanup(s3, 'bucket', cancel, datetime(2026,1,3,tzinfo=timezone.utc).timestamp())
        self.assertEqual(calls, ['c'])
        self.assertEqual(set(s3.data), {'unrelated/keep'})
