"""Collecte gratuite, bornée, avec attribution et contrôle de fraîcheur.
Les titres automatiques sont présentés comme des titres de presse, pas comme
des résumés rédigés par un journaliste. Aucune image distante n'est republiée.
"""
import preparation_privee as prive
import datetime as dt
import json
import re
import unicodedata
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse,urljoin,urldefrag
from pathlib import Path
import requests
from bs4 import BeautifulSoup
from .editorial import important,score,brief,editorial_score,compose_brief,rewrite_brief

ROOT=Path(__file__).resolve().parent
SOURCES={
 'www.bubblebd.com':('Bubble',False,'https://www.bubblebd.com/9emeart/','https://www.bubblebd.com/feed/'),
 'www.bodoi.info':('BoDoï',False,'https://www.bodoi.info/','https://www.bodoi.info/feed/'),
 'www.acbd.fr':('ACBD',True,'https://www.acbd.fr/category/actualites/','https://www.acbd.fr/feed/'),
 'www.citebd.org':('Cité internationale de la BD',True,'https://www.citebd.org/agenda',None),
 'www.palais-portedoree.fr':('Palais de la Porte Dorée',True,'https://www.palais-portedoree.fr/actualites',None),
 'actualitte.com':('ActuaLitté',False,'https://actualitte.com/','https://actualitte.com/rss-main.rss'),
 'www.actuabd.com':('ActuaBD',False,'https://www.actuabd.com/','https://www.actuabd.com/spip.php?page=backend'),
 'www.comicsblog.fr':('COMICSBLOG',False,'https://www.comicsblog.fr/news',None),
 'www.manga-news.com':('Manga-news',False,'https://www.manga-news.com/index.php/actus/','https://www.manga-news.com/index.php/feed/actumanga'),
 'www.lemonde.fr':('Le Monde',False,'https://www.lemonde.fr/bande-dessinee/','https://www.lemonde.fr/bande-dessinee/rss_full.xml'),
}
UA='Illyadera/1.0 (https://github.com/georgesatinne-design/agent-instagram-top7)'
def fold(s):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c)).split())
def clean(s):return ' '.join(BeautifulSoup(str(s),'html.parser').stripped_strings)
def allowed(url):
    p=urlparse(url)
    return p.scheme=='https' and p.hostname in SOURCES and not p.username and not p.password and p.port in (None,443)
def fetch(url,session):
    if not allowed(url):raise ValueError('Domaine non autorisé')
    # No arbitrary redirect or paywall bypass.
    r=session.get(url,headers={'User-Agent':UA},timeout=12,allow_redirects=False,stream=True)
    try:
        r.raise_for_status()
        if r.status_code!=200:raise ValueError('Redirection ou réponse non exploitable')
        chunks=[];size=0
        for b in r.iter_content(65536):
            size+=len(b)
            if size>3_000_000:raise ValueError('Page trop volumineuse')
            chunks.append(b)
        raw=b''.join(chunks)
        prive.conserver(raw,url,nature='source_actualites')
        # Requests applique Latin-1 par défaut à text/html sans charset.
        encoding=r.encoding or 'utf8'
        if encoding.lower() in ('iso-8859-1','latin-1'):
            try:return raw.decode('utf8')
            except UnicodeDecodeError:pass
        return raw.decode(encoding,errors='replace')
    finally:r.close()
def date_value(s):
    if not isinstance(s,str) or not s:return None
    try:return dt.date.fromisoformat(s[:10])
    except (ValueError,TypeError):pass
    try:return parsedate_to_datetime(s).date()
    except (ValueError,TypeError,OverflowError):return None
def broad_interest(title):
    s=fold(title)
    # Exclude isolated shops, local signings, school events and commercial offers.
    if re.search(r'\b(repreneur|reprend|reprise|dedicace|dedicaces|boutique|commercants|seance de signature|campagne de financement|precommande|agenda du week-end|classe de|concours local)\b',s):return False
    if re.search(r'\b(librairie|librairies)\b',s) and not re.search(r'\b(syndicat|secteur|marche|national|france|reseau|chiffres|etude|barometre|loi)\b',s):return False
    return True

