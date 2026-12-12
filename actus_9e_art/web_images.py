"""Recherche web ciblée, sans clé payante. Les résultats sont des pistes,
pas des preuves : la page doit confirmer l'entité recherchée.
"""
import preparation_privee as prive
import ipaddress,socket,re
from urllib.parse import urlparse,urljoin,parse_qs,unquote,urldefrag
from bs4 import BeautifulSoup
from .collecte import fold
from .page_images import discover

def public_url(url):
    p=urlparse(url)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443):return False
    try:return all(ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM))
    except (OSError,ValueError):return False

def fetch_public(session,url,limit=2_000_000):
    if not public_url(url):raise ValueError('URL non publique')
    with session.get(url,timeout=(4,10),stream=True,allow_redirects=False) as r:
        r.raise_for_status()
        if r.status_code!=200:raise ValueError('Redirection')
        chunks=[];n=0
        for chunk in r.iter_content(65536):
            n+=len(chunk)
            if n>limit:raise ValueError('Page trop volumineuse')
            chunks.append(chunk)
        return b''.join(chunks).decode(r.encoding or 'utf8',errors='replace')

def search_pages(session,query):
    # Deux index web publics, aucun scraping d'une page protégée.
    import xml.etree.ElementTree as ET
    from urllib.parse import urlencode
    from .recherche_memoire import get,put
    cached=get('web',query)
    if cached is not None and all(isinstance(x,list) and len(x)==2 and
                                  all(isinstance(field,str) for field in x) for x in cached['data']):
        return [tuple(x) for x in cached['data']]
    out=[]
    completed=0
    try:
        url='https://www.bing.com/search?'+urlencode({'q':query,'format':'rss'})
        root=ET.fromstring(fetch_public(session,url))
        out.extend((x.findtext('link') or '',x.findtext('title') or '') for x in root.findall('.//item'))
        completed+=1
    except Exception as exc:print('ACTUS_WEB_BING',type(exc).__name__)
    try:
        url='https://html.duckduckgo.com/html/?'+urlencode({'q':query})
        soup=BeautifulSoup(fetch_public(session,url),'html.parser')
        for a in soup.select('a.result__a'):
            u=urljoin(url,a.get('href',''))
            u=parse_qs(urlparse(u).query).get('uddg',[u])[0]
            out.append((u,a.get_text(' ',strip=True)))
        completed+=1
    except Exception as exc:print('ACTUS_WEB_DDG',type(exc).__name__)
    result=list(dict.fromkeys(out))[:8]
    if result or completed==2:put('web',query,bool(result),result)
    return result

def phrase(s):
    return ' '.join(re.findall(r'[a-z0-9]+',fold(s)))

def confirms(text,anchor):
    return ' '+phrase(anchor)+' ' in ' '+phrase(text)+' '

def web_candidates(item,session,queries,*,query_suffix=None):
    # Les titres/œuvres précis sont les clés, jamais la catégorie seule.
    anchors=list(dict.fromkeys(item.get('image_anchors',[])+queries))[:15]
    def page_stream():
        for u in item.get('image_sources',[]):yield u,''
        if item.get('corroboration'):yield item['corroboration'],''
        for anchor in anchors[:5]:
            yield from search_pages(session,'"'+anchor+'" '+(query_suffix or ('manga couverture éditeur' if item.get('theme')=='MANGA' else 'bande dessinée illustration')))
    from itertools import islice
    seen=set()
    for url,result_title in islice(page_stream(),42):
        if not isinstance(url,str):continue
        try:url=urldefrag(url)[0]
        except ValueError:continue
        if result_title and not any(confirms(result_title+' '+unquote(url),a) for a in anchors):continue
        if len(seen)>=10:break
        if url in seen or url==item['url']:continue
        seen.add(url)
        try:html=fetch_public(session,url)
        except Exception as exc:
            print('ACTUS_WEB_PAGE_REFUSE',url,type(exc).__name__);continue
        soup=BeautifulSoup(html,'html.parser')
        h=soup.find('h1');title=soup.title.get_text(' ',strip=True) if soup.title else ''
        heading=title+' '+(h.get_text(' ',strip=True) if h else '')
        # Le titre de la page doit désigner l'œuvre ou le sujet exact.
        matching=[a for a in anchors if confirms(heading,a)]
        if not matching:continue
        for row in discover(html,url):
            img=row['image_url']
            if not public_url(img):continue
            evidence=row['description']+' '+urlparse(img).path.replace('-',' ').replace('_',' ')
            exact=next((a for a in matching if confirms(evidence,a)),None)
            if not exact and row['origine']!='image principale':continue
            if row.get('licence_url'): # la voie des licences explicites reste séparée
                from .page_images import license_name
                lic=license_name(row['licence_url'])
                if not prive.active() and (not lic or not row['credit']):continue
                lic=lic or prive.INCONNU
            else:lic='Droits non renseignés'
            yield {**row,'article':item['url'],'notice':url,'licence':lic,
                   'credit':row['credit'] or 'Source : '+urlparse(url).hostname,
                   'correspondance':exact or matching[0],
                   'titre':heading[:180],'droits_verifies':lic!='Droits non renseignés',
                   'recoupement':{'article':item['url'],'page':url,'entite':exact or matching[0]}}
