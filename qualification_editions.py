"""Rejeu des éditions d'origine dans un dossier vide, sans réseau ni état de production.

python -m qualification_editions CHEMIN_ARCHIVE_PRIVEE DOSSIER_NEUF
"""
import argparse
import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path

from PIL import Image
from sources.collecte import parse_bdzoom
from sources.couvertures import cover_path
from manga_sources_hebdo import parse_top200, pub_date, _period_for_article
from actus_9e_art.collecte import article, select
from actus_9e_art.recoupement import recouper
from actus_9e_art.illustrations import resolve_all
from actus_9e_art.design_news import render
from visual_top7 import render_top7


def require(ok, message):
    if not ok:raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def original(root,url):
    path=root/'documents'/(hashlib.sha256(url.encode()).hexdigest()+'.gz')
    if not path.exists():return None
    with gzip.open(path) as raw:
        data=raw.read(8_000_001)
    require(len(data)<=8_000_000,'Document trop volumineux')
    return data


def livres_verifies(html,proof,root):
    if not proof.get('primaire_requis'):return parse_top200(html)
    from autonomie.concordance import document
    control=proof['controle_edistat']
    require(control['etat']=='ORDRE_ISBN_CONCORDANT','Preuve primaire absente')
    return parse_top200(html,edistat=document(root,control['page_sha256']),periode=proof['periode_ventes'])


def verifier_manga(html,edition,proof,*,root=None):
    published=pub_date(html)
    dates=list(_period_for_article(html,published))
    require(published.isoformat()==edition['date_publication'] and
            dates==[edition['debut_ventes'],edition['fin_ventes']]==proof['periode_ventes'],'Période ou publication divergente')
    import preparation_privee as prive
    books=livres_verifies(html,proof,root or prive.ROOT)
    require(len(books)==200 and len({b['ean'] for b in books})==200,'Top 200 incomplet ou dupliqué')
    require([b['rang_general'] for b in books]==list(range(1,201)),'Rangs Edistat discontinus')
    require([(r['ean'],r['rang']) for r in proof['rangs_generaux']]==
            [(r['ean'],r['rang_general']) for r in books],'Top 200 modifié')
    audit=proof['audit_genre']
    require(not audit['indetermines'] and all(x['statut']=='NON_MANGA' for x in audit['details']),
            'Classification incomplète')
    excluded={x['ean'] for x in audit['details']}
    selected=[b for b in books if b['ean'] not in excluded][:7]
    require(len(excluded)==len(audit['details'])==selected[-1]['rang_general']-7,'Périmètre de genre incomplet')
    for b in audit['details']:
        require(books[b['rang_general_livres']-1]['ean']==b['ean'],'ISBN écarté au mauvais rang')
    for pos,(book,row) in enumerate(zip(selected,edition['titres'],strict=True),1):
        require((pos,book['ean'],book['rang_general'])==(row['rang'],row['ean'],row['rang_general_livres'])
                and row.get('preuve_genre'),'Ordre ou ISBN manga divergent')


def classement(folder,out):
    saved=read(folder/'source.json')
    module=folder.parent.name
    require(saved['categorie']==module and saved['fin_ventes']==folder.name,'Édition déplacée')
    html=original(folder.parents[1],saved['url_source']).decode()
    if module=='BD':
        current=parse_bdzoom(html,saved['url_source'])
        require(current['titres'][:7]==saved['titres'] and all(saved[k]==current[k]
                for k in ('debut_ventes','fin_ventes')),'Tableau BD divergent')
    else:
        verifier_manga(html,saved,read(folder/'preuves.json'))
    images=[cover_path(folder/'images',row['titre']) for row in saved['titres']]
    require(len({digest(f) for f in images})==7,'Couvertures répétées')
    render_top7(saved,out,folder/'images',use_watermark=bool(saved.get('catalogue_seul')))
    result=read(out/'post_manifest.json')
    require(not result['missing_covers'],'Couverture manquante')
    return result['pages'],dict(debut=saved['debut_ventes'],fin=saved['fin_ventes'],
        source=saved['url_source'],titres=saved['titres'],images=[digest(p) for p in images],
        catalogue_seul=bool(saved.get('catalogue_seul')))


def actualites(folder,out):
    root=folder.parents[1]
    day=dt.date.fromisoformat(folder.name)
    require(day.weekday()==0,'Édition hors lundi')
    pool=[]
    for url in read(root/'articles.json'):
        html=original(root,url).decode()
        item=article(html,url)
        if not item or not 1<=(day-dt.date.fromisoformat(item['date'])).days<=7:continue
        refs=recouper(item,html,lambda u:original(root,u))
        if refs:item['documents_concordants']=refs
        pool.append(item)
    items=select(pool,day,version=3)  # Barème de production du corpus historique PR 40.
    proofs=read(folder/'images.json')
    require(len({r['sha256'] for r in proofs})==len(proofs)==5,'Illustrations répétées')
    resolved={}
    for r in proofs:
        path=folder/'images'/(r['sha256']+'.jpg')
        require(path.parent==folder/'images' and digest(path)==r['sha256'],'Image altérée')
        resolved[r['article']]=(path,r)
    require({x['url'] for x in items}==set(resolved),'Sélection modifiée, visuels à reprendre')
    paths,ordered=resolve_all(items,out,resolved=resolved)
    pages=render(items,out,day,illustrations=paths,proofs=ordered)
    return pages,dict(debut=str(day-dt.timedelta(days=7)),fin=str(day-dt.timedelta(days=1)),
                      sujets=items,images=ordered,candidats=len(pool))


def rejouer(root,out):
    require(root.resolve()!=out.resolve() and not out.exists(),'Choisir une destination neuve')
    require(not any(f.is_symlink() for f in root.rglob('*')),'Lien symbolique interdit')
    out.mkdir(mode=0o700,parents=True)
    for module in ('ACTUS','MANGA','BD'):
        folders=sorted((root/module).glob('20??-??-??'))
        require(len(folders)>=3,'Moins de trois éditions '+module)
        for folder in folders:
            dest=out/module/folder.name
            dest.mkdir(parents=True)
            pages,record=(actualites if module=='ACTUS' else classement)(folder,dest)
            hashes={}
            for name in pages:
                with Image.open(dest/name) as image:
                    require(image.size==(1080,1350) and image.format=='PNG','Format inattendu')
                    image.verify()
                hashes[name]=digest(dest/name)
            require(len(set(hashes.values()))==(6 if module=='ACTUS' else 8),'Diapositives répétées')
            record.update(pages=hashes,diffusion=False)
            (dest/'edition.json').write_text(json.dumps(record,ensure_ascii=False,indent=2))
            print(module,folder.name,len(hashes),'pages',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('sortie',type=Path)
    opts=parser.parse_args()
    rejouer(opts.archive,opts.sortie)
