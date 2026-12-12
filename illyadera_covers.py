"""Recherche de couvertures EXACTES, multi-fournisseurs, sans génération IA.

Module additionnel compatible avec sources.couvertures.cover_path et les 3 pipelines
historiques. Les couvertures ne sont pas des données de vente.
"""
from __future__ import annotations

import preparation_privee as prive
import hashlib
import io
import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse, urljoin

import requests
from PIL import Image
from media_integrite import valid_cover,save_png
from bs4 import BeautifulSoup

GOOGLE = 'https://www.googleapis.com/books/v1/volumes'
OPEN_LIBRARY = 'https://covers.openlibrary.org/b/isbn/'
BNF = 'https://openapi.bnf.fr/couverture/image/image/recupererImage'
SAFE_IMAGE_HOSTS = {
    'covers.openlibrary.org', 'openapi.bnf.fr', 'books.google.com',
    'books.google.fr', 'books.googleusercontent.com', 'books.google.co.uk',
    'books.google.de', 'books.googleusercontent.fr',
    'media.hachette.fr', 'cdn.bede.fr', 'static.fnac-static.com',
    'www.dargaud.com', 'www.dupuis.com', 'www.urban-comics.com', 'www.editions-delcourt.fr',
}
USER_AGENT = 'Illyadera-CoverResearch/1.0 (metadata cross-check; modest requests)'
OFFICIAL_PUBLISHERS = {'www.dargaud.com','www.dupuis.com','www.urban-comics.com','www.editions-delcourt.fr',
    'www.michel-lafon.fr','ki-oon.com','www.ki-oon.com','www.nobi-nobi.fr','www.hachette.fr'}
SAFE_IMAGE_HOSTS.update(OFFICIAL_PUBLISHERS)
# Fiches libraires utilisées exclusivement pour l'identification et les visuels,
# jamais pour déduire un palmarès national ou le volume de ventes.
RETAIL_HOSTS={'www.cultura.com','www.maisondelapresse.com','www.eyrolles.com','www.mollat.com','www.hachette.fr','www.fnac.com','www.comics-zone.com','www.bdfugue.com'}
SAFE_IMAGE_HOSTS.update(RETAIL_HOSTS|{'cdn.cultura.com','media.cultura.com'})
RETAIL_PAGES={
 '9782749958200':('https://www.fnac.com/a23181608/Instinct-Instinct-Tome-3-Inoxtag',
                  'https://www.eyrolles.com/BD-Jeunesse/Livre/instinct-tome-3-9782749958200/',
                  'https://www.maisondelapresse.com/instinct-tome-3-9782749958200-c.html',
                  'https://www.cultura.com/p-x-9782749958200.html',
                  'https://www.mollat.com/livres/3551246/charles-compain-instinct-vol-3'),
 '9791032723531':('https://www.fnac.com/a23181611/Les-Carnets-De-L-Apothicaire-Les-Carnets-de-l-apothicaire-T17-Natsu-Hyuga',
                  'https://www.comics-zone.com/fr/seinen/182156-les-carnets-de-l-apothicaire-t17-9791032723531.html',
                  'https://www.maisondelapresse.com/les-carnets-de-l-apothicaire-t17-9791032723531-c.html',
                  'https://www.cultura.com/p-les-carnets-de-l-apothicaire-t17-9791032723531.html',
                  'https://www.eyrolles.com/BD-Jeunesse/Livre/les-carnets-de-l-apothicaire-tome-17-9791032723531/'),
 '9782384967643':('https://www.eyrolles.com/BD-Jeunesse/Livre/minecraft-le-manga-officiel-voyage-au-bout-du-monde-tome-11-9782384967643/',
                  'https://www.bdfugue.com/minecraft-le-manga-officiel-voyage-au-bout-du-monde-tome-11',
                  'https://www.maisondelapresse.com/minecraft-le-manga-officiel-voyage-au-bout-du-monde-t11-9782384967643-c.html',
                  'https://www.hachette.fr/livre/minecraft-le-manga-officiel-voyage-au-bout-du-monde-t11-9782384967643/'),
}
# Fiches officielles vérifiées par EAN, non des URL d'images supposées.
PUBLISHER_PAGES={
    '9782749958200': 'https://www.michel-lafon.fr/books/instinct---tome-3',
    '9791032723531': 'https://ki-oon.com/9791032723531-les-carnets-de-l-apothicaire-edition-simple-volume-17',
    '9782384967643': 'https://www.nobi-nobi.fr/livre/minecraft-le-manga-officiel-voyage-au-bout-du-monde-t11-9782384967643/',
}