def theme(title,host):
    s=fold(title)
    if not broad_interest(title):return None
    if re.search(r'\b(rumeur|leak|scoop|pourrait|suppose|teaser|bande-annonce|critique de|chronique|promo|concours|meilleures ventes|top 10|top 100|trailer|disparition|accuse|scandale)\b',s) or '?' in s:return None
    if host not in ('www.acbd.fr','www.citebd.org','www.actuabd.com','www.comicsblog.fr','www.manga-news.com') and not re.search(r'\b(bd|bande dessinee|manga|mangas|comics|roman graphique)\b',s):return None
    if 'angouleme' in s and 'selection' in s:return 'FESTIVAL'
    if host=='www.manga-news.com' and re.search(r'\b(fin|acheve|achevement|termine|s.acheve|prend fin|fini|nouveau manga|nouvelle serie|licence|annonce)\b',s):return 'MANGA'
    if host=='www.comicsblog.fr' and re.search(r'\b(spawn|invincible|x-men|wonder woman|serie|adaptation|crossover|marvel|dc comics|batman|spider-man|star wars|superman|avengers)\b',s):return 'COMICS'
    for name,pattern in [
        ('PRIX',r'\b(prix|laureat|laureate|finalistes|recompense|palmares)\b'),
        ('EXPOSITION',r'\b(exposition|retrospective|musee)\b'),
        ('FESTIVAL',r'\b(festival|salon|biennale)\b'),
        ('LIBRAIRIES',r'\b(librairie|librairies|repreneur)\b'),
        ('ÉDITION',r'\b(editeur|editeurs|edition|editions|publiera|publie|publication|reedition|integrale|nouvelle serie)\b'),
        ('PATRIMOINE',r'\b(archives|patrimoine|bibliotheque|collection|donation)\b'),
        ('CRÉATION',r'\b(auteur|autrice|dessinateur|dessinatrice|scenariste|adaptation)\b')]:
        if re.search(pattern,s):return name
    return None
def links(html,base):
    soup=BeautifulSoup(html,'html.parser')
    out=[]
    host=urlparse(base).hostname
    selector='article a[href], main h2 a[href], main h3 a[href], h2 a[href], h3 a[href]'
    if host=='www.comicsblog.fr':selector+=', main a[href], aside a[href]'
    if host=='www.actuabd.com':
        selector+=', a.text-dark[href]'
        if urlparse(base).query=='page=listebreves':selector+=', a[href^="+"]'
    if host=='www.manga-news.com':selector+=', a[href*="/index.php/actus/20"]'
    for a in soup.select(selector):
        url=urldefrag(urljoin(base,a['href']))[0]
        if host=='www.comicsblog.fr' and not re.match(r'^/[0-9]+-',urlparse(url).path):continue
        heading=a.select_one('h2,h3,h4')
        t=clean((heading or a).get_text(' ',strip=True))
        if allowed(url) and urlparse(url).hostname==urlparse(base).hostname and url!=base and 20<=len(t)<=170 and theme(t,urlparse(url).hostname):
            if url not in out:out.append(url)
    return out[:20]
def rss(html,base):
    # BeautifulSoup HTML parser tolerates malformed RSS; link text in XML
    # is parsed explicitly with ElementTree (no external entity resolution).
    import xml.etree.ElementTree as ET
    try:root=ET.fromstring(html)
    except ET.ParseError:return []
    out=[]
    for item in root.findall('.//item'):
        url=(item.findtext('link') or '').strip();t=clean(item.findtext('title') or '')
        day=date_value(item.findtext('pubDate'))
        if allowed(url) and urlparse(url).hostname==urlparse(base).hostname and day and theme(t,urlparse(url).hostname):
            out.append((url,day))
    return out[:25]
