"""Audit de genre pour les livres mieux vendus que le septième manga.

Ne confond pas : apparier un ISBN, reconnaître un genre, et établir le rang.
Une réponse API absente/ambiguë ne prouve JAMAIS qu'un livre n'est pas manga.
Aucune mutation Buffer. Aucun changement aux scripts BD.
"""
from __future__ import annotations
import datetime as dt
import json
import re
from xml.etree import ElementTree as ET
from urllib.parse import urlparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests

from manga_sources_hebdo import norm, EvidenceError, match_titles

GOOGLE = 'https://www.googleapis.com/books/v1/volumes'
OPENLIBRARY = 'https://openlibrary.org/api/books'
BNF_SRU = 'https://catalogue.bnf.fr/api/SRU'
HEADERS = {'User-Agent': 'AgentMangaFrance/2.0 (verification bibliographique)' }
# Ne jamais considérer « roman graphique » comme preuve que le livre n'est pas manga.
MANGA_WORDS = ('manga', 'shonen', 'shonen', 'shojo', 'shoujo', 'seinen', 'josei', 'manhwa')
NON_MANGA_GENRES = (
    # Marques SPECIFIQUES d'un genre non-manga. 'fiction' ou 'histoire' seuls
    # sont trop larges : un manga peut traiter d'histoire ou être une fiction.
    'romance', 'thriller', 'biographie', 'biography', 'political science',
    'science politique', 'cuisine', 'cookbook', 'livre de cuisine',
    'developpement personnel', 'self help', 'essai politique',
    'romans', 'roman', 'novel', 'poesie', 'poetry', 'theatre', 'theater',
    'memoirs', 'memoires', 'récit de voyage', 'guide de voyage',
)


def _matches_isbn(info: dict, ean: str) -> bool:
    ids = info.get('industryIdentifiers') or []
    return any(str(x.get('identifier','')).replace('-','') == ean for x in ids if isinstance(x,dict))


def _genre_from_tokens(categories: list[str], *, exclusive=False) -> tuple[str,str]:
    """Return MANGA, NON_MANGA or INCERTAIN. Genre != statistical sales proof."""
    cleaned = [norm(c) for c in categories if isinstance(c,str)]
    joined = ' | '.join(cleaned)
    if any(re.search(r'\b'+re.escape(w)+r'\b',joined) for w in MANGA_WORDS):
        return 'MANGA', 'mention explicite manga dans catégories bibliographiques'
    # Comics, bande dessinée et graphic novel ne suffisent pas à EXCLURE manga.
    if re.search(r'\b(?:comic|comics|graphic novel|bande dessinee|bd|sequential art|illustrated)\b',joined):
        return 'INCERTAIN', 'BD/comics non spécifique : peut être manga'
    # Parent genre book categories can include non-manga comics in some catalogs;
    # require clearly non-graphic subject and precise bibliographic ISBN.
    if cleaned and any(re.search(r'\b'+re.escape(norm(w))+r'\b',joined) for w in NON_MANGA_GENRES):
        return 'NON_MANGA', 'catégories bibliographiques non graphiques explicites'
    return 'INCERTAIN', 'aucune catégorie suffisamment discriminante'


def google_isbn(ean: str, *, getter=requests.get) -> dict:
    try:
        r=getter(GOOGLE, params={'q':'isbn:'+ean,'maxResults':10, 'printType':'books'},headers=HEADERS,timeout=12)
        r.raise_for_status()
        raw=r.json()
        for hit in raw.get('items',[])[:10]:
            info=hit.get('volumeInfo') or {}
            if not _matches_isbn(info,ean):continue
            categories=info.get('categories') or []
            status,reason=_genre_from_tokens(categories)
            return {'statut':status,'raison':reason,'titres_catalogue':[info.get('title','')],
                    'categories':categories,'source':'Google Books ISBN',
                    'url':'https://books.google.com/books?vid=ISBN'+ean}
    except (requests.RequestException,ValueError,KeyError,TypeError):pass
    return {'statut':'INCERTAIN','raison':'ISBN exact non trouvé ou service indisponible','source':'Google Books ISBN'}


