"""Archives éditoriales pré-identifiées, sans dépendre du moteur de recherche Commons.

Les œuvres sont authentiques et anciennes. Les notices de la NGA et du Met
attestent l'accès libre ; les notices de la LOC identifient l'auteur et l'année.
Les reproductions de Doré proviennent de la collection Polona (1854).
Aucune image synthétique ou image de substitution générique.
"""
from __future__ import annotations
import preparation_privee as prive
import hashlib,io,time
from urllib.parse import quote,urlparse
from pathlib import Path
import requests
from PIL import Image,ImageOps
from .catalogue import STATE,read,write
from .photos_reelles import PhotosIndisponibles,_phash

CACHE=STATE/'photos_authentiques'/'archives_institutionnelles'
UA='Illyadera/2.0 (public GitHub repository; archival research)'
ALLOWED={'schulzmuseum.org','tezukaosamu.net','images-api.nasa.gov','images-assets.nasa.gov','images.metmuseum.org','collectionapi.metmuseum.org','www.metmuseum.org','api.nga.gov',
         'tile.loc.gov','cdn.loc.gov','upload.wikimedia.org','www.loc.gov'}
MET_CORPORA={
    'hogarth-gravures-incendie':('harlot',[(399540,1),(399542,2),(399545,3),(399547,4),(399551,6)]),
    'hogarth-heritage-huit-images':('rake',[(401576,1),(401573,2),(399561,8)]),
}
# Notices Wikimedia Commons (recherche Little Nemo 1905, auteur Winsor McCay,
# statut Public domain). Une autre numérisation impose une nouvelle vérification.
NEMO_ORIGINALS={
    "Little Nemo 1905-10-15.jpg": "339d7b1228ca24bbffa55afe46efb4203db484afb6875eaa5888684694fce9d6",
    "Little Nemo 1905-10-29.jpg": "858c2158e678dceb4ab25feea7a9e67973c85bd13b6102fd0d5bd1d43679c7ab",
    "Little Nemo 1905-11-05.jpg": "16586b20d7940cee3123f2dcb81b1efa10edcf4bbbbf5352e492fff157d56a2d",
    "Little Nemo 1905-11-12.jpg": "8eae9b9e60c695ce5da0bd136231b6a9e9a8abe52dd82d7e6bee379cfe37d20a",
    "Little Nemo 1905-12-10.jpg": "a7bcdb160c5730c766c7ffab577dd994453b42fbc90b0e714a30b90a00aa7c6b"
}
FACTS={'hokusai-fin-posthume','little-nemo-reves-journal','mccay-pseudonyme-silas','hokusai-manga-carnets','dore-cinq-cents-gravures'}|set(MET_CORPORA)
def commons(title):
    # Standard Wikimedia original path, from the exact file title in the notice.
    name=title.replace(' ','_');key=hashlib.md5(name.encode('utf8')).hexdigest()
    return 'https://upload.wikimedia.org/wikipedia/commons/'+key[0]+'/'+key[:2]+'/'+quote(name,safe='()')
def safe(url):
    p=urlparse(url)
    return p.scheme=='https' and p.hostname in ALLOWED and not p.username and not p.password and p.port in (None,443)
