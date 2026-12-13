"""Contrôle du rayon lié à un EAN, sans déduire le genre du titre."""
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import requests

BASE='https://www.librairiedialogues.fr/livre/'


def rubrique(raw,ean,url):
    soup=BeautifulSoup(raw,'html.parser')
    fields={}
    for row in soup.select('tr'):
        if row.th and row.td:
            key=row.th.get_text(' ',strip=True)
            value=row.td.get_text(' ',strip=True)
            if key in ('EAN13','Éditeur','Collection') and fields.setdefault(key,value)!=value:
                return None
    if fields.get('EAN13')!=ean:return None
    publisher=fields.get('Éditeur','')
    collection=fields.get('Collection','')
    description=' '.join(x.get_text(' ',strip=True) for x in soup.select('article.product-description'))
    # Un éditeur généraliste ou la seule rubrique BD ne suffisent jamais.
    ligne_bd=(publisher,collection) in {
        ('Glénat','Tchô !'),('Bamboo','BAMBOO HUMOUR'),('Drakoo','DRAK.FANTASY')}
    album=publisher=='Albert René' and 'album illustré' in description.casefold()
    documentaire=publisher=='Allary éditions' and 'dans cette bd' in description.casefold()
    contradictoire=re.search(r'\bmangas?\b',collection+' '+description,re.I)

    paths=[]
    for node in soup.select('ul.breadcrumb'):
        parts=[x.get_text(' ',strip=True) for x in node.select('li')]
        if parts[:2]!=['Accueil','Livres'] or len(parts)<5:return None
        paths.append(parts[2:-1])
    if not paths:return None
    def genre(path):
        root,section=path[:2]
        if root=='Mangas':return 'MANGA'
        if root=='BD' and not contradictoire and len(path)==2:
            if section in ('Les Classiques','BD adultes','BD jeunesse') and (ligne_bd or album):
                return 'NON_MANGA'
            if section=='BD Documentaires' and documentaire:return 'NON_MANGA'
        if re.search(r'manga|graphic|graphique|illustré|bande dessinée|\bbd\b',' '.join(path),re.I):return None
        if (root,section) in {
            ('Sciences Humaines et Sociales','Actualités'),
            ('Sciences Humaines et Sociales','Sciences sociales'),
            ('Littérature et Essais littéraires','Nouvelles'),
        } or path==['Loisirs','Loisirs créatifs et jeux','Jeux']:
            return 'NON_MANGA'
        if section in ('Romans contemporains','Romans Régionaux et de terroir','Romance','Romans noirs',
                       "Policier et Romans d'espionnage",'Thriller','Sciences politiques','Gastronomie'):
            return 'NON_MANGA'
    statuses={genre(p) for p in paths}
    if None in statuses or len(statuses)!=1:return None
    return dict(statut=statuses.pop(),source='Librairie Dialogues',isbn=ean,url=url,
                categories=paths,editeur=publisher,collection=collection,
                indice_description=('album illustré' if album else 'dans cette BD' if documentaire else ''),
                titre_fiche=soup.h1.get_text(' ',strip=True) if soup.h1 else '',raison='EAN de la fiche et rayons explicites concordants')


def chercher(ean):
    if not re.fullmatch(r'97[89][0-9]{10}',ean):return None
    if sum(int(n)*(1 if i%2==0 else 3) for i,n in enumerate(ean))%10:return None
    import preparation_privee as prive
    url=BASE+ean
    try:
        with requests.Session() as session:
            for _ in range(3):
                with session.get(url,timeout=(4,9),allow_redirects=False,stream=True) as response:
                    if response.status_code in (301,302,307,308):
                        url=urljoin(url,response.headers.get('Location',''))
                        if not url.startswith(BASE):return None
                        continue
                    if response.status_code!=200:return None
                    raw=bytearray()
                    for block in response.iter_content(65536):
                        raw.extend(block)
                        if len(raw)>2000000:return None
                    proof=rubrique(bytes(raw),ean,url)
                    if proof:
                        prive.conserver(bytes(raw),url,nature='notice_genre',isbn=ean)
                    return proof
    except requests.RequestException:
        return None