def openlibrary_isbn(ean: str, *, getter=requests.get) -> dict:
    try:
        r=getter(OPENLIBRARY,params={'bibkeys':'ISBN:'+ean,'jscmd':'data','format':'json'},headers=HEADERS,timeout=12)
        r.raise_for_status()
        v=r.json().get('ISBN:'+ean) or {}
        # Une absence du fichier ISBN = preuve insuffisante.
        if not v:return {'statut':'INCERTAIN','raison':'ISBN absent','source':'Open Library'}
        subjects=[x.get('name','') for x in (v.get('subjects') or []) if isinstance(x,dict)]
        status,reason=_genre_from_tokens(subjects)
        return {'statut':status,'raison':reason,'categories':subjects[:15],
                'source':'Open Library ISBN','url':v.get('url','')}
    except (requests.RequestException,ValueError,KeyError,TypeError):pass
    return {'statut':'INCERTAIN','raison':'Métadonnées non disponibles','source':'Open Library ISBN'}




def bnf_isbn(ean: str, *, getter=requests.get) -> dict:
    """Recherche ISBN/EAN exact dans le catalogue général de la BnF (SRU public).

    Une notice sans identifiant exact ou sans sujet de genre reste INCERTAINE.
    Aucune clé API ou inscription payante n'est nécessaire.
    """
    fallback={'statut':'INCERTAIN','raison':'Notice BnF absente ou genre indéterminé',
              'source':'BnF catalogue général SRU'}
    if not re.fullmatch(r'(?:978|979)\d{10}',str(ean)):
        return fallback
    try:
        r=getter(BNF_SRU,params={
            'version':'1.2','operation':'searchRetrieve',
            'query':f'bib.fuzzyISBN all "{ean}"',
            'recordSchema':'dublincore','maximumRecords':'5'
        },headers=HEADERS,timeout=16,allow_redirects=True)
        r.raise_for_status()
        final=urlparse(getattr(r,'url', BNF_SRU))
        if final.scheme!='https' or final.hostname!='catalogue.bnf.fr':return fallback
        if len(r.content)>1_500_000:return fallback
        tree=ET.fromstring(r.content)
        ns_srw='{http://www.loc.gov/zing/srw/}'
        ns_dc='{http://purl.org/dc/elements/1.1/}'
        for rec in tree.findall('.//'+ns_srw+'record'):
            raw_ids=[(n.text or '').strip() for n in rec.iter() if n.tag==ns_dc+'identifier']
            # La BnF peut exprimer des identifiants avec des tirets ou ISBN:...
            # Ne pas utiliser une notice générique d'une autre édition.
            digits=[''.join(re.findall(r'\d',i)) for i in raw_ids]
            if str(ean) not in digits and not any(str(ean) in d for d in digits):
                continue
            subjects=[(n.text or '').strip() for n in rec.iter() if n.tag==ns_dc+'subject']
            titles=[(n.text or '').strip() for n in rec.iter() if n.tag==ns_dc+'title']
            stat,why=_genre_from_tokens(subjects)
            return {'statut':stat,'raison':why, 'categories':subjects[:20],
                    'titres_catalogue':titles[:3], 'source':'BnF catalogue général SRU',
                    'url':f'https://catalogue.bnf.fr/rechercher.do?motRecherche={ean}'}
    except (requests.RequestException,ET.ParseError,ValueError,TypeError,AttributeError):
        pass
    return fallback


def merger(ean: str, candidates: list[dict]) -> dict:
    statuses={c['statut'] for c in candidates}
    if 'MANGA' in statuses and 'NON_MANGA' in statuses:
        return {'statut':'INCERTAIN','raison':'Sources bibliographiques contradictoires','sources':candidates}
    if 'MANGA' in statuses:return {'statut':'MANGA','raison':'Genre manga confirmé','sources':candidates}
    if 'NON_MANGA' in statuses:return {'statut':'NON_MANGA','raison':'Genre non-manga confirmé via ISBN','sources':candidates}
    return {'statut':'INCERTAIN','raison':'Catégorie bibliographique inconnue','sources':candidates}


def catalog_status(row: dict, *, google=google_isbn,
                   openlibrary=openlibrary_isbn, bnf=bnf_isbn) -> dict:
    ean=str(row['ean'])
    a=google(ean)
    # BnF : source française, interrogée quand Google Books est insuffisant.
    b=bnf(ean) if a.get('statut') != 'MANGA' else {'statut':'INCERTAIN','raison':'non interrogée','source':'BnF'}
    if a.get('statut')=='MANGA' or b.get('statut')=='MANGA':
        return merger(ean,[a,b])
    c=openlibrary(ean) if a.get('statut')!='NON_MANGA' and b.get('statut')!='NON_MANGA' else {'statut':'INCERTAIN','raison':'non interrogée','source':'Open Library'}
    return merger(ean,[a,b,c])


