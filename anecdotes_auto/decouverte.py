"""Repérage de pistes historiques gratuites ; aucun texte libre promu automatiquement.
Le parseur de fiches commerciales reste disponible pour les contrôles historiques.
"""
from __future__ import annotations
import preparation_privee as prive
import datetime as dt,hashlib,json,re,time
from pathlib import Path
from urllib.parse import urljoin,urlparse,urldefrag
from bs4 import BeautifulSoup
import requests
from .catalogue import ROOT,STATE,CONFIG,SOURCES,read,write,valid_url,normalized,valid_fact

UA='AgentEditorialBD/1.0 (+usage raisonnable; contact via repository GitHub)'

PUBLISHERS={'www.dargaud.com','www.dupuis.com','www.urban-comics.com','www.editions-delcourt.fr'}

def html_get(url,session,timeout=12,*,archive=True):
    if not valid_url(url):raise ValueError('Domaine interdit')
    response=session.get(url,headers={'User-Agent':UA},timeout=timeout,allow_redirects=False)
    current=url
    for _ in range(2):
        if response.status_code not in (301,302,303,307,308):break
        dest=urljoin(current,response.headers.get('Location',''))
        current=dest
        from .catalogue import source_organization
        if not valid_url(dest) or source_organization(url)!=source_organization(dest):
            raise ValueError('Redirection hors source primaire')
        response=session.get(dest,headers={'User-Agent':UA},timeout=timeout,allow_redirects=False)
    if 300<=response.status_code<400:raise ValueError('Redirection non résolue')
    response.raise_for_status()
    if 'text/html' not in response.headers.get('Content-Type','').lower():raise ValueError('Pas HTML')
    if len(response.content)>2_000_000:raise ValueError('Page trop volumineuse')
    if archive:prive.conserver(response.content,getattr(response,'url',url),nature='source_documentaire')
    return response.text

def documentary_link(base,href):
    """Conserver les identifiants de notices, même encodés, sans le suivi."""
    if not isinstance(href,str) or not href.strip() or href.strip().startswith('#'):
        return ''
    try:
        p=urlparse(urldefrag(urljoin(base,href.strip()))[0])
        query='&'.join(part for part in p.query.split('&') if part and
                       not re.match(r'^(?:utm_[^=]*|fbclid|gclid)=',part,re.I))
        url=p._replace(query=query).geturl()
        return url if valid_url(url) else ''
    except ValueError:
        return ''


def saved_leads(data):
    rows=data.get('pistes') if isinstance(data,dict) else None
    if not isinstance(rows,list):return []
    leads=[]
    for row in rows:
        if not isinstance(row,dict) or not documentary_url(row.get('url')):continue
        priority=row.get('priorite') if type(row.get('priorite')) is int else 0
        if isinstance(row.get('titre'),str) and row['titre'].strip():
            priority=editorial_priority(row['titre'],row['url'])
            if not priority:continue
        leads.append(dict(row,priorite=priority))
    return leads


def candidate_links(soup,base):
    host=urlparse(base).hostname
    out=[]
    for a in soup.select('a[href]'):
        href=documentary_link(base,a['href'])
        p=urlparse(href)
        if p.hostname!=host or not valid_url(href):continue
        path=p.path.lower()
        if host=='www.urban-comics.com':
            ok=bool(re.fullmatch(r'/[a-z0-9-]+-tome-[0-9]+/',path))
        elif host=='www.dargaud.com':
            ok=path.startswith('/bd/') and len(path.split('/'))>=4
        elif host=='www.dupuis.com':
            ok=path.startswith('/bd/') or ('/bd/' in path)
        else:
            ok='/album-' in path
        if ok and href not in out:out.append(href)
    return out

def _ld_books(soup):
    records=[]
    for s in soup.find_all('script',type='application/ld+json'):
        try:blob=json.loads(s.string or s.get_text())
        except (ValueError,TypeError):continue
        nodes=blob if isinstance(blob,list) else [blob]
        for obj in nodes:
            if isinstance(obj,dict) and isinstance(obj.get('@graph'),list):nodes.extend(obj['@graph'])
            if isinstance(obj,dict) and 'Book' in str(obj.get('@type','')):records.append(obj)
    return records

def _text(soup):
    for tag in soup(['script','style','noscript']):tag.decompose()
    return ' '.join(soup.stripped_strings)

