"""Contrôle du Top 200 papier et sélection BD distincte du panel GfK."""
import datetime as dt
import hashlib
import json
import re
from bs4 import BeautifulSoup
from media_integrite import atomic_bytes
from manga_sources_hebdo import _explicit_period,norm
from manga_score_publication import ean_valide

URL='https://www.edistat.com/palmares.php'
MODE='BD_HORS_MANGA_TOP200'


def palmares(raw):
    soup=BeautifulSoup(raw,'html.parser')
    headings=[norm(h.get_text(' ',strip=True)) for h in soup.select('header')
              if 'top 200 ventes hebdomadaires marche' in norm(h.get_text(' ',strip=True))]
    if len(headings)!=1:raise ValueError('EDISTAT_PERIMETRE')
    week=re.search(r'semaine (\d{1,2}) du .* (20\d\d)$',headings[0])
    if not week:raise ValueError('EDISTAT_DATE')
    periods=_explicit_period(headings[0],int(week[2]))
    if len(periods)!=1 or dt.date.fromisoformat(periods[0][1]).isocalendar().week!=int(week[1]):
        raise ValueError('EDISTAT_SEMAINE')
    rows=[]
    for cell in soup.select('td.RANG'):
        tr=cell.parent
        label=tr.select_one('td.CAB13')
        if not label:raise ValueError('EDISTAT_FICHE')
        title=label.find_next_sibling('td')
        if not title:raise ValueError('EDISTAT_TITRE')
        name,_,ean=title.get_text(' ',strip=True).rpartition(' ')
        fields=[tr.select_one('td.'+c) for c in ('AUTEURS','SEGMENT','EDITEUR')]
        if not all(fields) or not name or not ean_valide(ean):raise ValueError('EDISTAT_ISBN')
        authors,segment,publisher=[x.get_text(' ',strip=True) for x in fields]
        rank=int(cell.get_text(strip=True))
        if rank!=len(rows)+1 and (not rows or rank!=rows[-1]['rang_general_livres']):
            raise ValueError('EDISTAT_RANG_INCOHERENT')
        rows.append(dict(position=len(rows)+1,rang_general_livres=rank,titre=name,ean=ean,
                         auteurs=authors,segment=segment,editeur=publisher))
    if len(rows)!=200 or len({x['ean'] for x in rows})!=200:
        raise ValueError('EDISTAT_RANGS')
    return list(periods[0]),rows


def comparer(raw,periode,proof):
    dates,rows=palmares(raw)
    if dates!=periode:raise ValueError('EDISTAT_PERIODE_DIFFERENTE')
    if [(x['position'],x['ean']) for x in rows]!=[(x['rang'],x['ean']) for x in proof['rangs_generaux']]:
        raise ValueError('EDISTAT_DIVERGENCE')
    return rows


def selection(raw,manga,proof):
    from manga_qualite import verifier_rangs
    verifier_rangs(manga,proof)
    dates=[manga['debut_ventes'],manga['fin_ventes']]
    rows=comparer(raw,dates,proof)
    exclusions={x['ean'] for x in manga['titres']}
    classifications={x['ean']:x for x in proof['audit_genre']['details']}
    result=[]
    for row in rows:
        if norm(row['segment'])!='bandes dessinees':continue
        isbn=row['ean']
        if isbn in exclusions:continue
        evidence=classifications.get(isbn,{})
        if evidence.get('statut')!='NON_MANGA' or not row['auteurs'] or not row['editeur']:
            raise ValueError('BD_GENRE_NON_DOCUMENTE')
        result.append(dict(row,rang=len(result)+1,mouvement='NON DOCUMENTÉ'))
        if len(result)==7:break
    if len(result)!=7:raise ValueError('BD_TOP_INCOMPLET')
    if len(set(r['rang_general_livres'] for r in result))!=7 or any(
            x['rang_general_livres']==result[-1]['rang_general_livres'] for x in rows[result[-1]['position']:]):
        raise ValueError('BD_EX_AEQUO')
    return dict(categorie='BD',source='Edistat',url_source=URL,nature_classement=MODE,
                perimetre='Top 200 livres papier France, segment BD hors mangas identifiés',
                debut_ventes=dates[0],fin_ventes=dates[1],publication_actualitte=manga['date_publication'],
                variations_verifiees=False,titres=result)


def charger(path):
    return json.loads(path.read_text(encoding='utf8'))


def enregistrer(path,data):
    atomic_bytes(path,json.dumps(data,ensure_ascii=False,indent=2).encode())


