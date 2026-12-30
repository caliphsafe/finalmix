"""Private, read-only Google Drive folder import for the cloud worker.

No public links, folder recursion, shortcuts, or caller-provided download URLs.
Callers must authenticate users and enforce job/storage budgets before using this.
"""
import re
import time
from pathlib import Path
from urllib.parse import urlparse

API = 'https://www.googleapis.com/drive/v3/files'
ID = re.compile(r'^[A-Za-z0-9_-]{10,200}$')
EXTENSIONS = {'.mp3', '.wav', '.flac', '.aif', '.aiff', '.m4a', '.ogg'}


def folder_id(value):
    value = value.strip()
    if ID.fullmatch(value):
        return value
    url = urlparse(value)
    match = re.fullmatch(r'/drive/(?:u/\d+/)?folders/([A-Za-z0-9_-]{10,200})/?', url.path)
    if url.scheme != 'https' or url.netloc != 'drive.google.com' or not match:
        raise ValueError('Use a Google Drive folder link or folder ID')
    return match.group(1)


def authorized_session(credentials_info):
    """Credentials must come from Modal Secrets, never request bodies or reports."""
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession
    credentials = service_account.Credentials.from_service_account_info(
        credentials_info, scopes=['https://www.googleapis.com/auth/drive.readonly'])
    return AuthorizedSession(credentials)


class DriveReader:
    def __init__(self, session, max_bytes=150*1024*1024, max_files=50):
        if not 1 <= max_files <= 100 or not 1 <= max_bytes <= 500*1024*1024:
            raise ValueError('Import limits are out of bounds')
        self.session, self.max_bytes, self.max_files = session, max_bytes, max_files

    def metadata(self, identity):
        if not ID.fullmatch(identity):
            raise ValueError('Invalid Drive ID')
        response = self.session.get(f'{API}/{identity}', params={
            'fields': 'id,name,mimeType,size,parents,trashed,version,capabilities(canDownload)',
            'supportsAllDrives': 'true'}, timeout=30)
        if response.status_code != 200:
            raise ValueError(f'Drive file is unavailable (HTTP {response.status_code})')
        return response.json()

    def list_folder(self, value):
        identity = folder_id(value)
        root = self.metadata(identity)
        if root.get('trashed') or root.get('mimeType') != 'application/vnd.google-apps.folder':
            raise ValueError('This item is not an accessible folder')
        files, token, seen = [], None, set()
        # Cap pages as well as songs, so a folder with thousands of other files is bounded.
        for _ in range(10):
            params = {'q': f"'{identity}' in parents and trashed = false", 'pageSize': 100,
                      'fields': 'nextPageToken,files(id,name,mimeType,size,version,capabilities(canDownload))',
                      'supportsAllDrives': 'true', 'includeItemsFromAllDrives': 'true'}
            if token:
                params['pageToken'] = token
            response = self.session.get(API, params=params, timeout=30)
            if response.status_code != 200:
                raise ValueError(f'Folder listing failed (HTTP {response.status_code})')
            data = response.json()
            for item in data.get('files', []):
                if item['id'] in seen:
                    continue
                seen.add(item['id'])
                if item.get('mimeType', '').startswith('application/vnd.google-apps.') or Path(item.get('name', '')).suffix.lower() not in EXTENSIONS:
                    continue
                size = int(item.get('size', 0))
                files.append({**item, 'eligible': 0 < size <= self.max_bytes and item.get('capabilities', {}).get('canDownload') is True})
                if len(files) > self.max_files:
                    raise ValueError(f'Folder contains more than {self.max_files} audio files. Use a smaller folder.')
            token = data.get('nextPageToken')
            if not token:
                return {'id': identity, 'name': root['name'], 'files': files, 'recursive': False}
        raise ValueError('Folder is too large to review. Use a smaller folder.')

    def download(self, folder, file_id, destination, expected_version=None, cancel=None):
        """Recheck direct membership and size immediately before a bounded download."""
        folder = folder_id(folder)
        item = self.metadata(file_id)
        if folder not in item.get('parents', []) or item.get('trashed'):
            raise ValueError('File is no longer in the selected folder')
        if item.get('mimeType', '').startswith('application/vnd.google-apps.') or Path(item.get('name', '')).suffix.lower() not in EXTENSIONS:
            raise ValueError('Unsupported Drive audio file')
        size = int(item.get('size', 0))
        if not 0 < size <= self.max_bytes or item.get('capabilities', {}).get('canDownload') is not True:
            raise ValueError('File exceeds the import limit or download is restricted')
        if expected_version is not None and item.get('version') != expected_version:
            raise ValueError('Drive file changed since review. Analyze it again.')
        destination = Path(destination)
        if destination.exists():
            raise ValueError('Import destination already exists')
        started, count = time.monotonic(), 0
        try:
            with self.session.get(f'{API}/{file_id}', params={'alt': 'media', 'supportsAllDrives': 'true'}, stream=True, timeout=(10, 30)) as response:
                if response.status_code != 200:
                    raise ValueError(f'Audio download failed (HTTP {response.status_code})')
                with destination.open('xb') as handle:
                    for chunk in response.iter_content(1024*1024):
                        if (cancel and cancel.is_set()) or time.monotonic()-started > 180:
                            raise RuntimeError('Drive import canceled or timed out')
                        count += len(chunk)
                        if count > self.max_bytes or count > size:
                            raise ValueError('Downloaded audio exceeds the declared size')
                        handle.write(chunk)
            if count != size:
                raise ValueError('Incomplete Drive download')
            if self.metadata(file_id).get('version') != item.get('version'):
                raise ValueError('Drive file changed during download')
            return item
        except Exception:
            destination.unlink(missing_ok=True)
            raise