def genre_bede(row:dict, rows:list[dict]) -> dict | None:
    """Genre éditorial dans le chemin de couverture, titre/tome concordants.

    Bédé.fr n'est PAS la source de rang; nous n'employons ici que sa rubrique
    iconographique si elle est explicite et univoque.
    """
    matches=[x for x in rows if match_titles(row['titre_article'],x.get('alt',''))]
    if len(matches)!=1:return None
    url=(matches[0].get('cover_url') or '').lower()
    if '/media/manga/' in url:
        stat='MANGA'
    elif '/media/bd/' in url or '/media/comics/' in url:
        stat='NON_MANGA'
    elif '/media/albums/' in url:
        # Chez Bédé.fr, la catégorie 'albums' peut couvrir divers formats.
        # On ne l'exclut que pour des éditeurs / collections BD identifiés.
        b=norm(matches[0].get('alt',''))
        bd_imprints=('lucky comics','dupuis','dargaud', 'blake et mortimer',
                    'le lombard', 'mr tan', 'bayard jeunesse', 'bamboo',
                    'casterman', 'rue de sevres')
        if not any(p in b for p in bd_imprints):return None
        stat='NON_MANGA'
    else:return None
    return {'statut':stat,'raison':'Rubrique du catalogue Bédé.fr + titre et collection concordants',
            'source':'Bédé.fr / type de couverture','url':url}

