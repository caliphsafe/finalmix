import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
import numpy as np
from audio_engine import dsp
from audio_engine.public_drive import PublicDriveReader,safe_url
from audio_engine.cloud_review import run

class Response:
    def __init__(self,data,headers=None,status=200):self.data=data;self.headers=headers or {};self.status_code=status
    def iter_content(self,size):yield self.data
    def close(self):pass
    def __enter__(self):return self
    def __exit__(self,*args):pass

class PublicDriveTests(unittest.TestCase):
    def test_reject_untrusted_redirect_targets(self):
        for url in ('http://drive.google.com/a','https://drive.google.com.evil.test/a','https://127.0.0.1/a','https://user:pass@drive.google.com/a','https://drive.google.com:8443/a'):
            self.assertFalse(safe_url(url))
        self.assertTrue(safe_url('https://drive.usercontent.google.com/download?id=a'))

    def test_actual_public_folder_parser(self):
        data=[[['song_123456789',None,'Song.mp3','audio/mpeg'],['folder_123456789',None,'Nested','application/vnd.google-apps.folder']]]
        html=("<title>Music - Google Drive</title><script>window['_DRIVE_ivd'] = '"+json.dumps(data)+"';</script>").encode()
        session=Mock();session.get.return_value=Response(html)
        result=PublicDriveReader(session=session).list_folder('https://drive.google.com/drive/folders/folder_123456789')
        self.assertEqual(result['files'][0]['name'],'Song.mp3');self.assertEqual(result['ignored'],1)
        self.assertFalse(session.get.call_args.kwargs['allow_redirects'])

    def test_stream_limit_deletes_partial(self):
        session=Mock();session.get.return_value=Response(b'12345')
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'input.mp3'
            with self.assertRaises(ValueError):PublicDriveReader(max_bytes=4,session=session).download({'id':'song_123456789'},path)
            self.assertFalse(path.exists())

    def test_html_restriction_not_saved_as_audio(self):
        session=Mock();session.get.return_value=Response(b'<html>Sign in</html>',{'Content-Type':'text/html'})
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'input.mp3'
            with self.assertRaises(ValueError):PublicDriveReader(session=session).download({'id':'song_123456789'},path)
            self.assertFalse(path.exists())

    def test_review_pipeline_actual_wav_import_and_analysis(self):
        class Store:
            def __init__(self):self.data={}
            def get_object(self,**kwargs):return {'Body':io.BytesIO(b'{"state":"analyzing"}')}
            def put_object(self,**kwargs):self.data[kwargs['Key']]=json.loads(kwargs['Body'])
            def upload_file(self,path,bucket,key,**kwargs):self.data[key]=Path(path).read_bytes()
        class Reader:
            def list_folder(self,url):return {'name':'Controlled signals','files':[{'id':'song_123456789','name':'Quiet.wav','mimeType':'audio/wav'}]}
            def download(self,item,path):
                sr=44100;t=np.arange(sr*2)/sr;dsp.write_float(path,np.stack([.02*np.sin(2*np.pi*220*t)]*2,axis=1),sr);return path.stat().st_size
        s3=Store();progress=Mock()
        report=run({'jobId':'test-job','folderUrl':'unused'},s3,'test',progress,Reader())
        row=report['rows'][0]
        self.assertEqual(row['result']['assessment']['category'],'mastering_only')
        self.assertTrue(row['assetId']);self.assertTrue(row['project']['id'])
        self.assertEqual(progress.call_args.args[1],'completed')
        self.assertEqual(progress.call_args.kwargs['outputAssets'],{'report':'users/owner/jobs/test-job/report.json'})
        assets=[x for k,x in s3.data.items() if k.startswith('metadata/assets/')]
        self.assertEqual(assets[0]['state'],'ready');self.assertEqual(assets[0]['kind'],'source')
        self.assertNotIn('master',progress.call_args.kwargs['outputAssets'])