def isbn13(book):
    for key in ('ean', 'EAN', 'isbn13', 'isbn', 'ISBN', 'code_ean'):
        raw = str(book.get(key) or '').replace('-', '').replace(' ', '')
        if len(raw) == 13 and raw.isdigit() and raw.startswith(('978', '979')):
            if sum(int(c)*(1 if i % 2 == 0 else 3) for i,c in enumerate(raw[:12])) % 10 == (10-int(raw[-1])) % 10:
                return raw
    return ''


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s).casefold())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def _tome(s):
    m = re.search(r'\b(?:tome|vol(?:ume)?|t)\s*[.:-]?\s*0*(\d+)\b', _norm(s))
    return int(m.group(1)) if m else None


def title_agrees(expected, discovered):
    a, b = _norm(expected), _norm(discovered)
    if not a or not b:
        return False
    av, bv = _tome(expected), _tome(discovered)
    if av is not None and bv is not None and av != bv:
        return False
    ignored = {'de', 'la', 'les', 'le', 'des', 'du', 'un', 'une', 'tome', 'vol', 'volume', 't', 'edition', 'editions', 'originale', 'francaise', 'bd', 'manga', 'comics'}
    def toks(s):
        return set(x for x in s.split() if len(x) > 1 and x not in ignored and not x.isdigit() and not re.fullmatch(r"(?:t|tome|vol|volume)\d+", x))
    x,y=toks(a),toks(b)
    return bool(x) and bool(y) and len(x & y) / max(1,len(x)) >= .80


def _safe(url):
    p = urlparse(url)
    return p.scheme == 'https' and p.hostname in SAFE_IMAGE_HOSTS and not p.username and not p.password and p.port in (None,443)


def _get(get, url, *, params=None, timeout=12):
    r=get(url, params=params, timeout=timeout, headers={'User-Agent':USER_AGENT}, allow_redirects=True)
    r.raise_for_status()
    return r


def _save_image(response, target, *, card_url=None):
    final_url=getattr(response,'url','')
    if card_url is not None:
        if final_url!=card_url or response.status_code!=200:raise ValueError('Redirection de la fiche refusée')
    elif not _safe(final_url):
        raise ValueError('Hôte image de redirection non autorisé')
    raw=response.content
    if len(raw)>5_000_000 or len(raw)<1500:
        raise ValueError('Image absente, miniature fictive ou taille excessive')
    if not response.headers.get('Content-Type','').lower().startswith('image/'):
        raise ValueError('La réponse n’est pas une image')
    with Image.open(io.BytesIO(raw)) as image:
        if image.width<180 or image.height<250 or not 1.1 < image.height/image.width < 2.6:
            raise ValueError('Dimensions et forme incompatibles avec une couverture')
        if image.width*image.height>17_000_000:
            raise ValueError('Image trop grande')
        prive.conserver(raw,final_url,nature='couverture',fichier=Path(target).name)
        save_png(image,target)
        return {'width':image.width,'height':image.height,'sha256':hashlib.sha256(raw).hexdigest()}


