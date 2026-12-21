"""Exploration bornée de liens publics. Le module destinataire relit et valide la page."""
import datetime as dt
import re
from urllib.parse import urljoin, urlparse, urldefrag

import requests
from bs4 import BeautifulSoup
from .memoire import safe, valid


def indexes(kind):
    if kind == 'BD':
        from sources.collecte import BDZOOM
        return [BDZOOM]
    if kind == 'MANGA':
        from manga_sources_hebdo import ACTUALITTE_INDEX
        return [ACTUALITTE_INDEX]
    if kind.startswith('COMICS_'):
        from comics_sources_periodiques import MDCU_LISTINGS
        return list(MDCU_LISTINGS)
    if kind == 'ACTUS':
        from actus_9e_art.collecte import SOURCES
        return [s[2] for s in SOURCES.values()]
    if kind == 'DOCUMENTS':
        from anecdotes_auto.catalogue import SOURCES
        return list(SOURCES['points_entree_editoriaux'])
    raise ValueError('Objectif de recherche inconnu')


def read_public(url):
    from actus_9e_art.collecte import UA
    with requests.get(url, headers={'User-Agent':UA}, timeout=(4,8),
                      allow_redirects=False, stream=True) as response:
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError('Aucune redirection de prospection')
        data = bytearray()
        for block in response.iter_content(65536):
            data.extend(block)
            if len(data)>2_000_000:
                raise ValueError('Page trop volumineuse')
        return data.decode('utf8', errors='replace')


def extract(kind, html, url, now):
    if kind == 'BD':
        from sources.collecte import latest_bdzoom_url
        return [(latest_bdzoom_url(html), 6)]
    if kind == 'MANGA':
        from manga_sources_hebdo import latest_article_urls
        return [(u,6-i) for i,u in enumerate(latest_article_urls(html))]
    if kind.startswith('COMICS_'):
        from comics_sources_periodiques import article_urls
        return [(u,5) for u in article_urls(html,url,kind.split('_')[1])]
    if kind == 'DOCUMENTS':
        from anecdotes_auto.decouverte import editorial_links
        return [(r['url'],r['priorite']) for r in editorial_links(html,url)]
    from actus_9e_art.collecte import links,rss
    fresh = [(u,8) for u,d in rss(html,url) if 0 <= (now.date()-d).days <= 7]
    return fresh or [(u,3) for u in links(html,url)]


def routes(kind, html, base):
    """Les rubriques liées restent sur le même domaine et ne confèrent aucune confiance."""
    soup = BeautifulSoup(html,'html.parser')
    for tag in soup.select('link[rel~=alternate][href], nav a[href], main a[href]')[:120]:
        try:
            url = urldefrag(urljoin(base,tag['href']))[0]
            p = urlparse(url)
        except ValueError:
            continue
        if not safe(url) or p.hostname != urlparse(base).hostname or p.query or url == base:
            continue
        if kind == 'ACTUS' and tag.get('type') in ('application/rss+xml','application/atom+xml'):
            yield url
        elif re.search(r'(?:actualites|meilleures-ventes|bande-dessinee|patrimoine|archives|histoire|comics|manga)(?:/|$)',p.path,re.I):
            yield url


