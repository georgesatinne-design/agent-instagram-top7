"""Croisement de notices. Les index seuls ne valident ni fait ni image."""
import hashlib
import re
from xml.etree import ElementTree as ET

from bs4 import BeautifulSoup
import preparation_privee as prive
from .catalogue import STATE, read, write, independent_proofs, valid_fact, fingerprint
from .decouverte_structuree import UA

MAD='https://mediaarts-db.artmuseums.go.jp'
BNF='https://catalogue.bnf.fr/api/SRU?version=1.2&operation=searchRetrieve&query=bib.title%20all%20%22hokusai%20manga%22&maximumRecords=3'
MET='https://www.metmuseum.org/art/collection/search/57804'
SERIE='hokusai-fin-posthume'


def lire(session,url,**options):
    with session.get(url,headers={'User-Agent':UA},timeout=(4,12),allow_redirects=False,
                     stream=True,**options) as response:
        if response.status_code!=200:raise ValueError('Notice indisponible')
        data=bytearray()
        for block in response.iter_content(65536):
            data.extend(block)
            if len(data)>4_000_000:raise ValueError('Notice trop longue')
        return bytes(data)


def piste(session,provider,offset):
    """Un appel par tour. Métadonnées de repérage, sans reprise de texte ni de couverture."""
    import json
    if provider=='GCD':
        url=f'https://www.comics.org/api/series/{offset+1}/?format=json'
        row=json.loads(lire(session,url))
        if row.get('api_url')!=url or not row.get('active_issues'):return None
        return row['name'],str(int(row['year_began']))
    if provider!='MAD':raise ValueError('Index inconnu')
    query=f"""SELECT ?book ?title ?author WHERE {{
      ?book a <{MAD}/data/class#MangaBook> ;
            <https://schema.org/name> ?title ;
            <https://schema.org/creator> ?author .
      FILTER(isLiteral(?author))
    }} LIMIT 1 OFFSET {int(offset)}"""
    rows=json.loads(lire(session,MAD+'/sparql',params={'query':query,'format':'json'}))['results']['bindings']
    if rows and rows[0]['book']['value'].startswith(MAD+'/id/'):
        return rows[0]['title']['value'],rows[0]['author']['value']


def extraire(xml,html):
    if re.search(br'<!DOCTYPE|<!ENTITY',xml,re.I):raise ValueError('XML non admis')
    for record in ET.fromstring(xml).findall('.//{*}recordData'):
        notice=' '.join(s.strip() for s in record.itertext() if s.strip())
        ark=re.search(r'ark:/12148/cb[a-z0-9]+',notice)
        note=re.search(r'Manga.{0,30}comptant (\d+) vol\..{0,80}publiée entre (\d{4}) et (\d{4})',notice)
        if ark and note and 'Hokusai manga' in notice and 'Katsushika Hokusai 1760-1849' in notice:
            break
    else:raise ValueError('Notice BnF insuffisante')
    soup=BeautifulSoup(html,'html.parser')
    for node in soup(['script','style']):node.decompose()
    text=' '.join(soup.stripped_strings)
    passage=re.search(r'The series Hokusai manga had fifteen volumes\. The first volume was published in (\d{4}).{0,285}ending with volume (\d+) in (\d{4}), long after Hokusai.s death in\s*(\d{4})',text)
    if (not passage or 'the tenth, which was supposed to be the final volume' not in passage[0]
            or 'so popular that the publishers added several more books' not in passage[0]):
        raise ValueError('Notice Met insuffisante')
    start,count,end,death=passage.groups()
    if (count,start,end)!=note.groups() or not int(start)<int(death)<int(end):
        raise ValueError('Chronologie divergente')
    proofs=[]
    for url,data,excerpt in [('https://catalogue.bnf.fr/'+ark[0],xml,note[0]),(MET,html,passage[0])]:
        proofs.append(dict(url=url,page_sha256=hashlib.sha256(data).hexdigest(),
                           assertions_sha256=hashlib.sha256(excerpt.encode()).hexdigest(),extrait=excerpt))
    return dict(id=SERIE,topic='Hokusai',theme='COULISSES',type_preuve='SOURCE_PRIMAIRE_OFFICIELLE',
                hook='Comment Hokusai a-t-il pu sortir un livre après sa mort ?',
                fait=f'Le dernier volume des Hokusai Manga paraît en {end}, soit {int(end)-int(death)} ans après la mort de Katsushika Hokusai.',
                contexte=f'Le premier recueil de croquis paraît en {start}. Selon le Met, le dixième devait clore la série.',
                detail=f'Le succès des dessins incite les éditeurs à poursuivre la collection. Elle atteint finalement {count} volumes.',
                question='Quel dessin aimerais-tu retrouver dans ces carnets ?',
                url_source=MET,preuve_courte=passage[0],preuves_independantes=proofs)


def croiser(session,state=STATE):
    if not prive.active():raise RuntimeError('Atelier requis')
    file=state/'decouvertes.json'
    data=read(file,{'faits':[]})
    if any(f['id']==SERIE for f in data['faits']):return False
    xml=lire(session,BNF)
    html=lire(session,MET)
    fact=extraire(xml,html)
    if not valid_fact(fact) or not independent_proofs(fact):raise ValueError('Recoupement invalide')
    from .catalogue import bank
    if any(fingerprint(f)==fingerprint(fact) or f['id']==SERIE for f in bank()):return False
    for url,raw in ((BNF,xml),(MET,html)):prive.conserver(raw,url,nature='notice')
    data['faits'].append(fact)
    write(file,data)
    return True