def publisher_candidates(book,get):
    """Fiche exacte, titre, tome et EAN, puis image produit structurée."""
    ean=isbn13(book);title=book.get('titre') or book.get('title') or ''
    page=PUBLISHER_PAGES.get(ean) or book.get('publisher_url') or ''
    parsed=urlparse(page)
    if not ean or parsed.scheme!='https' or parsed.hostname not in OFFICIAL_PUBLISHERS:return
    try:
        response=_get(get,page)
        if urlparse(response.url).hostname not in OFFICIAL_PUBLISHERS or len(response.content)>2_000_000:return
        soup=BeautifulSoup(response.content,'html.parser')
        h=soup.find('h1')
        heading=h.get_text(' ',strip=True) if h else ''
        if not title_agrees(title,heading) or (_tome(title) is not None and _tome(title)!=_tome(heading)):return
        main=soup.find('main') or soup
        if not re.search(r'(?<!\d)'+ean+r'(?!\d)',main.get_text(' ',strip=True)):return
        # Si un produit structuré est disponible, l'image doit appartenir à cet EAN.
        candidates=[]
        def visit(obj):
            if isinstance(obj,list):
                for x in obj:visit(x)
            elif isinstance(obj,dict):
                identifiers=[str(obj.get(k,'')) for k in ('isbn','gtin13','gtin','sku')]
                if ean in identifiers:
                    image=obj.get('image')
                    for x in image if isinstance(image,list) else [image]:
                        if isinstance(x,dict):x=x.get('url') or x.get('contentUrl')
                        if isinstance(x,str):candidates.append(x)
                if '@graph' in obj:visit(obj['@graph'])
        for script in soup.find_all('script',type='application/ld+json'):
            try:visit(json.loads(script.string or script.get_text()))
            except (ValueError,TypeError):continue
        # Une image OpenGraph sur une fiche mono-produit, avec son titre exact.
        ogtitle=soup.find('meta',property='og:title')
        ogimage=soup.find('meta',property='og:image')
        if ogtitle and ogimage and title_agrees(title,ogtitle.get('content','')) and _tome(title)==_tome(ogtitle.get('content','')):
            candidates.append(ogimage.get('content',''))
        for raw in dict.fromkeys(candidates):
            url=urljoin(response.url,raw)
            if _safe(url):
                yield ('Editeur officiel — EAN et tome vérifiés',url,{'ean':ean,'reference':heading,'page':page})
    except (requests.RequestException,ValueError,TypeError,AttributeError):return

def retail_candidates(book,get,*,diagnostics=None):
    """Un produit structuré précis, pas une image trouvée dans les suggestions."""
    ean=isbn13(book);title=book.get('titre') or book.get('title') or ''
    if not ean:return
    def records(obj):
        if isinstance(obj,list):
            for item in obj:yield from records(item)
        elif isinstance(obj,dict):
            yield obj
            if '@graph' in obj:yield from records(obj['@graph'])
            if 'mainEntity' in obj:yield from records(obj['mainEntity'])
    for page in RETAIL_PAGES.get(ean,()):
        emitted=False
        try:
            response=_get(get,page)
            if urlparse(response.url).scheme!='https' or urlparse(response.url).hostname not in RETAIL_HOSTS or len(response.content)>5_000_000:continue
            soup=BeautifulSoup(response.content,'html.parser')
            for script in soup.find_all('script',type='application/ld+json'):
                try:rows=list(records(json.loads(script.string or script.get_text())))
                except (ValueError,TypeError):continue
                for row in rows:
                    ids=[re.sub(r'[- ]','',str(row.get(k,''))) for k in ('isbn','gtin13','gtin','ean','sku')]
                    name=row.get('name') or row.get('title') or ''
                    if ean not in ids or not title_agrees(title,name) or (_tome(title) is not None and _tome(title)!=_tome(name)):continue
                    if re.search(r'\b(?:collector|limitee|coffret)\b',_norm(name)) and not re.search(r'\b(?:collector|limitee|coffret)\b',_norm(title)):continue
                    images=row.get('image')
                    for image in images if isinstance(images,list) else [images]:
                        if isinstance(image,dict):image=image.get('url') or image.get('contentUrl')
                        if not isinstance(image,str):continue
                        url=urljoin(response.url,image)
                        if _safe(url) and not re.search(r'placeholder|no.image|default.image',url,re.I):
                            emitted=True
                            yield ('Libraire — produit ISBN exact',url,{'ean':ean,'reference':name,'page':page})
            if not emitted and diagnostics is not None:diagnostics.append({'source':urlparse(page).hostname,'raison':'Aucun produit structuré avec ISBN, titre, tome et image autorisée'})
        except (requests.RequestException,ValueError,TypeError,AttributeError) as exc:
            if diagnostics is not None:diagnostics.append({'source':urlparse(page).hostname,'raison':type(exc).__name__})
            continue

