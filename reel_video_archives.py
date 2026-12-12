"""Recherche bornée d'archives vidéo Commons; pas de téléchargement de réseaux sociaux.
Une vidéo de contexte doit confirmer les deux ancres de la scène et être CC0
ou explicitement réutilisable sans attribution selon une preuve éditoriale.
"""
import preparation_privee as prive
import hashlib,json,subprocess
from pathlib import Path
from urllib.parse import urlparse
from PIL import Image
import requests

MAX_BYTES=25_000_000
def eligible(row,scene):
    from anecdotes_auto.recherche_images import _match_candidate
    from anecdotes_auto.photos_reelles import _meta_value,BAD_SIGNS
    info=(row.get('imageinfo') or [{}])[0];meta=info.get('extmetadata') or {}
    title=row.get('title','')
    desc=' '.join((title,_meta_value(meta,'ImageDescription'),_meta_value(meta,'Artist'),_meta_value(meta,'Categories')))
    url=info.get('url','');p=urlparse(url)
    label=_meta_value(meta,'LicenseShortName').lower()
    if not (info.get('mime','').startswith('video/') or info.get('mime')=='application/ogg') or not (p.scheme=='https' and p.hostname=='upload.wikimedia.org' and not p.username and not p.password):return False
    if not 0<info.get('size',0)<=MAX_BYTES or BAD_SIGNS.search(desc):return False
    if not prive.active() and not ('cc0' in label or 'cc-zero' in label):return False
    return _match_candidate({'meta_text':desc},scene)

def search(scene,session):
    from anecdotes_auto.photos_reelles import API,UA
    query=scene[2]+' filetype:video'
    r=session.get(API,params={'action':'query','format':'json','generator':'search','gsrnamespace':6,'gsrsearch':query,'gsrlimit':12,'prop':'imageinfo','iiprop':'url|mime|size|extmetadata'},headers={'User-Agent':UA},timeout=(4,9))
    r.raise_for_status()
    return [p for p in r.json().get('query',{}).get('pages',{}).values() if eligible(p,scene)]

def extract(row,session,folder,scene):
    from anecdotes_auto.photos_reelles import UA
    info=row['imageinfo'][0]
    source=folder/'archive_input'
    h=hashlib.sha256();n=0
    with session.get(info['url'],headers={'User-Agent':UA},stream=True,allow_redirects=False,timeout=(4,12)) as r:
        if r.status_code!=200:raise ValueError('Téléchargement vidéo non confirmé')
        with source.open('wb') as f:
            for chunk in r.iter_content(65536):
                n+=len(chunk)
                if n>MAX_BYTES:raise ValueError('Archive trop volumineuse')
                h.update(chunk);f.write(chunk)
    # Décodage réel: 3 secondes au maximum, sans la bande-son originale.
    result=subprocess.run(['ffmpeg','-hide_banner','-v','error','-xerror','-threads','2','-i',str(source),'-t','3','-an','-vf','fps=30,scale=600:600:force_original_aspect_ratio=decrease,pad=600:600:(ow-iw)/2:(oh-ih)/2','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],check=True,capture_output=True,timeout=40)
    raw=result.stdout;size=600*600*3
    frames=[Image.frombytes('RGB',(600,600),raw[i:i+size]) for i in range(0,len(raw)-size+1,size)]
    if len(frames)<30:raise ValueError('Extrait trop court')
    from anecdotes_auto.photos_reelles import _meta_value
    meta=info.get('extmetadata') or {}
    label=_meta_value(meta,'LicenseShortName') or prive.INCONNU
    if prive.active():
        prive.conserver(source.read_bytes(),info['url'],notice=info.get('descriptionurl'),titre=row['title'],licence=label,auteur=_meta_value(meta,'Artist'))
    return {'frames':frames,'proof':{'page':scene[0],'title':row['title'],'notice':info.get('descriptionurl'),'source':info['url'],'sha256':h.hexdigest(),'licence':label if prive.active() else 'CC0','duration':len(frames)/30,'pertinence':scene[2]}}
def find(fact,folder):
    from anecdotes_auto.recherche_images import SCENES
    scenes=SCENES.get(fact['id']) or SCENES.get(fact['id'].split('-')[0]) or []
    out={}
    with requests.Session() as session:
        for scene in [x for x in scenes if x[0] in (2,3,4)][:2]:
            try:
                for row in search(scene,session)[:2]:
                    try:
                        out[scene[0]]=extract(row,session,folder,scene)
                        return out # un extrait par vidéo pour limiter temps et mémoire
                    except (OSError,ValueError,KeyError,subprocess.SubprocessError,requests.RequestException) as exc:print('REEL_CLIP_REJECT',type(exc).__name__)
            except (OSError,ValueError,KeyError,TypeError,requests.RequestException) as exc:print('REEL_CLIP_SEARCH',type(exc).__name__)
    return out
