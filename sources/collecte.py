"""Collecteurs gratuits de classements français. Des échecs explicites, jamais des rangs inventés."""
from __future__ import annotations
import datetime as dt
import json
import re
import unicodedata
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
import requests

BDZOOM = 'https://www.bdzoom.com/meilleures-ventes/'
BEDE = 'https://www.bede.fr/meilleures-ventes'
MDCU = 'https://mdcu-comics.fr/'
HEADERS = {'User-Agent':'Mozilla/5.0 (compatible; ClassementsFranceInstagram/1.0; research)'}
MONTHS = dict(zip(('janvier','fevrier','mars','avril','mai','juin','juillet','aout','septembre','octobre','novembre','decembre'),range(1,13)))

class SourceError(RuntimeError): pass

def norm(value):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(value).lower()) if not unicodedata.combining(c))

def fetch(url, *, session=None, timeout=25):
    parsed=urlparse(url)
    if parsed.scheme!='https' or parsed.hostname not in {'www.livreshebdo.fr','www.bdzoom.com','bdzoom.com','www.bede.fr','bede.fr','mdcu-comics.fr','www.mdcu-comics.fr','www.mdcu.fr','mdcu.fr'}:
        raise SourceError(f'Domaine de collecte non autorisé: {url}')
    response=(session or requests).get(url,headers=HEADERS,timeout=timeout)
    response.raise_for_status()
    final=urlparse(getattr(response,'url',url))
    if final.scheme!='https' or final.hostname not in {'www.livreshebdo.fr','www.bdzoom.com','bdzoom.com','www.bede.fr','bede.fr','mdcu-comics.fr','www.mdcu-comics.fr','www.mdcu.fr','mdcu.fr'} or final.username or final.password:
        raise SourceError('Redirection de collecte non autorisée')
    if len(response.content)>8_000_000: raise SourceError('Page HTML trop volumineuse')
    return response.text

def bdzoom_urls(html):
    soup=BeautifulSoup(html,'html.parser')
    links=[]
    for a in soup.select('a[href]'):
        title=norm(a.get_text(' ',strip=True))
        href=urljoin(BDZOOM,a['href'])
        if 'zoom sur les meilleures ventes de bd du' in title and urlparse(href).hostname in ('www.bdzoom.com','bdzoom.com'):
            match=re.search(r'zoom-sur-les-meilleures-ventes-de-bd-du-(\d{1,2})-([a-z]+)-(20\d{2})',norm(href))
            published=None
            if match:
                day,month,year=match.groups()
                if month in MONTHS:
                    try: published=dt.date(int(year),MONTHS[month],int(day))
                    except ValueError:pass
            if href not in [u for _,u in links]:
                links.append((published,href))
    if not links: raise SourceError('Aucun lien vers le dernier classement BD sur la page source')
    dated=[(date,url) for date,url in links if date is not None and date<=dt.date.today()]
    return [url for _,url in (sorted(dated,key=lambda item:item[0],reverse=True) or links)]


def latest_bdzoom_url(html):
    return bdzoom_urls(html)[0]

def dates_semaine(s):
    """Cherche une période de VENTES explicite, jamais la date de publication.

    Tolère les paragraphes, espaces insécables et légendes WordPress.
    """
    cleaned=' '.join(norm(str(s)).replace('\xa0',' ').replace('1er','1').replace('1 er','1').split())
    # Variantes réelles : "Top 20 BD (copyright GfK/Livres Hebdo) du 2 au 8 novembre 2026"
    # et "Top 20 BD du 26 octobre au 1er novembre 2026".
    patterns=(
        r'top\s*20\s*(?:des\s*ventes\s*de\s*)?bd\b.{0,220}?\bdu\s+(\d{1,2})(?:\s+([a-z]+))?\s+au\s+(\d{1,2})\s+([a-z]+)\s+(20\d{2})',
        r'(?:gfk\s*/\s*livres\s*hebdo|palmares\s+bd).{0,180}?\bdu\s+(\d{1,2})(?:\s+([a-z]+))?\s+au\s+(\d{1,2})\s+([a-z]+)\s+(20\d{2})'
    )
    matches=[]
    for pattern in patterns:
        for m in re.finditer(pattern,cleaned,re.I):
            sday,smonth,eday,emonth,year=m.groups()
            smonth=smonth or emonth
            if smonth not in MONTHS or emonth not in MONTHS:
                continue
            try:
                end=dt.date(int(year),MONTHS[emonth],int(eday))
                start=dt.date(int(year)-(MONTHS[smonth]>MONTHS[emonth]),MONTHS[smonth],int(sday))
            except ValueError:
                continue
            if (end-start).days==6:  # semaine complète de 7 jours
                matches.append((start.isoformat(),end.isoformat()))
    unique=list(dict.fromkeys(matches))
    if len(unique)==1:return unique[0]
    if not unique:
        raise SourceError('Impossible de lire les dates EXACTES des ventes du Top 20 BD')
    raise SourceError('Plusieurs périodes de ventes BD différentes détectées : vérification humaine nécessaire')

