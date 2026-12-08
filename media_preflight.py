"""Contrôle du véritable PNG public avant toute réservation Buffer."""
from io import BytesIO
from urllib.parse import urlparse,unquote
import time
import requests
from PIL import Image

MAX_BYTES=12_000_000
SIZE=(1080,1350)
STORY_SIZE=(1080,1920)

def _url(value):
    p=urlparse(value)
    if (p.scheme!='https' or p.hostname!='raw.githubusercontent.com' or p.username or p.password
            or p.port not in (None,443) or p.query or p.fragment):
        raise ValueError('Média GitHub public HTTPS obligatoire')
    path=unquote(p.path)
    parts=path.split('/')[1:]
    if len(parts)<4 or any(not x or x in ('.','..') or '\\' in x or any(ord(c)<32 for c in x) for x in parts):
        raise ValueError('Chemin média non valide')
    return value

def _valid_png(response,size=SIZE):
    if response.status_code!=200 or response.headers.get('Content-Type','').split(';',1)[0].strip().lower()!='image/png':
        return False
    length=response.headers.get('Content-Length')
    if length is not None:
        try:
            if not 0<int(length)<=MAX_BYTES:return False
        except (ValueError,TypeError):return False
    data=bytearray();deadline=time.monotonic()+25
    for chunk in response.iter_content(chunk_size=65536):
        if time.monotonic()>deadline or len(data)+len(chunk)>MAX_BYTES:return False
        data.extend(chunk)
    try:
        if length is not None and len(data)!=int(length):return False
        with Image.open(BytesIO(data)) as im:
            if im.format!='PNG' or im.size!=size:return False
            im.verify()
        with Image.open(BytesIO(data)) as im:im.load()
        return True
    except (OSError,ValueError,SyntaxError,Image.DecompressionBombError):return False

def verify_public_assets(assets, *, getter=requests.get, attempts=3, pause=time.sleep, size=SIZE):
    if size not in (SIZE,STORY_SIZE):raise ValueError('Format Instagram non autorisé')
    if not isinstance(assets,list) or not 1<=len(assets)<=10:
        raise ValueError('Nombre de médias invalide')
    if type(attempts) is not int or not 1<=attempts<=6:raise ValueError('Nombre de tentatives invalide')
    urls=[_url(item['image']['url']) for item in assets]
    if len(set(urls))!=len(urls):raise ValueError('Médias publics dupliqués')
    for url in urls:
        for attempt in range(attempts):
            ok=False
            try:
                response=getter(url,timeout=(4,12),stream=True,allow_redirects=False)
                try:
                    response.raise_for_status()
                    ok=_valid_png(response,size)
                finally:response.close()
            except requests.RequestException:
                pass
            if ok:break
            if attempt+1<attempts:pause(3)
        else:
            raise RuntimeError('Média public non vérifiable : aucun arbitrage Buffer '+url)
    return True