def request(session,url):
    if not safe(url):raise PhotosIndisponibles('Origine interdite')
    # Retry only short transient outages; no hammering a rate-limited provider.
    for i in range(2):
        met=urlparse(url).hostname=='images.metmuseum.org'
        options={'allow_redirects':False} if met or (urlparse(url).hostname.endswith('.nasa.gov') or urlparse(url).hostname in ('tezukaosamu.net','schulzmuseum.org')) else {}
        r=session.get(url,headers={'User-Agent':UA},timeout=(8,22),stream=True,**options)
        if met and r.status_code in (301,302,307,308):
            # Seul le miroir officiel à chemin identique est admis.
            mirror=url.replace('https://images.metmuseum.org/','https://images2.metmuseum.org/',1)
            if r.headers.get('Location')==mirror:
                r.close()
                r=session.get(mirror,headers={'User-Agent':UA},timeout=(8,22),stream=True,allow_redirects=False)
        if options and 300<=r.status_code<400:
            r.close()
            raise PhotosIndisponibles('Redirection interdite')
        if r.status_code not in (429,502,503,504):break
        delay=r.headers.get('Retry-After','2');r.close()
        if i or (delay.isdigit() and int(delay)>8):raise PhotosIndisponibles('Source temporairement indisponible')
        time.sleep(max(1,int(delay)) if delay.isdigit() else 2)
    try:
        if not safe(r.url) and not (met and r.url==url.replace("https://images.metmuseum.org/","https://images2.metmuseum.org/",1)):raise PhotosIndisponibles('Redirection interdite')
        r.raise_for_status()
        data=bytearray()
        for c in r.iter_content(65536):
            data.extend(c)
            if len(data)>35_000_000:raise PhotosIndisponibles('Archive trop volumineuse')
        return bytes(data)
    finally:r.close()
def file_for(session,url,notice,licence,author,label,cache):
    key=hashlib.sha256(url.encode()).hexdigest()[:24]
    dest=cache/(key+'.jpg');proof=cache/(key+'.json')
    from media_integrite import read_photo_cache,atomic_bytes
    meta=read_photo_cache(dest,proof,expected_notice=notice)
    original=next((digest for name,digest in NEMO_ORIGINALS.items() if url==commons(name)),None)
    if (meta is not None and meta.get('licence')==licence and meta.get('image_url')==url
            and (not original or meta.get('original_sha256')==original)):return dest,meta
    raw=request(session,url)
    digest=hashlib.sha256(raw).hexdigest()
    if original and digest!=original:raise PhotosIndisponibles('Numérisation différente de la notice vérifiée')
    with Image.open(io.BytesIO(raw)) as src:
        if min(src.size)<340 or src.width*src.height>85_000_000:raise PhotosIndisponibles('Résolution inadmissible')
        im=ImageOps.exif_transpose(src).convert('RGB');im.thumbnail((1800,1800),Image.Resampling.LANCZOS)
        out=io.BytesIO();im.save(out,'JPEG',quality=88,optimize=True)
    prive.conserver(raw,url,notice=notice,licence=licence,auteur=author,titre=label)
    data=out.getvalue();atomic_bytes(dest,data)
    meta={'original_sha256':digest,'titre_commons':label,'url_commons':notice,'image_url':url,'licence':licence,'auteur':author,
          'description':label,'sha256':hashlib.sha256(data).hexdigest(),'illustration_IA':False}
    write(proof,meta);return dest,meta
