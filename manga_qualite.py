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
    # Vérifier les contradictions entre les trois catalogues indépendants.
    b=bnf(ean)
    c=openlibrary(ean)
    if all(x['statut']=='INCERTAIN' for x in (a,b,c)) and (google,openlibrary,bnf)==(google_isbn,openlibrary_isbn,bnf_isbn):
        from manga_rayons import chercher,editeur_isbn
        extra=chercher(ean,row.get('catalogue_albums',())) or editeur_isbn(row)
        if extra:return merger(ean,[a,b,c,extra])
    return merger(ean,[a,b,c])


def genre_bede(row:dict, rows:list[dict]) -> dict | None:
    """Genre éditorial dans le chemin de couverture, titre/tome concordants.

    Bédé.fr n'est PAS la source de rang; nous n'employons ici que sa rubrique
    iconographique si elle est explicite et univoque.
    """
    matches=[x for x in rows if x.get('ean')==row.get('ean') and x.get('ean')]
    exact=bool(matches)
    if not exact:
        matches=[x for x in rows if not x.get('ean') and match_titles(row['titre_article'],x.get('alt',''))]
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
        if not any(p in b for p in bd_imprints) and not (
                exact and norm(row.get('segment_edistat') or '')=='bandes dessinees'
                and b.split()[-1] in ('drakoo','deman','morgen')):return None
        stat='NON_MANGA'
    else:return None
    return {'statut':stat,'raison':'Rubrique Bédé.fr et ISBN exact' if exact else 'Rubrique du catalogue Bédé.fr + titre et collection concordants',
            'source':'Bédé.fr / type de couverture','url':url}

