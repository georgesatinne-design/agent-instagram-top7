"""Passerelles communes: ACTUS, TOP BD/MANGA/COMICS et ANECDOTES.
La découverte est séparée de la preuve; aucune image générée.
"""
import preparation_privee as prive
import re
from pathlib import Path
from urllib.parse import urlparse
def exact_book_candidates(item,session):
    from isbn_catalogues import candidates
    from illyadera_covers import isbn13
    for book in item.get('books',[]):
        ean=isbn13(book)
        if not ean:continue
        for provider,url,proof in candidates(book,session.get):
            yield {'article':item['url'],'notice':proof['page'],'image_url':url,
                   'credit':'Couverture : '+book['title'],'licence':'Droits non renseignés','licence_url':'',
                   'correspondance':book['title'],'titre':book['title'],'droits_verifies':False,
                   'recoupement':proof}
def cover_web_candidates(book,get):
    """Recherche secondaire pour TOP, sans substituer un autre tome."""
    from actus_9e_art.web_images import search_pages,confirms
    from actus_9e_art.page_images import discover
    from illyadera_covers import isbn13,title_agrees,_tome,_safe
    from isbn_catalogues import extract,PAGE_HOSTS
    import requests
    ean=isbn13(book);title=book.get('titre') or book.get('title') or ''
    if not ean or not title:return
    with requests.Session() as session:
        for page,label in search_pages(session,'"'+ean+'" "'+title+'" couverture')[:6]:
            if urlparse(page).hostname not in PAGE_HOSTS:continue
            try:
                response=get(page,timeout=12,allow_redirects=False)
                if response.status_code!=200 or len(response.content)>2_000_000:continue
                for image,name,method in extract(response.content,page,ean,title):
                    if _safe(image) and title_agrees(title,name) and (_tome(title) is None or _tome(name)==_tome(title)):
                        yield ('Recherche web — ISBN exact',image,{'ean':ean,'reference':name,'page':page,'mode':method})
            except (requests.RequestException,ValueError,TypeError):continue

def anecdote_web_candidates(fact,scene,session):
    """Une page indépendante doit confirmer les deux ancres narratives.
    En atelier privé, conserver les mentions disponibles sans filtrer par licence."""
    from actus_9e_art.web_images import web_candidates
    from image_policy import open_credit_license
    page,role,query,must,secondary=scene
    item={'url':'https://github.com/georgesatinne-design/agent-instagram-top7',
          'title':query,'body':query,'image_anchors':list(must),'theme':'HISTOIRE'}
    for row in web_candidates(item,session,list(must),query_suffix='archive illustration photographie'):
        from actus_9e_art.web_images import confirms
        blob=row['titre']+' '+row.get('description','')
        from anecdotes_auto.recherche_images import _match_candidate
        if not any(confirms(blob,a) for a in secondary):continue
        if not _match_candidate({'meta_text':blob},scene):continue
        if not prive.active() and not (row['licence']=='CC0 1.0' or open_credit_license(row['licence'],row['licence_url'],row['credit'])):continue
        yield row