def actuabd_date(h):
    if not h:return None
    tag=h.parent.select_one('[data-print=date]') or h.parent.select_one('.post_commentbox > span')
    if not tag:return None
    parts=fold(tag.get_text(' ',strip=True)).split()
    if len(parts)!=3:return None
    months='janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre'.split()
    try:return dt.date(int(parts[2]),months.index(parts[1])+1,int(parts[0]))
    except (ValueError,OverflowError):return None


def article(html,url,fallback_date=None):
    soup=BeautifulSoup(html,'html.parser')
    def meta(key):
        m=soup.find('meta',attrs={'property':key}) or soup.find('meta',attrs={'name':key})
        return (m.get('content') or '') if m else ''
    h=soup.find('h1')
    title=clean(meta('og:title') or (h.get_text(' ',strip=True) if h else ''))
    day=date_value(meta('article:published_time') or meta('datePublished'))
    if not day:
        for script in soup.find_all('script',type='application/ld+json'):
            try:
                obj=json.loads(script.string or '{}')
                rows=obj if isinstance(obj,list) else obj.get('@graph',[obj])
                for x in rows:
                    if isinstance(x,dict) and x.get('datePublished'):day=date_value(x['datePublished']);break
            except (ValueError,TypeError,AttributeError):pass
            if day:break
    if not day:
        for tag in soup.select('article time[datetime], main time[datetime]'):
            day=date_value(tag.get('datetime')); 
            if day:break
    host=urlparse(url).hostname
    if host=='www.actuabd.com':
        stamp=actuabd_date(h)
        if stamp and any(d and d!=stamp for d in (day,fallback_date)):return None
        day=day or stamp
        if h:title=clean(h.get_text(' ',strip=True))
    if host=='www.comicsblog.fr' and h:
        title=clean(h.get_text(' ',strip=True))
    if host=='www.manga-news.com':
        match=re.match(r'^/index[.]php/actus/(\d{4})/(\d{2})/(\d{2})/',urlparse(url).path)
        if match:
            try:stamp=dt.date(*map(int,match.groups()))
            except ValueError:return None
            if (day and day!=stamp) or (fallback_date and fallback_date!=stamp):return None
            months='janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre'.split()
            suffix=f'{stamp.day} {months[stamp.month-1]} {stamp.year}'
            before,_,date_text=title.rpartition(', ')
            if before and re.fullmatch(r'\d{1,2} [a-z]+ \d{4}',fold(date_text)):
                if fold(date_text).lstrip('0')!=suffix:return None
                title=before
                day=stamp
    if host=='www.palais-portedoree.fr' and h:
        stamp=re.search(r'publie le (\d{1,2}) ([a-z]+) (20\d\d)',fold(soup.get_text(' ',strip=True)))
        if stamp:
            from sources.collecte import MONTHS
            day=dt.date(int(stamp[3]),MONTHS[stamp[2]],int(stamp[1]))
            title=h.get_text(' ',strip=True)
    day=day or fallback_date
    kind=theme(title,host)
    if not kind or not day or not 18<=len(title)<=145 or len(title.split())>22:return None
    description=clean(meta('og:description') or meta('description'))
    paragraphs=[re.sub(r'\s+([,.])',r'\1',p.get_text(' ',strip=True))
                for p in soup.select('article p, main p, #actu .actu-content p'+(', .single_page_content p' if host=='www.actuabd.com' else ''))]
    if host=='www.actuabd.com' and kind=='PRIX' and not important(title) and paragraphs:
        # Citation exacte du résultat, avec le même lauréat et le même prix.
        for sentence in re.split(r'(?<=[.!?])\s+',clean(paragraphs[0])):
            winner,sep,award=sentence.partition(' vient de recevoir le prix ')
            dated=re.match(r'(.{3,60} 20[0-9]{2}) de la meilleure? ',award)
            if dated:sentence=winner+sep+dated.group(1)+'.'
            if (sep and 3<=len(winner)<=45 and 18<=len(sentence)<=85 and sentence.endswith('.')
                    and fold(winner) in fold(title) and fold(award.split(' 20')[0].rstrip('.')) in fold(title)):
                title=sentence
                break
    if host=='www.palais-portedoree.fr' and kind=='PRIX' and paragraphs:
        winner=re.search(r'et à ([^,()]{3,48}) pour ([^,()]{3,60}) \([^)]+\) en bande dessinée[.]',paragraphs[0])
        if winner and 'ont été décernés' in paragraphs[0] and winner[1] in title:
            title='Prix BD de la Porte Dorée décerné à '+winner[1]
            text='Le prix BD de la Porte Dorée distingue '+winner[1]+' pour '+winner[2]+'.'
            return dict(title=title,body=text,theme=kind,source=SOURCES[host][0],url=url,
                        date=day.isoformat(),official=True,redaction=dict(text=text,evidence=[paragraphs[0]]))
    if host=='www.comicsblog.fr' and not important(title):
        # Une date dans un titre ne suffit pas. Exiger une annonce explicite
        # dans le corps avec le même album et le même mois de parution.
        for paragraph in paragraphs:
            match=re.fullmatch(r"(.{5,55}) a été annoncé pour le (\d{1,2} ([a-zéû]+ 20\d{2}))(?: au prix de [^.!?]+)?[.]",paragraph)
            if not match:continue
            work=match[1].removeprefix('Le premier tome de ')
            short=f'{work} annoncé pour le {match[2]}'
            if work in title and match[3] in title and len(short)<=85 and theme(short,host)==kind:
                title=short
                break
    if not important(title):return None
    # Une annonce de décès exige une confirmation indépendante avant sélection.
    if re.search(r'\bdeces\b',fold(title)):return None
    if host=='www.acbd.fr':
        paragraphs=[p.get_text(' ',strip=True) for p in soup.select_one('article').select('p')] if soup.select_one('article') else paragraphs
        description=''
    rédaction=rewrite_brief(title,description,paragraphs)
    if host=='www.comicsblog.fr':
        for paragraph in paragraphs:
            releases=re.fullmatch(r"Rendez-vous le (\d{1,2} [a-zéû]+ 20\d{2}) pour (.{5,78}) en version originale, et le (\d{1,2} [a-zéû]+ 20\d{2}) pour le même numéro en version française[.]",paragraph)
            if releases:
                vo,work,vf=releases.groups()
                text=f'{work} est annoncé le {vo} en version originale et le {vf} en français.'
                rédaction=dict(text=text,evidence=[paragraph],method='dates de parution comparées')
                break
        series=re.fullmatch(r"(.{3,42}) : une nouvelle mini-série annoncée chez (.{3,30}) par (.{3,40}) en ([a-zéû]+ 20[0-9]{2})",title)
        if series:
            work,publisher,author,month=series.groups()
            proof=next((x for x in paragraphs if work in x and month in x and 'est attendu' in x),None)
            if proof:
                text=f'La mini-série de {author} est annoncée chez {publisher} pour {month}.'
                rédaction=dict(text=text,evidence=[title,proof],method='auteur et échéance attestés')
                title=f'{work} : une nouvelle mini-série chez {publisher}'
    if not rédaction:return None
    body=rédaction['text']
    if len(rédaction['evidence'])==2 and body.startswith(title.rstrip('.')):
        detail=rédaction['evidence'][1]
        if body.endswith(detail) and 55<=len(detail)<=230:
            body=detail
            rédaction={**rédaction,'text':body,'evidence':[detail]}
    if len(title)>85:
        short=re.split(r'\s+[–—|]\s+',title)[0]
        if host=='www.comicsblog.fr' and len(short)>85:
            short=re.sub(r' au programme du (?:printemps|mois de [a-zéû]+) 20[0-9]{2} chez .+$','',short)
            if len(short)>85:short=re.sub(r'\s+\([^()]+\)$','',short)
            if len(short)>85:
                short=re.split(r' avec une série de | dans les premières pages | en un seul album$',short)[0]
        if host=='www.comicsblog.fr' and len(short)>85 and ' collection pour ' in fold(short):
            prefix,sep,details=short.partition(' chez ')
            if sep and 18<=len(prefix)<=85 and len(details)<=68 and re.search(r'20[0-9]{2}',details):
                body='Chez '+details+'.'
                rédaction={'text':body,'evidence':[title],'method':'annonce intégrale de la collection'}
                short=prefix
        if host=='www.comicsblog.fr' and len(short)>85:
            credits=re.fullmatch(r"(.+ lance une série sur .+) par [A-ZÀ-Ü][\w’-]+ [A-ZÀ-Ü][\w’-]+ et [A-ZÀ-Ü][\w’-]+ [A-ZÀ-Ü][\w’-]+ en [a-zéû]+ [0-9]{4}",short)
            if credits:
                short=credits.group(1)
                # Garder les noms et la date qui disparaissent du titre abrégé.
                if 'le scénariste' in body:
                    body='Série '+title[len(short)+1:]+'.'
                    rédaction={'text':body,'evidence':[title],'method':'crédits et date du titre original'}
        if 18<=len(short)<=85 and important(short) and theme(short,host)==kind:title=short
        else:return None
    item=dict(title=title,body=body,theme=kind,source=SOURCES[host][0],url=url,date=day.isoformat(),official=SOURCES[host][1],quote=True,redaction=rédaction)
    if host=='www.acbd.fr' and ',' in title:
        item['image_anchors']=[title.split(',')[0]]
    return item