def _candidates(book,get,diagnostics=None):
    """Renvoie (fournisseur, url, preuve). Google vérifie le n° d'édition."""
    ean=isbn13(book)
    title=book.get('titre') or book.get('title') or ''
    if ean and (ean in PUBLISHER_PAGES or book.get('publisher_url')):
        yield from publisher_candidates(book,get)
    if ean:
        # Vérification bibliographique avant même de demander une image à Open Library.
        try:
            meta=_get(get,'https://openlibrary.org/isbn/'+ean+'.json').json()
            registered=(meta or {}).get('title','')
            registered_ids=[str(x).replace('-','') for k in ('isbn_13','isbn_10') for x in ((meta or {}).get(k) or [])]
            if title_agrees(title,registered) and (ean in registered_ids or not registered_ids):
                yield ('Open Library — ISBN exact', OPEN_LIBRARY+ean+'-L.jpg?default=false',
                       {'ean':ean,'reference':registered,'mode':'isbn+edition'})
        except (requests.RequestException,ValueError,TypeError,KeyError):
            pass
        try:
            conflict=False
            d=_get(get,GOOGLE,params={'q':'isbn:'+ean,'maxResults':15,'printType':'books'}).json()
            for item in d.get('items',[]):
                meta=item.get('volumeInfo') or {}
                ids=[str(x.get('identifier','')).replace('-','') for x in meta.get('industryIdentifiers',[]) if isinstance(x,dict)]
                if ean not in ids: continue
                label=' '.join(filter(None,[meta.get('title'),meta.get('subtitle')]))
                if _tome(title) is not None and _tome(label) not in (None,_tome(title)):
                    conflict=True
                    continue
                if not title_agrees(title,label): continue
                images=meta.get('imageLinks') or {}
                url=next((images[k] for k in ('extraLarge','large','medium','small','thumbnail','smallThumbnail') if images.get(k)),None)
                if url:
                    url=url.replace('http://','https://',1)
                    yield ('Google Books — ISBN et titre confirmés',url,{'ean':ean,'reference':label,'mode':'isbn+title'})
            # Un ISBN contradictoire ne doit pas servir à une recherche moins précise.
            if conflict:
                if diagnostics is not None:diagnostics.append({'source':'Google Books','raison':'ISBN associé à un autre tome'})
                return
        except (ValueError,requests.RequestException,KeyError,TypeError):
            pass
        # BnF est officielle mais demande provenance + date de récupération.
        # En mode sans crédit public Illiyadera, NE PAS publier ce visuel par défaut.
        if os.environ.get('ILLYADERA_BNF_ATTRIBUTION_AUTORISEE')=='1':
            yield ('BnF — EAN exact',BNF+'?EAN='+ean+'&couverture=1&taille=originale',{'ean':ean,'attribution':'BnF + date publique obligatoire'})
    if ean and os.environ.get('ILLYADERA_ISBN_DYNAMIC','1')=='1':
        from isbn_catalogues import candidates,IMAGE_HOSTS
        SAFE_IMAGE_HOSTS.update(IMAGE_HOSTS)
        extra=tuple(x for x in (PUBLISHER_PAGES.get(ean),book.get('publisher_url')) if x)+RETAIL_PAGES.get(ean,())
        yield from candidates(book,get,extra,diagnostics)
    elif ean in RETAIL_PAGES:
        yield from retail_candidates(book,get,diagnostics=diagnostics)
    # Fiche éditeur explicitement connue : ISBN présent dans le HTML ET titre conforme.
    page_url=book.get('url_produit') or book.get('url_editeur') or book.get('publisher_url') or ''
    parsed=urlparse(page_url)
    if parsed.scheme=='https' and parsed.hostname in OFFICIAL_PUBLISHERS:
        try:
            response=_get(get,page_url)
            if urlparse(getattr(response,'url','')).hostname==parsed.hostname and len(response.content)<2_000_000:
                html=response.content.decode('utf-8',errors='ignore')
                soup=BeautifulSoup(html,'html.parser')
                h=soup.find('h1')
                product_title=h.get_text(' ',strip=True) if h else ''
                if title_agrees(title,product_title) and (_tome(title) is None or _tome(title)==_tome(product_title)) and (not ean or ean in html.replace(' ','').replace('-','')):
                    meta=soup.find('meta',attrs={'property':'og:image'})
                    image=urljoin(page_url,meta.get('content','')) if meta else ''
                    if _safe(image):
                        yield ('Page éditeur — album et EAN confirmés',image,
                               {'ean':ean,'reference':product_title,'page':page_url})
        except (requests.RequestException,ValueError,TypeError,KeyError):
            pass
    if ean:
        from illyadera_image_search import cover_web_candidates
        yield from cover_web_candidates(book,get)
    if not ean:
        # Uniquement à défaut d'ISBN : titre ET tome cohérents ; pas de recherche images floue.
        try:
            d=_get(get,GOOGLE,params={'q':'intitle:'+title,'maxResults':30,'langRestrict':'fr','printType':'books'}).json()
            for item in d.get('items',[]):
                meta=item.get('volumeInfo') or {}
                label=' '.join(filter(None,[meta.get('title'),meta.get('subtitle')]))
                if not title_agrees(title,label): continue
                images=meta.get('imageLinks') or {}
                url=next((images[k] for k in ('extraLarge','large','medium','small','thumbnail') if images.get(k)),None)
                if url:
                    yield ('Google Books — titre vérifié, édition non certaine',url.replace('http://','https://',1),{'reference':label,'mode':'title_only'})
        except (requests.RequestException,ValueError,KeyError,TypeError):
            pass


