"""Rechercher les textes cités. Un lien ou un thème commun ne valent pas confirmation."""
import re
from urllib.parse import urlparse
from bs4 import BeautifulSoup
import requests
from .collecte import fold, date_value, allowed, UA
from .editorial import keywords
import preparation_privee as prive

REFERENCES={'www.dc.com','www.comicsbeat.com','bleedingcool.com','www.marvel.com',
            'www.mana-books.com','www.ki-oon.com','www.glenat.com','www.dargaud.com'}


def autorise(url):
    p=urlparse(url)
    return (p.scheme=='https' and p.hostname in REFERENCES and p.netloc==p.hostname
            and not p.query and len(p.path)>5) or allowed(url)


def lire(url,session):
    if not autorise(url):raise ValueError('Source non autorisée')
    with session.get(url,timeout=8,stream=True,allow_redirects=False,headers={'User-Agent':UA}) as r:
        if r.status_code!=200 or 'text/html' not in r.headers.get('Content-Type',''):return
        raw=bytearray()
        for block in r.iter_content(65536):
            raw.extend(block)
            if len(raw)>3000000:return
        prive.conserver(bytes(raw),url,nature='source_actualites')
        return bytes(raw)


def recouper(item,html,reader):
    """Citer les éléments vérifiés, sans attribuer une indépendance au site qui les relaie."""
    source=BeautifulSoup(html,'html.parser')
    links=dict.fromkeys(a['href'] for a in source.select('article p a[href], main p a[href], .single_page_content p a[href], #actu .actu-content p a[href]'))
    refs=[]
    exclusions=set('selection prix nouvelle festival grand edition serie nouvelles marvel comics crossover devoile annonce mois nouvelle cette dans pour tome entre autres premier apres janvier fevrier mars avril juillet novembre decembre'.split())
    def termes(text):return {x for x in keywords(text)-exclusions if not x.isdigit()}
    title=termes(item['title'])
    body=termes(item['body'])
    for url in [u for u in links if autorise(u) and urlparse(u).hostname!=urlparse(item['url']).hostname][:3]:
        try:
            raw=reader(url)
            if not raw:continue
            page=BeautifulSoup(raw,'html.parser')
            stamp=page.select_one('meta[property="article:published_time"]')
            day=date_value(stamp.get('content','')) if stamp else None
            if not day:
                match=re.match(r'^/blog/(\d{4}-\d{2}-\d{2})/',urlparse(url).path)
                if match:day=date_value(match[1])
            if not day or day.isoformat()>item['date'] or not page.title:continue
            for para in page.select('p'):
                text=para.get_text(' ',strip=True)
                anchors=termes(text)
                if len(title&anchors)<2 or not (body-title)&anchors:continue
                refs.append(dict(url=url,date=day.isoformat(),titre=page.title.get_text(strip=True),
                    termes_communs=sorted(anchors&(title|body)),nature='document cité concordant'))
                break
        except (ValueError,requests.RequestException):continue
    return refs