def regrouper(items,*,version=4):
    """Une nouvelle, plusieurs témoignages. La similarité ne prouve pas l’indépendance."""
    groups=[]
    def signature(x):
        text=fold(x['title'])
        words=set(re.findall(r'[a-z]{4,}',text))-set('avec pour dans cette annonce manga comics prix grand selection finale festival nouvelle nouvelles serie recoit lance edition devoile bande dessinee'.split())
        phase=next((k for k,rx in [('finale',r'finalistes?|selection'),('resultat',r'remporte|laureat|recoit|recompens') ] if re.search(rx,text)),None)
        return words,phase
    for x in sorted(items,key=lambda row:(-editorial_score(row,version=version)[0],row['url'])):
        words,phase=signature(x)
        for group in groups:
            a,b=signature(group[0])
            if phase and b and phase!=b:continue
            if len(words&a)>=2 and len(words&a)>=.65*min(len(words),len(a)):
                group.append(x)
                break
        else:groups.append([x])
    for group in groups:
        head=group[0]
        refs=[]
        def origines(item):
            return {r['url'].split('?')[0].rstrip('/') for r in item.get('documents_concordants',[])}
        known=origines(head)
        bodies={fold(head.get('body',''))}
        sources={head['source']}
        for x in group[1:]:
            body=fold(x.get('body',''))
            if x['source'] in sources:continue
            if version>=4 and (known&origines(x) or (body and body in bodies)):continue
            refs.append({k:x[k] for k in ('url','title','date','source')})
            known.update(origines(x))
            sources.add(x['source'])
            bodies.add(body)
        yield dict(head,recoupements=refs) if refs else head