def mouvement(s):
    s=norm(s).strip(' ()').replace('−','-').replace('–','-').replace('—','-')
    if 'nouveau' in s or 'new'==s: return 'NOUVEAU'
    if 'retour' in s: return 'RETOUR'
    if s in ('=', 'stable', 'idem'):return 'STABLE'
    m=re.fullmatch(r'([+-])\s*(\d+)',s)
    if m:return ('+' if m.group(1)=='+' else '−')+m.group(2)+' PL.'
    return 'NON DOCUMENTÉ'

def parse_bdzoom(html,url):
    soup=BeautifulSoup(html,'html.parser')
    headline=soup.find('h1')
    if headline and 'meilleures ventes' not in norm(headline.get_text(' ',strip=True)):
        raise SourceError('L’article lu ne semble pas être un classement des ventes')
    # Certaines pages WordPress placent le titre de tableau hors .entry-content.
    # On essaie d'abord l'article, puis le texte complet, mais sans mélanger
    # des périodes différentes. Aucun rang n'est supposé.
    regions=[]
    for part in (soup.select_one('main article'),soup.select_one('article .entry-content'),
                 soup.select_one('.entry-content'),soup.select_one('main'),soup):
        if part is not None and all(id(part)!=id(x) for x in regions):regions.append(part)
    beginning=end=None
    for part in regions:
        try:
            beginning,end=dates_semaine(part.get_text(' ',strip=True))
            break
        except SourceError:
            continue
    if not beginning:
        raise SourceError('Période du Top 20 BD introuvable, même après recherche dans toute la page')

    tables=[]
    for part in regions:
        for table in part.find_all('table'):
            if id(table) not in {id(t) for t in tables}:tables.append(table)
    best=[]
    for table in tables:
        possible=[]
        for row in table.select('tr'):
            cells=row.find_all(['td','th'],recursive=False)
            vals=[c.get_text(' ',strip=True).replace('\xa0',' ').strip() for c in cells]
            if len(vals)<4:continue
            matched=re.match(r'^\s*(\d{1,2})\s*(?:er|e|eme|re)?\s*$',norm(vals[0]))
            if not matched:continue
            rank=int(matched.group(1))
            if not 1<=rank<=20:continue
            # La variation peut être dans une cellule séparée OU avec le rang.
            if len(vals)>=5:
                m=norm(vals[1]).strip(' ()')
                has_variation=bool(re.fullmatch(r'[+\-−–—]\s*\d+|=|nouveau|retour|stable|idem',m))
                # Une colonne variation vide reste une colonne : elle ne doit
                # jamais décaler le titre et le nom de l'auteur.
                separate=has_variation or not m or bool(re.fullmatch(r'[+\-−–—=()\s\d]+',m))
                offset=2 if separate else 1
                change=vals[1] if separate else ''
            else:
                offset=1;change=''
            if len(vals)<offset+3:continue
            title=vals[offset]
            if not 3<len(title)<220 or not any(c.isalpha() for c in title):continue
            possible.append({'rang':rank,'titre':title,'auteurs':vals[offset+1],
                             'editeur':vals[offset+2],'mouvement':mouvement(change)})
        ranked=sorted(possible,key=lambda x:x['rang'])
        # Validation stricte : 7 premiers obligatoires, sans doublon de rang.
        if len(ranked)>=7 and [v['rang'] for v in ranked[:7]]==list(range(1,8)):
            if len({norm(v['titre']).strip() for v in ranked[:7]})!=7:continue
            best=ranked[:10] if len(ranked)>=10 and [v['rang'] for v in ranked[:10]]==list(range(1,11)) else ranked[:7]
            break
    if not best:raise SourceError('Tableau national Top 7 BD absent ou HTML modifié')
    confirmed=all(b['mouvement']!='NON DOCUMENTÉ' for b in best[:7])
    return {'categorie':'BD','perimetre':'Top 20 BD GfK / Livres Hebdo — rangs 1 à '+str(len(best))+', France',
        'debut_ventes':beginning,'fin_ventes':end, 'source':'BDZoom / GfK-Livres Hebdo','url_source':url,
        'statut':'À VALIDER — extraction du tableau original', 'variations_verifiees':confirmed,'titres':best}