def explore(memory, kind, budget, fetch=read_public):
    from sources.collecte import SourceError
    from actus_9e_art.collecte import SOURCES
    roots = indexes(kind)
    offset = int(memory.now.timestamp()//(86400 if kind=='ACTUS' else 21600)) % len(roots)
    queue = roots[offset:]+roots[:offset]
    # Une place pour l'exploration, les autres pour les itinéraires utiles.
    queue[1:] = sorted(queue[1:],key=lambda u:-memory.score(kind,u))
    seen, blocked, found = set(), set(), set()
    while queue and len(seen)<min(8,budget):
        url = queue.pop(0)
        if not safe(url) or url in seen or urlparse(url).hostname in blocked:
            continue
        seen.add(url)
        try:
            html = fetch(url)
            try:
                rows = extract(kind,html,url,memory.now)
            except SourceError:
                rows = []
            useful = [(u,weight) for u,weight in rows if valid(kind,u)]
            for u,weight in useful[:12]:
                memory.remember(kind,u,url,weight)
                found.add(u)
            memory.observe(kind,url,'+' if useful else '0')
            if not useful and url in roots:
                alternatives = list(dict.fromkeys(routes(kind,html,url)))[:2]
                if kind == 'ACTUS':
                    feed = SOURCES[urlparse(url).hostname][3]
                    if feed: alternatives.append(feed)
                queue[0:0] = alternatives
        except (requests.RequestException,ValueError,TypeError,KeyError,SourceError):
            blocked.add(urlparse(url).hostname)
            memory.observe(kind,url,'-')
    return {'lectures':len(seen),'pistes':len(found),'indisponibles':len(blocked)}


def fallback_comics(memory,kind,fetch=None):
    """Réserver au maximum deux lectures aux relevés glissants, jamais à une semaine fictive."""
    from comics_sources_periodiques import rolling_chart,SourceError
    from comics_sources_periodiques import fetch as standard
    count=5
    def observed(url):
        try:return (fetch or standard)(url)
        except (ValueError,SourceError,requests.RequestException):
            memory.observe(kind,url,'-')
            raise
    try:
        html,rows,url=rolling_chart(observed,count=count)
    except (ValueError,SourceError,requests.RequestException):
        return {'statut':'RELEVE_INDISPONIBLE'}
    memory.observe(kind,url,'+')
    return {'statut':'RELEVE_LU','fenetre':'30_JOURS_GLISSANTS','source':url,
            'titres':len(rows),'periode_calendaire_confirmee':False}


def seek_confirmation(memory, pending, search, diagnostic=None):
    """Une seule requête nominale. Les résultats restent des pistes à relire."""
    from anecdotes_auto.catalogue import source_organization,normalized
    from anecdotes_auto.decouverte import documentary_link
    from anecdotes_auto.preuves_persistantes import load_pending
    rows=load_pending(pending,memory.now)
    if not rows:return 0
    key=sorted(rows)[int(memory.now.timestamp()//21600)%len(rows)]
    proof=rows[key][-1]
    meta=proof.get('preuve_structuree',{})
    names=[meta.get(k) for k in ('subject_label','target_label')]
    if not all(isinstance(s,str) and re.fullmatch(r"[\w ’'.-]{4,65}",s) for s in names):
        return 0
    institutions={source_organization(r['url_source']) for r in rows[key]}
    if meta.get('mode')=='EVENEMENT':
        # Les noms et la date proviennent de la notice, jamais une liste de faits prédéfinis.
        suffix={'LETTRE':'letters','CORRESPONDANCE':'correspondence',
                'REFUS':'rejected','COLLABORATION':'collaboration'}.get(meta['propriete'],'')
        if int(memory.now.timestamp()//21600)%2:
            suffix=str(meta['annee'])
            names=[re.sub(r'\b[A-Z]\. ', '',n) for n in names]
        query=' '.join(['"'+s+'"' for s in names]+[suffix]).strip()
    else:
        query=' '.join('"'+s+'"' for s in names)+' comics OR "bande dessinée"'
    from collections import Counter
    retained=set()
    rejected=Counter()
    results=search(query)[:8]
    for url,title in results:
        if not isinstance(title,str) or not valid('DOCUMENTS',url):
            rejected['hors_perimetre']+=1
            continue
        url=documentary_link(proof['url_source'],url)
        if not valid('DOCUMENTS',url) or source_organization(url) in institutions:
            rejected['source_non_independante_ou_invalide']+=1
            continue
        text=normalized(title+' '+urlparse(url).path.replace('-',' '))
        if normalized(names[0]) not in text and (
                meta.get('mode')!='EVENEMENT' or normalized(names[1]) not in text):
            rejected['nom_absent']+=1
            continue
        memory.remember('DOCUMENTS',url,proof['url_source'],10)
        retained.add(url)
    if diagnostic is not None:
        diagnostic.update(candidat=key,requete=query,resultats=len(results),retenus=len(retained),
                          rejets=dict(rejected) if results else {'aucun_resultat':1})
    return len(retained)


def seek_relations(memory, search):
    """Sans premier candidat, rechercher une formulation exploitable sur un portail autorisé."""
    from anecdotes_auto.decouverte import documentary_link, editorial_priority
    roots={}
    for url in indexes('DOCUMENTS'):
        if safe(url):
            roots.setdefault(urlparse(url).hostname,url)
    if not roots:return 0
    turn=int(memory.now.timestamp()//21600)
    host=list(roots)[turn%len(roots)]
    english=host.endswith(('.gov','.org','.net','.uk')) and not host.endswith(('goscinny.org','citebd.org'))
    terms=('comic "was named after"','manga "adapted from"','cartoonist "wrote to"',
           'comic "collaborated with"','manga "first serialized"','comic "was inspired by"',
           'cartoonist "rejected"','comic "renamed"','comic "first sketch"',
           'comics "experimented with"','cartoonist "rediscovered"') if english else (
           'personnage "tire son nom de"','"bande dessinée" "adaptation de"',
           'dessinateur "a écrit à"','BD "a collaboré avec"','manga "feuilleton"',
           'dessinateur "inspiré de"','éditeur BD "a refusé"','personnage "rebaptisé"',
           'BD "premier dessin"','dessinateur "a expérimenté"','BD "planches originales"')
    query='site:'+host+' '+terms[(turn+turn//len(roots))%len(terms)]
    found=set()
    for url,title in search(query)[:8]:
        if not isinstance(title,str) or not valid('DOCUMENTS',url):continue
        url=documentary_link(roots[host],url)
        if not valid('DOCUMENTS',url) or urlparse(url).hostname!=host or url in roots.values():continue
        if editorial_priority(title,url)<3:continue
        memory.remember('DOCUMENTS',url,roots[host],9)
        found.add(url)
    return len(found)


def suivre_indice(memory,visites,search):
    """Chercher les deux personnes ensemble hors de l'organisme initial.
    Une cooccurrence peut orienter un prochain contrôle, jamais confirmer la relation.
    """
    from anecdotes_auto.catalogue import normalized,source_organization
    from anecdotes_auto.decouverte import documentary_link
    from .memoire import age
    from hashlib import sha256
    pending=[]
    for url,row in visites.items():
        if not valid('DOCUMENTS',url) or not isinstance(row,dict):continue
        for hint in (row.get('indices') or [])[:3]:
            names=hint.get('noms') if isinstance(hint,dict) else None
            if (not isinstance(names,list) or len(names)!=2 or names[0]==names[1]
                    or not all(isinstance(n,str) and n.strip() and re.fullmatch(r"[\w ’'.-]{4,64}",n) for n in names)):continue
            key='indice:'+sha256('|'.join(sorted(normalized(n) for n in names)).encode()).hexdigest()
            if age(memory.now,memory.data['sources'].get(key,{}).get('date'))<168:continue
            pending.append((key,url,names))
    if not pending:return None
    key,origin,names=sorted(pending)[0]
    query=' '.join('"'+n+'"' for n in names)
    results=search(query)[:8]
    found=set()
    for url,title in results:
        if not isinstance(title,str) or not valid('DOCUMENTS',url):continue
        link=documentary_link(origin,url)
        if not valid('DOCUMENTS',link) or source_organization(link)==source_organization(origin):continue
        label=normalized(title+' '+urlparse(link).path.replace('-',' '))
        if not all(normalized(n.split()[-1]) in re.findall(r'\w+',label) for n in names):continue
        memory.remember('DOCUMENTS',link,origin,10)
        found.add(link)
    memory.data['sources'][key]=dict(date=memory.now.isoformat(),origine=origin,
                                    methode='NOMS_CROISES',resultats=len(results),retenus=len(found))
    return len(found)
