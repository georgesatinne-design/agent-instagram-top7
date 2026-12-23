"""Relecture locale des pièces produites, sans confiance dans le score de préparation."""
import datetime as dt
import hashlib
import json
import re
from pathlib import Path


def document(root,sha,relative=None):
    if not isinstance(sha,str) or not re.fullmatch('[a-f0-9]{64}',sha):
        raise ValueError('EMPREINTE_SOURCE_INVALIDE')
    file=root/(relative or Path('originaux')/sha[:2]/(sha+'.bin'))
    if file.is_symlink() or not file.resolve().is_relative_to(root.resolve()):
        raise ValueError('CHEMIN_SOURCE_INVALIDE')
    raw=file.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=sha:raise ValueError('SOURCE_ALTEREE')
    return raw.decode()


def lire(path):
    return json.loads(path.read_text(encoding='utf8'))


def verifier(root,row,plan=None):
    kind=row['module']
    folder=(root/row['dossier']).resolve()
    if not folder.is_relative_to(root.resolve()):raise ValueError('DOSSIER_HORS_ATELIER')
    parent=folder.parent
    if kind=='ACTUS':
        from actus_9e_art.collecte import article,allowed
        day=dt.date.fromisoformat(row['date'])
        urls=plan['urls']
        if (len(set(urls))!=5 or len(urls)!=5 or day.weekday()!=0 or
                len({p['sha256'] for p in plan['preuves_images']})!=5):
            raise ValueError('ACTUS_INCOMPLETES')
        for url,item,proof in zip(urls,plan['sujets'],plan['preuves_images'],strict=True):
            if not allowed(url) or url!=item['url'] or proof['article']!=url:
                raise ValueError('ACTUS_PROVENANCE')
            fresh=article(document(root,item['page_sha256']),url)
            if (not fresh or any(fresh[k]!=item[k] for k in ('date','title','body'))
                    or not 1<=(day-dt.date.fromisoformat(fresh['date'])).days<=7):
                raise ValueError('ACTUS_DIVERGENCE')
        return
    if kind=='MANGA':
        from qualification_editions import verifier_manga
        data=lire(parent/'classement_manga.json')
        proof=lire(parent/'preuves_manga.json')
        verifier_manga(document(root,row['releve']['page_sha256']),data,proof,root=root)
        control=proof.get('controle_edistat',{})
        if control.get('etat')=='ORDRE_ISBN_CONCORDANT':
            from sources.edistat import comparer
            rows=comparer(document(root,control['page_sha256']),proof['periode_ventes'],proof)
            for book in data['titres']:
                r=rows[book['rang_general_livres']-1]
                if (r['rang_general_livres'],r['auteurs'],r['editeur'])!=(
                        book['rang_edistat'],book['auteurs_edistat'],book['editeur_edistat']):
                    raise ValueError('MANGA_EDISTAT_DIVERGENT')
    elif kind=='BD':
        from sources.collecte import parse_bdzoom,releve_livres_hebdo,LIVRES_HEBDO
        data=lire(parent/'snapshot_bd_verifie.json')
        sha=row['releve']['page_sha256']
        from sources.edistat import MODE,selection
        if data.get('nature_classement')==MODE:
            from qualification_editions import verifier_manga
            from sources.couvertures import cover_path
            proof=lire(parent/'preuves_edistat.json')
            verifier_manga(document(root,data['preuve_manga']),proof['manga'],proof['proof'],root=root)
            parsed=selection(document(root,sha),proof['manga'],proof['proof'])
            if any(data[k]!=v for k,v in parsed.items()):raise ValueError('EDISTAT_DIVERGENCE')
            checks=lire(folder/'AUDIT_COUVERTURES.json')
            if len({c['sha256'] for c in checks})!=7:raise ValueError('BD_DOUBLON')
            for book,check in zip(parsed['titres'],checks,strict=True):
                image=cover_path(folder/'couvertures',book['titre'])
                if (hashlib.sha256(image.read_bytes()).hexdigest()!=check['sha256']
                        or book['ean']!=check['ean'] or '/'+book['ean']+'-' not in check['url']):
                    raise ValueError('BD_ISBN_COUVERTURE')
        else:
            path=Path('sorties/hebdomadaire/releves')/data['fin_ventes']/sha/'page.bin'
            html=document(root,sha,path)
            url=row['releve']['url']
            parsed=releve_livres_hebdo(html) if url==LIVRES_HEBDO else parse_bdzoom(html,url)
            if parsed['titres'][:7]!=data['titres'][:7] or any(parsed[k]!=data[k] for k in ('debut_ventes','fin_ventes','url_source')):
                raise ValueError('BD_DIVERGENCE')
    elif kind=='COMICS_HEBDO':
        from comics_sources_periodiques import parse_mdcu_article
        from sources.couvertures import cover_path
        data=lire(parent/'classement_comics.json')
        proof=lire(parent/'preuves_comics.json')
        html=document(root,proof['page_sha256'])
        parsed=parse_mdcu_article(html,proof['source_principale'],cadence='HEBDO')
        if any(parsed[k]!=data[k] for k in ('debut_ventes','fin_ventes','date_article','url_source','edition')):
            raise ValueError('COMICS_PERIODE')
        checks=lire(folder/'AUDIT_COUVERTURES.json')['controles']
        hashes=set()
        for book,source,check in zip(data['titres'],parsed['titres'],checks,strict=True):
            if any(book[k]!=source[k] for k in ('rang','titre','editeur')):
                raise ValueError('COMICS_RANG')
            image=cover_path(folder/'couvertures',book['titre'])
            sha=hashlib.sha256(image.read_bytes()).hexdigest()
            if sha!=check['sha256'] or sha in hashes or check['rang']!=book['rang']:
                raise ValueError('COMICS_COUVERTURE')
            hashes.add(sha)
    else:raise ValueError('FORMAT_INATTENDU')
    if row['periode_source']!=[data['debut_ventes'],data['fin_ventes']]:
        raise ValueError('PERIODE_VISUEL_DIVERGENTE')

def precedent_prive(root,kind,start):
    """Réutiliser le classement local réellement vérifié de la semaine N-1.
    Le reçu de diffusion n'est ni nécessaire ni fabriqué.
    """
    import preparation_privee as prive
    if not prive.active():return None
    root=Path(root).resolve()
    try:
        end=dt.date.fromisoformat(start)-dt.timedelta(days=1)
    except (ValueError,TypeError):return None
    expected=[(end-dt.timedelta(days=6)).isoformat(),end.isoformat()]
    names={'MANGA':'classement_manga.json','COMICS_HEBDO':'classement_comics.json'}
    if kind not in names:return None
    for path in sorted((root/'sorties/validation').glob('*/validation.json'),reverse=True):
        try:
            row=lire(path)
            if (row.get('module')!=kind or row.get('periode_source')!=expected
                    or row.get('diffusion') is not False or row.get('concordance')!=1
                    or row.get('periode_a_confirmer') or row.get('glissant')):continue
            folder=(root/row['dossier']).resolve()
            if not folder.is_relative_to(root):continue
            verifier(root,row)
            previous=lire(folder.parent/names[kind])
            if [previous.get('debut_ventes'),previous.get('fin_ventes')]==expected:return previous
        except (OSError,ValueError,KeyError,TypeError,RuntimeError,AttributeError,IndexError):continue
    return None
