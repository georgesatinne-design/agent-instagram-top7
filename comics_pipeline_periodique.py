"""Comics autonomes: hebdo Top 5.
Les fichiers BD/MANGA et le moteur graphique partagé ne sont jamais modifiés.
"""
from __future__ import annotations
import preparation_privee as prive
import os
import argparse, datetime as dt, io, json
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo
import requests
from PIL import Image
from comics_sources_periodiques import collect_one,fetch,image_url,SourceError,HEADERS,IMAGE_HOSTS,normal
from comics_score_periodique import calculer
from comics_visual_periodique import render
from sources.couvertures import cover_path,search_google_books,meme_livre
from illyadera_covers import resolve_cover
from media_integrite import valid_cover,save_png

VERSION='comics_top5_top7_2026_v1'

def save(path,data):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    from media_integrite import atomic_bytes
    atomic_bytes(p,(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf8'))

def load(path):
    try:return json.loads(Path(path).read_text(encoding='utf8'))
    except (ValueError,OSError):return None

def update_evolution(data,previous):
    for item in data['titres']:item['mouvement']='NON DOCUMENTÉ'
    data['variations_verifiees']=False
    if not previous or previous.get('cadence')!=data['cadence'] or previous.get('mode_interne')!=data.get('mode_interne'):
        return
    current=data.get('edition','');prior=previous.get('edition','')
    if data['cadence']=='HEBDO':
        expected=dt.date.fromisocalendar(data['annee'],data['semaine'],1)-dt.timedelta(days=7)
        a=expected.isocalendar()
        if prior!=f'COMICS_HEBDO_{a.year}_W{a.week:02d}':return
    prior_map={normal(b['titre']):b['rang'] for b in previous.get('titres',[])}
    for item in data['titres']:
        old=prior_map.get(normal(item['titre']))
        if old is None:item['mouvement']='NOUVEAU'
        elif old==item['rang']:item['mouvement']='STABLE'
        else:item['mouvement']=f'{old-item["rang"]:+d} PL.'
    data['variations_verifiees']=True

def _download_one(book,folder,*,getter=requests.get,searcher=search_google_books):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    path=cover_path(folder,book['titre'])
    if valid_cover(path,max_pixels=16_000_000):
        return {'rang':book['rang'],'ok':True,'origine':'cache_local'}
    url=book.get('couverture_candidate_url') or ''
    urls=[]
    if image_url(url,url) and meme_livre(book['titre'],book.get('couverture_reference',book['titre'])):
        urls.append((url,book['titre']))

    allowed=IMAGE_HOSTS|{'books.google.com','books.google.fr','books.googleusercontent.com',
        'books.google.co.uk','books.google.de','books.googleusercontent.fr','media.hachette.fr'}
    for url,reference in urls:
        u=urlparse(url)
        if u.scheme!='https' or u.hostname not in allowed:continue
        try:
            r=getter(url,headers=HEADERS,timeout=25,allow_redirects=True)
            r.raise_for_status()
            dest=urlparse(getattr(r,'url',url))
            if dest.scheme!='https' or dest.hostname not in allowed:continue
            if len(r.content)>4_000_000:continue
            mime=(r.headers.get('Content-Type') or '').partition(';')[0].strip().lower()
            if mime and not mime.startswith('image/'):continue
            with Image.open(io.BytesIO(r.content),formats=['JPEG','PNG','WEBP']) as im:
                if getattr(im,'is_animated',False) or im.width<180 or im.height<250 or im.width*im.height>16_000_000:continue
                im.load()
                original=prive.conserver(r.content,getattr(r,'url',url),nature='couverture')
                save_png(im,path)
                return dict(rang=book['rang'],ok=True,origine=url,format_verifie=im.format,
                            mime_absent=not mime,original_sha256=original)
        except (requests.RequestException,OSError,ValueError):continue
    # Dernière chance: une couverture de catalogue avec titre et édition conformes.
    try:alternate=searcher(book)
    except Exception:alternate=None
    if alternate and alternate.get('url') and meme_livre(book['titre'],alternate.get('reference','')):
        url=alternate['url'];u=urlparse(url)
        if u.scheme=='https' and u.hostname in allowed:
            try:
                r=getter(url,headers=HEADERS,timeout=22,allow_redirects=True);r.raise_for_status()
                dest=urlparse(getattr(r,'url',url))
                if dest.scheme=='https' and dest.hostname in allowed and len(r.content)<4_000_000 and r.headers.get('Content-Type','').lower().startswith('image/'):
                    with Image.open(io.BytesIO(r.content)) as im:
                        if im.width>=180 and im.height>=250 and im.width*im.height<=16_000_000:
                            prive.conserver(r.content,getattr(r,'url',url),nature='couverture');save_png(im,path)
                            return {'rang':book['rang'],'ok':True,'origine':url}
            except (requests.RequestException,OSError,ValueError):pass
    if os.environ.get('ILLYADERA_MULTI_COVER_ON')=='1':
        extra=resolve_cover(book,folder)
        if extra['ok']:
            return {'rang':book['rang'],'ok':True,'origine':extra['source']}
        return {'rang':book['rang'],'ok':False,'origine':extra['raison'],'tentatives':extra['essais']}
    return {'rang':book['rang'],'ok':False,'origine':'Couverture exacte indisponible ou trop petite'}

def _enrich_rolling(data,fetcher=fetch):
    if data['mode_interne'] not in ('BDFUGUE_HEBDO_30J',):return
    from comics_pipeline_auto import enrich_product
    from comics_sources_hebdo import CollectError
    from comics_sources_periodiques import BDFUGUE_HOSTS
    from urllib.parse import urlunparse
    for b in data['titres']:
        original=b.get('url_produit','');url=urlparse(original)
        if url.scheme!='https' or url.hostname not in BDFUGUE_HOSTS:continue
        for host in dict.fromkeys([url.hostname,'www.bdfugue.com','api.bdfugue.com']):
            candidate={**b,'url_produit':urlunparse(url._replace(netloc=host))}
            try:enrich_product(candidate,fetcher=fetcher)
            except (requests.RequestException,SourceError,CollectError,ValueError):continue
            if candidate.get('editeur'):
                b.update(candidate);break

def run_one(cadence,*,output=Path('sorties/comics_periodique'),history=Path('comics_history'),
            now=None,prebuilt=None,fetcher=fetch,covers_fn=None,skip_finalized=False,root=Path('.')):
    now=now or dt.datetime.now(ZoneInfo('Europe/Paris'));today=now.astimezone(ZoneInfo('Europe/Paris')).date()
    if cadence!='HEBDO':raise ValueError('Cadence inconnue')
    n=5
    try:
        data,proofs=prebuilt if prebuilt is not None else collect_one(cadence,now=now,fetcher=fetcher)
        if data['cadence']!=cadence or len(data['titres'])!=n:raise SourceError('Top incomplet')
    except (requests.RequestException,ValueError,SourceError) as exc:
        target=Path(output)/f'SANS_TOP{n}_{cadence}'
        state={'categorie':'COMICS','cadence':cadence,'pret_buffer':False,
            'motif':str(exc),'action':'AUCUN_POST_ENVOYE'}
        save(target/'ETAT.json',state)
        (target/'RAPPORT.md').write_text('# Comics: aucune publication\n\n'+str(exc)+'\n',encoding='utf8')
        return target
    if skip_finalized:
        from cadence_collecte import finalized
        reason=finalized(data['edition'],root=root,version=VERSION,now=now)
        if reason:
            out=Path(output)/data['edition']
            save(out/'ETAT.json',{'categorie':'COMICS','cadence':cadence,'edition':data['edition'],
                'pret_buffer':False,'action':reason})
            return out
    _enrich_rolling(data,fetcher=fetcher)
    previous=load(Path(history)/cadence.lower()/'dernier_classement.json')
    if prive.active() and cadence=='HEBDO':
        from autonomie.concordance import precedent_prive
        previous=precedent_prive(root,'COMICS_HEBDO',data.get('debut_ventes')) or previous
    update_evolution(data,previous)
    out=Path(output)/data['edition'];vis=out/'COMICS';folder=vis/'couvertures'
    import hashlib
    audit=vis/'AUDIT_COUVERTURES.json'
    preceding={x.get('rang'):x for x in (load(audit) or {}).get('controles',[])}
    cover_checks=[]
    for book in data['titres']:
        check=(covers_fn or _download_one)(book,folder)
        old=preceding.get(book['rang'],{})
        if check.get('ok'):
            key=hashlib.sha256(cover_path(folder,book['titre']).read_bytes()).hexdigest()
            if check.get('origine')=='cache_local' and old.get('sha256')==key:
                check=dict(old,reutilisee=True)
            check.update(sha256=key,titre=book['titre'])
            if old.get('ok') is False:check['incident_resolu']=old.get('origine')
        cover_checks.append(check)
    score=calculer(data,proofs,cover_checks,today=today)
    data['qualite_editoriale']=score
    save(out/'classement_comics.json',data)
    save(out/'preuves_comics.json',proofs)
    save(out/'SCORE_PUBLICATION.json',score)
    save(vis/'AUDIT_COUVERTURES.json',{'controles':cover_checks})
    drawing=render(data,vis,folder,watermark=not score['autorise_publication'])
    ready=bool(score['autorise_publication'] and not drawing['missing'])
    state={'categorie':'COMICS','cadence':cadence,'edition':data['edition'],
        'pret_buffer':ready,'score_qualite_editoriale':score['valeur'],'seuil':70.0,
        'pages':drawing['pages'],'couvertures':sum(bool(x['ok']) for x in cover_checks),
        'action':'CARROUSEL_PRET' if ready else 'NON_PUBLIABLE'}
    save(out/'ETAT.json',state)
    save(vis/'post_manifest.json',{'category':'COMICS','cadence':cadence,'edition':data['edition'],
        'version_contenu':VERSION,'pages':drawing['files'],'quality':score,
        'ready_to_stage':ready,'source_validated':ready})
    (out/'RAPPORT.md').write_text(
        f'# Audit interne comics {cadence}\n\n- Édition : {data["edition"]}\n'
        f'- Score : {score["valeur"]}/100 (non probabiliste)\n'
        f'- Sources : {data["url_source"]}\n- Couvertures : {state["couvertures"]}/{n}\n'
        f'- Pages : {state["pages"]}/{n+1}\n- Buffer autorisé : {ready}\n',encoding='utf8')
    return out

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--cadence',choices=('HEBDO',),default='HEBDO')
    p.add_argument('--sortie',type=Path,default=Path('sorties/comics_periodique'))
    p.add_argument('--historique',type=Path,default=Path('comics_history'))
    p.add_argument('--skip-finalized',action='store_true')
    a=p.parse_args()
    for cad in (a.cadence,):
        out=run_one(cad,output=a.sortie,history=a.historique,skip_finalized=a.skip_finalized)
        print((out/'ETAT.json').read_text(encoding='utf8'))

if __name__=='__main__':main()
