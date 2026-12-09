"""Recherche ISBN dynamique : pages spécialisées, produit structuré et microdonnées.
Les URL de recherche sont des pistes ; aucun résultat n'est accepté sans preuve locale.
"""
import json,re,unicodedata
from urllib.parse import urlparse,urljoin
from bs4 import BeautifulSoup
import requests

PAGE_HOSTS={'www.glenat.com','www.drakoo.fr','www.abebooks.fr','www.decitre.fr','www.bdbase.fr','www.bubblebd.com','www.mangabase.fr',
            'www.eyrolles.com','www.michel-lafon.fr','ki-oon.com','www.ki-oon.com','www.nobi-nobi.fr',
            'www.hachette.fr','www.bdweb.fr','www.maisondelapresse.com','www.cultura.com','www.mollat.com',
            'www.fnac.com','www.bdfugue.com','www.comics-zone.com','www.manga-news.com'}
IMAGE_HOSTS=PAGE_HOSTS|{'media.hachette.fr','static.fnac-static.com','cdn.cultura.com','media.cultura.com',
                      'pictures.abebooks.com','images.abebooks.com','images-na.ssl-images-amazon.com',
                      'images-eu.ssl-images-amazon.com','www.decitre.fr','media.electre-ng.com'}
SPECIAL={
 '9782723488525':['https://www.bdbase.fr/manga/one-piece-tome-1-a-l-aube-d-une-grande-aventure-9782723488525','https://www.mollat.com/livres/1154336/eiichiro-oda-one-piece-edition-originale-vol-1-romance-dawn-a-l-aube-d-une-grande-aventure'],
 '9782382333709':['https://www.bdbase.fr/bd/le-grimoire-d-elfie-tome-7-la-riviere-aux-etoiles','https://www.maisondelapresse.com/le-grimoire-d-elfie-vol-07-histoire-complete-la-riviere-aux-etoiles-9782382333709-c.html'],
 '9782749958200':['https://www.bdbase.fr/manga/instinct-3','https://www.bubblebd.com/instinct-tome-3/album/ZAfDheT07LaqoM/O2lqPfBjuwjqmV','https://www.mangabase.fr/book/instinct/volume/instinct-fr-michel-lafon-tankobon/3'],
 '9791032723531':['https://www.manga-news.com/index.php/manga/Carnets-de-lapothicaire-les/vol-17','https://www.bdbase.fr/manga/les-carnets-de-l-apothicaire-17','https://www.bubblebd.com/les-carnets-de-l-apothicaire-tome-17/album/xV37pZGkjlaJmi','https://www.bdweb.fr/fr-fr/pazo-1/mangas-10/les-carnets-de-lapothicaire-t17']
}
def safe(url,hosts):
    try:
        p=urlparse(url)
        return p.scheme=='https' and p.hostname in hosts and not p.username and not p.password and p.port in (None,443)
    except (ValueError,TypeError):return False

def slug(title):
    a=unicodedata.normalize('NFKD',str(title).lower())
    return re.sub(r'[^a-z0-9]+','-',''.join(x for x in a if not unicodedata.combining(x))).strip('-')[:150]

def pages(ean,title,extra=()):
    return list(dict.fromkeys([*extra,*SPECIAL.get(ean,()),
        'https://www.abebooks.fr/products/isbn/'+ean,
        'https://www.decitre.fr/livres/'+slug(title)+'-'+ean+'.html',
        'https://www.eyrolles.com/BD-Jeunesse/Livre/'+slug(title)+'-'+ean+'/']))

def records(obj):
    if isinstance(obj,list):
        for item in obj:yield from records(item)
    elif isinstance(obj,dict):
        yield obj
        for key in ('@graph','mainEntity'):
            if key in obj:yield from records(obj[key])

def exact_id(value,ean):
    return re.sub(r'[-\s]','',str(value or ''))==ean