def sources(fact_id,session):
    if fact_id=='hokusai-fin-posthume':
        import json
        for oid,volume in ((57687,10),(57686,9),(57685,8),(57682,4),(57679,1)):
            endpoint='https://collectionapi.metmuseum.org/public/collection/v1/objects/'+str(oid)
            try:
                raw=request(session,endpoint)
                obj=json.loads(raw)
                title=obj['title']
                if (obj['objectID']!=oid or obj['isPublicDomain'] is not True
                        or obj['artistDisplayName']!='Katsushika Hokusai'
                        or 'Hokusai manga' not in title
                        or ('volume '+str(volume)+' ' not in title and not (volume==1 and 'first volume' in title))):continue
                url=obj['primaryImageSmall']
                if not safe(url) or urlparse(url).hostname!='images.metmuseum.org':continue
                prive.conserver(raw,endpoint,nature='licence')
                yield url,'https://www.metmuseum.org/art/collection/search/'+str(oid),'Domaine public — Met Open Access (CC0)',obj['artistDisplayName'],title
            except (requests.RequestException,KeyError,ValueError,TypeError,PhotosIndisponibles):
                continue
    elif fact_id=='little-nemo-reves-journal':
        for title in NEMO_ORIGINALS:
            notice='https://commons.wikimedia.org/wiki/File:'+title.replace(' ','_')
            yield (commons(title),notice,'Domaine public — planche publiée en 1905, auteur mort en 1934',
                   'Winsor McCay (1867–1934)','Little Nemo — '+title[12:-4])
    elif fact_id in MET_CORPORA:
        import json,re
        series,objects=MET_CORPORA[fact_id]
        for oid,plate in objects:
            notice='https://www.metmuseum.org/art/collection/search/'+str(oid)
            try:
                obj=json.loads(request(session,'https://collectionapi.metmuseum.org/public/collection/v1/objects/'+str(oid)))
                title=str(obj.get('title',''))
                if obj.get('objectID')!=oid or obj.get('isPublicDomain') is not True or 'William Hogarth' not in obj.get('artistDisplayName',''):continue
                if series not in title.casefold() or not re.search(r'plate\s+'+str(plate)+r'\b',title,re.I):continue
                for url in dict.fromkeys(x for x in (obj.get('primaryImageSmall'),obj.get('primaryImage')) if x):
                    if safe(url):yield url,notice,'Domaine public — Met Open Access (CC0)','William Hogarth (1697–1764)',title
            except (requests.RequestException,ValueError,TypeError,PhotosIndisponibles) as exc:
                print('NOTICE_ARCHIVE_INDISPONIBLE',oid,type(exc).__name__,flush=True)
    elif fact_id=='hokusai-manga-carnets':
        import json
        for oid,vol,direct in [
            (57679,1,'https://collectionapi.metmuseum.org/api/collection/v1/iiif/57679/165413/main-image'),
            (57682,4,'https://collectionapi.metmuseum.org/api/collection/v1/iiif/57682/202758/main-image'),
            (57687,10,'https://collectionapi.metmuseum.org/api/collection/v1/iiif/57687/202837/main-image'),
            (57686,9,''),(57685,8,''),(57804,'1–11','')]:
            notice='https://www.metmuseum.org/art/collection/search/'+str(oid)
            label='Hokusai Manga — volume '+str(vol)
            try:
                obj=json.loads(request(session,'https://collectionapi.metmuseum.org/public/collection/v1/objects/'+str(oid)))
                if not obj.get('isPublicDomain') or 'Hokusai' not in obj.get('artistDisplayName',''):continue
                urls=[obj.get('primaryImageSmall'),obj.get('primaryImage'),direct,*obj.get('additionalImages',[])[:4]]
            except Exception:
                # These three image URLs are explicitly linked from the checked
                # museum notices, all marked Public Domain.
                urls=[direct] if direct else []
            for url in dict.fromkeys(x for x in urls if x):
                yield url,notice,'Domaine public — Met Open Access (CC0)','Katsushika Hokusai (1760–1849)',label
        for title in ('Hokusaimanga vol1 okuzuke.jpg','Hokusaimanga vol3 title.jpg','Hokusaimangapas.png'):
            yield commons(title),'https://commons.wikimedia.org/wiki/File:'+quote(title.replace(' ','_')),'Domaine public — Hokusai (mort en 1849)','Katsushika Hokusai (1760–1849)',title
    elif fact_id=='mccay-pseudonyme-silas':
        # LOC notices contain exact reproduction identifiers and confirm Silas.
        for digital,notice,label in [
            ('07860','https://www.loc.gov/pictures/item/2005680624/','Le tramway — Dream of the Rarebit Fiend'),
            ('09520','https://www.loc.gov/pictures/item/2016684823/','La mère et son enfant — planche de 1907')]:
            for size in ('v','r'):
                yield ('https://tile.loc.gov/storage-services/service/pnp/ppmsca/'+digital[:3]+'00/'+digital+size+'.jpg',notice,
                       'Domaine public — œuvre publiée avant 1931, auteur mort en 1934; LOC sans restriction connue','Winsor McCay (1869–1934)',label)
        for uuid,notice,label in [
            ('b9502787-6dca-4a68-a925-ad0676150976','https://www.nga.gov/artworks/142155-dream-rarebit-fiend-bucking-automobile','Bucking Automobile, 1907'),
            ('244f37c4-bf6b-4f8e-b132-5a47a45de546','https://www.nga.gov/artworks/142157-dream-rarebit-fiend-here-comes-washington','Here Comes Washington, 1908')]:
            for size in ('1600,','full'):
                yield 'https://api.nga.gov/iiif/'+uuid+'/full/'+size+'/0/default.jpg',notice,'Domaine public — NGA Open Access','Winsor McCay (1869–1934)',label
        for title in ('Winsor McCay - Dream of the Rarebit Fiend - Flying Bed.png','Dream of the Rarebit Fiend 1905-01-07.jpg','Dream of the Rarebit Fiend 1905-01-28.jpg','Dream of the Rarebit Fiend 1905-02-25.jpg','Cauchemars de l\'amateur de fondue au Chester2.jpg'):
            yield commons(title),'https://commons.wikimedia.org/wiki/File:'+quote(title.replace(' ','_')),'Domaine public — publication 1904–1905; auteur mort en 1934','Winsor McCay (1869–1934)',title
    elif fact_id=='dore-cinq-cents-gravures':
        # Exact original page titles from Polona/GLAM Commons notices.
        for number in ('142927547','142927589','142927599','142927969','142927737','142927672','142927558'):
            title='Histoire pittoresque, dramatique et caricaturale de la Sainte Russie 1854 ('+number+').jpg'
            yield commons(title),'https://commons.wikimedia.org/wiki/File:'+quote(title.replace(' ','_')),'Domaine public — œuvre publiée en 1854, auteur mort en 1883','Gustave Doré (1832–1883)','Gravures de 1854 — exemplaire Polona '+number
        for number in ('2010645853','2010645854'):
            title='Histoire de la Sainte Russie LCCN'+number+'.jpg'
            yield commons(title),'https://www.loc.gov/item/'+number+'/','Domaine public — gravures de 1854; auteur mort en 1883','Gustave Doré (1832–1883)','Gravures de 1854 — exemplaire LOC '+number
