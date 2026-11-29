"""Mémoire locale des couvertures vérifiées, indexée par ISBN et non par rang."""
import hashlib,json
from pathlib import Path
from urllib.parse import urlparse
from media_integrite import atomic_bytes,valid_cover
from illyadera_covers import isbn13,title_agrees

def read(path):
    try:
        x=json.loads(Path(path).read_text(encoding='utf8'))
        return x if isinstance(x,dict) else {}
    except (OSError,ValueError):return {}

def archive_candidate(book,archive):
    ean=isbn13(book)
    row=read(Path(archive)/'references_historiques.json').get(ean,{})
    if not isinstance(row,dict) or row.get('ean')!=ean or not title_agrees(book['titre'],row.get('titre','')):return None
    url=row.get('url','')
    p=urlparse(url)
    if p.scheme!='https' or p.hostname!='cdn.bede.fr' or not p.path.startswith('/box/') or '/media/manga/' not in p.path:return None
    if not title_agrees(book['titre'],row.get('reference','')):return None
    return {'url':url,'reference':row['reference']}

def restore(book,archive,target):
    ean=isbn13(book)
    if not ean:return False
    folder=Path(archive)/'images';p=folder/(ean+'.png')
    meta=read(folder/(ean+'.json'))
    if meta.get('ean')!=ean or not title_agrees(book['titre'],meta.get('titre','')) or not meta.get('provenance'):return False
    try:
        if p.is_symlink() or p.stat().st_size>12_000_000 or not valid_cover(p):return False
        raw=p.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=meta.get('sha256'):return False
        atomic_bytes(target,raw);return True
    except OSError:return False

def remember(book,archive,target,provenance):
    ean=isbn13(book)
    if not ean or not isinstance(provenance,dict) or not provenance.get('url') or not valid_cover(target):return False
    if Path(target).stat().st_size>12_000_000:return False
    raw=Path(target).read_bytes()
    folder=Path(archive)/'images'
    atomic_bytes(folder/(ean+'.png'),raw)
    atomic_bytes(folder/(ean+'.json'),(json.dumps({'ean':ean,'titre':book['titre'],'provenance':provenance,'sha256':hashlib.sha256(raw).hexdigest()},ensure_ascii=False,indent=2)+'\n').encode())
    return True
