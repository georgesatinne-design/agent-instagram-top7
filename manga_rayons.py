"""Contrôle du rayon lié à un EAN, sans déduire le genre du titre."""
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import requests

BASE='https://www.librairiedialogues.fr/livre/'


def rubrique(raw,ean,url,*,recouper=False):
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
    preuve=fiction_texte(ean,publisher,paths) if recouper else None
    def genre(path):
        root,section=path[:2]
        if preuve:return 'NON_MANGA'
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
                categories=paths,recoupement_bnf=preuve,editeur=publisher,collection=collection,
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
                    proof=rubrique(bytes(raw),ean,url,recouper=True)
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