def structured_fact(url,html,stamp=None):
    """Aucune anecdote générée sur une phrase libre. Exige 3 faits structurés."""
    if not valid_url(url) or urlparse(url).hostname not in PUBLISHERS:return None
    soup=BeautifulSoup(html,'html.parser')
    h1=soup.find('h1')
    title=h1.get_text(' ',strip=True) if h1 else ''
    if not (6<=len(title)<=90):return None
    books=_ld_books(soup)
    plain=_text(soup)
    if len(plain)<150:return None
    # Les valeurs structurées sont prises de la fiche officielle, jamais d'un moteur IA.
    date_text=None;pages=None;creator=None
    for item in books:
        name=item.get('name')
        if isinstance(name,str) and normalized(name) in normalized(title):
            d=item.get('datePublished') or item.get('dateCreated')
            if isinstance(d,str):date_text=d[:10]
            p=item.get('numberOfPages')
            if isinstance(p,int) and 24<=p<=1200:pages=p
            author=item.get('author')
            if isinstance(author,list):author=author[0] if author else None
            creator=author.get('name') if isinstance(author,dict) else author if isinstance(author,str) else None
    # Urban: les informations sont exposées par la fiche elle-même.
    if not pages:
        m=re.search(r'Pagination\s*[:：]?\s*(\d{2,4})\s*pages',plain,re.I)
        if m and 24<=int(m.group(1))<=1200:pages=int(m.group(1))
    if not date_text:
        month={'janvier':1,'février':2,'mars':3,'avril':4,'mai':5,'juin':6,'juillet':7,'août':8,'septembre':9,'octobre':10,'novembre':11,'décembre':12}
        m=re.search(r'Date de sortie\s*[:：]?\s*(\d{1,2})\s+(\w+)\s+(20\d{2})',plain,re.I)
        if m and m.group(2).lower() in month:
            try:date_text=dt.date(int(m.group(3)),month[m.group(2).lower()],int(m.group(1))).isoformat()
            except ValueError:pass
    if not creator:
        m=re.search(r'scénariste\s*[:：]?\s*([A-ZÀ-Ý][^:]{4,55}?)\s+(?:dessinateurs?|traducteur|Date de sortie)',plain,re.I)
        if m:creator=m.group(1).strip(' ,;-')
    if not(pages and date_text and creator):return None
    try:published=dt.date.fromisoformat(date_text)
    except (TypeError,ValueError):return None
    if published.year<1900 or published>dt.date.today()+dt.timedelta(days=400):return None
    creator=re.sub(r'\s+',' ',str(creator)).strip()
    if len(creator)>70 or len(creator)<3:return None
    fid='edition-'+hashlib.sha256((url+'|'+date_text).encode()).hexdigest()[:18]
    fact={
      'id':fid,'theme':'EDITION','url_source':url,'hook':f'{title[:60]} : trois détails !',
      'fait':f'Cette édition de « {title} » compte {pages} pages.',
      'contexte':f'Sa fiche officielle indique une date de parution au {published.strftime("%d/%m/%Y")}.',
      'detail':f'Elle mentionne également {creator} parmi les auteurs.',
      'preuve_courte':f'{title} — {pages} pages — {date_text} — {creator}'[:350],
      'question':'Tu connaissais cette édition ?',
      'type_preuve':'METADONNEES_EDITEUR_OFFICIEL',
      'controle_editorial':'EXTRACTION_STRUCTUREE_AUTOMATIQUE',
      'empreinte_page_sha256':hashlib.sha256(html.encode('utf8')).hexdigest(),
      'controle_date_utc':stamp or dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    return fact if valid_fact(fact) else None

SIGNALS = ('coulisse','secret','origine','histoire','naissance','archive','anecdote',
           'creation','personnage','inspiration','portrait','chronologie',
           'premiere publication','premiere apparition','adaptation','traduction','exposition',
           'gravure','planche originale','manuscrit','collection','behind','history','origin',
           'character','timeline','first published','first appearance','translation',
           'exhibition','original artwork','manuscript','printmaking')

def documentary_url(url):
    """Écarter les pistes manifestement commerciales, sans changer les preuves."""
    if not isinstance(url,str) or not valid_url(url):
        return False
    p=urlparse(url)
    path=normalized(p.path)
    if re.search(r'/(?:les-)?lettres?-d[-’]?information(?:-|/|$)',path):return False
    if re.search(r'(?:^|[/_-])(?:concours|gagnants|gagner|boutique|panier|checkout|newsletter)(?:[/_-]|$)',path):
        return False
    if re.search(r'/(?:terms-conditions|privacy-policy|mentions-legales|politique-de-confidentialite|contact|recrutement)(?:/|$)',path):
        return False
    if p.hostname in PUBLISHERS and ('/bd/' in path or '/seriebd/' in path or '/series/' in path or '/catalogue/' in path):
        return False
    return True


def editorial_priority(title,url):
    """Privilégier les sujets et les relations exploitables, jamais les valider ici."""
    label=normalized(title).strip()
    if label.startswith(('click to open the search','aller au contenu','skip to content','rss -')):
        return 0
    text=label+' '+normalized(urlparse(url).path).replace('-',' ').replace('_',' ')
    subject=bool(re.search(r'\b(?:bd|bande dessinee|comics?|comic strips?|mangas?|cartoonists?|mangakas?|dessinateurs?|scenaristes?|personnages?|characters?)\b',text))
    relation=bool(re.search(r'\b(?:adaptations?|adapte de|adaptee de|adapted from|named after|tire son nom|doit son nom|premiere apparition|first appearance|first appeared|first published|premiere publication)\b',text))
    from .evenements import SIGNALS as events
    event=any(pattern.search(text) for pattern in events.values())
    weight=sum(token in text for token in SIGNALS)+3*event
    if not subject and not relation and re.search(r'archives institutionnelles|histoire de la bnf|depot legal|collections? sonores?|studio de creation audiovisuelle',text):
        return 0
    return min(10,weight+3*subject+4*relation)


def editorial_links(html, base):
    """Ne retourne que des pistes ; jamais des faits ou des textes publiables."""
    soup=BeautifulSoup(html,'html.parser')
    out={}
    for a in soup.select('a[href]'):
        url=documentary_link(base,a['href'])
        if not documentary_url(url) or urlparse(url).hostname!=urlparse(base).hostname:continue
        title=' '.join(a.stripped_strings)
        if not 15<=len(title)<=160:continue
        weight=editorial_priority(title,url)
        if not weight:continue
        if url not in out or weight>out[url]['priorite']:
            out[url]={'url':url,'titre':title,'priorite':weight,'statut':'A_VERIFIER'}
    return sorted(out.values(),key=lambda row:(-row['priorite'],row['url']))

def discover(session=None,*,limit=None,now=None):
    session=session or requests.Session()
    now=now or dt.datetime.now(dt.timezone.utc)
    last=read(STATE/'collecte_rapport.json',{}) or {}
    if not isinstance(last,dict):last={}
    if last.get('controle_date_utc') and last.get('mode')=='PISTES_EDITORIALES' and not last.get('erreurs'):
        try:
            previous=dt.datetime.fromisoformat(last['controle_date_utc'])
            if previous.tzinfo and dt.timedelta(0)<=now-previous<dt.timedelta(hours=20) and (last.get('decouverte_structuree') or {}).get('objectif_nouveaux')==30 and (last.get('decouverte_structuree') or {}).get('statut')!='INDEX_INDISPONIBLE' and last.get('decouverte_directe') and (now-previous)<dt.timedelta(hours=6):
                return {**last,'rapport_reutilise':True}
        except (TypeError,ValueError,AttributeError):pass
    cfg=CONFIG['collecte']
    max_pages=max(0,min(18,int(limit if limit is not None else cfg['max_pages_par_execution'])))
    old=read(STATE/'pistes_editoriales.json',{}) or {}
    candidates={r['url']:r for r in saved_leads(old)}
    before=set(candidates);errors=[];pages=0
    portals=list(dict.fromkeys(SOURCES.get('points_entree_editoriaux',[])))
    try:offset=int(last.get('portail_suivant',0))%max(1,len(portals))
    except (ValueError,TypeError):offset=0
    rotating=portals[offset:]+portals[:offset]
    for portal in rotating[:max_pages]:
        pages+=1
        try:
            content=html_get(portal,session,cfg['timeout_secondes'])
            for row in editorial_links(content,portal)[:cfg['max_liens_par_source']]:
                if row['url'] not in candidates:
                    candidates[row['url']]={**row,'date_detection':now.isoformat()}
        except Exception as exc:
            errors.append(f'{urlparse(portal).hostname}: {type(exc).__name__}')
        time.sleep(.2)
    ranked=sorted(candidates.values(),key=lambda r:(-r['priorite'],r['url']))[:250]
    write(STATE/'pistes_editoriales.json',{'note':'Pistes à lire et vérifier. Jamais publiées directement.', 'pistes':ranked})
    from .decouverte_structuree import enrich
    def discovered():
        return {f['id']:f for f in (read(STATE/'decouvertes.json',{}) or {}).get('faits',[]) if valid_fact(f)}
    initial=set(discovered())
    structured=enrich(session=session,now=now,state=STATE)
    from .decouverte_directe import run as direct_discover
    direct=direct_discover(session=session,now=now,state=STATE,root=ROOT)
    from .catalogue import independent_proofs
    from .storytelling import editorial_eligible
    from .politique_editoriale import accepte
    new=[f for k,f in discovered().items() if k not in initial]
    verified=[f for f in new if independent_proofs(f)]
    selected=[f['id'] for f in verified if editorial_eligible(f) and accepte(f)]
    current=structured if structured.get('tentative_utc')==now.isoformat() else {}
    funnel={'portails_tentes':pages,'portails_accessibles':pages-len(errors),
            'index_reutilise':not bool(current),'pages_tentees':direct.get('pages',0)+current.get('pages',0),
            'pages_accessibles':direct.get('accessibles',0)+current.get('accessibles',0),
            'pages_avec_signaux_directs':direct.get('pages_avec_signaux',0),
            'candidats':direct.get('candidats',0)+current.get('candidats',0),
            'recoupements':direct.get('recoupements',0)+current.get('nouveaux',0),
            'nouveaux_verifies':len(verified),'rejets_editoriaux':len(verified)-len(selected),
            'retenus':selected}
    report={'mode':'PISTES_EDITORIALES','pages_consultees':pages,'nouveaux_faits':len(verified),'parcours':funnel,
            'decouverte_directe':direct,
            'decouverte_structuree':structured,
            'nouvelles_pistes':len(set(candidates)-before),'total_pistes':len(ranked),
            'portail_suivant':(offset+pages)%max(1,len(portals)),
            'erreurs':errors,'controle_date_utc':now.isoformat()}
    write(STATE/'collecte_rapport.json',report)
    return report
