"""Enrichissement vidéo : alternatives éditoriales et recherche multi-source.
Les nouveaux visuels ne modifient ni le carrousel ni ses preuves."""
import preparation_privee as prive
from pathlib import Path
import hashlib,json
from PIL import Image,ImageOps

def enrich(fact,archives,root,target=6):
    from anecdotes_auto import photos_reelles as pr,recherche_images as ri
    from anecdotes_auto.visuels import _photo_hash
    from media_integrite import read_photo_cache,atomic_bytes
    import requests
    if len(archives)>=target:return archives
    state=Path(root)/'anecdotes_state'
    cache=state/'photos_authentiques'/'actifs_v5'
    cache.mkdir(parents=True,exist_ok=True)
    used={p.get('sha256') for _,p in archives.values()}
    notices={p.get('notice') for _,p in archives.values()}
    titles={p.get('title') for _,p in archives.values()}
    fingerprints=[_photo_hash(im) for im,_ in archives.values()]
    def accept(path,meta,page,role,reason):
        if not role or not reason or not 1<=int(page)<=5:return False
        if not prive.active() and not str(meta.get('licence','')).lower().startswith(('domaine public','public domain','cc0')):return False
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        notice=meta.get('url_commons') or meta.get('notice')
        title=meta.get('titre_commons') or meta.get('titre')
        if not notice or not title or digest!=meta.get('sha256') or digest in used or notice in notices or title in titles:return False
        if meta.get('illustration_IA') is not False:return False
        with Image.open(path) as src:art=ImageOps.exif_transpose(src).convert('RGB')
        if min(art.size)<160:return False
        fp=_photo_hash(art)
        if any((fp^h).bit_count()<=6 for h in fingerprints):return False
        art.thumbnail((1400,1400),Image.Resampling.LANCZOS)
        key=max(archives)+1 if max(archives)>=5 else 6
        archives[key]=(art,{'page':int(page),'role':role,'notice':notice,'sha256':digest,'title':title,'method':'archive_video_verifiee','pertinence':reason})
        used.add(digest);notices.add(notice);titles.add(title);fingerprints.append(fp)
        return True
    with requests.Session() as session:
        try:scenario=json.loads(pr.CATALOGUE.read_text(encoding='utf8')).get('scenarios',{}).get(fact['id'],{})
        except (OSError,ValueError):scenario={}
        attempts=0
        for op in scenario.get('visuels',[]):
            for alt in [op,*op.get('alternatives',[])]:
                if len(archives)>=target or attempts>=9:break
                candidate={**op,**alt};title=candidate.get('titre')
                if not title or title in titles or not candidate.get('pertinence'):continue
                attempts+=1
                try:
                    key=hashlib.sha256(title.encode()).hexdigest()[:22]
                    path=cache/(key+'.jpg');proof=path.with_suffix('.json')
                    meta=read_photo_cache(path,proof,expected_title=title)
                    if meta is None:
                        blob,meta=pr._fetch_file(session,title,candidate)
                        atomic_bytes(path,blob);pr.write(proof,meta)
                    accept(path,meta,op['page'],candidate.get('role'),candidate.get('pertinence'))
                except (OSError,ValueError,TypeError,KeyError,requests.RequestException,pr.PhotosIndisponibles) as exc:print('REEL_ARCHIVE_ALT',title,type(exc).__name__)
        # Nouvelle recherche pour les scènes précises, jamais une requête générique.
        scenes=ri.SCENES.get(fact['id']) or ri.SCENES.get(fact['id'].split('-')[0]) or []
        queries=0;downloads=0
        for scene in scenes:
            page,role,query,must,secondary=scene
            for provider in ('commons','openverse','loc'):
                if len(archives)>=target or queries>=5 or downloads>=8:break
                queries+=1
                try:results=ri._cached_search(provider,query,session,ri.CACHE)
                except (OSError,ValueError,KeyError,requests.RequestException,pr.PhotosIndisponibles) as exc:print('REEL_ARCHIVE_SEARCH',type(exc).__name__);continue
                for item in results[:18]:
                    if len(archives)>=target or downloads>=8:break
                    try:
                        if item.get('title') in titles or not ri._match_candidate(item,scene):continue
                        downloads+=1
                        path,meta=ri._file_from_candidate(item,session,ri.CACHE)
                        accept(path,meta,page,role,'Correspondance titre/description avec les deux ancres de la scène : '+query)
                    except (OSError,ValueError,TypeError,KeyError,requests.RequestException,pr.PhotosIndisponibles) as exc:print('REEL_ARCHIVE_SEARCH_IMAGE',type(exc).__name__)
    return archives
