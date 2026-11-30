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