def rangs_bede(html):
    """Lit les rangs EXPLICITES de l'index général Bédé.fr, sans les renuméroter."""
    soup=BeautifulSoup(html,'html.parser')
    headline=soup.get_text(' ',strip=True)
    md=re.search(r'palmar[eè]s\s+du\s+(\d{2}/\d{2}/\d{4})',headline,re.I)
    palmares=md.group(1) if md else ''
    out={}
    # Les blocs modernes sont parfois des <div>, pas des <li>.
    for container in soup.find_all(['li','article','div']):
        imgs=container.find_all('img',alt=True)
        if not imgs or len(imgs)>2:continue
        img=next((i for i in imgs if i.get('alt','').strip()),None)
        if not img:continue
        direct=container.get_text(' ',strip=True)
        if len(direct)>700:continue
        # Exiger #n comme sur l'index Edistat ; un numéro de tome n'est pas un rang.
        m=re.search(r'(?:^|\s)#\s*(\d{1,3})\b',direct)
        if not m:continue
        rank=int(m.group(1))
        if not 1<=rank<=600:continue
        alt=img.get('alt','').strip()
        cover=urljoin(BEDE,img.get('data-src') or img.get('data-lazy-src') or img.get('src') or '')
        links=[urljoin(BEDE,a['href']) for a in container.select('a[href]')
               if urlparse(urljoin(BEDE,a.get('href',''))).hostname in ('bede.fr','www.bede.fr')
               and urljoin(BEDE,a.get('href','')).rstrip('/')!=BEDE.rstrip('/')]
        link=next((u for u in links if urlparse(u).path not in ('/meilleures-ventes','/')), '')
        candidate={'rang_general':rank,'titre_candidat':re.sub(r'^(BD|Manga|Comics)\s+','',alt,flags=re.I),
                   'alt':alt,'couverture_url':cover,'fiche_url':link}
        if rank not in out or (not out[rank]['fiche_url'] and link):out[rank]=candidate
    return {'source':'Bédé.fr / palmarès général Edistat','url_source':BEDE, 'date_palmares':palmares,
            'classement_general':[out[k] for k in sorted(out)]}

def categorie_fiche(html):
    """Ne reconnaît le genre que dans des breadcrumbs structurés, pas le menu du site."""
    soup=BeautifulSoup(html,'html.parser')
    names=[]
    for script in soup.select('script[type="application/ld+json"]'):
        try: js=json.loads(script.string or script.get_text())
        except (ValueError,TypeError):continue
        blocks=js if isinstance(js,list) else [js]
        for block in blocks:
            if isinstance(block,dict) and ('BreadcrumbList' in str(block.get('@type',''))):
                for item in block.get('itemListElement',[]):
                    if not isinstance(item,dict):continue
                    v=item.get('name') or (item.get('item',{}).get('name') if isinstance(item.get('item'),dict) else '')
                    names.append(str(v))
    for breadcrumb in soup.select('nav.breadcrumb, nav[aria-label*="readcrumb"], nav[aria-label*="ariane"], .breadcrumb, ol.breadcrumb'):
        names.append(breadcrumb.get_text(' ',strip=True))
    s=' | '.join(norm(v) for v in names)
    hits=[]
    if re.search(r'\bmangas?\b',s):hits.append('MANGA')
    if re.search(r'\bcomics?\b',s):hits.append('COMICS')
    if re.search(r'\b(bandes? dessinees?|bd franco.belge)\b',s):hits.append('BD')
    return hits[0] if len(hits)==1 else ''

