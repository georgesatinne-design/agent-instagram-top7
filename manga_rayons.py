"""Contrôle du rayon lié à un EAN, sans déduire le genre du titre."""
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import requests

BASE='https://www.librairiedialogues.fr/livre/'


def rubrique(raw,ean,url,*,recouper=False,albums=()):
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
        ('Soleil','Lanfeust'),('Glénat','Tchô !'),('Bamboo','BAMBOO HUMOUR'),('Drakoo','DRAK.FANTASY')}
    album=publisher=='Albert René' and 'album illustré' in description.casefold()
    documentaire=publisher=='Allary éditions' and 'dans cette bd' in description.casefold()
    contradictoire=re.search(r'\bmangas?\b',collection+' '+description,re.I)

    paths=[]
    for node in soup.select('ul.breadcrumb'):
        parts=[x.get_text(' ',strip=True) for x in node.select('li')]
        if parts[:2]!=['Accueil','Livres'] or len(parts)<5:return None
        paths.append(parts[2:-1])
    if not paths and (publisher,collection) in {('Gallimard','Blanche'),('MR TAN AND CO','Mortelle Adèle')}:
        if contradictoire:return None
        return dict(statut='NON_MANGA',source='Librairie Dialogues',isbn=ean,url=url,
                    editeur=publisher,collection=collection,raison='Collection identifiée sur la notice ISBN')
    preuve=fiction_texte(ean,publisher,paths) if recouper else None
    confirmation=None
    if paths==[['BD','BD adultes']] and soup.h1 and not contradictoire:
        from manga_sources_hebdo import norm
        full=norm(soup.h1.get_text(' ',strip=True))
        marque=norm(publisher).removeprefix('editions ')
        hits=[r for r in albums if '/media/albums/' in r.get('cover_url','')
              and len(full.split())>=3 and len(marque)>=4
              and norm(r.get('alt','')).startswith(full+' '+marque)]
        if len(hits)==1:confirmation=hits[0]['alt']
    def genre(path):
        if confirmation:return 'NON_MANGA'
        root,section=path[:2]
        if preuve:return 'NON_MANGA'
        if root!='Mangas' and not contradictoire and not re.search('manga|graphique|dessinée',' '.join(path),re.I):
            if root in ('Ados et Jeunes Adultes','Jeunesse') and collection.startswith('Romans de '):return 'NON_MANGA'
            if root=='Jeunesse' and (section in ('Les tout-petits','de 3 à 6 ans','Loisirs et activités') or 'Premières lectures' in path):return 'NON_MANGA'
            if path in (['Loisirs','Sports'],['Sciences Humaines et Sociales','Géopolitique'],
                        ['Histoire et Géographie','Histoire','Histoire générale'],
                        ['Spiritualités, Esotérisme et Religions','Religions','Christianisme']):return 'NON_MANGA'
            if root=="Littératures de l'imaginaire" and (['Littérature et Essais littéraires','Romans contemporains','Francophones'] in paths or publisher=='De Saxus'):return 'NON_MANGA'
            if (publisher=='Pocket Jeunesse' and ['Littérature et Essais littéraires','Œuvres Classiques','Classiques commentés'] in paths):return 'NON_MANGA'
        if root=='Mangas':return 'MANGA'
        if (path==['Loisirs','Loisirs créatifs et jeux','Loisirs créatifs']
                and collection.startswith('Coloriages ')):return 'NON_MANGA'
        if path in (['Écologie et nature','Écologie'],['Économie-Droit-Gestion','Sciences Economiques'],
                   ['Littérature et Essais littéraires','Contes et Légendes']):return 'NON_MANGA'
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
                categories=paths,recoupement_albums=confirmation,recoupement_bnf=preuve,editeur=publisher,collection=collection,
                indice_description=('album illustré' if album else 'dans cette BD' if documentaire else ''),
                titre_fiche=soup.h1.get_text(' ',strip=True) if soup.h1 else '',raison='EAN de la fiche et rayons explicites concordants')


def chercher(ean,albums=()):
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
                    proof=rubrique(bytes(raw),ean,url,recouper=True,albums=albums)
                    if proof:
                        prive.conserver(bytes(raw),url,nature='notice_genre',isbn=ean)
                    return proof
    except requests.RequestException:
        return None