def missions(fact,session):
    import json,re
    from urllib.parse import urlencode
    from .catalogue import independent_proofs
    if not prive.active() or not independent_proofs(fact):
        return
    meta=fact['preuve_structuree']
    mission=meta['subject_label']
    people=(meta['target_label'],meta['complement'])
    url='https://images-api.nasa.gov/search?'+urlencode({'q':mission+' '+people[1],'media_type':'image'})
    raw=request(session,url)
    prive.conserver(raw,url,nature='source_documentaire')
    rows=[]
    for item in json.loads(raw)['collection']['items'][:40]:
        info=item['data'][0]
        label=info.get('description','')
        code=info.get('nasa_id','')
        if not re.fullmatch(r'[A-Za-z0-9_-]+',code) or str(meta['annee']) not in label:continue
        if not re.search(r'\b'+re.escape(mission)+r'\b',label,re.I):continue
        names=sum(name in label for name in people)
        if not names or 'artist' in label.lower() or 'concept' in label.lower():continue
        for link in item.get('links',[]):
            image=link.get('href','')
            if image==f'https://images-assets.nasa.gov/image/{code}/{code}~orig.jpg':
                rows.append((-names,image,'https://images.nasa.gov/details/'+code,prive.INCONNU,'NASA',label[:500]))
    for row in sorted(rows):
        yield row[1:]


def galerie(fact):
    import re
    from .catalogue import valid_fact
    if not prive.active() or not valid_fact(fact):
        return None
    return re.fullmatch(r'https://tezukaosamu[.]net/en/manga/([0-9]{1,4})[.]html',fact['url_source'])


def illustrations(fact,session):
    from .decouverte import html_get
    from urllib.parse import urljoin
    from bs4 import BeautifulSoup
    import re
    page=fact['url_source']
    code='m'+galerie(fact)[1].zfill(4)
    html=html_get(page,session)
    soup=BeautifulSoup(html,'html.parser')
    if not soup.title:return
    title=soup.title.get_text(strip=True).split('｜')[0].split('ï½')[0]
    seen=set()
    for tag in soup.select('.manga-area img[src]'):
        image=urljoin(page,tag['src'])
        if image in seen:continue
        if not re.fullmatch(r'https://tezukaosamu[.]net/(?:en|jp)/manga/img/'+code+'/'+code+r'_(?:main[0-9]*|[0-9]{2})[.]jpg',image):continue
        seen.add(image)
        # L'URL du fichier identifie l'image, la fiche documente son rattachement à l'œuvre.
        yield image,image,prive.INCONNU,'Crédit non renseigné',title+' — '+image.split('/')[-1]
        if len(seen)>=8:return


