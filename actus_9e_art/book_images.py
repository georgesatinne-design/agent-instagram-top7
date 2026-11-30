"""Résolution bibliographique : titre + auteur + ISBN, puis couverture."""
import re,json
from urllib.parse import urlencode
from .web_images import fetch_public,confirms

def valid_isbn(value):
    return bool(re.fullmatch(r'\d{13}',value) and sum(int(c)*(1 if i%2==0 else 3) for i,c in enumerate(value))%10==0)

def book_candidates(item,session):
    for book in item.get('books',[]):
        isbn=book['isbn']
        if not valid_isbn(isbn) or not confirms(item['body']+' '+item['title'],book['title']):continue
        try:
            notice=fetch_public(session,book['notice'])
            from bs4 import BeautifulSoup
            txt=BeautifulSoup(notice,'html.parser').get_text(' ',strip=True)
            if not confirms(txt,book['title']) or not confirms(txt,book['author']) or isbn not in re.sub(r'[^0-9]','',txt):continue
        except Exception as exc:
            print('ACTUS_BOOK_NOTICE_REFUSE',str(exc)[:120]);continue
        urls=[]
        if book.get('cover') and book.get('cover_page'):
            try:
                page=fetch_public(session,book['cover_page'])
                if isbn in page and book['cover'] in page:urls.append((book['cover'],book['cover_page']))
            except Exception as exc:print('ACTUS_BOOK_COVER_PAGE',str(exc)[:120])
        urls.append(('https://covers.openlibrary.org/b/isbn/'+isbn+'-L.jpg?default=false','https://openlibrary.org/isbn/'+isbn))
        for url,source in urls:
            yield {'article':item['url'],'notice':source,'image_url':url,'credit':'Couverture : '+book['title']+' — '+book['author'],'licence':'Droits non renseignés','licence_url':'','correspondance':book['title']+' (album finaliste)','titre':book['title'],'droits_verifies':False,'recoupement':{'isbn':isbn,'notice':book['notice']}}


def discover_books(item,session,queries):
    """Recherche bibliographique dynamique. Ne déduit jamais un ISBN d'un titre
    approximatif. Exige un titre exact présent dans l'article et un auteur
    corroboré, ou deux catalogues concordants sur le même ISBN."""
    from .web_images import phrase
    body=item['title']+' '+item.get('body','')
    for q in list(dict.fromkeys(item.get('image_anchors',[])+queries))[:5]:
        if not confirms(body,q):continue
        if len(phrase(q).split())<2:continue
        try:
            url='https://openlibrary.org/search.json?'+urlencode({'title':q,'limit':5,'fields':'title,author_name,isbn,key'})
            data=json.loads(fetch_public(session,url))
        except Exception as exc:
            print('ACTUS_BOOK_SEARCH',type(exc).__name__);continue
        for doc in data.get('docs',[])[:5]:
            title=doc.get('title','')
            if phrase(title)!=phrase(q):continue
            authors=doc.get('author_name',[])
            if not authors:continue
            for isbn in [x for x in doc.get('isbn',[]) if valid_isbn(x)][:2]:
                try:
                    meta=json.loads(fetch_public(session,'https://www.googleapis.com/books/v1/volumes?'+urlencode({'q':'isbn:'+isbn,'maxResults':3})))
                except Exception as exc:
                    print('ACTUS_BOOK_CROSSCHECK',type(exc).__name__);continue
                for result in meta.get('items',[]):
                    info=result.get('volumeInfo',{})
                    if phrase(info.get('title',''))!=phrase(title):continue
                    if not any(phrase(a)==phrase(b) for a in authors for b in info.get('authors',[])):continue
                    if not any(x.get('identifier')==isbn for x in info.get('industryIdentifiers',[])):continue
                    yield {'article':item['url'],'notice':'https://openlibrary.org/isbn/'+isbn,
                           'image_url':'https://covers.openlibrary.org/b/isbn/'+isbn+'-L.jpg?default=false',
                           'credit':'Couverture : '+title+' — '+authors[0],'licence':'Droits non renseignés',
                           'licence_url':'','correspondance':title,'titre':title,'droits_verifies':False,
                           'recoupement':{'isbn':isbn,'catalogues':['Open Library','Google Books']}}
