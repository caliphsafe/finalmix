"""Anonymous public Drive access. No credentials, cookies from users, or arbitrary URLs."""
import importlib
import re
import time
from pathlib import Path
from urllib.parse import urlparse, urljoin, parse_qs, urlencode
import requests
from .drive_reader import folder_id, ID, EXTENSIONS


def safe_url(url):
    p=urlparse(url)
    return p.scheme=='https' and not p.username and not p.password and p.port in (None,443) and (p.hostname in ('drive.google.com','drive.usercontent.google.com') or (p.hostname or '').endswith('.googleusercontent.com'))


class PublicDriveReader:
    def __init__(self, max_bytes=150*1024*1024, session=None):
        self.max_bytes=min(max_bytes,150*1024*1024)
        self.session=session or requests.Session()

    def get(self,url):
        for _ in range(5):
            if not safe_url(url):raise ValueError('Google returned an unsupported download destination')
            r=self.session.get(url,stream=True,allow_redirects=False,timeout=(10,30))
            if r.status_code in (301,302,303,307,308):
                location=r.headers.get('Location','');r.close();url=urljoin(url,location);continue
            if r.status_code!=200:
                r.close();raise ValueError('Google denied or throttled this public link. Check sharing or upload the files directly.')
            return r
        raise ValueError('Too many Google redirects')

    @staticmethod
    def read(response,limit):
        output=bytearray();started=time.monotonic()
        for chunk in response.iter_content(65536):
            if time.monotonic()-started>120 or len(output)+len(chunk)>limit:raise ValueError('Google response exceeds the allowed size or time')
            output.extend(chunk)
        return bytes(output)

    def list_folder(self,url):
        identity=folder_id(url);resource=parse_qs(urlparse(url).query).get('resourcekey',[''])[0]
        if resource and not re.fullmatch(r'[A-Za-z0-9_-]{1,200}',resource):raise ValueError('Invalid resource key')
        canonical=f'https://drive.google.com/drive/folders/{identity}?'+urlencode({'hl':'en',**({'resourcekey':resource} if resource else {})})
        with self.get(canonical) as response:html=self.read(response,4*1024*1024).decode('utf-8')
        try:
            parser=importlib.import_module('gdown.download_folder')._parse_google_drive_file
            folder,items=parser(canonical,html)
        except Exception as exc:
            raise ValueError('Cannot read this folder publicly. Use Anyone with the link / Viewer, or upload the songs directly.') from exc
        if len(items)>=50:raise ValueError('Google may truncate this folder. Use a folder containing fewer than 50 items.')
        files=[];ignored=0
        for identity,name,mime in items:
            if not ID.fullmatch(identity):raise ValueError('Invalid file identifier in Google folder')
            if mime.startswith('application/vnd.google-apps.') or Path(name).suffix.lower() not in EXTENSIONS:
                ignored+=1;continue
            files.append({'id':identity,'name':name[:200],'mimeType':mime})
        if len(files)>10:raise ValueError('Review up to 10 songs at a time. Split this folder into smaller folders.')
        if not files:raise ValueError('No supported audio files found directly in this folder. Nested folders and shortcuts are not included.')
        return {'name':folder.name[:100],'files':files,'ignored':ignored}

    def download(self,item,destination):
        from bs4 import BeautifulSoup
        identity=item['id']
        if not ID.fullmatch(identity):raise ValueError('Invalid file identifier')
        url='https://drive.usercontent.google.com/download?'+urlencode({'id':identity,'export':'download','confirm':'t'})
        path=Path(destination);started=time.monotonic()
        try:
            for attempt in range(2):
                with self.get(url) as response:
                    if 'text/html' in response.headers.get('Content-Type',''):
                        html=self.read(response,1024*1024)
                        form=BeautifulSoup(html,'html.parser').find('form',id='download-form')
                        if not form or attempt:raise ValueError('Google blocked this download. Check public download permissions or upload the song directly.')
                        action=urljoin(url,form.get('action',''))
                        if not safe_url(action):raise ValueError('Unsupported Google confirmation destination')
                        fields={x.get('name'):x.get('value','') for x in form.find_all('input') if x.get('name') in ('id','export','confirm','uuid')}
                        fields['id']=identity;url=action.split('?')[0]+'?'+urlencode(fields);continue
                    declared=response.headers.get('Content-Length')
                    if declared and int(declared)>self.max_bytes:raise ValueError('Song exceeds the upload size limit')
                    size=0
                    with path.open('xb') as handle:
                        for chunk in response.iter_content(1024*1024):
                            size+=len(chunk)
                            if size>self.max_bytes or time.monotonic()-started>180:raise ValueError('Download exceeds the size or time limit')
                            handle.write(chunk)
                    if not size or (declared and size!=int(declared)):raise ValueError('Google download was incomplete')
                    return size
            raise ValueError('Google download unavailable')
        except Exception:
            path.unlink(missing_ok=True);raise