def auditer(classement: dict, preuves: dict, *, cache: dict | None=None,
            resolver=catalog_status, limite_en_ligne=125) -> tuple[dict,dict,dict]:
    """N'audit que les inconnus AVANT le rang du 7e manga.

    Exception: un ISBN auparavant non-manga mais nouvellement manga doit être
    recontrôlé avant d'écarter le livre. Les entrées du cache sont datées,
    renouvelées après 90 jours. Ne préjuge pas des classements futurs.
    """
    if len(classement.get('titres',[]))!=7:
        raise EvidenceError('Sept mangas candidats requis')
    cache=dict(cache or {})
    bede_rows=preuves.get('bede_lignes') or []
    unknown=preuves.get('titres_anterieurs_sans_preuve_genre') or []
    # A seventh manga can legitimately rank 180th among all books. Validate
    # the population, then bound only the online work, not the valid input.
    if len(unknown)>193 or not 0<=limite_en_ligne<=200:
        raise EvidenceError('Population ou budget bibliographique invalide')
    last_rank=classement['titres'][-1]['rang_general_livres']
    ranks=[b.get('rang_general_livres') for b in unknown]
    if any(type(r) is not int or not 1<=r<last_rank for r in ranks) or len(set(ranks))!=len(ranks) or len({b['ean'] for b in unknown})!=len(unknown):
        raise EvidenceError('Population bibliographique incohérente')
    details=[]
    now=dt.date.today()
    def resolve_one(book,online):
        ean=str(book['ean'])
        cached=cache.get(ean) if isinstance(cache.get(ean),dict) else None
        fresh=False
        if cached and cached.get('statut') in ('MANGA','NON_MANGA'):
            try:fresh=0<=(now-dt.date.fromisoformat(cached.get('verifie_le',''))).days<=90
            except ValueError:pass
        bede_evidence=genre_bede(book,bede_rows)
        if fresh:result=cached
        elif online:result=merger(ean,[bede_evidence,resolver(book)]) if bede_evidence else resolver(book)
        elif bede_evidence:result=bede_evidence
        else:result={'statut':'INCERTAIN','raison':'Budget en ligne atteint ; à vérifier au prochain passage','source':'audit différé'}
        if not isinstance(result,dict) or result.get('statut') not in ('MANGA','NON_MANGA','INCERTAIN'):
            raise EvidenceError('Réponse du classificateur bibliographique invalide')
        return {'rang_general_livres':book['rang_general_livres'],
                'titre_article':book['titre_article'],'ean':ean, **result}
    # Les requêtes Google/Open Library sont indépendantes; borne stricte.
    def fresh_cached(book):
        c=cache.get(str(book['ean']))
        if not isinstance(c,dict) or c.get('statut') not in ('MANGA','NON_MANGA'):return False
        try:return 0<=(now-dt.date.fromisoformat(c.get('verifie_le',''))).days<=90
        except ValueError:return False
    remaining=limite_en_ligne;tasks=[]
    def audit_priority(book):
        c=cache.get(str(book['ean'])) or {}
        return (fresh_cached(book),str(c.get('verifie_le') or ''),book['rang_general_livres'])
    for book in sorted(unknown,key=audit_priority):
        online=remaining>0 and not fresh_cached(book)
        if online:remaining-=1
        tasks.append((book,online))
    with ThreadPoolExecutor(max_workers=5) as workers:
        details=list(workers.map(lambda task:resolve_one(*task),tasks))
    details.sort(key=lambda x:x['rang_general_livres'])
    for item in details:
        if item.get('source')=='audit différé' or (item.get('statut') in ('MANGA','NON_MANGA') and fresh_cached(item)):continue
        cache[item['ean']]={key:value for key,value in item.items()
                            if key not in ('rang_general_livres','titre_article','ean')}
        cache[item['ean']]['verifie_le']=now.isoformat()
    missed=[x for x in details if x['statut']=='MANGA']
    # Edition confirmed by the French publisher and ISBN-matched library
    # catalogue. Edistat sometimes provides only the subtitle of an album.
    canonical={'9782723488525':{'aliases':{'romance dawn','romance dawn a l aube d une grande aventure'},'title':'One Piece Tome 1','publisher':'Glénat','page':'https://www.glenat.com/glenat-manga/one-piece-edition-originale-tome-01-9782723488525/'}}
    def recovered(item):
        title=item['titre_article'];publisher=item.get('editeur','')
        edition=canonical.get(str(item['ean']))
        row={'rang_general_livres':item['rang_general_livres'],'titre':title,'ean':item['ean'],'editeur':publisher,'preuve_genre':'isbn_manga_confirme','mouvement':'NON DOCUMENTÉ'}
        if edition and norm(title) in edition['aliases']:
            row.update(titre=edition['title'],editeur=edition['publisher'],publisher_url=edition['page'])
        return row
    unresolved=[x for x in details if x['statut']=='INCERTAIN']
    if missed:
        # Correction automatique des oublis; aucune renumérotation fictive.
        combined=list(classement['titres'])
        for item in missed:
            combined.append(recovered(item))
        combined=sorted(combined,key=lambda x:x['rang_general_livres'])
        # Conserver une seule fois chaque édition EAN.
        unique={}
        for book in combined:unique.setdefault(book['ean'],book)
        top=sorted(unique.values(),key=lambda x:x['rang_general_livres'])[:7]
        for index,item in enumerate(top,1):item['rang']=index
        classement['titres']=top
    # Une découverte plus haut dans le Top200 réduit le périmètre de l'audit.
    # Ne pas déclarer incertains des ouvrages situés après le nouveau septième.
    last_rank=classement['titres'][-1]['rang_general_livres']
    details=[x for x in details if x['rang_general_livres']<last_rank and x['ean'] not in {b['ean'] for b in classement['titres']}]
    unresolved=[x for x in details if x['statut']=='INCERTAIN']
    if unresolved:
        status='A_VERIFIER'
        reason=f'{len(unresolved)} ouvrage(s) avant le rang 7 restent non classifiés avec certitude'
    else:
        status='TOP7_EDISTAT_VERIFIE'
        reason='Toutes les entrées mieux classées ont été catégorisées avec une preuve'
    # Ne pas prétendre qu un Top200 est une représentation parfaite de tous les
    # circuits de vente français. Il s agit du champ mesuré par Edistat.
    if missed:
        classement['variations_verifiees']=False
    classement['certification']=status
    classement['perimetre']='Sept premiers mangas identifiés dans le Top 200 Edistat/ActuaLitté en France'
    classement['methode']='Extraction Top 200, ISBN exact, classement des 7 premiers manga, vérification bibliographique des ouvrages précédents'
    classement['controle_genre_complet']=(status=='TOP7_EDISTAT_VERIFIE')
    classement['variations_verifiees']=bool(classement.get('variations_verifiees') and classement['controle_genre_complet'])
    if not classement['variations_verifiees']:
        for x in classement['titres']:x['mouvement']='NON DOCUMENTÉ'
    preuves['audit_genre']={
        'statut':status,'motif':reason,'avant_septieme_examines':len(details),
        'non_mangas_confirmes':sum(x['statut']=='NON_MANGA' for x in details),
        'mangas_possiblement_omis':missed,'indetermines':unresolved,
        'details':details,
        'limites':['Top 200 général (pas tout le marché)', 'Métadonnées publiques parfois incomplètes',
                   'Catégories bibliographiques non équivalentes aux ventes en caisse']}
    return classement,preuves,cache


def read_cache(path: Path) -> dict:
    try:
        p=Path(path)
        if p.exists():return json.loads(p.read_text(encoding='utf8'))
    except (ValueError,OSError):pass
    return {}


def write_json(path:Path,obj:dict):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