def select(items,day,used=(),seed_compat=False,*,version=4):
    def impact(item):return editorial_score(item,version=version)
    chosen=[];counts={};themes={};seen=set(used)
    def words(s):return set(re.findall(r'[a-z0-9]{4,}',fold(s)))-{'dans','pour','avec','bande','dessinee','manga','comics','nouvelle','prix','edition','2026','2027'}
    def rank(x):return (-impact(x)[0],-dt.date.fromisoformat(x['date']).toordinal(),not x.get('official',False),x['url'])
    # Diversité des sources d'abord, puis la priorité éditoriale existante.
    def valid(item):
        if not isinstance(item,dict) or not all(isinstance(item.get(k),str) and item[k].strip()
                for k in ('title','url','theme','date','source')):return False
        if not isinstance(item.get('body',''),str):return False
        try:
            dt.date.fromisoformat(item['date'])
            if item.get('event'):dt.date.fromisoformat(item['event'])
            return allowed(item['url'])
        except (ValueError,TypeError):return False
    pool=[x for x in filter(valid,items) if x['url'] not in seen and important(x['title'])
          and 0<=(day-dt.date.fromisoformat(x['date'])).days<=(14 if seed_compat else 7)]
    remaining=sorted(regrouper(pool,version=version),key=rank)
    while remaining:
        x=min(remaining,key=lambda item:(-impact(item)[0]+5*themes.get(item['theme'],0)+3*counts.get(item['source'],0),rank(item)))
        remaining.remove(x)
        if not allowed(x['url']) or x['url'] in seen or not broad_interest(x['title']) or not important(x['title']):continue
        age=(day-dt.date.fromisoformat(x['date'])).days
        if age<0 or age>(14 if seed_compat else 7):continue
        if x.get('event') and dt.date.fromisoformat(x['event'])<day:
            # Un résultat récent reste pertinent. Une invitation échue ne l'est plus.
            if (day-dt.date.fromisoformat(x['event'])).days>7 or not re.search(
                    r'\b(remporte|laureates?|recoit|decerne|empoche|prend fin|s.acheve|clap de fin)\b',fold(x['title'])):continue
        if counts.get(x['source'],0)>=2 or themes.get(x['theme'],0)>=3:continue
        w=words(x['title'])
        if any(len(w&words(y['title']))>=2 and len(w&words(y['title']))/max(1,min(len(w),len(words(y['title']))))>=0.65 for y in chosen):continue
        chosen.append({**x,'importance':impact(x)[0],'criteres_importance':impact(x)[1]});seen.add(x['url']);counts[x['source']]=counts.get(x['source'],0)+1;themes[x['theme']]=themes.get(x['theme'],0)+1
        if len(chosen)==5:break
    if len(chosen)!=5 or len(counts)<3:raise RuntimeError('Moins de cinq sujets fiables et diversifiés : aucune actualité inventée')
    return chosen
