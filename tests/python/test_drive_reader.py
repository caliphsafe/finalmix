import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from audio_engine.drive_reader import DriveReader, folder_id

FOLDER, FILE = 'folder_12345678', 'audio_123456789'


class DriveReaderTests(unittest.TestCase):
    def metadata(self, **changes):
        return dict(id=FILE, name='Song.mp3', mimeType='audio/mpeg', size='3',
                    parents=[FOLDER], version='1', capabilities={'canDownload': True}, **changes)

    def test_folder_urls_are_restricted(self):
        self.assertEqual(folder_id(f'https://drive.google.com/drive/u/0/folders/{FOLDER}?usp=sharing'), FOLDER)
        for url in ('https://evil.test/drive/folders/'+FOLDER, 'http://drive.google.com/drive/folders/'+FOLDER,
                    'https://drive.google.com@evil.test/drive/folders/'+FOLDER):
            with self.assertRaises(ValueError):
                folder_id(url)

    def test_folder_membership_enforced(self):
        reader = DriveReader(Mock())
        item = self.metadata(); item['parents'] = ['another_folder']
        reader.metadata = Mock(return_value=item)
        with self.assertRaises(ValueError):
            reader.download(FOLDER, FILE, '/tmp/not-downloaded.wav')
        reader.session.get.assert_not_called()

    def test_changed_version_rejected_before_download(self):
        reader = DriveReader(Mock()); reader.metadata = Mock(return_value=self.metadata())
        with self.assertRaises(ValueError):
            reader.download(FOLDER, FILE, '/tmp/not-downloaded.wav', expected_version='0')
        reader.session.get.assert_not_called()

    def run_download(self, chunks):
        reader = DriveReader(Mock()); reader.metadata = Mock(return_value=self.metadata())
        response = Mock(status_code=200); response.iter_content.return_value = chunks
        reader.session.get.return_value.__enter__ = Mock(return_value=response)
        reader.session.get.return_value.__exit__ = Mock(return_value=False)
        return reader

    def test_bounded_download_and_original_name_not_used_as_path(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory)/'source.mp3'
            reader = self.run_download([b'abc'])
            reader.download(FOLDER, FILE, destination, expected_version='1')
            self.assertEqual(destination.read_bytes(), b'abc')

    def test_oversized_or_partial_download_removed(self):
        for chunks in ([b'abcd'], [b'a']):
            with tempfile.TemporaryDirectory() as directory:
                destination = Path(directory)/'source.mp3'
                with self.assertRaises(ValueError):
                    self.run_download(chunks).download(FOLDER, FILE, destination)
                self.assertFalse(destination.exists())

    def test_larger_folder_not_silently_truncated(self):
        session = Mock(); response = Mock(status_code=200)
        response.json.return_value = {'files': [self.metadata(), {**self.metadata(), 'id': 'second_12345678'}]}
        session.get.return_value = response
        reader = DriveReader(session, max_files=1)
        reader.metadata = Mock(return_value={'name':'Music', 'mimeType':'application/vnd.google-apps.folder'})
        with self.assertRaises(ValueError):
            reader.list_folder(FOLDER)
