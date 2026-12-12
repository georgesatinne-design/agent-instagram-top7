"""Découverte des images sur la page de l'actualité, sans catalogue d'images.
Découverte et autorisation sont deux étapes distinctes : une balise og:image
n'accorde pas, à elle seule, le droit de republier un visuel.
"""
import json,re
from urllib.parse import urljoin,urlparse,unquote
from bs4 import BeautifulSoup

def license_name(url):
    m=re.fullmatch(r'https://creativecommons.org/(licenses/(by|by-sa)/(2\.5|[234]\.0)|publicdomain/zero/1\.0)/?',str(url))
    if not m or (m[2]=='by-sa' and m[3]!='4.0'):return None
    return ('CC BY-SA ' if m[2]=='by-sa' else 'CC BY ')+m[3] if m[2] else 'CC0 1.0'

def nodes(obj):
    if isinstance(obj,dict):
        yield obj
        for val in obj.values():yield from nodes(val)
    elif isinstance(obj,list):
        for val in obj:yield from nodes(val)

def absolute(raw,base):
    if not isinstance(raw,str) or not raw:return None
    url=urljoin(base,raw);p=urlparse(url)
    # Les CDN externes sont découverts mais pas téléchargés sans politique de domaine.
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443):return None
    return url

def discover(html,url):
    soup=BeautifulSoup(html,'html.parser');found={}
    def add(raw,kind,desc='',credit='',license_url=''):
        u=absolute(raw,url)
        if not u or re.search(r'logo|avatar|favicon|placeholder|tracking|pixel|sprite|advert',u,re.I):return
        row={'image_url':u,'notice':url,'origine':kind,'description':str(desc)[:300],
             'credit':str(credit)[:200],'licence_url':str(license_url)}
        prior=found.get(u)
        if not prior:found[u]=row
        else:
            if kind=='image principale':prior['origine']=kind
            if desc and not prior['description']:prior['description']=str(desc)[:300]
            if credit:prior['credit']=str(credit)[:200]
            if license_url:prior['licence_url']=str(license_url)
    if urlparse(url).hostname=='www.actuabd.com':
        h=soup.find('h1')
        img=soup.select_one('.single_page_content img[alt][src]')
        if h and img and ' '.join(img['alt'].split())==' '.join(h.get_text(' ',strip=True).split()):
            add(img['src'],'image principale',img['alt'])
    for script in soup.find_all('script',type='application/ld+json'):
        try:data=json.loads(script.string or '{}')
        except (ValueError,TypeError):continue
        for node in nodes(data):
            typ=node.get('@type',[])
            if 'ImageObject' not in ([typ] if isinstance(typ,str) else typ or []):continue
            creator=node.get('creator') or node.get('creditText') or node.get('copyrightHolder') or ''
            if isinstance(creator,dict):creator=creator.get('name','')
            if isinstance(creator,list):creator=', '.join(str(x.get('name','')) if isinstance(x,dict) else str(x) for x in creator)
            add(node.get('contentUrl') or node.get('url'),'ImageObject',node.get('caption') or node.get('name') or node.get('description',''),creator,node.get('license',''))
    for key in ('og:image','og:image:secure_url','twitter:image','twitter:image:src'):
        for tag in soup.find_all('meta',attrs={'property':key})+soup.find_all('meta',attrs={'name':key}):
            add(tag.get('content'),'image principale')
    for fig in soup.select('article figure, main figure'):
        caption=fig.find('figcaption');link=fig.select_one('a[rel~="license"]')
        credit=fig.select_one('[itemprop="creator"], [itemprop="creditText"]')
        for img in fig.select('img'):
            add(img.get('data-src') or img.get('data-lazy-src') or img.get('src'),'figure',
                ' '.join((img.get('alt',''),caption.get_text(' ',strip=True) if caption else '')),
                credit.get_text(' ',strip=True) if credit else '',link.get('href','') if link else '')
    for img in soup.select('article img, main img, [itemprop="articleBody"] img, .entry-content img, .article-content img, .news-content img, [itemprop="image"], .product-image img, .product-cover img, .cover img'):
        desc=' '.join((img.get('alt',''),img.get('title',''),unquote(img.get('src',''))))
        add(img.get('data-src') or img.get('data-lazy-src') or img.get('data-original') or img.get('src') or img.get('content'),'image article',desc)
        for attr in ('srcset','data-srcset'):
            variants=[v.strip().split()[0] for v in img.get(attr,'').split(',') if v.strip()]
            for v in reversed(variants[-3:]):add(v,'image article',desc)
    for tag in soup.select('picture source[srcset], noscript img'):
        raw=tag.get('srcset','')
        variants=[v.strip().split()[0] for v in raw.split(',') if v.strip()]
        for v in reversed(variants[-3:]):add(v,'image article',tag.get('alt',''))
        add(tag.get('src'),'image article',tag.get('alt',''))
    for script in soup.find_all('script',type='application/ld+json'):
        try:data=json.loads(script.string or '{}')
        except (ValueError,TypeError):continue
        for node in nodes(data):
            typ=node.get('@type',[])
            if not set([typ] if isinstance(typ,str) else typ or [])&{'Book','Product','NewsArticle','Article'}:continue
            raw=node.get('image',[])
            for val in raw if isinstance(raw,list) else [raw]:
                if isinstance(val,dict):add(val.get('contentUrl') or val.get('url'),'image principale',val.get('caption') or node.get('name') or node.get('headline',''))
                else:add(val,'image principale',node.get('name') or node.get('headline',''))
    return list(found.values())[:80]