def resolve(fact,*,session=None,cache=None):
    spatial=prive.active() and (fact.get('preuve_structuree') or {}).get('propriete')=='BAPTEME'
    album=galerie(fact)
    school=prive.active() and (fact.get('preuve_structuree') or {}).get('propriete')=='RETOUR_ECOLE'
    if not spatial and not school and not album and fact['id'] not in FACTS:raise PhotosIndisponibles('Pas de corpus institutionnel pré-identifié')
    session=session or requests.Session();cache=Path(cache or CACHE);cache.mkdir(parents=True,exist_ok=True)
    picked=[];proofs=[];hashes=[];origins=set();errors=[]
    if album:corpus=illustrations(fact,session)
    elif school:corpus=parcours_scolaire(fact,session)
    elif spatial:corpus=missions(fact,session)
    else:corpus=sources(fact['id'],session)
    for url,notice,licence,author,label in corpus:
        if notice in origins:continue
        try:
            file,meta=file_for(session,url,notice,licence,author,label,cache)
            h=_phash(file)
            if any((h^x).bit_count()<=6 for x in hashes):continue
            page=(1,3,4)[len(picked)]
            picked.append(file);hashes.append(h);origins.add(notice)
            proofs.append({**meta,'page':page,'role':label[:29],'pertinence':'Archive de l’œuvre précisément citée dans le récit : '+label,
                           'epoque':'historique','famille_source':notice,'fact_id':fact['id'],'intention_editoriale':fact['hook']})
            if school:
                proofs[-1].update(page_source=next(p['url'] for p in fact['preuves_independantes']
                                     if urlparse(p['url']).hostname=='schulzmuseum.org'),
                                  pertinence='Document du parcours de formation de '+fact['preuve_structuree']['subject_label']+' — '+label)
            if album:
                proofs[-1].update(page_source=fact['url_source'],epoque='non datée',
                                  pertinence='Illustration de la fiche officielle du manga '+label)
            if len(picked)==3:return picked,proofs
        except Exception as exc:
            errors.append(type(exc).__name__+': '+str(exc)[:110])
            print('ARCHIVE_REPLI',label,type(exc).__name__,str(exc)[:130],flush=True)
    raise PhotosIndisponibles('Corpus institutionnel '+fact['id']+' : '+str(len(picked))+'/3 ; '+'; '.join(errors[-5:]))


def parcours_scolaire(fact,session):
    """Sélectionner les notices illustrées du musée par légende et rôle."""
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin
    from .catalogue import independent_proofs
    if not prive.active() or not independent_proofs(fact):return
    meta=fact['preuve_structuree']
    for proof in fact['preuves_independantes']:
        url=proof['url']
        if urlparse(url).hostname!='schulzmuseum.org':continue
        from .decouverte import html_get
        page=html_get(url,session)
        items={}
        for image in BeautifulSoup(page,'html.parser').select('a.colorbox[href] img[alt]'):
            label=image['alt'].strip()
            src=urljoin(url,image.parent.get('href',''))
            if not src.startswith('https://schulzmuseum.org/wp-content/uploads/'):continue
            if 'Advertisement for ' in label and 'Art Instruction' in label:role=1
            elif meta['subject_label'] in label and 'offices of the '+meta['target_label'].rstrip('s') in label:role=2
            elif meta['subject_label'] in label and str(meta['annee']) in label and 'yearbook' in label:role=0
            else:continue
            items[role]=(src,src,prive.INCONNU,'Charles M. Schulz Museum',label)
        if len(items)==3:
            yield from (items[n] for n in range(3))
