"""Intégrité commune des fichiers générés. Aucun accès réseau ni publication."""
import hashlib
import json
import os
import tempfile
from pathlib import Path
from PIL import Image

def atomic_bytes(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.'+path.name+'.',suffix='.tmp',delete=False) as out:
            tmp=Path(out.name);out.write(data)
        os.replace(tmp,path)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)

def save_png(image,path):
    import io
    buf=io.BytesIO()
    image.convert('RGB').save(buf,format='PNG',optimize=True)
    atomic_bytes(path,buf.getvalue())

def valid_cover(path,*,max_pixels=17_000_000):
    try:
        with Image.open(path) as im:
            if im.format!='PNG' or im.width<180 or im.height<250 or im.width*im.height>max_pixels:return False
            im.load()
            return True
    except (OSError,ValueError,Image.DecompressionBombError):return False

def read_photo_cache(path,proof,*,expected_title=None,expected_notice=None):
    try:
        meta=json.loads(Path(proof).read_text(encoding='utf8'))
        if not isinstance(meta,dict) or not meta.get('licence') or meta.get('illustration_IA') is True:return None
        if expected_title is not None and meta.get('titre_commons')!=expected_title:return None
        if expected_notice is not None and meta.get('url_commons')!=expected_notice:return None
        if Path(path).stat().st_size>12_000_000:return None
        if meta.get('sha256')!=hashlib.sha256(Path(path).read_bytes()).hexdigest():return None
        with Image.open(path) as im:
            if min(im.size)<340 or im.width*im.height>55_000_000:return None
            im.load()
        return meta
    except (OSError,ValueError,TypeError,Image.DecompressionBombError):return None