def fiction_texte(ean, publisher, paths, *, getter=requests.get):
    """La fiction jeunesse ne suffit pas. Exiger aussi le type de contenu et l'éditeur BnF."""
    if paths!=[['Ados et Jeunes Adultes','Jeunes Adultes','Science-Fiction']]:return None
    import xml.etree.ElementTree as ET
    from manga_qualite import BNF_SRU,HEADERS
    import preparation_privee as prive
    try:
        r=getter(BNF_SRU,params=dict(version='1.2',operation='searchRetrieve',
            query=f'bib.fuzzyISBN all "{ean}"',recordSchema='unimarcxchange',maximumRecords=5),
            headers=HEADERS,timeout=12,allow_redirects=False)
        if r.status_code!=200 or len(r.content)>1500000:return None
        records=[]
        for rec in ET.fromstring(r.content).iter():
            if not rec.tag.endswith('}record'):continue
            def values(tag,code):
                return {s.text for n in rec if n.get('tag')==tag for s in n if s.get('code')==code}
            if values('073','a')!={ean}:continue
            if (values('181','c')!={'txt'} or values('210','c')!={publisher}
                or re.search(r'manga|bande dessinée|illustrat|graphique',' '.join(rec.itertext()),re.I)):
                return None
            records.append(dict(isbn=ean,source=r.url,contenu='txt',editeur=publisher))
        if len(records)==1:
            prive.conserver(r.content,r.url,nature='notice_genre',isbn=ean)
            return records[0]
    except (requests.RequestException,ET.ParseError):pass
    return None


def hachette_isbn(html,ean,url,title):
    """Refuser les redirections vers un catalogue, les éditions voisines et les menus."""
    import json
    from manga_sources_hebdo import norm
    soup=BeautifulSoup(html,'html.parser')
    if not soup.h1 or not url.endswith('-'+ean+'/'):return None
    for script in soup.select('script[type="application/ld+json"]'):
        try:graph=json.loads(script.string or '{}')
        except ValueError:continue
        if not isinstance(graph,dict):continue
        for book in graph.get('@graph',[]):
            if not isinstance(book,dict) or book.get('@type')!='Book' or book.get('isbn')!=ean:continue
            label=soup.h1.get_text(' ',strip=True)
            if label!=book.get('name'):continue
            base=lambda t:re.split(r'\bedition\b',norm(t))[0].strip()
            if not base(title) or base(title)!=base(label):continue
            genres={node.get_text(' ',strip=True) for node in soup.select('a span.MuiChip-label')}
            if 'Littérature sentimentale' not in genres or any(re.search('manga|dessinée|comics',g,re.I) for g in genres):continue
            return dict(statut='NON_MANGA',source='Hachette Livre',isbn=ean,url=url,
                        titre_fiche=label,categories=sorted(genres),raison='ISBN et rubrique de la fiche éditeur')


def editeur_isbn(row):
    """Index public consulté une seule fois par processus pour un préfixe Hachette."""
    import preparation_privee as prive
    ean=str(row['ean'])
    if not re.fullmatch('978201[0-9]{7}',ean):return None
    try:
        url=index_editeur().get(ean)
        if not url:return None
        r=requests.get(url,timeout=12,allow_redirects=False)
        if r.status_code!=200 or len(r.content)>3000000:return None
        result=hachette_isbn(r.content,ean,url,row['titre_article'])
        if result:prive.conserver(r.content,url,nature='notice_genre',isbn=ean)
        return result
    except requests.RequestException:return None


from functools import lru_cache
@lru_cache(maxsize=1)
def index_editeur():
    base='https://www.hachette.fr/'
    books={}
    r=requests.get(base+'sitemap.xml',timeout=10,allow_redirects=False)
    if r.status_code!=200:return books
    for path in re.findall(r'<loc>https://www\.hachette\.fr/(products-\d+\.xml)</loc>',r.text)[:3]:
        r=requests.get(base+path,timeout=20,allow_redirects=False)
        if r.status_code!=200:break
        for url,key in re.findall(r'<loc>(https://www\.hachette\.fr/livre/[^/<>]+-(978201\d{7})/)</loc>',r.text):
            books[key]=url
    return books