def top_par_genre_bede(index, *, fetcher=fetch, limite=110, maximum=10):
    """Rangs *internes au sous-ensemble reconnu*, non les rangs du Top Edistat officiel.

    Évite d'appeler cela un «Top 10 national» puisque le site omet des albums.
    """
    groupes={'BD':[],'MANGA':[],'COMICS':[]}
    checks=[]
    for candidate in index['classement_general'][:limite]:
        if all(len(v)>=maximum for v in groupes.values()):break
        if not candidate['fiche_url']:continue
        try: cat=categorie_fiche(fetcher(candidate['fiche_url']))
        except Exception as e: checks.append(f"#{candidate['rang_general']}: {type(e).__name__}");continue
        if cat not in groupes:continue
        if len(groupes[cat])>=maximum:continue
        groupes[cat].append({'rang':len(groupes[cat])+1,'rang_general':candidate['rang_general'],
            'titre':candidate['titre_candidat'],'editeur':'Éditeur non confirmé',
            'mouvement':'NON DOCUMENTÉ', 'couverture_url':candidate['couverture_url'],
            'couverture_titre':candidate['alt'], 'fiche_url':candidate['fiche_url']})
    return groupes,checks


def collect_bd(*,fetcher=fetch,periode_attendue=None):
    from autonomie.memoire import Memory
    try:
        urls=bdzoom_urls(fetcher(BDZOOM))
    except (SourceError, requests.RequestException) as exc:
        # L'index peut changer de forme. Relire le classement, jamais les anciens rangs.
        if getattr(getattr(exc,'response',None),'status_code',0) in (401,402,403,429):raise
        leads=Memory().leads('BD',36)
        if not leads:raise
        urls=leads
    if not periode_attendue:return parse_bdzoom(fetcher(urls[0]),urls[0])
    from calendrier_editorial import PeriodeIndisponible
    for url in urls[:4]:
        try:data=parse_bdzoom(fetcher(url),url)
        except SourceError:continue
        dates=[data['debut_ventes'],data['fin_ventes']]
        if dates==periode_attendue:return data
    raise PeriodeIndisponible('Semaine BD non vérifiée')


LIVRES_HEBDO='https://www.livreshebdo.fr/meilleuresVentes'


def releve_livres_hebdo(html):
    """Le Top 20 général voisin ne donne ni la date ni les rangs de la rubrique BD."""
    section=BeautifulSoup(html,'html.parser').select_one('section#bd')
    if not section:raise SourceError('Livres Hebdo sans rubrique BD')
    text=norm(section.get_text(' ',strip=True))
    if not re.search(r'gfk\s*/\s*livres hebdo',text) or re.search(r'mangas?|comics',text[:80]):
        raise SourceError('Panel ou période BD non documenté')
    start,end=dates_semaine('Top 20 BD '+text)
    rows=[]
    for card in section.select('article.article-classed'):
        title=card.select_one('a[href^="/livres/"]:not(:has(img))')
        rank=re.search(r'(?:^|\s)(\d{1,2})\.\s',card.get_text(' ',strip=True))
        author=card.select_one('[class*="author"]')
        publisher=card.select_one('[class*="publisher"], [class*="editor"]')
        if not all((rank,title,author,publisher)):continue
        rows.append(dict(rang=int(rank[1]),titre=title.get_text(' ',strip=True),
                         auteurs=author.get_text(' ',strip=True),editeur=publisher.get_text(' ',strip=True),
                         mouvement='NON DOCUMENTÉ'))
    if [r['rang'] for r in rows[:7]]!=list(range(1,8)):raise SourceError('Aperçu BD incomplet')
    return dict(categorie='BD',source='GfK / Livres Hebdo',perimetre='Top BD GfK / Livres Hebdo France',
                debut_ventes=start,fin_ventes=end,url_source=LIVRES_HEBDO,variations_verifiees=False,titres=rows[:7])