def relever(root,today,minimum,reader=None):
    import preparation_privee as prive
    from autonomie.references import lecture
    from autonomie.concordance import document
    from qualification_editions import verifier_manga
    if not prive.active():raise ValueError('Atelier privé requis')
    raw=(reader or lecture)(URL)
    dates,rows=palmares(raw)
    if dates[1]<=minimum or not 0<(today-dt.date.fromisoformat(dates[1])).days<=14:
        raise ValueError('AUCUNE_SEMAINE_PLUS_RECENTE')
    for file in sorted((root/'sorties/manga_production').glob('**/observation.json'),reverse=True):
        info=charger(file)
        if info.get('periode')!=dates or not info.get('page_sha256'):continue
        data=charger(file.parent/'classement_manga.json')
        proof=charger(file.parent/'preuves_manga.json')
        if proof['audit_genre']['indetermines']:continue
        html=document(root,info['page_sha256'])
        verifier_manga(html,data,proof,root=root)
        bd=selection(raw,data,proof)
        bd.update(page_sha256=prive.conserver(raw,URL,nature='palmares_edistat'),
                  observe_le=today.isoformat(),preuve_manga=info['page_sha256'])
        return bd,dict(manga=data,proof=proof)
    raise ValueError('AUCUN_AUDIT_ISBN_CONCORDANT')


def produire(dest,bd,justifications):
    from qualification_editions import livres_verifies
    from autonomie.concordance import document
    import preparation_privee as prive
    from illyadera_covers import resolve_cover
    from sources.couvertures import cover_path
    from visual_top7 import render_top7
    if not prive.active():raise ValueError('Atelier privé requis')
    html=document(prive.ROOT,bd['preuve_manga'])
    cards={x['ean']:x.get('image_fiche') for x in livres_verifies(html,justifications["proof"],prive.ROOT)}
    folder=dest/'BD'
    directory=folder/'couvertures'
    directory.mkdir(parents=True,exist_ok=True)
    enregistrer(dest/'preuves_edistat.json',justifications)
    audit=folder/'AUDIT_COUVERTURES.json'
    known={x['ean']:x for x in charger(audit)} if audit.exists() else {}
    checks=[]
    for book in bd['titres']:
        url=cards.get(book['ean'])
        if not url:raise ValueError('FICHE_ISBN_MANQUANTE')
        card=dict(url=url,titre=book['titre'])
        target=cover_path(directory,book['titre'])
        old=known.get(book['ean'],{})
        if target.is_file() and old.get('url')==url and old.get('sha256')==hashlib.sha256(target.read_bytes()).hexdigest():
            checks.append(old)
            continue
        import tempfile
        with tempfile.TemporaryDirectory() as work:
            from pathlib import Path
            result=resolve_cover(dict(book,fiche_classement=card),Path(work))
            if result.get('url')!=url:raise ValueError('BD_FICHE_DIVERGENTE')
            atomic_bytes(target,cover_path(Path(work),book['titre']).read_bytes())
        if not result.get('ok') or result.get('ean')!=book['ean']:raise ValueError('ILLUSTRATION_BD')
        sha=hashlib.sha256(cover_path(directory,book['titre']).read_bytes()).hexdigest()
        checks.append(dict(ean=book['ean'],url=result.get('url',url),sha256=sha))
    if len({c['sha256'] for c in checks})!=7:raise ValueError('DOUBLON_BD')
    enregistrer(audit,checks)
    render_top7(bd,folder,directory)


def completer_manga(data,proof,reader=None):
    """Le rang imprimé peut être ex æquo. La position reste l’ordre du fichier."""
    from autonomie.references import lecture
    import preparation_privee as prive
    from requests import RequestException
    try:
        raw=(reader or lecture)(URL)
        dates,rows=palmares(raw)
    except (ValueError,OSError,RequestException):
        proof['controle_edistat']={'etat':'INDISPONIBLE'}
        return
    if dates!=proof['periode_ventes']:
        proof['controle_edistat']=dict(etat='AUTRE_PERIODE',periode=dates)
        return
    comparer(raw,dates,proof)
    selected=data['titres']
    for book in selected:
        r=rows[book['rang_general_livres']-1]
        if book['ean']!=r['ean'] or norm(r['segment'])!='bandes dessinees':
            raise ValueError('MANGA_SEGMENT_OU_ISBN_DIVERGENT')
        book['rang_edistat']=r['rang_general_livres']
        book['auteurs_edistat']=r['auteurs']
        book['editeur_edistat']=r['editeur']
    cutoff=selected[-1]['rang_general_livres']
    if (len({x['rang_edistat'] for x in selected})!=7 or
            (cutoff<200 and rows[cutoff]['rang_general_livres']==selected[-1]['rang_edistat'])):
        raise ValueError('MANGA_EX_AEQUO')
    proof['controle_edistat']=dict(etat='ORDRE_ISBN_CONCORDANT',url=URL,periode=dates,
        page_sha256=prive.conserver(raw,URL,nature='palmares_edistat'),
        ex_aequo=[(r['position'],r['rang_general_livres']) for r in rows if r['position']!=r['rang_general_livres']])
