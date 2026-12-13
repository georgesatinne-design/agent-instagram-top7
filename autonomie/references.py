"""Qualifier une page citée, jamais un domaine entier, sans en faire une preuve indépendante."""
import datetime as dt
import hashlib
import re
from urllib.parse import urljoin,urlparse,urldefrag
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
from .memoire import safe,age


def domaine(url):
    return (urlparse(url).hostname or '').removeprefix('www.')


def candidats(html,origin):
    soup=BeautifulSoup(html,'html.parser')
    for tag in soup.select('article p a[href], main p a[href], .single_page_content p a[href], #actu .actu-content p a[href], .entry-content p a[href]')[:80]:
        try:
            url=urldefrag(urljoin(origin,tag['href']))[0]
            p=urlparse(url)
            if (not safe(url) or p.query or p.netloc!=p.hostname or domaine(url)==domaine(origin)
                    or not re.fullmatch(r'[a-z0-9.-]+[.][a-z]{2,24}',p.hostname)
                    or re.search(r'(?:^|[.])(?:instagram|facebook|twitter|x|buffer|tiktok|youtube|linkedin|pinterest|google|localhost|internal|local)(?:[.]|$)',p.hostname)
                    or re.search(r'/(?:login|account|cart|checkout|logout|subscribe|admin)(?:/|$)',p.path,re.I)):
                continue
            yield url
        except ValueError:
            continue


def lecture(url):
    from actus_9e_art.web_images import public_url
    from marketing_veille import bounded_get,UA
    if not public_url(url):raise ValueError('Hôte non public')
    with requests.Session() as session:
        status,robots=bounded_get(session,urljoin(url,'/robots.txt'),200000)
        if status==200:
            rules=RobotFileParser()
            rules.parse(robots.decode('utf8','replace').splitlines())
            if not rules.can_fetch(UA,url) or rules.crawl_delay(UA):
                raise ValueError('Restrictions de lecture')
        elif status not in (404,410):raise ValueError('Règles indisponibles')
        status,raw=bounded_get(session,url,2_000_000)
        if status!=200:raise ValueError('Lecture indisponible')
        return raw


def qualifier(item,url,raw):
    from actus_9e_art.editorial import keywords
    from actus_9e_art.collecte import date_value
    soup=BeautifulSoup(raw,'html.parser')
    canonical=soup.select_one('link[rel~=canonical][href]')
    if canonical and domaine(urljoin(url,canonical['href']))!=domaine(url):return
    if not soup.title or soup.select_one('[itemprop=isAccessibleForFree][content=false]'):return
    stamp=soup.select_one('meta[property="article:published_time"],meta[name="datePublished"],time[datetime]')
    date=date_value(stamp.get('datetime') or stamp.get('content','')) if stamp else None
    if not date:
        m=re.search(r'/(20\d\d-\d\d-\d\d)/',urlparse(url).path)
        date=date_value(m[1]) if m else None
    if not date or not 0<=(dt.date.fromisoformat(item['date'])-date).days<=14:return
    ignore=set('comic comics manga livre bande dessinee edition prix grand selection officielle festival nouvelle auteur series serie annonce premier premiere janvier fevrier mars avril juillet novembre decembre'.split())
    def termes(text):return {w for w in keywords(text)-ignore if not w.isdigit()}
    title=termes(item['title'])
    extra=termes(item['body'])-title
    name=soup.title.get_text(' ',strip=True)
    if not title&termes(name):return
    for p in soup.select('article p,main p,.entry-content p')[:80]:
        text=p.get_text(' ',strip=True)
        words=termes(text)
        if len(words&title)<2 or not (words&extra):continue
        return dict(url=url,date=date.isoformat(),titre=name[:200],termes_communs=sorted(words&(title|extra)),
                    nature='document cité concordant',independance='non établie',
                    empreinte=hashlib.sha256(raw).hexdigest(),
                    extrait_sha256=hashlib.sha256(' '.join(text.lower().split()).encode()).hexdigest())


class Veille:
    def __init__(self,memory,limit=4,reader=lecture):
        self.memory=memory
        self.remaining=limit
        self.reader=reader
        self.seen=set()

    def verifier(self,kind,item,html,ignore=()):
        import preparation_privee as prive
        origin=item['url']
        if not safe(origin):return []
        refs=[]
        for url in candidats(html,origin):
            if self.remaining<=0 or len(refs)>=2:break
            if url in ignore or url in self.seen:continue
            key='citation:'+hashlib.sha256(url.encode()).hexdigest()
            records=self.memory.data['sources']
            prev=records.get(key,{})
            if age(self.memory.now,prev.get('date'))<24:
                if prev.get('origine')==origin and prev.get('preuve') and prev.get('sujet')==item['title'] and prev.get('corps')==item['body'] and prev.get('parution')==item['date']:
                    refs.append(prev['preuve'])
                continue
            self.remaining-=1
            self.seen.add(url)
            entry=dict(date=self.memory.now.isoformat(),origine=origin,url=url,sujet=item['title'],corps=item['body'],parution=item['date'],usage=kind)
            records[key]=entry
            try:
                raw=self.reader(url)
                evidence=qualifier(item,url,raw)
                if evidence:
                    prive.conserver(raw,url,nature='reference_documentaire')
                    entry['preuve']=evidence
                    refs.append(evidence)
                entry['etat']='CONCORDANT' if evidence else 'NON_CONFIRME'
                self.memory.observe(kind,url,'+' if evidence else '0')
            except (requests.RequestException,ValueError,OSError) as exc:
                entry['etat']=type(exc).__name__
                self.memory.observe(kind,url,'-')
        return refs


def panorama(items,day,veille,feeds=None):
    """Les flux orientent une lecture. Aucun titre de flux ne devient un fait."""
    import xml.etree.ElementTree as ET
    from actus_9e_art.collecte import date_value
    from actus_9e_art.editorial import keywords
    from html import escape
    if feeds is None:feeds=('https://www.comicsbeat.com/feed/','https://aiptcomics.com/feed/')
    report={'flux_lus':0,'titres_dates':0,'documents':0}
    stop=set('marvel episode selection prix grand festival serie launch review previews preview december january book album exclusive cover announces'.split())
    def anchors(text):
        return {k for k in keywords(text)-stop if not k.isdigit()}
    targets=[(article,anchors(article['title'])) for article in items
             if not article.get('documents_concordants') and article.get('theme') in ('COMICS','MANGA','PRIX','FESTIVAL')]
    if not targets:return report
    for url in feeds[:2]:
        if veille.remaining<=0:break
        try:
            raw=veille.reader(url)
            if b'<!DOCTYPE' in raw.upper():continue
            entries=ET.fromstring(raw).findall('./channel/item')[:35]
            if not entries:continue
            report['flux_lus']+=1
            veille.memory.observe('ACTUS',url,'+')
        except (OSError,ValueError,requests.RequestException,ET.ParseError):
            veille.memory.observe('ACTUS',url,'-')
            continue
        for row in entries:
            date=date_value(row.findtext('pubDate',''))
            link=row.findtext('link','')
            if not date or not 1<=(day-date).days<=7 or not safe(link) or domaine(link)!=domaine(url):continue
            report['titres_dates']+=1
            subject=anchors(row.findtext('title',''))
            for item,words in targets:
                if item.get('documents_concordants') or len(subject&words)<2:continue
                docs=veille.verifier('ACTUS',item,'<article><p><a href="'+escape(link,quote=True)+'">RSS</a></p></article>')
                if docs:
                    item['documents_concordants']=[dict(x,nature='document concordant via flux',flux=url) for x in docs]
                    report['documents']+=1
    return report