def archive_bd(archive,today):
    """Relire les octets source, sans faire confiance au classement JSON seul."""
    from hashlib import sha256
    from surveillance_bd import identifier_edition
    for folder in sorted(archive.glob('????-??-??'),reverse=True):
        rows=[]
        for file in folder.glob('*/releve.json'):
            try:
                meta=json.loads(file.read_text())
                raw=(file.parent/'page.bin').read_bytes()
                if sha256(raw).hexdigest()!=file.parent.name or meta['page_sha256']!=file.parent.name:continue
                html=raw.decode()
                url=meta['url_source']
                if url==LIVRES_HEBDO:
                    row=releve_livres_hebdo(html)
                elif url.startswith(BDZOOM.split('/meilleures-ventes/')[0]+'/') and panel_bdzoom(html):
                    row=parse_bdzoom(html,url)
                else:continue
                end=dt.date.fromisoformat(row['fin_ventes'])
                seen=dt.date.fromisoformat(meta['observe_le'])
                if end.weekday()!=6 or folder.name!=end.isoformat() or not end<seen<=today:continue
                identifier_edition(row,now=dt.datetime.combine(seen,dt.time(12),dt.timezone.utc))
                if any(row[k]!=meta[k] for k in ('debut_ventes','fin_ventes','titres')):continue
                rows.append(dict(row,page_sha256=file.parent.name,observe_le=seen.isoformat()))
            except (ValueError,TypeError,KeyError,OSError,SourceError):continue
        if rows:
            verifier_accord_bd(rows)
            return max(rows,key=lambda r:r['observe_le'])


def panel_bdzoom(html):
    return re.search(r'gfk\s*/\s*livres? hebdo',norm(BeautifulSoup(html,'html.parser').get_text(' ',strip=True)))


def verifier_accord_bd(rows):
    if len({tuple(norm(t['titre']) for t in x['titres'][:7]) for x in rows})>1:
        raise SourceError('Divergence entre relevés du même panel')


def bd_disponible(today,archive,*,fetcher=fetch):
    """Cycle de préparation, jamais de recyclage d'une archive comme nouveau relevé."""
    from media_integrite import atomic_bytes
    from calendrier_editorial import PeriodeIndisponible
    from surveillance_bd import identifier_edition
    from hashlib import sha256
    observations=[]
    errors=[]
    archive.mkdir(parents=True,exist_ok=True)
    previous=archive_bd(archive,today)
    def accept(data,html):
        end=dt.date.fromisoformat(data['fin_ventes'])
        if end.weekday()!=6 or not 0<(today-end).days<=28:raise SourceError('Relevé hors fenêtre')
        identifier_edition(data,now=dt.datetime.combine(today,dt.time(12),dt.timezone.utc))
        obj=html.encode()
        data['page_sha256']=sha256(obj).hexdigest()
        data['observe_le']=today.isoformat()
        dest=archive/data['fin_ventes']/data['page_sha256']
        atomic_bytes(dest/'page.bin',obj)
        atomic_bytes(dest/'releve.json',json.dumps(data,ensure_ascii=False).encode())
        observations.append(data)
    try:
        for url in bdzoom_urls(fetcher(BDZOOM))[:3]:
            try:
                html=fetcher(url)
                data=parse_bdzoom(html,url)
                if not panel_bdzoom(html):
                    raise SourceError('Panel BDZoom absent')
                accept(data,html)
                break
            except (requests.RequestException,SourceError,ValueError) as e:errors.append(str(e))
    except (requests.RequestException,SourceError,ValueError) as e:errors.append(str(e))
    try:
        html=fetcher(LIVRES_HEBDO)
        accept(releve_livres_hebdo(html),html)
    except (requests.RequestException,SourceError,ValueError) as e:errors.append(str(e))
    if previous:observations.append(previous)
    if not observations:raise PeriodeIndisponible(' / '.join(errors))
    best=max(observations,key=lambda x:x['fin_ventes'])
    verifier_accord_bd([x for x in observations if x['fin_ventes']==best['fin_ventes']])
    best['limites_collecte']=errors
    best['archive_datee']=(best is previous or (today-dt.date.fromisoformat(best['fin_ventes'])).days>14)
    return best