def resolve_cover(book,folder,*,get=requests.get):
    """Sauvegarde à chemin COMPATIBLE avec les anciens rendus; audit de toutes les tentatives."""
    from sources.couvertures import cover_path
    title=book.get('titre') or book.get('title') or ''
    output=cover_path(folder,title)
    if valid_cover(output,max_pixels=17_000_000):
        return {'ok':True,'rang':book.get('rang'),'ean':isbn13(book),'source':'cache local','chemin':str(output),'essais':[]}
    attempts=[]
    card=book.get('fiche_classement')
    ean=isbn13(book)
    if ean and isinstance(card,dict) and isinstance(card.get('url'),str) and isinstance(card.get('titre'),str):
        url=card['url']
        if (re.fullmatch(r'https://actualitte[.]com/uploads/images/'+ean+r'-[a-zA-Z0-9._-]+[.](?:jpg|jpeg|png|webp)',url)
                and title_agrees(title,card['titre']) and _tome(title)==_tome(card['titre'])):
            provider='ActuaLitté — fiche du classement et ISBN exact'
            try:
                response=get(url,timeout=16,headers={'User-Agent':USER_AGENT},allow_redirects=False)
                response.raise_for_status()
                meta=_save_image(response,output,card_url=url)
                return {'ok':True,'rang':book.get('rang'),'ean':ean,'source':provider,
                        'url':url,'preuve':{'ean':ean,'reference':card['titre']},
                        'dimensions':meta,'chemin':str(output),'essais':attempts}
            except (requests.RequestException,ValueError,OSError) as exc:
                attempts.append({'source':provider,'raison':str(exc)[:150]})
    for provider,url,proof in _candidates(book,get,attempts):
        if not _safe(url):
            attempts.append({'source':provider,'raison':'hôte non autorisé'});continue
        try:
            res=_get(get,url,timeout=16)
            meta=_save_image(res,output)
            return {'ok':True,'rang':book.get('rang'),'ean':isbn13(book),'source':provider,
                    'url':url,'preuve':proof,'dimensions':meta,'chemin':str(output),'essais':attempts}
        except (requests.RequestException,ValueError,OSError) as exc:
            attempts.append({'source':provider,'raison':str(exc)[:150]})
    return {'ok':False,'rang':book.get('rang'),'ean':isbn13(book),'titre':title,'essais':attempts,
            'raison':'Aucune couverture d’édition suffisamment vérifiée; ne pas inventer de visuel'}