def choose_illustrated(items,day,used,eligible,*,seed_compat=False):
    pool=[x for x in items if isinstance(x,dict) and isinstance(x.get('url'),str)]
    used=tuple(used)
    while True:
        chosen=select(pool,day,used,seed_compat=seed_compat)
        rejected={x['url'] for x in chosen if not eligible(x)}
        if not rejected:return chosen
        pool=[x for x in pool if x['url'] not in rejected]

def collect(day,*,used=(),session=None,eligible=None,memory=None):
    session=session or requests.Session()
    seed=json.loads((ROOT/'premier_numero.json').read_text(encoding='utf8'))
    items=[]
    if day.isoformat()==seed['edition']:
        # First issue individually researched from the named original pages.
        # Revalidate each URL/anchors if accessible; verified seed persists even
        # if a temporary network failure prevents a fresh read.
        for x in seed['items']:
            x['official']=SOURCES[urlparse(x['url']).hostname][1]
        if eligible is None:return select(seed['items'],day,used,seed_compat=True)
        try:return choose_illustrated(seed['items'],day,used,eligible,seed_compat=True)
        except RuntimeError:
            print('ACTUS : vivier initial insuffisant, élargissement aux sources de la semaine')
            items.extend(seed['items'])
    from collections import Counter
    rejections=Counter()
    from autonomie.memoire import Memory
    from autonomie.references import Veille
    memory=memory or Memory()
    veille=Veille(memory,limit=3)
    leads=memory.leads('ACTUS',168)
    def documenter(raw,url,hint=None):
        item=article(raw,url,hint)
        if not item:
            rejections['article_non_qualifie']+=1
            return
        if not 1<=(day-dt.date.fromisoformat(item['date'])).days<=7:
            rejections['hors_semaine']+=1
            return
        from .recoupement import recouper,lire
        refs=recouper(item,raw,lambda u:lire(u,session))
        if prive.active():
            from .recoupement import autorise
            from autonomie.references import candidats
            connus=[u for u in candidats(raw,url) if autorise(u)]
            if not refs and editorial_score(item)[0]>=15:
                refs.extend(veille.verifier('ACTUS',item,raw,ignore=connus))
            item['page_sha256']=prive.conserver(raw.encode(),url,nature='source_actualites')
        if prive.active():memory.remember('ACTUS',url,url,9)
        if refs:item['documents_concordants']=refs
        items.append(item)

    attempted=set()
    for host,(source,official,index,feed) in sorted(SOURCES.items(),key=lambda x:-memory.score('ACTUS',x[1][2])):
        rejections.clear()
        candidates={}
        if feed:
            try:candidates.update(rss(fetch(feed,session),feed))
            except (requests.RequestException,ValueError):pass
        try:
            for url in links(fetch(index,session),index):candidates.setdefault(url,None)
        except (requests.RequestException,ValueError):pass
        remembered=[u for u in leads if urlparse(u).hostname==host]
        candidates={**dict.fromkeys(remembered[:5]),**candidates}
        for u in remembered[5:]:candidates.setdefault(u,None)
        # Les liens des index complémentaires ne dispensent jamais de lire l'article.
        if len(candidates)<12 and host in ('www.comicsblog.fr','www.manga-news.com','www.actuabd.com'):
            alternative='https://'+host+'/' if host!='www.actuabd.com' else 'https://www.actuabd.com/-Actualite-'
            try:
                for url in links(fetch(alternative,session),alternative):candidates.setdefault(url,None)
            except (requests.RequestException,ValueError):pass
        if host=='www.comicsblog.fr':
            for n in (2,3):
                page=index+'/all/'+str(n)
                try:
                    for url in links(fetch(page,session),page):candidates.setdefault(url,None)
                except (requests.RequestException,ValueError):pass
        before=len(items)
        failures=0
        for url,day_hint in list(candidates.items())[:24]:
            if url in used or url in attempted or (day_hint and not 0<=(day-day_hint).days<=14):
                rejections['doublon_ou_flux_ancien']+=1
                continue
            try:
                attempted.add(url)
                documenter(fetch(url,session),url,day_hint)
            except (requests.RequestException,ValueError,KeyError):failures+=1
        print('ACTUS_SOURCE',host,'pistes',len(candidates),'erreurs',failures,'articles',len(items)-before,'rejets',dict(rejections),flush=True)
    if prive.active() and veille.remaining:
        from autonomie.references import panorama
        print('ACTUS_VEILLE',panorama(items,day,veille),flush=True)
    # Comparer les événements avant toute recherche d’image. Une simple
    # annonce parmi les cinq justifie de consulter les autres rubriques.
    try:
        shortlist=select(items,day,used)
        if min(x['importance'] for x in shortlist)>=25:
            if eligible is None:return shortlist
            if all(eligible(x) for x in shortlist):return shortlist
    except RuntimeError:
        pass
    # Une seule extension de la fenêtre de navigation, jamais de la date éditoriale.
    print('ACTUS_DATES',[(x['source'],x['date'],x['theme']) for x in items],flush=True)
    seen=attempted|set(used)
    remaining=20
    for index in ('https://www.actuabd.com/spip.php?page=listebreves',
                  'https://www.manga-news.com/index.php/actus/?page=3',
                  'https://www.manga-news.com/index.php/actus/?page=2',
                  'https://www.citebd.org/actualites'):
        if not allowed(index):continue
        if not remaining:break
        try:urls=links(fetch(index,session),index)
        except (requests.RequestException,ValueError):continue
        print('ACTUS_REPLI',index,'pistes',len(urls),flush=True)
        for url in [u for u in urls if u not in seen][:min(6,remaining)]:
            seen.add(url)
            remaining-=1
            try:documenter(fetch(url,session),url)
            except (requests.RequestException,ValueError,KeyError):continue
    if eligible is not None:return choose_illustrated(items,day,used,eligible)
    return select(items,day,used)
