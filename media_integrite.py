"""Intégrité commune des fichiers générés. Aucun accès réseau ni publication."""
import preparation_privee as prive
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
        if meta.get('preparation_privee') and not prive.active():return None
        if not prive.active() and str(meta['licence']).strip().upper().startswith('CC BY'):
            from image_policy import open_credit_license
            if not open_credit_license(meta['licence'],meta.get('licence_url'),meta.get('auteur')):return None
        if expected_title is not None and meta.get('titre_commons')!=expected_title:return None
        if expected_notice is not None and meta.get('url_commons')!=expected_notice:return None
        if Path(path).stat().st_size>12_000_000:return None
        if meta.get('sha256')!=hashlib.sha256(Path(path).read_bytes()).hexdigest():return None
        with Image.open(path) as im:
            if min(im.size)<340 or im.width*im.height>55_000_000:return None
            im.load()
        return meta
    except (OSError,ValueError,TypeError,Image.DecompressionBombError):return None


def local_file(folder,name):
    """Un manifeste ne peut pas lire hors de son dossier de livraison."""
    folder=Path(folder).resolve()
    if not isinstance(name,str) or not name or Path(name).name!=name or name in ('.','..') or '\\' in name:
        raise ValueError('Nom de fichier de livraison invalide')
    path=folder/name
    if path.is_symlink() or path.resolve().parent!=folder:
        raise ValueError('Fichier de livraison hors dossier')
    if not path.is_file():raise FileNotFoundError(path)
    return path

def verify_png(folder,name,*,size=(1080,1350)):
    """Contrôle complet, y compris les données compressées et les CRC PNG."""
    path=local_file(folder,name)
    try:
        with Image.open(path) as im:
            if im.format!='PNG' or im.size!=size:raise ValueError('Dimensions ou format incorrect')
            im.verify()
        with Image.open(path) as im:im.load()
    except (OSError,ValueError,Image.DecompressionBombError,SyntaxError) as exc:
        raise ValueError('PNG Instagram invalide : '+name) from exc
    return path

def verify_pages(folder,names,*,count,size=(1080,1350)):
    if not isinstance(names,list) or len(names)!=count or not all(isinstance(n,str) for n in names) or len(set(names))!=count:
        raise ValueError('Liste de pages incorrecte ou dupliquée')
    return [verify_png(folder,n,size=size) for n in names]