def verifier_rangs(classement,preuves):
    """Les sept mangas et les exclusions doivent partitionner le début du Top 200."""
    from evolutions_ventes import full_ranks
    rows=preuves['rangs_generaux']
    ranks=full_ranks(rows)
    if not ranks or [x['rang'] for x in rows]!=list(range(1,201)):
        raise EvidenceError('Top 200 incomplet, en désordre ou dupliqué')
    top=classement['titres']
    details=preuves['audit_genre']['details']
    positions=[x['rang_general_livres'] for x in top]
    if (len(top)!=7 or [x['rang'] for x in top]!=list(range(1,8))
            or positions!=sorted(positions)
            or any(ranks.get(x['ean'])!=x['rang_general_livres'] for x in top+details)
            or sorted(x['rang_general_livres'] for x in top+details)!=list(range(1,positions[-1]+1))
            or any(x['statut'] not in ('NON_MANGA','INCERTAIN') for x in details)):
        raise EvidenceError('Rangs du Top 7 ou exclusions incohérents avec le Top 200')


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
    if len(unknown)>199:
        raise EvidenceError('Nombre d ouvrages non qualifiés anormal')
    details=[]
    now=dt.date.today()
    def resolve_one(book):
        ean=str(book['ean'])
        cached=cache.get(ean) if isinstance(cache.get(ean),dict) else None
        fresh=False
        if cached and cached.get('statut') in ('MANGA','NON_MANGA'):
            try:fresh=0<=(now-dt.date.fromisoformat(cached.get('verifie_le',''))).days<=90
            except (ValueError,TypeError):pass
        bede_evidence=genre_bede(book,bede_rows)
        # Une nouvelle rubrique explicite contradictoire impose un contrôle réel.
        if fresh and bede_evidence and bede_evidence['statut']!=cached['statut']:
            fresh=False
        segment=norm(book.get('segment_edistat') or '')
        outside=segment in {'litterature hors poche','litterature poche','essais references','vie pratique loisirs'}
        if outside and not bede_evidence and not (cached and (cached.get('conflit') or cached.get('statut')=='MANGA')):
            # Limité au segment de ce relevé, jamais réutilisé comme notice de catalogue.
            result=dict(statut='NON_MANGA',source='Edistat',raison=book['segment_edistat'])
        elif fresh:
            result=dict(cached)
        elif (bede_evidence and bede_evidence['raison']=='Rubrique Bédé.fr et ISBN exact'
              and not (cached and (cached.get('conflit') or cached.get('statut')=='MANGA'))):
            result=dict(bede_evidence,verifie_le=now.isoformat())
        else:
            resolved=resolver(dict(book,catalogue_albums=bede_rows)) if resolver is catalog_status else resolver(book)
            result=merger(ean,[bede_evidence,resolved]) if bede_evidence else resolved
            if isinstance(result,dict):
                result={**result,'verifie_le':now.isoformat()}
        if not isinstance(result,dict) or result.get('statut') not in ('MANGA','NON_MANGA','INCERTAIN'):
            raise EvidenceError('Réponse du classificateur bibliographique invalide')
        return {'rang_general_livres':book['rang_general_livres'],
                'titre_article':book['titre_article'],'ean':ean, **result}
    # Les requêtes Google/Open Library sont indépendantes; borne stricte.
    with ThreadPoolExecutor(max_workers=5) as workers:
        # Arrêter dès que le septième est situé et tous ses prédécesseurs examinés.
        positions=[x['rang_general_livres'] for x in classement['titres']]
        ordered=sorted(unknown,key=lambda b:b['rang_general_livres'])
        for i in range(0,len(ordered),10):
            boundary=sorted(positions)[6]
            batch=[b for b in ordered[i:i+10] if b['rang_general_livres']<boundary]
            if not batch:break
            if len(details)+len(batch)>limite_en_ligne:raise EvidenceError('Limite d audit ISBN atteinte')
            rows=list(workers.map(resolve_one,batch))
            details.extend(rows)
            positions.extend(r['rang_general_livres'] for r in rows if r['statut']=='MANGA')
    for item in details:
        if item.get('source')=='Edistat':continue
        cache[item['ean']]={key:value for key,value in item.items()
                            if key not in ('rang_general_livres','titre_article','ean')}
        # Garder la date de la dernière interrogation, pas celle de la lecture du cache.
        cache[item['ean']].setdefault('verifie_le',now.isoformat())
    missed=[x for x in details if x['statut']=='MANGA']
    unresolved=[x for x in details if x['statut']=='INCERTAIN']
    if missed:
        # Correction automatique des oublis; aucune renumérotation fictive.
        combined=list(classement['titres'])
        for item in missed:
            titre=item['titre_article']
            for source in item.get('sources',[]):
                if (source.get('source')=='Librairie Dialogues' and source.get('isbn')==item['ean']
                        and source.get('statut')=='MANGA' and 4<=len(source.get('titre_fiche',''))<=85):
                    titre=source['titre_fiche']
            combined.append({'rang_general_livres':item['rang_general_livres'],
                 'titre':titre, 'ean':item['ean'],
                 'editeur':item.get('editeur',''),
                 'preuve_genre':'isbn_manga_confirme', 'mouvement':'NON DOCUMENTÉ'})
        combined=sorted(combined,key=lambda x:x['rang_general_livres'])
        # Conserver une seule fois chaque édition EAN.
        unique={}
        for book in combined:unique.setdefault(book['ean'],book)
        top=sorted(unique.values(),key=lambda x:x['rang_general_livres'])[:7]
        for index,item in enumerate(top,1):item['rang']=index
        classement['titres']=top
    # Une découverte plus haut dans le Top200 réduit le périmètre de l'audit.
    # Ne pas déclarer incertains des ouvrages situés après le nouveau septième.
    # Une marque éditoriale ne suffit pas à attester le genre de ce volume.
    if preuves.get('articles_dans_top200')==200:
        confirmations=[]
        for book in classement['titres']:
            if book['preuve_genre']!='editeur_manga':continue
            fact=resolve_one(dict(book,titre_article=book['titre']))
            if fact['statut']!='MANGA':
                raise EvidenceError('Genre du candidat éditeur non confirmé par ISBN')
            confirmations.append(fact)
            book['preuve_genre']='isbn_manga_confirme'
            cache[book['ean']]={k:v for k,v in fact.items() if k not in ('titre_article','ean','rang_general_livres')}
        preuves['confirmations_editeur']=confirmations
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