def extract(html,url,ean,title):
    from illyadera_covers import title_agrees,_tome,_norm
    soup=BeautifulSoup(html,'html.parser')
    def compatible(name):
        if not isinstance(name,str) or not title_agrees(title,name):return False
        # L'ISBN exact permet un titre sans numéro ; un numéro contradictoire reste interdit.
        if _tome(title) is not None and _tome(name) is not None and _tome(title)!=_tome(name):return False
        return not (re.search(r'\b(?:collector|limitee|coffret)\b',_norm(name)) and not re.search(r'\b(?:collector|limitee|coffret)\b',_norm(title)))
    def img(raw):
        if isinstance(raw,dict):raw=raw.get('url') or raw.get('contentUrl')
        if not isinstance(raw,str):return ''
        u=urljoin(url,raw)
        return u if safe(u,IMAGE_HOSTS) and not re.search(r'placeholder|no.image|default.image|logo|sprite',u,re.I) else ''
    found=[]
    def add(raw,name,method):
        u=img(raw)
        if u and u not in [x[0] for x in found]:found.append((u,name,method))
    for script in soup.find_all('script',type='application/ld+json'):
        try:rows=records(json.loads(script.string or script.get_text()))
        except (ValueError,TypeError):continue
        for row in rows:
            name=row.get('name') or row.get('title')
            if not compatible(name) or not any(exact_id(row.get(k),ean) for k in ('isbn','gtin13','gtin','ean')):continue
            images=row.get('image')
            for x in images if isinstance(images,list) else [images]:add(x,name,'JSON-LD produit ISBN')
    # Microdonnées : image ET ISBN ET titre dans le même objet produit.
    for node in soup.select('[itemscope][itemtype]'):
        if not re.search(r'/(?:Book|Product)$',node.get('itemtype','')):continue
        def values(key):
            return [x.get('content') or x.get('href') or x.get_text(' ',strip=True) for x in node.select('[itemprop="'+key+'"]')]
        names=values('name')
        ids=sum((values(k) for k in ('isbn','gtin13','gtin','ean')),[])
        if len(names)!=1 or not compatible(names[0]) or not any(exact_id(i,ean) for i in ids):continue
        # Si plusieurs éditions sont imbriquées, ne rien déduire de ce bloc.
        if any(re.fullmatch(r'(?:978|979)\d{10}',re.sub(r'[-\s]','',str(i))) and not exact_id(i,ean) for i in ids):continue
        for x in node.select('[itemprop="image"]'):add(x.get('content') or x.get('src') or x.get('href'),names[0],'Microdonnées ISBN')
    # Fiche unique : H1, ISBN explicitement affiché, image dont l'URL porte cet ISBN.
    # Pas d'OpenGraph générique ou de première image arbitraire.
    h=soup.find('h1')
    name=h.get_text(' ',strip=True) if h else ''
    main=soup.find('main') or soup
    text=main.get_text(' ',strip=True)
    ean_text=re.compile(r'(?<!\d)'+r'[-\s]*'.join(ean)+r'(?!\d)')
    if compatible(name) and ean_text.search(text):
        for x in main.select('img, meta[property="og:image"]'):
            for attr in ('src','data-src','data-original','content'):
                raw=x.get(attr,'')
                if isinstance(raw,str) and re.search(r'(?<!\d)'+ean+r'(?!\d)',raw):
                    add(raw,name,'Image indexée ISBN sur fiche exacte')
    return found

def candidates(book,get,extra=(),diagnostics=None):
    from illyadera_covers import isbn13
    ean=isbn13(book);title=book.get('titre') or book.get('title') or ''
    if not ean or not title:return
    for url in pages(ean,title,extra):
        if not safe(url,PAGE_HOSTS):continue
        try:
            response=get(url,timeout=10,headers={'User-Agent':'Illyadera/1.0 (verification ISBN)'},allow_redirects=True)
            response.raise_for_status()
            if not safe(response.url,PAGE_HOSTS) or len(response.content)>5_000_000:raise ValueError('Fiche hors périmètre')
            rows=extract(response.content,response.url,ean,title)
            if not rows and diagnostics is not None:diagnostics.append({'source':urlparse(url).hostname,'raison':'Aucune preuve image ISBN exploitable'})
            for image,name,method in rows:
                yield ('Catalogue ISBN dynamique',image,{'ean':ean,'reference':name,'page':response.url,'mode':method})
        except (requests.RequestException,ValueError,TypeError,AttributeError) as exc:
            if diagnostics is not None:diagnostics.append({'source':urlparse(url).hostname,'raison':type(exc).__name__})
